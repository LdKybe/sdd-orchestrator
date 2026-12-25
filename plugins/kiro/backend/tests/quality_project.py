"""品質の確かめ(kiro-quality check)の試験の土台。

- `Project`: 一時のフォルダのリポジトリ。ファイルを書いてコミットし、設定のファイルを書き、
  コマンドを走らせて終了コードと結果の JSON を受け取る。コマンドは、入口
  `kiro_spec.quality.cli.main` を同じプロセスの中で呼ぶ
- 差分の読み取りの偽のクラス(`FakeRepo`): 入口が作る `diff.Repo` の代わり。コミットは、作業ツリーの
  ファイルの写しで、git を起動しない。足した行は、行の並びの差分から出す(git の `-U0` と同じ数え方)
- 道具の偽物(`Fake`): 道具を起動するつなぎ目 `spawn_tool` の代わり。決まったファイルを書き、決まった
  出力と終了コードを返し、呼ばれた引数を残す。時間切れと起動できないときは、本物と同じ結果を返す
  (本物の形は test_kiro_boundary_quality_tools.py と test_kiro_boundary_quality_diff.py が確かめる)

本物の git と道具の台本を使う形(`GitProject`)は、quality_boundary.py にある。
"""

import contextlib
import difflib
import fnmatch
import hashlib
import io
import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files as file_io
from kiro_spec.quality import cli, diff
from kiro_spec.quality.adapters import base as adapters_base
from kiro_spec.quality.adapters.base import Launch, Unreadable

GOLDEN = Path(__file__).resolve().parent / "golden" / "quality"
RESULT_KEYS = {
    "version",
    "phase",
    "base",
    "head",
    "passed",
    "reasons",
    "settings",
    "settings_problems",
    "targets",
    "loosened",
    "error",
}


def timed_out(command: list[str], seconds: float) -> Unreadable:
    """道具が時間切れになったときに、つなぎ目が返す結果。"""
    return Unreadable(f"`{' '.join(command)}` が {seconds} 秒で終わりませんでした(時間切れ)。")


def cannot_start(command: list[str]) -> Unreadable:
    """道具のコマンドが見つからないときに、つなぎ目が返す結果。"""
    return Unreadable(f"`{' '.join(command)}` を起動できません(FileNotFoundError)。")


@dataclass
class Run:
    code: int
    result: dict[str, Any]
    summary: str  # 標準エラー(人が読む要約)
    output: str = ""  # 標準出力(結果の JSON の文字列)

    def target(self, name: str) -> dict[str, Any]:
        return next(t for t in self.result["targets"] if t["name"] == name)


class Killed(BaseException):
    """計測の途中で、kiro-quality のプロセスが止まった。"""


class FakeClock:
    """テストが進めた分だけ進む時計。待機は、時間を置かずに `waiting` を呼んで終わる。"""

    def __init__(self) -> None:
        self.seconds = 0.0
        self.waiting: Callable[[], None] = lambda: None

    def now(self) -> datetime:
        return datetime(2026, 12, 24, 10, tzinfo=UTC) + timedelta(seconds=self.seconds)

    def elapsed(self) -> float:
        return self.seconds

    def pause(self) -> None:
        self.waiting()

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


