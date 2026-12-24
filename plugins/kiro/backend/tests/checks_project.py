"""検査の実行コマンド(kiro-check)のテストの土台。

- `Project`: 一時のフォルダのプロジェクト。ファイルは `kiro_spec.files` で書くので、ふだんはメモリの
  中にある。コマンドは、入口 `kiro_spec.checks.cli.main` を同じプロセスの中で呼ぶ
- 外とのやり取りの偽物(`FakeGit`・`FakeProbe`・`FakeSpawn`・`FakeTurns`・`FakeClock`)。どれも、
  テストが決めた値を返す。本物の形は test_kiro_boundary_checks.py が確かめる
"""

import contextlib
import hashlib
import io
import json
import os
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from kiro_spec import files
from kiro_spec.checks import cli
from kiro_spec.checks.process import Finished, Stopped, Unstartable

START = 1_798_106_400  # 2026-12-24T10:00:00Z
SECOND = 1_000_000_000
SETTINGS = ".kiro/settings/checks.yaml"


def nothing() -> None:
    """何も起きない。"""


class FakeClock:
    """進めた分だけ進む時計。休むと、待たずに休みの分だけ進み、`asleep` を呼ぶ。"""

    def __init__(self) -> None:
        self.seconds: float = 0
        self.asleep: Callable[[], None] = nothing

    def now(self) -> int:
        return START * SECOND + round(self.seconds * SECOND)

    def elapsed(self) -> float:
        return self.seconds

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)
        self.asleep()

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


@dataclass
class FakeGit:
    """作業フォルダのファイルと、写したコミットを返す git。

    コミットは名前で指す。`nested` は、作業フォルダの中の別の git のリポジトリ、`submodules` は
    サブモジュール、`ignored` は無視しているフォルダ(どれも最上位からの相対)。
    """

    root: Path
    common: Path
    commits: dict[str, dict[str, tuple[str, bytes]]] = field(default_factory=dict)
    ignored: tuple[str, ...] = ()
    nested: tuple[str, ...] = ()
    submodules: tuple[str, ...] = ()
    repository: bool = True
    broken: str | None = None  # このサブコマンドだけ失敗する

    def __call__(self, root: Path, args: Sequence[str]) -> tuple[int, bytes]:
        assert root.is_relative_to(self.root), "作業フォルダの外で git を呼んだ"
        words = [arg for arg in args if arg not in ("--no-optional-locks", "-z")]
        if not self.repository or words[0] == self.broken:
            return 128, b""
        answers = {
            "rev-parse": self._rev_parse,
            "ls-files": self._ls_files,
            "ls-tree": self._ls_tree,
            "status": self._status,
            "show": self._show,
        }
        return answers[words[0]](words[1:])

    def commit(self, name: str) -> None:
        """いまの作業フォルダを、名前を付けて写す。HEAD もそこに動く。"""
        self.commits[name] = self.commits["HEAD"] = dict(self._tree())

    def _tree(self) -> Iterator[tuple[str, tuple[str, bytes]]]:
        for path in self._paths():
            place = self.root / path
            if files.is_symlink(place):
                yield path, ("120000", files.read_link(place).encode())
            else:
                mode = "100755" if files.stat(place).mode & 0o100 else "100644"
                yield path, (mode, files.read_bytes(place))
        for path in self.submodules:
            yield path, ("160000", b"")

    def _paths(self) -> list[str]:
        hidden = (*self.ignored, *self.nested, *self.submodules)
        names = [
            str(path.relative_to(self.root))
            for path in files.walk(self.root)
            if files.is_symlink(path) or not files.is_dir(path)
        ]
        return [name for name in names if not any(name.startswith(h + "/") for h in hidden)]

    def _rev_parse(self, args: list[str]) -> tuple[int, bytes]:
        if args == ["--show-toplevel"]:
            return 0, f"{self.root}\n".encode()
        if args == ["--path-format=absolute", "--git-common-dir"]:
            return 0, f"{self.common}\n".encode()
        name = args[-1].removesuffix("^{commit}")
        if args[0] != "--verify" or name not in self.commits:
            return 128, b""
        return 0, f"{self._sha(name)}\n".encode()

    def _sha(self, name: str) -> str:
        tree = sorted((path, mode, data.hex()) for path, (mode, data) in self.commits[name].items())
        return hashlib.sha1(json.dumps(tree).encode()).hexdigest()

    def _at(self, sha: str) -> dict[str, tuple[str, bytes]]:
        return next(tree for name, tree in self.commits.items() if self._sha(name) == sha)

    def _ls_files(self, args: list[str]) -> tuple[int, bytes]:
        assert args == ["--cached", "--others", "--exclude-standard"]
        missing = set(self.commits.get("HEAD", {})) - set(self._paths())  # 消したが、まだ管理にある
        names = [*self._paths(), *missing, *self.submodules, *(f"{n}/" for n in self.nested)]
        return 0, b"".join(os.fsencode(name) + b"\0" for name in names)

    def _ls_tree(self, args: list[str]) -> tuple[int, bytes]:
        assert args[0] == "-r"
        rows = [
            f"{mode} blob {hashlib.sha1(data).hexdigest()}\t".encode() + os.fsencode(path) + b"\0"
            for path, (mode, data) in self._at(args[1]).items()
        ]
        return 0, b"".join(rows)

    def _status(self, args: list[str]) -> tuple[int, bytes]:
        assert args == ["--porcelain"]
        changed = dict(self._tree()) != self.commits.get("HEAD")
        return 0, b" M x\n" if changed else b""

    def _show(self, args: list[str]) -> tuple[int, bytes]:
        sha, _, path = args[0].partition(":")
        found = self._at(sha).get(path)
        return (128, b"") if found is None else (0, found[1])


