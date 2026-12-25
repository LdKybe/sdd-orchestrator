"""書き換えたテストの前の版を、今のソースに対して走らせる(kiro-behavior の `tests`)。

新しい動きに合わせてテストを書き換えると、行を足すだけで止めた動きも、全件のテストが通ってしまう。
そこで、書き換えたテストのファイルだけを前の版に戻し、リポジトリの複製の中で走らせて、結果を記録する。
合否は決めない。落ちたテストの行き先は、記録を読む最終の段階の検査が確かめる。

起動の仕方は、プロジェクトの設定(`.kiro/settings/behavior.yaml`)から読む。結果は、pytest と
vitest が書く JUnit の XML から読む。git は自分では起動せず、口を behavior_check から受け取る。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from itertools import count
from pathlib import Path

from kiro_spec import behavior_doc, files, qa_yaml
from kiro_spec.baseline import Unreadable
from kiro_spec.behavior_diff import (
    Change,
    History,
    Names,
    Origin,
    Repo,
    Run,
    Version,
    counted,
    is_test,
)
from kiro_spec.behavior_doc import PYTHON, TestCase
from kiro_spec.processes import kill_tree

SETTINGS_FILE = ".kiro/settings/behavior.yaml"
VERSION = 1
DEFAULT_TIMEOUT = 1800
PASSED, FAILED, NOT_RUN, FAILED_BEFORE = "passed", "failed", "not_run", "failed_before"
REPORT, FILES, HOME = "{report}", "{files}", "{home}"
CONFIG_DIR = "CLAUDE_CONFIG_DIR"
SHOWN_REASON, SHOWN_OUTPUT = 200, 4000

# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
HOW = """.kiro/settings/behavior.yaml に、テストの起動の仕方を、次の形で書いてください。
    version: 1
    tests:
    - name: backend
      root: app/backend
      include: ['app/backend/tests/**/test_*.py']
      helpers: ['app/backend/tests/**']
      setup: [[uv, sync, -q]]
      command: [uv, run, pytest, -q, --continue-on-collection-errors, \
'--junitxml={report}', '{files}']
      timeout_seconds: 1800