@dataclass
class Fake:
    """偽の道具の 1 つ。`command` を設定に置き、`calls` で呼ばれた引数を読む。"""

    command: list[str]
    spec: dict[str, Any]
    calls: list[list[str]] = field(default_factory=list)
    cwds: list[Path] = field(default_factory=list)  # 呼ばれた回ごとの、走らせたフォルダ
    clock: FakeClock = field(default_factory=FakeClock)

    def answer(
        self, launch: Launch, args: list[str]
    ) -> subprocess.CompletedProcess[str] | Unreadable:
        """道具を 1 回走らせた結果。台本(`TOOL_SCRIPT`)と同じ動き。"""
        command = [*self.command, *args]
        if "--version" in args:
            text = self.spec.get("version_text", "")
            return subprocess.CompletedProcess(command, self.spec.get("version", 0), text, "")
        self.calls.append(list(args))
        self.cwds.append(launch.cwd)
        env = {**os.environ, **launch.tool["env"]}
        if any(env.get(key) != value for key, value in self.spec.get("env", {}).items()):
            return subprocess.CompletedProcess(command, 97, "", "")
        self.clock.advance(self.spec.get("seconds", 0))
        if self.spec.get("hangs"):
            return timed_out(command, launch.tool["timeout_seconds"])
        for path, text in self.spec.get("write", {}).items():
            _put(launch.cwd / path, text)
        if "mutmut" in self.spec:
            _mutmut(launch.cwd, self.spec["mutmut"], args)
        log = ""
        if "stryker" in self.spec:
            log = _stryker(launch.cwd, self.spec["stryker"], args)
        if "during" in self.spec:
            self.spec["during"]()
        if self.spec.get("stops"):
            raise Killed
        if "oxlint" in self.spec:
            return _oxlint(launch.cwd, self.spec["oxlint"], command, args)
        outputs = self.spec.get("stdouts", [])
        count = len(self.calls)
        stdout = outputs[count - 1] if count <= len(outputs) else self.spec.get("stdout", log)
        return subprocess.CompletedProcess(
            command, self.spec.get("exit", 0), stdout, self.spec.get("stderr", "")
        )


def _put(path: Path, text: str) -> None:
    file_io.make_dir(path.parent)
    file_io.write_text_atomic(path, text)


def _mutmut(cwd: Path, conf: dict[str, Any], args: list[str]) -> None:
    """偽の mutmut。`run <名前の型>…` を受け、どのファイルの `.meta` にも全部の書き換えを載せ、
    名前の型に当たる書き換えにだけ終了コードを書く(ほかは null。走らなかった物)。"""
    patterns = [arg for arg in args[1:] if not arg.startswith("-")]
    folder = cwd / conf.get("dir", "mutants")
    _put(folder / "mutmut-stats.json", "{}")
    for name, mutants in conf["files"].items():
        codes, spans = {}, {}
        for key, (start, end, code) in mutants.items():
            ran = any(fnmatch.fnmatchcase(key, pattern) for pattern in patterns)
            codes[key] = code if ran else None
            spans[key] = [start, 4, end, 9]
        meta = {"exit_code_by_key": codes, "source_span_by_key": spans}
        _put(folder / f"{name}.meta", json.dumps(meta, ensure_ascii=False))


def _mutate_ranges(args: list[str]) -> dict[str, list[tuple[int, int]]]:
    """`--mutate <ファイル>[:<開始>-<終わり>],…` の範囲(ファイルごと)。"""
    ranges: dict[str, list[tuple[int, int]]] = {}
    for item in args[args.index("--mutate") + 1].split(","):
        path, _, span = item.rpartition(":")
        if not path or "-" not in span:
            path, span = item, "1-1000000"
        start, end = span.split("-")
        ranges.setdefault(path, []).append((int(start), int(end)))
    return ranges


def _stryker(cwd: Path, conf: dict[str, Any], args: list[str]) -> str:
    """偽の StrykerJS。`--mutate` の範囲に入る書き換え(行の全部が範囲に入る物。`"always": True` の
    物は範囲によらず)だけを報告に載せる。
    `outside` のファイル(リポジトリの外を指す名前)は、書き換え無しで報告の頭に載せる。
    `omit_empty` が真なら、本物と同じに、書き換えの無いファイルを報告に載せない。
    返り値は標準出力のログ(本物の info の 2 行。見つけたファイルの数と作った書き換えの数)。
    `log` があれば、その文を返す。"""
    ranges = _mutate_ranges(args)
    files: dict[str, Any] = {
        name: {"language": "typescript", "mutants": []} for name in conf.get("outside", [])
    }
    found = made = 0
    for path, mutants in conf["files"].items():
        if path not in ranges:
            continue
        chosen = [
            mutant
            for mutant in mutants
            if mutant.get("always")
            or any(start <= mutant["start"] and mutant["end"] <= end for start, end in ranges[path])
        ]
        found, made = found + 1, made + len(chosen)
        if conf.get("omit_empty") and not chosen:
            continue
        files[path] = {
            "language": "typescript",
            "mutants": [
                {
                    "id": f"{path}#{number}",
                    "mutatorName": "ConditionalExpression",
                    "replacement": "true",
                    "status": mutant["status"],
                    "location": {
                        "start": {"line": mutant["start"], "column": 1},
                        "end": {"line": mutant["end"], "column": 2},
                    },
                    # 試験ごとのカバレッジ(StrykerJS の既定)なら、どの書き換えにも付く
                    "coveredBy": mutant.get("coveredBy", []),
                }
                for number, mutant in enumerate(chosen)
            ],
        }
    report: dict[str, Any] = {"schemaVersion": "1.0", "files": files}
    _put(cwd / conf.get("report", "reports/mutation/mutation.json"), json.dumps(report))
    return conf.get(
        "log",
        f"INFO ProjectReader Found {found} of 99 file(s) to be mutated.\n"
        f"INFO Instrumenter Instrumented {found} source file(s) with {made} mutant(s)\n",
    )