class FakeProbe:
    """版のコマンド。決めていないコマンドは `1.0` を返す。"""

    def __init__(self) -> None:
        self.answers: dict[tuple[str, ...], tuple[int, bytes]] = {}
        self.calls: list[tuple[list[str], Path, dict[str, str]]] = []

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str]
    ) -> tuple[int, bytes]:
        self.calls.append((list(command), cwd, dict(env)))
        return self.answers.get(tuple(command), (0, b"1.0\n"))


@dataclass
class Call:
    """検査の起動 1 回。"""

    command: list[str]
    cwd: Path
    env: dict[str, str]
    keep: int | None


class FakeSpawn:
    """検査の起動。`result` を返し、出力を本物と同じに流す。走っている間に `during` を呼ぶ。"""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.result: Finished | Stopped | Unstartable = Finished(0, b"ok\n", b"")
        self.seconds: float = 5
        self.during: Callable[[], None] = nothing
        self.calls: list[Call] = []

    def __call__(
        self, command: Sequence[str], cwd: Path, env: Mapping[str, str], keep: int | None
    ) -> Finished | Stopped | Unstartable:
        if isinstance(self.result, Unstartable):
            return self.result
        self.calls.append(Call(list(command), cwd, dict(env), keep))
        self.clock.advance(self.seconds)
        self.during()
        if isinstance(self.result, Finished):
            sys.stdout.buffer.write(self.result.stdout)
        sys.stderr.buffer.write(self.result.stderr)
        return self.result


@dataclass
class FakeRun:
    """走っている検査 1 回。"""

    turns: "FakeTurns"
    key: str
    number: str
    lock: int | None

    def end(self) -> None:
        self.turns.ending()
        self.turns.log.append("end")
        del self.turns.runs[self.number]


class FakeTurns:
    """順番待ち。`runs` は、走っている検査の実行番号と鍵。

    `waiting` には、待っている間に起きることを、待つ回ごとに並べる。待ったあとは、待った検査が
    走っている物から消える。`log` に、起きた順を残す。`fails` は、ロックを作れない理由。
    `ending` は、ロックを放す直前に呼ぶ。
    """

    place = "/turns"

    def __init__(self) -> None:
        self.runs: dict[str, str] = {}
        self.begun: list[FakeRun] = []
        self.waiting: list[Callable[[], None]] = []
        self.log: list[str] = []
        self.fails: OSError | None = None
        self.lock: int | None = 77  # 検査に引き継がせるファイル記述子
        self.ending: Callable[[], None] = nothing

    @contextmanager
    def deciding(self) -> Iterator["FakeTurns"]:
        if self.fails:
            raise self.fails
        self.log.append("gate")
        yield self
        self.log.append("open")

    def running(self, key: str) -> list[str]:
        return [number for number, same in self.runs.items() if same == key]

    def begin(self, key: str) -> FakeRun:
        self.log.append("begin")
        run = FakeRun(self, key, f"run-{len(self.begun) + 1}", self.lock)
        self.begun.append(run)
        self.runs[run.number] = key
        return run

    def wait(self, runs: Sequence[str]) -> None:
        self.log.append("wait")
        if self.waiting:
            self.waiting.pop(0)()
        for number in runs:
            self.runs.pop(number, None)