走らせないテストは、`exclude: [{include: [<場所>], reason: <理由>}]` に書きます。\
テストを走らせられないプロジェクトでは、`tests: []` と `reason: <理由>` を書きます。"""
NO_SETTINGS = "設定がありません。"
BAD_SETTINGS = "{file} が使えません: {reason}{how}"
NOT_YAML = "YAML として読めません({reason})。"
NOT_TEXT = "UTF-8 の文書として読めません。"
BAD_VERSION = "version は 1 にしてください。"
BAD_TESTS = "tests は、1 つずつの起動の仕方の並びで書いてください。"
NO_REASON = "tests が空のときは、reason に理由を書いてください。"
BAD_EXCLUDE = "exclude は、include と reason の組の並びで書いてください。"
BAD_TEXT = "{at}の {key} は、文字で書いてください。"
BAD_TEXTS = "{at}の {key} は、文字の並びで書いてください。"
BAD_SETUP = "{at}の setup は、コマンドの並びで書いてください。"
BAD_COMMAND = "{at}の command に、`{{report}}` と `{{files}}` を書いてください。"
BAD_TIMEOUT = "{at}の timeout_seconds は、1 以上の整数で書いてください。"
BAD_ENV = "{at}の env は、名前と文字の対応で書いてください。"
AT = "{key} の {number} 番目"
UNMATCHED = "設定の include にも exclude にも合わないテストがあります: {paths}。{how}"
NOT_STARTED = "{command} を起動できません: {reason}"
TOO_LONG = "{command} が、時間の上限({seconds} 秒)を超えました。"
SETUP_FAILED = "準備({command})に失敗しました:\n{output}"
NO_REPORT = (
    "テストのコマンドが、結果の XML を書きません({name})。"
    "設定の command を確かめてください。コマンドの出力:\n{output}"
)
NO_PLACE = (
    "結果の XML に、どのファイルの物か分からない結果があります({name}、{case})。"
    "pytest では、設定の command に、走らせるファイルを全部含むフォルダを"
    "`--rootdir` で書いてください。"
)

NO_RECORD = "がありません。"
BAD_RECORD = "の形が違います。"
OLD_RECORD = "は、今のソースで走らせた結果ではありません。"
NO_RESULT = "に、{test} の結果がありません。"

_GLOB = re.compile(r"(\*\*/|\*\*|\*|\?)")
_GLOBS = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
# `it.each` の名前の中の、値に置き換わる所
_FILLED = re.compile(r"%(?:\.\d+)?[sdifjoOc#$%]|\$\{[^}]*\}|\$[\w.]+")
_ERROR_MARK = re.compile(r"^E\s+")
_NESTED = "(?:.* > )?"
_CLONE = ["clone", "-q", "--shared", "--no-checkout"]
_RESET = ["reset", "-q", "--hard"]
_CHECKOUT = ["checkout", "-q"]


def run(
    command: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: float
) -> subprocess.CompletedProcess[bytes]:
    """テストのコマンドの起動の口(試験は偽物に替える)。上限を超えたら、子のプロセスも止める。"""
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        try:
            out, _ = process.communicate(timeout=timeout)
        except BaseException:
            kill_tree(process)
            raise
    return subprocess.CompletedProcess(command, process.returncode, out)


# --- 設定 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Target:
    """テストの起動の仕方の 1 つ。"""

    name: str
    root: str
    include: tuple[str, ...]
    helpers: tuple[str, ...]
    setup: tuple[tuple[str, ...], ...]
    command: tuple[str, ...]
    timeout: int
    env: Mapping[str, str]


@dataclass(frozen=True)
class Settings:
    targets: tuple[Target, ...] = ()
    excluded: tuple[tuple[tuple[str, ...], str], ...] = ()  # 走らせない場所と、その理由
    reason: str = ""  # テストを走らせられない理由(targets が空のとき)


class _Bad(Exception):
    """設定の誤り。"""


def _need(good: bool, text: str, **values: object) -> None:
    if not good:
        raise _Bad(text.format(**values))


def _is_texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(one, str) for one in value)


def _text(entry: Mapping, key: str, at: str) -> str:
    value = entry.get(key)
    _need(isinstance(value, str) and bool(value.strip()), BAD_TEXT, at=at, key=key)
    return value


def _texts(entry: Mapping, key: str, at: str, default: object = None) -> tuple[str, ...]:
    value = entry.get(key, default)
    _need(_is_texts(value), BAD_TEXTS, at=at, key=key)
    return tuple(value)


def _entries(data: Mapping, key: str, text: str) -> list[tuple[str, Mapping]]:
    value = data.get(key)
    _need(isinstance(value, list) and all(isinstance(one, dict) for one in value), text)
    return [(AT.format(key=key, number=n), one) for n, one in enumerate(value, start=1)]


def _target(at: str, entry: Mapping) -> Target:
    setup, env = entry.get("setup", []), entry.get("env", {})
    timeout = entry.get("timeout_seconds", DEFAULT_TIMEOUT)
    command = _texts(entry, "command", at)
    _need(
        isinstance(setup, list) and all(_is_texts(one) and one for one in setup), BAD_SETUP, at=at
    )
    _need(FILES in command and any(REPORT in arg for arg in command), BAD_COMMAND, at=at)
    _need(type(timeout) is int and timeout > 0, BAD_TIMEOUT, at=at)
    _need(isinstance(env, dict) and _is_texts([*env, *env.values()]), BAD_ENV, at=at)
    return Target(
        name=_text(entry, "name", at),
        root=_text(entry, "root", at),
        include=_texts(entry, "include", at),
        helpers=_texts(entry, "helpers", at, []),
        setup=tuple(tuple(one) for one in setup),
        command=command,
        timeout=timeout,
        env=env,
    )


def _settings(data: Mapping) -> Settings:
    _need(data.get("version") == VERSION, BAD_VERSION)
    targets = tuple(_target(at, one) for at, one in _entries(data, "tests", BAD_TESTS))
    reason = data.get("reason")
    _need(bool(targets) or isinstance(reason, str) and bool(reason.strip()), NO_REASON)
    excluded = [
        (_texts(one, "include", at), _text(one, "reason", at))
        for at, one in _entries({"exclude": [], **data}, "exclude", BAD_EXCLUDE)
    ]
    return Settings(targets, tuple(excluded), "" if targets else str(reason).strip())


def read_settings(project: Path) -> Settings:
    """テストの起動の設定。無いか使えなければ、書き方を示す Unreadable。"""
    try:
        return _settings(qa_yaml.load(files.read_text(project / SETTINGS_FILE)))
    except FileNotFoundError as error:
        raise Unreadable(NO_SETTINGS + HOW) from error
    except qa_yaml.YamlProblem as error:
        reason = NOT_YAML.format(reason=error.message)
    except UnicodeDecodeError:
        reason = NOT_TEXT
    except _Bad as error:
        reason = str(error)
    raise Unreadable(BAD_SETTINGS.format(file=SETTINGS_FILE, reason=reason, how=HOW))


@cache
def _pattern(glob: str) -> re.Pattern[str]:
    """場所の型。`**` は 0 個以上のフォルダ、`*` と `?` は `/` を越えない。"""
    return re.compile("".join(_GLOBS.get(part) or re.escape(part) for part in _GLOB.split(glob)))


def matches(globs: Iterable[str], path: str) -> bool:
    return any(_pattern(glob).fullmatch(path) for glob in globs)


# --- 書き換えたテスト -------------------------------------------------------------------------


@dataclass(frozen=True)
class Pair:
    """前の版のテストと、名前で組にした、今のテスト。"""

    change: Change
    test: TestCase
    counted: bool  # この起点で数えるテストか
    after: Version = Version("", "")
    path: str = ""  # 今のテストの場所(無ければ空)
    now: TestCase | None = None


def pair_tests(origin: Origin, changes: Iterable[Change]) -> list[Pair]:
    """変わったテストのファイルの、前のテストを、今のテストと名前で組にする。"""
    repo = origin.history.repo
    changed = [c for c in changes if counted(c.path) and is_test(c.path)]
    repo.load(version for c in changed for version in (c.before[0], c.after))

    def tests(change: Change, version: Version) -> list[TestCase]:
        repo.tick()
        return repo.read(behavior_doc.tests_in, change.path, version)

    now = [(c, test) for c in changed for test in tests(c, c.after)]
    before = [
        Pair(c, test, bool(origin.lines(c.path, [test.line])))
        for c in changed
        for test in tests(c, c.before[0])
    ]
    kept = {(c.path, test.title) for c, test in now}
    # この起点で数えない物を、先に組にする。次に、同じ名前が減ったとき、無くなった方の場所が
    # 出るように、同じ所に残っている物を組にする
    before.sort(key=lambda one: (one.counted, (one.change.path, one.test.title) not in kept))
    left: defaultdict[str, list[tuple[Change, TestCase]]] = defaultdict(list)
    for change, test in now:
        left[test.name].append((change, test))
    found = []
    for one in before:
        places = left[one.test.name]
        here = [place for place in places if place[0].path == one.change.path]
        if places:
            change, test = (here or places)[0]
            places.remove((change, test))
            one = Pair(one.change, one.test, one.counted, change.after, change.path, test)
        found.append(one)
    return found


@dataclass(frozen=True)
class Old:
    """名前の残っているテストの、前の版。"""

    origin: str
    ancestors: frozenset[str]  # 起点と、その前のコミット
    path: str
    name: str
    title: str
    place: str  # 今の場所と名前
    label: str
    before: str
    now: str

    @property
    def changed(self) -> bool:
        return self.before != self.now

    @property
    def test(self) -> str:
        return f"{self.path}::{self.title}"

    @property
    def key(self) -> str:
        return f"{self.label}{self.test}"


def _span(tests: Sequence[TestCase], test: TestCase, count: int) -> tuple[int, int]:
    """テストの始まりの行と、次のテストの始まりの前の行。"""
    later = [one.start for one in tests if one.start > test.start]
    return test.start, min(later) - 1 if later else count


def _body(repo: Repo, path: str, version: Version, test: TestCase) -> tuple[str, range]:
    """テストの始まりから次のテストの始まりまでの文と、その行の番号。"""
    text = repo.text(version)
    lines = text.split("\n")
    first, last = _span(repo.read(behavior_doc.tests_in, path, version), test, len(lines))
    return "\n".join(lines[first - 1 : last]).strip(), range(first, last + 1)


def bodies(repo: Repo, old: Old) -> Names:
    """ファイルの姿ごとの、その名前のテストの文。テストの中身を変えたコミットを探すのに使う。"""
    return lambda version: [
        _body(repo, old.path, version, test)[0]
        for test in repo.read(behavior_doc.tests_in, old.path, version)
        if test.name == old.name
    ]


def rewritten(history: History, rounds: Iterable[tuple[Origin, Sequence[Pair]]]) -> list[Old]:
    """名前の残っているテストの前の版のうち、書き換えたテストのあるファイルの物。古い起点から並べる。

    前と今の文が同じ物(before と now が等しい)も、書き換えたテストと同じファイルにあれば含める。
    """
    touched = history.touched()
    seen: set[tuple[str, str, str]] = set()
    found: list[Old] = []
    for origin, pairs in rounds:
        here: list[Old] = []
        versions: set[tuple[str, str, str]] = set()
        for one in pairs:
            history.repo.tick()
            path = one.change.path
            if one.now is None or not {path, one.path} & touched:
                continue
            before, numbers = _body(history.repo, path, one.change.before[0], one.test)
            now, _ = _body(history.repo, one.path, one.after, one.now)
            version = (path, one.test.name, before)
            if before != now:
                versions.add(version)
                if version in seen or origin.written_by_us(path, numbers):
                    continue
            place = f"{one.path}::{one.now.title}"
            test = one.test
            here.append(
                Old(
                    origin.sha,
                    origin.before,
                    path,
                    test.name,
                    test.title,
                    place,
                    origin.label,
                    before,
                    now,
                )
            )
        seen |= versions
        running = {old.path for old in here if old.changed}
        found += sorted(
            (old for old in here if old.path in running), key=lambda old: (old.path, old.title)
        )
    return found


# --- 結果の XML -------------------------------------------------------------------------------

Key = tuple[str, str]  # テストのファイルと、ソースに書かれた名前


@dataclass(frozen=True)
class Outcome:
    result: str
    reason: str = ""


MISSING = Outcome(NOT_RUN)


@dataclass
class Attempt:
    """テストのコマンドの 1 回の結果。"""

    output: str = ""
    reported: bool = False  # 結果の XML が出たか
    # テストごとの、引数の違いや同じ名前で分かれた結果の、名前と結果
    found: defaultdict[Key, list[tuple[str, Outcome]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    broken: dict[str, str] = field(default_factory=dict)  # 読み込めなかったファイルと、その理由

    def outcome(self, key: Key) -> Outcome:
        """分かれた結果を、1 つにまとめる。1 つでも落ちれば落ちた物、走らなければ走らなかった物。"""
        results = [outcome for _, outcome in self.found.get(key, ())]
        ranks = (FAILED, NOT_RUN, PASSED)
        return min(
            results or [Outcome(NOT_RUN, self.broken.get(key[0]) or "")],
            key=lambda one: ranks.index(one.result),
        )

    def passed(self, key: Key) -> set[str]:
        """分かれた結果のうち、通った物の名前。"""
        results = self.found.get(key, ())
        others = {name for name, outcome in results if outcome.result != PASSED}
        return {name for name, _ in results} - others


def _first_line(text: str) -> str:
    return next((line.strip() for line in text.split("\n") if line.strip()), "")


def _case_outcome(case: ElementTree.Element) -> Outcome:
    for child in case:
        if child.tag in ("failure", "error"):
            reason = _first_line(child.get("message") or child.text or "")
            return Outcome(FAILED, reason[:SHOWN_REASON])
    return Outcome(NOT_RUN if case.find("skipped") is not None else PASSED)


def _load_error(case: ElementTree.Element) -> str:
    """読み込めなかった理由。pytest は、出力の最後の行に書く。"""
    error = case.find("error")
    if error is None:
        return _case_outcome(case).reason
    last = _first_line("\n".join(reversed((error.text or "").split("\n"))))
    return _ERROR_MARK.sub("", last)[:SHOWN_REASON]


def _place_of(parts: Sequence[str], paths: Mapping[str, Sequence[str]]) -> str | None:
    """結果に書かれた場所と、末尾がいちばん長く合うファイル。

    結果の場所は、コマンドが基準にしたフォルダからの物なので、プロジェクトからの場所より短いことも、
    長いこともある。合う長さが同じなら、短い方にする。
    """
    found = [
        (short, -len(wanted), path)
        for path, wanted in paths.items()
        for short in [min(len(parts), len(wanted))]
        if list(parts[-short:]) == list(wanted[-short:])
    ]
    return max(found)[2] if found else None


def _module(path: str) -> list[str]:
    return path.removesuffix(".py").replace("/", ".").split(".")


def _python_place(name: str, paths: Mapping[str, Sequence[str]]) -> str | None:
    """`tests.test_a.TestX` の形の名前の指すファイル。末尾のクラスの名前は、1 つずつ除いて探す。"""
    parts = name.split(".")
    for end in range(len(parts), 0, -1):
        if found := _place_of(parts[:end], paths):
            return found
    return None


def _script_name(name: str, names: Iterable[str]) -> str | None:
    """`describe の名前 > テストの名前` に合う、ソースの名前。決まった文字の多い方を選ぶ。"""
    text = " ".join(name.split())
    found = [
        (sum(map(len, fixed)), one)
        for one in names
        for fixed in [_FILLED.split(one)]
        if re.fullmatch(_NESTED + ".*".join(map(re.escape, fixed)), text)
    ]
    return max(found)[1] if found else None


def read_report(data: bytes, name: str, names: Mapping[str, Sequence[str]], done: Attempt) -> None:
    """結果の XML を読む。names は、走らせたファイルごとの、ソースにあるテストの名前。"""
    try:
        cases = list(ElementTree.fromstring(data).iter("testcase"))
    except ElementTree.ParseError:
        return
    done.reported = True
    modules = {path: _module(path) for path in names if path.endswith(PYTHON)}
    scripts = {path: path.split("/") for path in names if path not in modules}
    for case in cases:
        place, title = (case.get(key) or "" for key in ("classname", "name"))
        # vitest は、起動したフォルダの外のファイルを `../` から書く
        if script := _place_of([part for part in place.split("/") if part != ".."], scripts):
            if title == place:
                done.broken[script] = _load_error(case)
            elif source := _script_name(title, names[script]):
                done.found[script, source].append((title, _case_outcome(case)))
        elif path := _python_place(place, modules):
            key = path, title.partition("[")[0]
            done.found[key].append((f"{place} {title}", _case_outcome(case)))
        elif not place and len(case) and (path := _place_of(title.split("."), modules)):
            done.broken[path] = _load_error(case)
        else:
            raise Unreadable(NO_PLACE.format(name=name, case=title))


# --- 走らせる ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Record:
    """前の版のテストの結果。`behavior-tests.json` に書く。"""

    source: str
    results: list[dict[str, str]] = field(default_factory=list)
    same: list[str] = field(default_factory=list)
    excluded: list[dict[str, str]] = field(default_factory=list)
    reason: str = ""

    def data(self) -> dict[str, object]:
        found: dict[str, object] = {
            "version": VERSION,
            "source": self.source,
            "results": self.results,
            "same_text_failed": self.same,
            "excluded": self.excluded,
        }
        return found | ({"reason": self.reason} if self.reason else {})


def source_value(repo: Repo) -> str:
    """今のコミットのソースから計算した値。仕様の書類と現行仕様は含めない。"""
    total = hashlib.sha256()
    for path, version in sorted(repo.tree.items()):
        if counted(path):
            total.update(f"{version.blob} {path}\0".encode(errors="surrogateescape"))
    return total.hexdigest()


@dataclass(frozen=True)
class Copy:
    """リポジトリの複製の 1 つ。"""

    git: Run
    project: Path  # 複製の中の、プロジェクトのフォルダ
    prefix: str
    sha: str

    def reset(self) -> None:
        """git の扱うファイルを、元のコミットの物に戻す。"""
        self.git([*_RESET, self.sha])

    def bring(self, sha: str, paths: Sequence[str]) -> None:
        """別のコミットのファイルを置く。"""
        if paths:
            self.git([*_CHECKOUT, sha, "--", *(f"{self.prefix}{path}" for path in paths)])

    def drop(self, paths: Iterable[str]) -> None:
        for path in paths:
            files.remove(self.project / path)


class NotStarted(Unreadable):
    """準備かコマンドの起動に失敗した。"""


class Bench:
    """前の版のテストを走らせる場所。temp の中だけに書く。"""

    def __init__(self, repo: Repo, top: Path, temp: Path, git_at: Callable[[Path], Run]) -> None:
        self.repo = repo
        self.top = top
        self.temp = temp
        self.git_at = git_at
        self.home = os.environ.get("HOME") or ""
        self.env = {name: value for name, value in os.environ.items() if name != CONFIG_DIR}
        self.env["HOME"] = str(temp / "home")
        files.make_dir(temp / "home")
        self.numbers = count()  # 一時の物の名前に付ける番号
        self.now = self.copy("HEAD")

    def copy(self, name: str) -> Copy:
        """1 つのコミットのファイルを置いた複製。"""
        sha = self.repo.resolve(name)
        assert sha is not None  # 読める起点と、今のコミットだけを渡す
        folder = self.temp / f"copy-{next(self.numbers)}"
        self.git_at(self.top)([*_CLONE, str(self.top), str(folder)])
        copy = Copy(self.git_at(folder), folder / self.repo.prefix, self.repo.prefix, sha)
        copy.reset()
        return copy

    def _launch(
        self, target: Target, copy: Copy, command: Sequence[str]
    ) -> subprocess.CompletedProcess[bytes]:
        env = {name: value.replace(HOME, self.home) for name, value in target.env.items()}
        try:
            return run(command, copy.project / target.root, self.env | env, target.timeout)
        except subprocess.TimeoutExpired as error:
            text = TOO_LONG.format(command=command[0], seconds=target.timeout)
            raise Unreadable(text) from error
        except OSError as error:
            text = NOT_STARTED.format(command=command[0], reason=error.strerror)
            raise NotStarted(text) from error

    def setup(self, target: Target, copy: Copy) -> None:
        for command in target.setup:
            done = self._launch(target, copy, command)
            if done.returncode:
                output = _tail(done.stdout)
                raise NotStarted(SETUP_FAILED.format(command=" ".join(command), output=output))

    def attempt(self, target: Target, copy: Copy, origin: str, paths: Iterable[str]) -> Attempt:
        """テストのコマンドを 1 回走らせて、結果の XML を読む。"""
        report = self.temp / f"report-{next(self.numbers)}.xml"
        tree = self.repo.tree_at(origin)
        names = {
            path: [test.name for test in self.repo.read(behavior_doc.tests_in, path, tree[path])]
            for path in sorted(paths)
        }
        places = [os.path.relpath(path, target.root) for path in names]
        command: list[str] = []
        for arg in target.command:
            command += places if arg == FILES else [arg.replace(REPORT, str(report))]
        done = Attempt(_tail(self._launch(target, copy, command).stdout))
        if files.is_file(report):
            # 記録に残る理由から、一時フォルダの場所を除く
            data = files.read_bytes(report).replace(f"{copy.project}/".encode(), b"")
            read_report(data, target.name, names, done)
        return done


def _tail(out: bytes) -> str:
    return out.decode(errors="replace").strip()[-SHOWN_OUTPUT:]


class Examination:
    """1 つの起点の版のテストのファイルを、今のソースに対して走らせる。"""

    def __init__(self, bench: Bench, target: Target, origin: str, keys: Iterable[Key]) -> None:
        self.bench = bench
        self.target = target
        self.origin = origin
        self.found = dict.fromkeys(keys, MISSING)
        # 今のソースで通った、引数の違いなどで分かれた結果の名前
        self.passed: defaultdict[Key, set[str]] = defaultdict(set)

    def _left(self) -> list[Key]:
        """通ったことを確かめていないテスト。"""
        return [key for key, outcome in self.found.items() if outcome.result != PASSED]

    def _attempt(self, copy: Copy, keys: Iterable[Key]) -> Attempt:
        return self.bench.attempt(self.target, copy, self.origin, {path for path, _ in keys})

    def _bring_helpers(self) -> None:
        """補助のファイルを前の版にする。前の版に無かった物は取り除く。"""
        old, now = self.bench.repo.tree_at(self.origin), self.bench.repo.tree
        helpers = [
            path
            for path in sorted(old.keys() | now.keys())
            if old.get(path) != now.get(path)
            and matches(self.target.helpers, path)
            and not matches(self.target.include, path)
        ]
        self.bench.now.bring(self.origin, [path for path in helpers if path in old])
        self.bench.now.drop(path for path in helpers if path not in old)

    def _try(self, *, helpers: bool = False) -> Attempt:
        """今のソースで走らせる。補助を前の版にした回と、今の版の回の、どちらかで通ればよい。"""
        left = self._left()
        self.bench.now.reset()
        self.bench.now.bring(self.origin, sorted({path for path, _ in left}))
        if helpers:
            self._bring_helpers()
        done = self._attempt(self.bench.now, left)
        for key in left:
            self.passed[key] |= done.passed(key)
            outcome = done.outcome(key)
            if outcome != MISSING and (outcome.result != NOT_RUN or self.found[key] == MISSING):
                self.found[key] = outcome
        return done

    def _try_before(self) -> Attempt:
        """起点のソースで走らせる。準備か起動に失敗したら、結果が出なかった物とする。"""
        copy = self.bench.copy(self.origin)
        try:
            self.bench.setup(self.target, copy)
            return self._attempt(copy, self._left())
        except NotStarted:
            return Attempt()

    def run(self) -> dict[Key, Outcome]:
        first = self._try(helpers=True)
        if not self._left():
            return self.found
        second = self._try()
        if not self._left():
            return self.found
        before = self._try_before()
        if not (first.reported or second.reported or before.reported):
            raise Unreadable(NO_REPORT.format(name=self.target.name, output=second.output))
        for key in self._left() if before.reported else ():
            # 始める前は通っていて、今は通らない結果が 1 つも無い
            if before.passed(key) <= self.passed[key]:
                self.found[key] = Outcome(FAILED_BEFORE, self.found[key].reason)
        return self.found


@dataclass
class Sorted:
    """設定に合わせて分けた、前の版のテスト。"""

    groups: defaultdict[int, list[Old]] = field(default_factory=lambda: defaultdict(list))
    excluded: list[tuple[Old, str]] = field(default_factory=list)  # 走らせない物と、その理由


def sort_out(olds: Iterable[Old], settings: Settings) -> Sorted:
    """走らせるテストを、起動の仕方ごとに分ける。どれにも合わない物があれば Unreadable。"""
    found = Sorted()
    unmatched = []
    for old in olds:
        reasons = [reason for globs, reason in settings.excluded if matches(globs, old.path)]
        numbers = [n for n, one in enumerate(settings.targets) if matches(one.include, old.path)]
        if reasons:
            found.excluded += [(old, reasons[0])] if old.changed else []
        elif numbers:
            found.groups[numbers[0]].append(old)
        else:
            unmatched.append(old.path)
    if unmatched:
        paths = "、".join(dict.fromkeys(unmatched))
        raise Unreadable(UNMATCHED.format(paths=paths, how=HOW))
    return found


def _run_group(bench: Bench, target: Target, olds: Sequence[Old], record: Record) -> None:
    """1 つの起動の仕方のテストを、起点ごとに走らせて記録する。"""
    bench.now.reset()
    bench.setup(target, bench.now)
    for origin in dict.fromkeys(old.origin for old in olds):
        here = [old for old in olds if old.origin == origin]
        found = Examination(bench, target, origin, [(old.path, old.name) for old in here]).run()
        for old in here:
            outcome = found[old.path, old.name]
            if old.changed:
                reason = {"reason": outcome.reason} if outcome.reason else {}
                test = {"origin": origin, "test": old.test, "result": outcome.result}
                record.results.append(test | reason)
            elif outcome.result in (FAILED, NOT_RUN):
                record.same.append(old.key)


def run_old_tests(
    repo: Repo, top: Path, olds: Sequence[Old], settings: Settings, git_at: Callable[[Path], Run]
) -> Record:
    """前の版のテストを走らせた結果。複製は、途中で失敗しても消す。"""
    record = Record(source_value(repo), reason=settings.reason)
    if settings.reason:
        return record
    parts = sort_out(olds, settings)
    record.excluded.extend({"test": old.key, "reason": why} for old, why in parts.excluded)
    if parts.groups:
        temp = files.make_temp_dir("kiro-behavior-")  # pragma: no mutate: 名前は何でもよい
        try:
            bench = Bench(repo, top, temp, git_at)
            for number, group in parts.groups.items():
                _run_group(bench, settings.targets[number], group, record)
        finally:
            files.remove_tree(
                temp,
                ignore_errors=True,  # pragma: no mutate: 消せないことは、試験では起こせない
            )
    return record


# --- 記録を読む -------------------------------------------------------------------------------


class BadRecord(Exception):
    """記録が使えない。文は、記録の場所のあとに続く理由。"""


@dataclass
class Checked:
    """書き換えたテストと、記録した結果。"""

    results: list[tuple[Old, Outcome]] = field(default_factory=list)
    same: list[str] = field(default_factory=list)


def _outcomes(data: object) -> dict[tuple[str, str], Outcome]:
    """記録の結果。形が違えば BadRecord。"""
    known = (PASSED, FAILED, NOT_RUN, FAILED_BEFORE)
    found = {}
    if isinstance(data, dict) and data.get("version") == VERSION:
        results, same = data.get("results"), data.get("same_text_failed")
        if isinstance(results, list) and _is_texts(same):
            for one in results:
                texts = one if isinstance(one, dict) and _is_texts([*one.values()]) else {}
                if not {"origin", "test", "result"} <= texts.keys() or texts["result"] not in known:
                    raise BadRecord(BAD_RECORD)
                outcome = Outcome(texts["result"], texts.get("reason") or "")
                found[texts["origin"], texts["test"]] = outcome
            return found
    raise BadRecord(BAD_RECORD)


def read_record(text: str | None, olds: Iterable[Old], source: str) -> Checked:
    """記録を、書き換えたテストと突き合わせる。1 つでも結果が無ければ、使わない。"""
    if text is None:
        raise BadRecord(NO_RECORD)
    try:
        data = json.loads(text)
    except ValueError as error:
        raise BadRecord(BAD_RECORD) from error
    outcomes = _outcomes(data)
    if data.get("source") != source:
        raise BadRecord(OLD_RECORD)
    found = Checked(same=data["same_text_failed"])
    for old in olds:
        outcome = outcomes.get((old.origin, old.test))
        if outcome is None:
            raise BadRecord(NO_RESULT.format(test=old.key))
        found.results.append((old, outcome))
    return found