def _oxlint(
    cwd: Path, conf: dict[str, Any], command: list[str], args: list[str]
) -> subprocess.CompletedProcess[str]:
    """偽の oxlint。`-c <設定> --format json --no-ignore <ファイル>…` を受ける。

    設定が複雑度の上限 0 なら、渡されたファイルの関数(`functions`: {cwd からのパス:
    [[始まりの行, 終わりの行, 名前]]})を、本物と同じ形(関数の始まりから終わりまでのバイトの範囲)で
    報告する。ほかの設定では何も報告しない。関数の範囲を取る走らせのファイルは、`spans` に足す。
    """
    config = json.loads(file_io.read_text(Path(args[args.index("-c") + 1])))
    files = args[args.index("--no-ignore") + 1 :]
    zero = config["rules"].get("eslint/complexity") == ["error", {"max": 0}]
    if zero:
        conf.setdefault("spans", []).append(files)
    if zero and conf.get("broken"):  # 関数の範囲(labels)の無い、読めない出力
        broken = [{"message": "function `f`", "code": "eslint(complexity)", "filename": files[0]}]
        stdout = json.dumps({"diagnostics": broken, "number_of_files": len(files)})
        return subprocess.CompletedProcess(command, 1, stdout, "")
    diagnostics = []
    for path in files if zero else []:
        source = file_io.read_bytes(cwd / path)
        starts = [0, *(index + 1 for index, byte in enumerate(source) if byte == ord("\n"))]
        for start, end, name in conf.get("functions", {}).get(path, []):
            offset = starts[start - 1]
            length = starts[end] - 1 - offset if end < len(starts) else len(source) - offset
            diagnostics.append(
                {
                    "message": f"function `{name}` has a complexity of 1. Maximum allowed is 0.",
                    "code": "eslint(complexity)",
                    "filename": path,
                    "labels": [{"span": {"offset": offset, "length": length, "line": start}}],
                }
            )
    stdout = json.dumps({"diagnostics": diagnostics, "number_of_files": len(files)})
    return subprocess.CompletedProcess(command, int(bool(diagnostics)), stdout, "")


def _sha(number: int) -> str:
    return hashlib.sha1(f"commit-{number}".encode()).hexdigest()


def _rows(text: str) -> list[str]:
    """行に分ける(git と同じく、改行だけで分け、改行を残す)。"""
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


def added_lines(old: str, new: str) -> set[int]:
    """新しい側で、足した・変えた行の番号。"""
    matcher = difflib.SequenceMatcher(None, _rows(old), _rows(new), autojunk=False)
    return {
        line + 1
        for tag, _, _, start, end in matcher.get_opcodes()
        if tag in ("replace", "insert")
        for line in range(start, end)
    }


def cut_places(old: str, new: str) -> list[dict[str, int]]:
    """行を消した所。新しい側で、すぐ前にある行の番号と、消した行の字下げの深さ。"""
    before = _rows(old)
    matcher = difflib.SequenceMatcher(None, before, _rows(new), autojunk=False)
    found = []
    for tag, first, last, start, _ in matcher.get_opcodes():
        # 同じ行が続くと、消した所の取り方がいくつもある。git と同じに、いちばん下の取り方にする
        while tag == "delete" and last < len(before) and before[first] == before[last]:
            first, last, start = first + 1, last + 1, start + 1
        if tag in ("replace", "delete"):
            depths = [len(row) - len(row.lstrip()) for row in before[first:last] if row.strip()]
            found.append({"after": start, "indent": depths[0] if depths else 0})
    return found