@dataclass
class FakeDeps:
    """`cli.main` に渡す、偽物の一式。"""

    git: FakeGit
    probe: FakeProbe
    spawn: FakeSpawn
    turns: FakeTurns
    clock: FakeClock


@dataclass
class Done:
    """コマンド 1 回の結果。"""

    code: int
    out: bytes
    err: bytes

    @property
    def notice(self) -> str:
        """知らせの行(標準エラーの最後の 1 行)。"""
        return self.err.split(b"\n")[-2].decode()


class Project:
    """一時のフォルダのプロジェクトと、偽物の一式。"""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = folder / "work"
        self.common = folder / "git"
        self.bin = folder / "bin"
        self.cwd = self.root
        self._monkeypatch = monkeypatch
        clock = FakeClock()
        git = FakeGit(self.root, self.common)
        self.deps = FakeDeps(git, FakeProbe(), FakeSpawn(clock), FakeTurns(), clock)
        self.git, self.spawn, self.turns, self.clock = git, self.deps.spawn, self.deps.turns, clock
        self.probe = self.deps.probe
        files.make_dir(self.root)
        files.make_dir(self.common)
        for name in ("tool", "kiro-quality", "env", "bash"):
            self.tool(name)
        for name in ("KIRO_CHECK_PATH", "KIRO_CHECK_VIRTUAL_ENV"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("PATH", str(self.bin))

    def tool(self, name: str, data: bytes = b"#!") -> Path:
        """PATH にあるコマンドの実体。"""
        path = self.bin / name
        files.write_atomic(path, data, mode=0o755)
        return path

    def write(self, path: str, text: str = "x", *, mode: int = 0o644) -> None:
        files.write_atomic(self.root / path, text.encode(), mode=mode)

    def remove(self, path: str) -> None:
        files.remove(self.root / path)

    def settings(self, data: Mapping[str, Any] | str) -> None:
        """checks.yaml を書く。文字列なら、そのまま書く。"""
        text = data if isinstance(data, str) else json.dumps({"version": 1, **data})
        self.write(SETTINGS, text)

    def check(self, **keys: Any) -> None:
        """検査 `tests` を設定に書く。範囲は src。None のキーは書かない。"""
        written = {"command": ["tool"], "inputs": ["code"], **keys}
        self.settings(
            {
                "inputs": {"code": {"include": ["src/**"]}},
                "checks": {"tests": {k: v for k, v in written.items() if v is not None}},
            }
        )

    def key(self) -> str:
        """最後に走らせた検査の鍵。"""
        assert self.turns.begun, "鍵の分かる検査が走っていない"
        return self.turns.begun[-1].key

    def records(self) -> list[dict[str, Any]]:
        """残っている記録の中身。古い順。"""
        folder = self.common / "kiro/records/areas/checks"
        paths = sorted(
            (path for path in files.walk(folder) if path.suffix == ".json"),
            key=lambda path: path.name,
        )
        return [json.loads(files.read_bytes(path))["data"] for path in paths]

    def usage(self, spec: str) -> list[dict[str, Any]]:
        """起動の控え。"""
        path = self.common / f"kiro/records/usage/{spec}.jsonl"
        if not files.exists(path):
            return []
        return [json.loads(line) for line in files.read_text(path).splitlines()]

    def main(self, *argv: str) -> Done:
        """コマンドを 1 回走らせる。"""
        out, err = io.TextIOWrapper(io.BytesIO()), io.TextIOWrapper(io.BytesIO())
        with (
            self._monkeypatch.context() as patch,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            patch.setattr(files.FILES, "cwd", lambda: self.cwd)
            code = cli.main(list(argv), self.deps)
            out.flush()
            err.flush()
        return Done(code, out.buffer.getvalue(), err.buffer.getvalue())  # type: ignore[attr-defined]

    def run(self, *argv: str, role: str = "実装者") -> Done:
        """`kiro-check run`。引数を省くと、名前の無い検査 `tool` を走らせる。"""
        return self.main("run", "--role", role, *(argv or ("--", "tool")))

    def ran(self, *argv: str, role: str = "実装者") -> bool:
        """もう一度起動すると、検査が走るか。"""
        before = len(self.spawn.calls)
        self.run(*argv, role=role)
        return len(self.spawn.calls) > before