class History:
    """コミットの並び。コミットは、作業ツリーの全部のファイルの写し。"""

    def __init__(self) -> None:
        self.commits: list[tuple[str, dict[str, str]]] = []

    def snapshot(self, root: Path) -> str:
        files = {
            path.relative_to(root).as_posix(): file_io.read_bytes(path).decode("utf-8", "replace")
            for path in sorted(file_io.walk(root))
            if file_io.is_file(path)
        }
        sha = _sha(len(self.commits))
        self.commits.append((sha, files))
        return sha

    def find(self, revision: str) -> dict[str, str] | None:
        shas = [sha for sha, _ in self.commits]
        if revision in shas:
            return self.commits[shas.index(revision)][1]
        name, _, back = revision.partition("~")
        if name in ("HEAD", "main") and (back.isdigit() or not back):
            index = len(self.commits) - 1 - int(back or 0)
            return self.commits[index][1] if index >= 0 else None
        return None

    def sha(self, revision: str) -> str:
        files = self.find(revision)
        return next(sha for sha, found in self.commits if found is files)


class FakeRepo:
    """差分の読み取りの偽のクラス(入口が作る `diff.Repo` の代わり)。本物と同じ 5 つの関数を持つ。"""

    def __init__(self, root: Path, history: History | None, broken: Exception | None) -> None:
        self.root = root
        self.history = history
        self.broken = broken

    def resolve(self, revision: str) -> str:
        if self.history is None:
            raise diff.GitError("git のリポジトリではありません。")
        if self.history.find(revision) is None:
            raise diff.GitError(f"コミット「{revision}」がありません。")
        return self.history.sha(revision)

    def changed(self, base: str, head: str) -> dict[str, set[int]]:
        if self.broken is not None:
            raise self.broken
        old, new = self._files(base), self._files(head)
        lines = {path: added_lines(old.get(path, ""), text) for path, text in new.items()}
        return {path: added for path, added in lines.items() if added}

    def cuts(self, base: str, head: str) -> dict[str, list[dict[str, int]]]:
        old, new = self._files(base), self._files(head)
        places = {path: cut_places(old.get(path, ""), text) for path, text in new.items()}
        return {path: cuts for path, cuts in places.items() if cuts}

    def show(self, revision: str, path: str) -> str:
        return self._files(revision).get(path, "")

    def files(self, head: str) -> list[str]:
        return sorted(self._files(head))

    def _files(self, revision: str) -> dict[str, str]:
        return self.history.find(revision)  # type: ignore[union-attr, return-value]


@dataclass
class Project:
    base: Path  # 一時のフォルダ(この下に repo/ を作る)
    monkeypatch: pytest.MonkeyPatch | None = None
    root: Path = field(init=False)
    tools: Path = field(init=False)
    count: int = 0
    fakes: list[Fake] = field(default_factory=list)
    broken: Exception | None = None  # 差分の読み取りが出す、思わぬ例外
    clock: FakeClock = field(default_factory=FakeClock)

    def __post_init__(self) -> None:
        self.root = self.base / "repo"
        self.tools = self.base / "tools"
        file_io.make_dir(self.root)
        file_io.make_dir(self.tools)
        self.top = self.root
        self.start()
        self.write("README.md", "見本\n")
        self.commit("始まり")

    def clear(self) -> None:
        """一時のフォルダを空にし、コミットと偽の道具を消して、作った直後と同じにする。"""
        file_io.remove_tree(self.root)
        file_io.remove_tree(self.tools)
        file_io.make_dir(self.root)
        file_io.make_dir(self.tools)
        self.history = History()
        self.fakes.clear()
        self.count = 0
        self.write("README.md", "見本\n")
        self.commit("始まり")

    def start(self) -> None:
        """差分の読み取りと道具のつなぎ目を、偽物に替える。"""
        assert self.monkeypatch is not None, "偽物を入れるには monkeypatch を渡す"
        self.history = History()
        self.monkeypatch.setattr(diff, "Repo", self._repo)
        self.monkeypatch.setattr(adapters_base, "spawn_tool", self._spawn)

    def _repo(self, root: Path) -> FakeRepo:
        found = file_io.resolve(Path(root)) == file_io.resolve(self.top)
        return FakeRepo(Path(root), self.history if found else None, self.broken)

    def _spawn(self, launch: Launch, command: Any) -> subprocess.CompletedProcess[str] | Unreadable:
        command = list(command)
        for fake in self.fakes:
            if command[: len(fake.command)] == fake.command:
                return fake.answer(launch, command[len(fake.command) :])
        return cannot_start(command)

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        file_io.make_dir(target.parent)
        file_io.write_text_atomic(target, text)

    def remove(self, path: str) -> None:
        file_io.remove(self.root / path)

    def move(self, old: str, new: str) -> None:
        """ファイルの名前を変える(`git mv` と同じ)。"""
        target = self.root / new
        file_io.make_dir(target.parent)
        file_io.rename(self.root / old, target)

    def commit(self, message: str = "変更") -> str:
        """作業ツリーの全部をコミットし、その SHA を返す。"""
        return self.history.snapshot(self.root)

    def settings(self, data: dict[str, Any] | str) -> None:
        """設定のファイルを書く(JSON は YAML としても読める)。文字列は、そのまま書く。"""
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=1)
        self.write(".kiro/settings/quality.yaml", text)

    def fake(self, **spec: Any) -> Fake:
        """偽の道具を作る。

        spec: `write`({パス: 中身}。パスは絶対、または走らせたフォルダからの相対)、`stdout`、
        `stdouts`(呼ばれた回ごとの標準出力)、`stderr`、`exit`(終了コード)、`hangs`(終わらない。
        時間切れの結果を返す)、`version`(`--version` の終了コード)、`env`(渡されているはずの
        環境変数。違えば、何も書かずに終了コード 97)、`version_text`(`--version` の標準出力)、
        `seconds`(走っている間に、時計 `clock` を進める秒数)、`during`(ファイルを書いたあと、
        終わる前に呼ぶ関数)、`stops`(ファイルを書いたあと、kiro-quality ごと止まる)。

        道具の動きをまねる 3 つ(呼ばれた引数に応じて書く・答える):
        - `mutmut`: {"dir": 結果のフォルダ, "files": {ファイル: {鍵: [始まりの行, 終わりの行,
          終了コード]}}}。`run <名前の型>…` の型に当たる鍵にだけ終了コードを書き、ほかは null
          (走らなかった)
        - `stryker`: {"report": 報告, "files": {ファイル: [{"start", "end", "status",
          "coveredBy"?, "always"?}]}, "outside"?: [名前]}。
          `--mutate` の範囲に入る書き換え(`always` の物は範囲によらず)だけを載せる。`coveredBy` の
          既定は空の並び。`outside` はリポジトリの外のファイルとして頭に載せる
        - `oxlint`: {"functions": {ファイル: [[始まりの行, 終わりの行, 名前]]}}。複雑度の上限 0 の
          走らせで、渡されたファイルの関数を本物と同じ形で報告する(ほかの走らせは違反なし)。
          `"broken": True` なら、その走らせは範囲(labels)の無い 1 件を返す
        """
        self.count += 1
        made = Fake([f"tool-{self.count}"], spec, clock=self.clock)
        self.fakes.append(made)
        return made

    def golden(self, relative: str) -> str:
        """実際の道具が書いた出力の見本。`{ROOT}` は、このリポジトリの最上位に置き換える。"""
        text = file_io.read_text(GOLDEN / relative)
        return text.replace("{ROOT}", str(self.root))

    def copy_golden(self, relative: str) -> None:
        """見本のプロジェクト(`golden/quality/<relative>` の下)を、リポジトリの最上位に写す。"""
        source = GOLDEN / relative
        for path in file_io.walk(source):
            target = self.root / path.relative_to(source)
            if file_io.is_dir(path):
                file_io.make_dir(target)
            else:
                file_io.copy_file(path, target)

    def check(self, base: str, phase: str = "task", head: str | None = None) -> Run:
        """`kiro-quality check` を、このリポジトリの最上位で走らせる。"""
        argv = ["check", "--phase", phase, "--base", base]
        if head is not None:
            argv += ["--head", head]
        return self.run(argv)

    def run(self, argv: list[str]) -> Run:
        out, err = io.StringIO(), io.StringIO()
        # 入口はカレントディレクトリのリポジトリを測る。インメモリ実装ならその中の、本物なら OS の
        chdir = getattr(file_io.FILES, "chdir", os.chdir)
        before = file_io.cwd()
        chdir(self.root)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(argv)
        finally:
            chdir(before)
        text = out.getvalue()
        return Run(code, json.loads(text) if text.strip() else {}, err.getvalue(), text)


def scopes(coverage: str = "none", mutation: str = "none") -> dict[str, Any]:
    """設定の、範囲の 2 つの塊(両方の検証を同じ範囲にする)。"""
    return {
        "coverage": {"task": coverage, "final": coverage},
        "mutation": {"task": mutation, "final": mutation},
    }


def measuring(coverage: str = "diff", **keys: Any) -> dict[str, Any]:
    """カバレッジだけをはかる設定(ミューテーションテストは「なし」、関数の大きさの決まりは無効)。"""
    return {
        "coverage": {"task": coverage, "final": coverage, **keys},
        "mutation": {"task": "none", "final": "none"},
        "rules": {"function_size_tool": False},
    }


def mutating(task: str = "diff", final: str | None = None) -> dict[str, Any]:
    """ミューテーションテストだけをはかる設定(カバレッジは「なし」、関数の大きさの決まりは無効)。"""
    return {
        "coverage": {"task": "none", "final": "none"},
        "mutation": {"task": task, "final": final or task},
        "rules": {"function_size_tool": False},
    }


def sizing(**keys: Any) -> dict[str, Any]:
    """関数の大きさだけをはかる設定(カバレッジとミューテーションテストは「なし」)。"""
    return {**scopes(), **keys}


# mutmut が結果のフォルダに書く印(これがあるフォルダだけを、つなぎが削除する)
MUTMUT_DONE = {"mutants/mutmut-stats.json": "{}"}


def target(name: str = "svc", **keys: Any) -> dict[str, Any]:
    """設定の対象の 1 つ。root の既定は名前と同じフォルダ、include の既定は Python のファイル。"""
    return {"name": name, "root": name, "include": ["**/*.py"], **keys}


def coverage_tool(fake: Fake, tool: str = "coverage-json", **keys: Any) -> dict[str, Any]:
    """カバレッジの計測の設定。入っているかの確かめは、偽の道具に `--version` を渡す。"""
    return {"tool": tool, "command": fake.command, "probe": [*fake.command, "--version"], **keys}


def spanned(
    project: "Project", functions: dict[str, list[list[Any]]] | None = None
) -> dict[str, Any]:
    """関数の範囲を答える偽の oxlint の、関数の大きさの設定(TypeScript の対象に置く)。

    範囲が「差分」の TypeScript のミューテーションテストは、関数の範囲をこの道具で取るので、
    StrykerJS の差分の試験で対象に置く。functions は {cwd からのパス: [[始まりの行, 終わりの行,
    名前]]}。書かれていないファイルには関数が無い(全部の行が関数の外)。
    """
    return size_tool(project.fake(oxlint={"functions": functions or {}}), "oxlint")


def coverage_json(files: dict[str, tuple[list[int], list[int]]]) -> str:
    """coverage.py の JSON の報告。files は {パス: (通った行, 通っていない行)}。"""
    return json.dumps(
        {
            "files": {
                path: {
                    "executed_lines": executed,
                    "missing_lines": missing,
                }
                for path, (executed, missing) in files.items()
            }
        }
    )


def lines(count: int, start: int = 1) -> str:
    """`v<番号> = <番号>` が並ぶ Python のソース(1 行が 1 つの数えられる行)。"""
    return "".join(f"v{number} = {number}\n" for number in range(start, start + count))


def function(count: int, name: str = "f") -> str:
    """1 つの関数 `name` だけの Python のソース。

    `count` 行で、1 行目が def、2 行目から `v<番号> = <番号>`。

    範囲が「差分」のミューテーションテストは関数の単位で走るので、書き換えを関数の中に置く試験で使う。
    """
    return f"def {name}():\n" + "".join(f"    v{n} = {n}\n" for n in range(2, max(count, 2) + 1))


def lcov(files: dict[str, tuple[list[int], list[int]]]) -> str:
    """lcov の報告。files は {パス: (通った行, 通っていない行)}。"""
    records = []
    for path, (executed, missing) in files.items():
        hits = [f"DA:{line},1" for line in executed] + [f"DA:{line},0" for line in missing]
        records.append("\n".join(["TN:", f"SF:{path}", *hits, "end_of_record"]))
    return "\n".join(records) + "\n"


def mutation_tool(fake: Fake, tool: str = "mutmut", **keys: Any) -> dict[str, Any]:
    """ミューテーションテストの計測の設定。入っているかの確かめは、既定(`--version`)に任せる。"""
    return {"tool": tool, "command": fake.command, **keys}


def mutmut_meta(module: str, mutants: list[tuple[int, int | None]]) -> str:
    """mutmut の結果のファイル(`<ファイル>.meta`)。mutants は (行, 試験の終了コード) の並び。"""
    names = [f"{module}.x_f__mutmut_{number}" for number in range(1, len(mutants) + 1)]
    return json.dumps(
        {
            "exit_code_by_key": {
                name: code for name, (_, code) in zip(names, mutants, strict=True)
            },
            "source_span_by_key": {
                name: [line, 4, line, 9] for name, (line, _) in zip(names, mutants, strict=True)
            },
        }
    )


def stryker_report(files: dict[str, list[tuple[int, int, str]]]) -> str:
    """StrykerJS の JSON の報告。files は {パス: (始まりの行, 終わりの行, 状態) の並び}。"""
    return json.dumps(
        {
            "schemaVersion": "1.0",
            "files": {
                path: {
                    "language": "typescript",
                    "mutants": [
                        {
                            "id": str(number),
                            "mutatorName": "ConditionalExpression",
                            "replacement": "true",
                            "status": status,
                            "location": {
                                "start": {"line": start, "column": 1},
                                "end": {"line": end, "column": 2},
                            },
                            "coveredBy": [],
                        }
                        for number, (start, end, status) in enumerate(mutants)
                    ],
                }
                for path, mutants in files.items()
            },
        }
    )


def size_tool(fake: Fake, tool: str = "ruff", **keys: Any) -> dict[str, Any]:
    """関数の大きさの計測の設定。入っているかの確かめは、既定(`--version`)に任せる。"""
    return {"tool": tool, "command": fake.command, **keys}


# --- はかった結果(判定のモデルの入力)から、それを入口に出させる変更と道具を作る ----------

# 除外コメントの書き方(種類ごと)。理由は、同じコメントの中に書く
EXCLUSION_MARKERS = {
    "coverage": "pragma: no cover",
    "mutation": "pragma: no mutate",
    "lint": "noqa: C901",
}
# 関数の大きさの違反(はかる物ごとの ruff の規則と文)
SIZE_RULES = [
    ("C901", "`f` is too complex (11 > 10)"),
    ("PLR0915", "Too many statements (51 > 50)"),
    ("PLR0913", "Too many arguments in function definition (6 > 5)"),
    ("PLR1702", "Too many nested blocks (6 > 5)"),
]


def _source(fns: list[dict[str, Any]], exclusions: list[dict[str, Any]], prefix: str) -> list[str]:
    """関数と除外コメントの行。関数は `def <prefix><番号>()`、除外コメントは 1 行に 1 つ。"""
    rows: list[str] = []
    for number, _ in enumerate(fns):
        rows += [f"def {prefix}{number}():\n", "    return 0\n"]
    for number, exclusion in enumerate(exclusions):
        reason = " 理由の文" if exclusion["has_reason"] else ""
        rows.append(f"{prefix}x{number} = 0  # {EXCLUSION_MARKERS[exclusion['kind']]}{reason}\n")
    return rows


def _size_output(path: Path, fns: list[dict[str, Any]], first: dict[int, int]) -> str:
    """ruff の JSON の出力。関数ごとに、`over` 個の違う規則の違反を、関数の頭の行に置く。"""
    items = [
        {
            "code": code,
            "filename": str(path),
            "location": {"row": first[index], "column": 5},
            "message": message,
        }
        for index, fn in enumerate(fns)
        for code, message in SIZE_RULES[: fn["over"]]
    ]
    return json.dumps(items)


def judged_project(
    project: Project, settings: dict[str, Any], targets: list[dict[str, Any]]
) -> str:
    """はかった結果(対象ごと)を入口に出させる変更と偽の道具を作り、基準のコミットを返す。

    対象 `t<番号>` は、ファイル `t<番号>/m.py` を 1 つ持つ。基準のコミットには、変えていない関数と
    古い除外コメントを置き、先のコミットで、変えた関数・新しい除外コメント・数える行を足す。
    カバレッジ・ミューテーションテスト・関数の大きさの道具は、対象ごとに別の偽物にする。
    """
    data: dict[str, Any] = {**settings, "targets": []}
    heads: dict[str, str] = {}
    for index, facts in enumerate(targets):
        name = f"t{index}"
        old_fns = [fn for fn in facts["fns"] if not fn["changed"]]
        new_fns = [fn for fn in facts["fns"] if fn["changed"]]
        old = [e for e in facts["exclusions"] if not e["is_new"]]
        new = [e for e in facts["exclusions"] if e["is_new"]]
        before = _source(old_fns, old, "old")
        added = _source(new_fns, new, "new")
        added += [
            f"n{n} = {n}\n" for n in range(max(facts["total"], facts["survivors"] + 1) - len(added))
        ]
        lines = list(range(len(before) + 1, len(before) + len(added) + 1))
        # 書き換えを置く、変えた関数 f(範囲が「差分」のミューテーションテストは関数の単位で走る)
        body = len(before) + len(added) + 1
        added += ["def f():\n", "    return 0\n"]
        project.write(f"{name}/m.py", "".join(before))
        heads[f"{name}/m.py"] = "".join(before + added)
        # 関数の頭の行(並びは facts["fns"] と同じ)
        first: dict[int, int] = {}
        olds = iter(range(1, 2 * len(old_fns), 2))
        news = iter(range(len(before) + 1, len(before) + 2 * len(new_fns), 2))
        for number, fn in enumerate(facts["fns"]):
            first[number] = next(news) if fn["changed"] else next(olds)
        covered = lines[: facts["covered"]]
        missed = lines[facts["covered"] : facts["total"]]
        coverage = project.fake(
            version=0 if facts["cov_tool"] else 1,
            write={}
            if facts["cov_unreadable"]
            else {"coverage.json": coverage_json({"m.py": (covered, missed)})},
        )
        mutants = [(body + 1, 1)] + [(body + 1, 0)] * facts["survivors"]
        mutation = project.fake(
            version=0 if facts["mut_tool"] else 1,
            write={}
            if facts["mut_unreadable"]
            else {**MUTMUT_DONE, "mutants/m.py.meta": mutmut_meta("m", mutants)},
        )
        over = any(fn["over"] for fn in facts["fns"])
        size = project.fake(
            version=0 if facts["size_tool"] else 1,
            stdout=_size_output(project.root / name / "m.py", facts["fns"], first),
            exit=2 if facts["size_unreadable"] else int(over),
        )
        data["targets"].append(
            target(
                name,
                coverage=coverage_tool(coverage),
                mutation=mutation_tool(mutation),
                function_size=size_tool(size),
            )
        )
    project.settings(data)
    base = project.commit()
    for path, text in heads.items():
        project.write(path, text)
    project.commit()
    return base


def judged(project: Project, phase: str, base: str) -> dict[str, Any]:
    """入口の結果を、判定のモデルの返事の形(合否と、対象ごとの理由と一覧)にする。"""
    run = project.check(base, phase=phase)
    assert run.result["settings_problems"] == [], run.result["settings_problems"]
    return {
        "passed": run.result["passed"],
        "targets": [
            {
                "reasons": one["reasons"],
                "listed": [
                    {"kind": e["kind"], "is_new": True, "has_reason": e["reason"] is not None}
                    for e in one["exclusions"]
                ],
            }
            for one in run.result["targets"]
        ],
    }
