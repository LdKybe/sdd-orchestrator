"""既存の動きが勝手に消えていないかの検査(kiro-behavior)。

- `kiro-behavior requirements <スペック>`: 要件の段階の検査。書き換えるか消す現行仕様の
  条件の 1 つずつに行き先があるかと、消すと決めた項目に利用者の言葉か回答の根拠があるかを確かめる。
  現行仕様の無い機能では、今の動きを作っているソースの場所が書かれているかも確かめる。
- `kiro-behavior final <スペック>`: 最終の段階の検査。要件の段階の物に加えて、スペック開始時点の
  コミットなどと今のコミットを比べ、無くなった物の 1 つずつに行き先があるかを確かめる。
- `kiro-behavior hook`: 書き込みの前のフック。標準入力にフックの JSON を受ける。

カレントディレクトリをプロジェクトとして読む。終了コードは、0 が合格(対象外を含む)、1 が不合格、2 が
確かめられなかった。対象は、`spec.json` の `behavior_check` が `true` で、現行仕様への取り込みが
済んでいないスペックだけ。書類の形は behavior_doc、差分の
読み方は behavior_diff、判定の決まりは behavior(Lean のモデル
`BehaviorKeep`)が受け持つ。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Container, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from itertools import chain, dropwhile, pairwise
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from kiro_spec import behavior_diff, behavior_doc, behavior_tests, files
from kiro_spec.baseline import (
    BASELINE_DIR,
    REFLECTED_KEY,
    SPEC_FILE,
    START_KEY,
    Unreadable,
    load_feature,
    load_spec_json,
)
from kiro_spec.baseline import (
    TARGET_KEY as BASELINE_KEY,
)
from kiro_spec.baseline_doc import FEATURE_NAME, scan_marks
from kiro_spec.behavior import (
    CODE,
    CRITERION,
    LOST,
    Claim,
    Fate,
    Foreign,
    Hunk,
    Internal,
    Item,
    Line,
    Moved,
    Piece,
    Removal,
    Removed,
    judge,
    settle,
)
from kiro_spec.behavior_diff import (
    Block,
    Change,
    GitFailed,
    History,
    Loss,
    Origin,
    Reading,
    Repo,
    Row,
    Version,
    is_lock,
    is_test,
)
from kiro_spec.behavior_doc import (
    Accounts,
    Decision,
    Question,
    Target,
    TestCase,
    ToCommit,
    ToCriterion,
    ToInternal,
    ToPlace,
    ToRemoval,
)
from kiro_spec.qa_model import QuestionRecord
from kiro_spec.qa_store import SPEC_NAME, SPECS_DIR, FileQaStore, Invalid, NotFound
from kiro_spec.requirements_check import (
    MARK,
    REQUIREMENTS_FILE,
    Criterion,
    HookResult,
    check_baseline_marks,
    criteria_of,
)
from kiro_spec.yaml_packages import PackagesUnavailable

TARGET_KEY = "behavior_check"
BRIEF_FILE = "brief.md"
BEHAVIOR_FILE = "behavior.md"
SETTLED = "確定"
RECORD_FILE = "behavior-tests.json"
REQUIREMENTS, TESTS, FINAL = "requirements", "tests", "final"
LIMIT_SECONDS = 9 * 60
# どの呼び出しにも付ける指定。場所の文字を記号に変えず、場所の中の `*` などを模様と見ない。
# 複製の中でファイルを取り出すときに、利用者のフックも動かさない。最初のコミットの変更も、履歴に出す
GIT_OPTIONS = (
    *("--literal-pathspecs", "-c", "core.quotepath=off"),
    *("-c", "core.hooksPath=/dev/null"),
    *("-c", "log.showRoot=true"),
)
STAGES = {REQUIREMENTS: "要件の段階", TESTS: "前の版のテスト", FINAL: "最終の段階"}

USAGE = "使い方: kiro-behavior requirements|tests|final <スペックの名前>\n"
# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
NOT_TARGET = "{spec}: 対象外です(spec.json に behavior_check がありません)。\n"
REFLECTED = "{spec}: 対象外です(現行仕様への取り込みが済んでいます)。\n"
RESULTS = {
    0: "{spec}: 合格({stage})。\n",
    1: "{spec}: 不合格({stage})。\n",
    2: "{spec}: 前の版のテストのほかは、終わりまで確かめました({stage})。\n",
}
NOT_CHECKED = "{spec}: 確かめられませんでした。{reason}\n"
# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
NOTHING_REWRITTEN = "{spec}: 書き換えたテストはありません。前の版のテストの結果は要りません。\n"
TESTS_NOT_RUN = "{spec}: 前の版のテストは走らせません({reason})。\n"
TESTS_RUN = "{spec}: 前の版のテストを走らせました({counts})。結果は {file} に書きました。\n"
TEST_RESULTS = {
    behavior_tests.PASSED: "通った物",
    behavior_tests.FAILED: "落ちた物",
    behavior_tests.NOT_RUN: "走らなかった物",
    behavior_tests.FAILED_BEFORE: "始める前から通らない物",
}
TESTS_EXCLUDED = "走らせない物"
COUNT = "{what} {count} 件"
OLD_FAILED = "- {test}: {result}{reason}。\n"
OLD_RESULTS = {behavior_tests.FAILED: "落ちました", behavior_tests.NOT_RUN: "走りませんでした"}
BAD_NAME = "スペックの名前の形が違います。"
CANNOT_READ = "{file} が読めません: {reason}"
NOT_TEXT = "{file} が UTF-8 の文書として読めません。"

FROM_BRIEF = "brief.md の `## 利用者の言葉`"
FROM_DESCRIPTION = "requirements.md の `## Project Description (Input)`"
KEEP_OR_ASK = "消さずに残すか、消す前に利用者に質問してください。"
NOT_SAID = "「{text}」が、利用者の言葉({place})にありません。" + KEEP_OR_ASK
NO_QUESTION = "{question} が、質問の記録({folders})にありません。" + KEEP_OR_ASK
NOT_SETTLED = "{question} の状況が「{status}」で、「確定」ではありません。" + KEEP_OR_ASK
# 「確定」なのに回答が空の質問も、QA の記録の決まりに合わないので、ここに入る
BAD_QUESTION = "{question} の記録に誤りがあり、根拠にできません({reason})。"
MANY_QUESTIONS = (
    "{id} が 2 つ以上の記録({names})にあります。"
    "`{first} {id}` のように、スペックの名前を付けてください。"
)
NO_FATE = "行き先がありません。"
NOT_FRESH = "`{target}` は、このスペックで新しく書いた条件ではありません。"
NOT_FOR_CRITERIA = "現行仕様の条件に `{word}` は使えません。"
NOT_THERE = "`{target}` は、今ある物ではありません。"
NOT_REQUIRED = "`{target}` は、このスペックの要件にありません。"
NOT_FOREIGN = "`commit {sha}` は、{reason}。"
NOT_AGREED = (
    "要件の承認のあとに加えた項目です。"
    "消してよいかを利用者に質問し、回答の番号(`Q-<番号>`)を根拠に書いてください。"
)
NO_REMOVAL = "D-{id} が `## Behavior Removals` にありません。"
TWICE = "{file}: 条件 {id} が 2 つあります。条件の番号が重ならないようにしてください。"
REQUIREMENT_TWICE = (
    "{file}: 要件 {number} が 2 つあります。要件の番号が重ならないようにしてください。"
)
NOT_CURRENT = "{file}: {feature} R-{number} が現行仕様にありません。"
NO_CRITERIA = (
    "{file}: R-{number} の条件を読めません。"
    "`#### Acceptance Criteria` の下に `1. ` の形で書いてください。"
)
NOT_TEXT_BASELINE = "現行仕様の書類が UTF-8 の文書として読めません。"
# 無くなった物の種類ごとの、書ける行き先
CODE_FATES = (
    "書ける行き先: 移した先(例 `{place}`)、このスペックの要件の番号(例 `2.3`)、`D-<番号>`、"
    "`internal: <理由>`、`commit <SHA>`。"
)
FILE, TEST, LINES, OLD_TEST = "file", "test", "lines", "old test"
FATES = {
    CRITERION: "書ける行き先: このスペックで新しく書いた条件の番号(例 `2.3`)、`D-<番号>`。",
    FILE: CODE_FATES.format(place="app/b.py"),
    TEST: CODE_FATES.format(place="tests/test_b.py::test_new"),
    LINES: CODE_FATES.format(place="app/b.py「def load(」"),
    OLD_TEST: (
        "書ける行き先: このスペックの要件の番号(例 `2.3`)、`D-<番号>`、`internal: <理由>`、"
        "`commit <SHA>`。"
    ),
}
NOT_FOR_OLD = "前の版のテストに、移した先は書けません。"
# ui-wording: ignore(エージェントが使うコマンドと文書の形の文。画面には出ない)
RECORD_FAULT = "{file} {fault}`kiro-behavior tests {spec}` を走らせてください。"
OLD_LOST = "前の版のテストが、今のソースで{result}{reason}。"
READ_OLD = "前の版が通らないテスト: {key}(今は {place})\n    前:{before}\n    今:{now}"
READ_BEFORE = "始める前から通らないテスト: {key}{reason}"
READ_SAME = "文は同じなのに、前の版のファイルでは通らなかったテスト: {key}"
READ_EXCLUDED = "走らせなかった前の版のテスト: {key}({reason})"
READ_NOT_RUN = "前の版のテストは確かめていません({reason}):{keys}"
LINES_GONE = "消えた行: {lines}{more}。"
MORE_LINES = "(ほか {count} 行)"
SHOWN_LINES, SHOWN_LENGTH = 3, 100
FULL = Version(behavior_diff.EXECUTABLE, "")  # 実行の権限のあるファイル
TEST_GONE = "テストが無くなりました。"
FILE_GONE = "ファイルが無くなりました。"
MODE_GONE = "実行の権限が外れました。"
READ_ACCOUNT = "行き先を確かめる物: {key} -> {text}{lines}"
READ_REMOVED = "D-{id} で消す物: {text}{keys}"
READ_FOUND_TEST = "別のファイルに同じ名前で見つかったテスト: {key} -> {place}"
READ_REWRITTEN = "書き換えと見なした行: {path}:{before} -> {now}{pairs}"
READ_CHANGED = "承認のあとに変わった{what}: {name}\n    前: {before}\n    今: {now}"
ABSENT = "(なし)"
READ_MOVED_FILE = "中身を変えずに場所か名前が変わったファイル: {before} -> {after}"
BASELINE_CHANGED = "このスペックが変えた現行仕様の書類: {path}"
TOO_LONG = "時間の上限(9 分)を超えました。"
GIT_FAILED = "git {command} が失敗しました: {reason}"
NO_GIT = "git を動かせません: {reason}"
NO_START = "スペック開始時点のコミット(spec.json の baseline_start)が読めません: {start}"
NO_APPROVAL = "要件を承認したコミットがありません(spec.json の履歴)。"
START_CHANGED = (
    "spec.json の baseline_start が、初めに記録した値({first})と違います。元に戻してください。"
)
TARGET_DROPPED = "spec.json の behavior_check が true から変えられています。true に戻してください。"
NOT_REFLECTED = (
    "spec.json に baseline_reflected がありますが、現行仕様の記録"
    "(.kiro/baseline/<機能>/baseline.json の changes)に、このスペックがありません。"
)
NOT_COMMITTED = "コミットしていない変更があります。コミットしてから走らせてください: {paths}"
OLD_CRITERION = "前の条件「{text}」。"
WHERE = "{file} の `## Accounts` に、`- <左> -> <行き先>` の形で書いてください。"
NO_SOURCES = (
    "{file}: `## Sources` に、現行仕様の無い機能 {feature} のソースの場所がありません。"
    "`- {feature}: <今の動きを作っているファイル>、…` か "
    "`- {feature}: なし(<理由>)` と書いてください。"
)
SOURCE_GONE = "{file}: {line} 行: {feature} のソースの {path} がありません。"
READ_NEW_FEATURE = "今の動きが無いと書かれた機能: {feature}({reason})"
# フックが、記録と見る `spec.json` の値
WRITTEN_PHASE, COMPLETE_PHASE, GENERATED = (
    "requirements-generated",
    "implementation-complete",
    "generated",
)
WRITE_TOOLS = ("Write", "Edit", "MultiEdit")
WRITE = "spec.json への書き込み"
STOPPED = "{what}を止めました。{stage}の検査に合格していません。{told}"
FIX_FIRST = "検査の結果を直してから、もう一度記録してください。\n"
COMMIT = "git commit"
RECORD_LATER = (
    "spec.json に書いた記録を元に戻し(`git add` したあとなら、`git restore --staged <場所>` も、"
    "コミットとは別に走らせ)、実装を先にコミットしてください。"
    "検査に合格してから、もう一度記録します。"
    "ほかのスペックの変更を取り込んでいるなら、`git merge` で取り込み直すか、"
    "取ってきた変更にブランチの名前を付けて(`git branch <名前> <コミット>`)から、"
    "コミットしてください。\n"
)
UNKNOWN_PLACE = "{what} を止めました。検査するフォルダを、コマンドの文から決められません。"
RECORD_WAITS = "まだ検査に合格していない記録が {file} にあります。"
RECORDS_UNREAD = "{root} の記録を調べられません。"
WRITE_PLACE = "変数や記号を使わずに、フォルダの場所をそのまま書いてください。\n"
APPLY = "kiro-baseline"
VALIDATE_AGAIN = (
    "最終の検証(/kiro:validate-impl)をやり直してください。"
    "取り込みを頼まれたエージェントは、この文を呼び出し元にそのまま返してください。\n"
)
TOLD = {WRITE: FIX_FIRST, COMMIT: RECORD_LATER, APPLY: VALIDATE_AGAIN}
UNKNOWN_SPEC = (
    "kiro-baseline を止めました。検査するフォルダかスペックを、コマンドの文から決められません。"
    "変数や記号を使わずに、フォルダの場所とスペックの名前をそのまま書いてください。\n"
)
CANNOT_JUDGE = "検査を走らせられないので、止めました。{reason}\n"
BAD_INPUT = "フックの入力が読めないので、止めました。\n"
READS = "読む物:"
NOTES = "知らせ:"
# 書かれた行き先が指す、今ある物の key の頭。要件の条件の番号と混ざらないようにする
PLACE = "place "

_TEXT_PLACE = re.compile(r"(.+?)「(.+)」", re.DOTALL)
_CRITERION_KEY = re.compile(rf"{FEATURE_NAME} R-[0-9]+\.(?:[0-9]+|\*)")
_SPEC_JSON = re.compile(rf"((?:.*/)?){re.escape(SPECS_DIR)}/([^/]+)/{SPEC_FILE}")
# 長さの違う並びを組にしたら、誤りにする
_paired = partial(zip, strict=True)
_dump = partial(json.dumps, ensure_ascii=False, indent=2)
_PORCELAIN = ("--porcelain", "-z")
_WORKTREE = re.compile(r"(?:\A|\0\0)worktree ([^\0]+)")
# シェルの文の読み方
_BLANKS = re.compile(r"(?:[ \t\r]|\\\n|(?:(?<=[\s;&|()])|\A)#[^\n]*)+")
_ENDS_COMMAND = "\n;&|()"
_ENDS_WORD = _ENDS_COMMAND + "<> \t\r"
_REDIRECT = re.compile(r"(<<<|<<-|<<|[<>]+)[&|]?[ \t]*")
_VARIABLE = re.compile(r"\$(?:\{[^}]*\}?|\w+|'(?:\\.|[^'\\])*'?|[^\w\s\"]?)", re.DOTALL)
_BACKQUOTED = re.compile(r"`((?:\\.|[^`\\])*)`", re.DOTALL)
_ESCAPED_IN_QUOTES = ("$", "`", '"', "\\", "\n")
_SETS = re.compile(r"\w+\+?=")
_RESERVED = frozenset(("if", "then", "elif", "else", "while", "until", "do", "!", "{"))
# 後ろに、別のコマンドを書くコマンド
_WRAPPERS = frozenset(
    ("time", "command", "builtin", "exec", "env", "sudo", "nohup", "nice", "timeout", "xargs")
)
_READ_COMMANDS = frozenset(("git", "kiro-baseline", "cd", "eval", "bash", "sh", "zsh", "dash"))
_RUNS_TEXT = re.compile(r"-[a-z]*c[a-z]*")
_CD_OPTION = re.compile(r"-[-PLe@n]+")
# リポジトリの場所を変える指定。`cd` で着いた場所からは決まらない
_GIT_PLACES = ("GIT_DIR=", "GIT_WORK_TREE=")
_GIT_PLACES_OPTIONS = ("--git-dir", "--work-tree")
_GIT_OPTIONS_WITH_VALUE = ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env")


@dataclass
class Report:
    """1 回の検査の結果。problems が 1 つでもあれば不合格。"""

    problems: list[str] = field(default_factory=list)
    how: str = ""  # 行き先の書き方(行き先の要る物があるときだけ)
    reads: list[str] = field(default_factory=list)  # 別の AI が読んで確かめる物
    notes: list[str] = field(default_factory=list)
    unchecked: str = ""  # 終わりまで確かめられなかった理由

    @property
    def code(self) -> int:
        return 2 if self.unchecked else 1 if self.problems else 0

    def text(self, spec: str, stage: str) -> str:
        head = RESULTS[self.code].format(spec=spec, stage=STAGES[stage])
        lines = [f"- {line}" for line in self.problems]
        lines += [self.how] if self.how else []
        lines += [READS, *(f"- {line}" for line in self.reads)] if self.reads else []
        lines += [NOTES, *(f"- {line}" for line in self.notes)] if self.notes else []
        return head + "".join(f"{line}\n" for line in lines)


# --- 書類 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Spec:
    """検査する 1 つのスペック。"""

    project: Path
    name: str

    def path(self, file: str) -> str:
        """プロジェクトからの場所。"""
        return f"{SPECS_DIR}/{self.name}/{file}"

    def read(self, file: str) -> str | None:
        """スペックのフォルダの書類。無ければ None、読めなければ Unreadable。"""
        try:
            return files.read_text(self.project / self.path(file))
        except FileNotFoundError:
            return None
        except OSError as error:
            raise Unreadable(
                CANNOT_READ.format(file=self.path(file), reason=error.strerror)
            ) from error
        except ValueError as error:
            raise Unreadable(NOT_TEXT.format(file=self.path(file))) from error

    def behavior(self) -> str:
        """行き先の記録。無ければ、見出しの無い文と同じ。"""
        return self.read(BEHAVIOR_FILE) or ""  # pragma: no mutate: 見出しの無い文なら、何でも同じ

    def requirements(self) -> str:
        text = self.read(REQUIREMENTS_FILE)
        if text is None:
            raise Unreadable(
                CANNOT_READ.format(file=self.path(REQUIREMENTS_FILE), reason=os.strerror(2))
            )
        return text


@dataclass(frozen=True)
class Documents:
    """1 つの時点の、要件の書類と行き先の記録。"""

    requirements: str
    behavior: str


# --- git --------------------------------------------------------------------------------------

clock = time.monotonic  # 経過した時間の時計(試験は、決めた時刻を返す関数に替える)


def git(
    root: Path, args: Sequence[str], data: bytes, timeout: float | None
) -> subprocess.CompletedProcess[bytes]:
    """git のつなぎ目(試験は偽物に替える)。終了コードは確かめない。"""
    try:
        return subprocess.run(
            ["git", *args], cwd=root, input=data, capture_output=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as error:
        raise Unreadable(TOO_LONG) from error
    except OSError as error:
        raise Unreadable(NO_GIT.format(reason=error)) from error


class Runner:
    """git の口。時間の上限の時刻(None なら無い)を持ち、失敗は例外にする。"""

    def __init__(self, root: Path, deadline: float | None = None) -> None:
        self.root = root
        self.deadline = deadline

    def left(self) -> float | None:
        """残りの時間。上限を超えていれば例外にする。"""
        left = None if self.deadline is None else self.deadline - clock()
        if left is not None and left <= 0:
            raise Unreadable(TOO_LONG)
        return left

    def tick(self) -> None:
        """上限を超えていないことを確かめる。"""
        self.left()

    def __call__(self, args: Sequence[str], data: bytes = b"") -> bytes:
        done = git(self.root, [*GIT_OPTIONS, *args], data, self.left())
        if done.returncode:
            reason = behavior_diff.decode(done.stderr).strip()
            raise GitFailed(GIT_FAILED.format(command=args[0], reason=reason))
        return done.stdout


def open_repo(project: Path, deadline: float | None) -> tuple[Repo, Path]:
    """プロジェクトのリポジトリと、その一番上のフォルダ。git は、一番上のフォルダで動かす。"""
    run = Runner(project, deadline)
    top, prefix = behavior_diff.decode(
        run(["rev-parse", "--show-toplevel", "--show-prefix"])
    ).splitlines()
    run.root = Path(top)
    return Repo(run, prefix, run.tick), run.root


# --- `spec.json` の履歴 -----------------------------------------------------------------------


def _as_data(text: object) -> dict:
    """`spec.json` の中身。無い物(None)と読めない版は、何も書かれていない物と見る。"""
    try:
        data = json.loads(text)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _approved(data: dict) -> bool:
    approvals = data.get("approvals")
    requirements = approvals.get("requirements") if isinstance(approvals, dict) else None
    return isinstance(requirements, dict) and requirements.get("approved") is True


class Past:
    """`spec.json` の履歴。検査の対象と起点が変えられていないかと、承認された時の書類を調べる。"""

    def __init__(self, repo: Repo, top: Path, spec: Spec) -> None:
        self.repo = repo
        self.top = top  # リポジトリの一番上のフォルダ
        self.spec = spec
        # まだコミットの無いリポジトリには、履歴が無い
        commits = repo.commits("HEAD", spec.path(SPEC_FILE)) if repo.resolve("HEAD") else []
        self.changes = [(commit.sha, change) for commit in commits for change in commit.changes]
        repo.load(version for _, c in self.changes for version in (*c.before, c.after))

    def _data(self, version: Version) -> dict:
        return _as_data(self.repo.text(version))

    def _versions(self) -> list[dict]:
        """今までの中身。古い順。"""
        return [self._data(change.after) for _, change in reversed(self.changes)]

    def problems(self, data: dict) -> list[str]:
        """今の `spec.json` で、変えてはならない所が変わっていること。"""
        old = self._versions()
        starts = [one[START_KEY] for one in old if one.get(START_KEY)]
        problems = []
        if data.get(TARGET_KEY) is not True:
            return [TARGET_DROPPED] if any(one.get(TARGET_KEY) is True for one in old) else []
        if starts and data.get(START_KEY) != starts[0]:
            problems.append(START_CHANGED.format(first=starts[0]))
        if data.get(REFLECTED_KEY) and not self._reflected():
            problems.append(NOT_REFLECTED)
        return problems

    def _reflected(self) -> bool:
        """現行仕様の記録に、このスペックの取り込みがあるか。"""
        root = self.spec.project / BASELINE_DIR
        features = files.list_dir(root) if files.is_dir(root) else []
        baselines = (load_feature(self.spec.project, folder.name) for folder in sorted(features))
        return any(
            change.spec == self.spec.name for one in baselines if one for change in one.changes
        )

    def started(self, data: dict) -> Container[str]:
        """開始時点のファイルの場所。開始時点が読めなければ空(最終の段階では、別に 2 で止まる)。"""
        start = self.repo.resolve(str(data.get(START_KEY)))
        return self.repo.tree_at(start) if start else ()

    def approved(self) -> Documents:
        """要件の承認が、最後に記録されたコミットの書類。"""
        for sha, change in self.changes:
            before = any(_approved(self._data(version)) for version in change.before)
            if not before and _approved(self._data(change.after)):
                return Documents(
                    self.repo.text_at(sha, self.spec.path(REQUIREMENTS_FILE)),
                    self.repo.text_at(sha, self.spec.path(BEHAVIOR_FILE)),
                )
        raise Unreadable(NO_APPROVAL)


def changes_after(approved: Documents, now: Documents) -> list[str]:
    """承認のあとに変わった、条件・消すと決めた項目・条件の行き先。"""
    parts = {
        "条件": lambda one: {c.id: c.text for c in criteria_of(one.requirements)},
        "消す項目": lambda one: {
            f"D-{d.id}": d.text for d in behavior_doc.read_removals(one.requirements)[0]
        },
        "行き先": lambda one: _criterion_accounts(one.behavior),
    }
    notes = []
    for what, read in parts.items():
        before, after = read(approved), read(now)
        for name in dict.fromkeys([*before, *after]):
            texts = [" ".join(one.get(name, ABSENT).split()) for one in (before, after)]
            if behavior_doc.squeeze(texts[0]) != behavior_doc.squeeze(texts[1]):
                notes.append(
                    READ_CHANGED.format(what=what, name=name, before=texts[0], now=texts[1])
                )
    return notes


def _criterion_accounts(behavior_md: str) -> dict[str, str]:
    """現行仕様の条件の行き先。ソースの物の行き先は、承認のあとに書く物なので除く。"""
    lines = (account.text for account in behavior_doc.read_accounts(behavior_md))
    pairs = (line.partition(behavior_doc.ARROW) for line in lines)
    return {left: right for left, _, right in pairs if _CRITERION_KEY.fullmatch(left)}


# --- 消すと決めた項目の根拠 -------------------------------------------------------------------


class Evidence:
    """消すと決めた項目の根拠を突き合わせる相手(利用者の言葉と、QA の記録)。"""

    def __init__(self, spec: Spec, requirements_md: str) -> None:
        brief = spec.read(BRIEF_FILE)
        if brief is None:
            self.place = FROM_DESCRIPTION
            self.words = behavior_doc.user_words(requirements_md, behavior_doc.DESCRIPTION_HEADINGS)
        else:
            self.place = FROM_BRIEF
            self.words = behavior_doc.user_words(brief, behavior_doc.WORDS_HEADINGS)
        self.folders = behavior_doc.qa_folders(spec.name, requirements_md)
        self.store = FileQaStore(spec.project)

    def problems(self, decision: Decision) -> list[str]:
        """根拠の 1 つずつの、認められない理由。"""
        found = [
            self._question(source) if isinstance(source, Question) else self._quote(source.text)
            for source in decision.sources
        ]
        return [problem for problem in found if problem]

    def _quote(self, text: str) -> str | None:
        words = behavior_doc.squeeze(text)
        # 空白だけの引用は、どの文にも含まれてしまうので、根拠と認めない
        return (
            None if words and words in self.words else NOT_SAID.format(text=text, place=self.place)
        )

    def _record(self, spec: str, question_id: str) -> QuestionRecord | Invalid | None:
        try:
            return self.store.get(spec, question_id)
        except NotFound:
            return None
        except Invalid as error:
            return error

    def _question(self, question: Question) -> str | None:
        records = {
            spec: record
            for spec in self.folders
            if question.spec in (None, spec) and (record := self._record(spec, question.id))
        }
        if not records:
            folders = "、".join(f"{SPECS_DIR}/{spec}/qa" for spec in self.folders)
            return NO_QUESTION.format(question=question, folders=folders)
        if len(records) > 1:
            names = list(records)
            return MANY_QUESTIONS.format(id=question.id, names="、".join(names), first=names[0])
        [record] = records.values()
        if isinstance(record, Invalid):
            return BAD_QUESTION.format(question=question, reason=record)
        if record.status != SETTLED:
            return NOT_SETTLED.format(question=question, status=record.status)
        return None


# --- 比べる物 ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Lost:
    """無くなったかもしれない物の、見せ方。"""

    kind: str  # 書ける行き先の種類(FATES の名前)
    detail: str  # 前にあった物の中身
    group: str = ""  # まとめて指すときの `*` の前の部分(まとめられない物は空)
    loss: Loss | None = None  # 消したコミットを探す手がかり(現行仕様の条件には無い)
    lines: tuple[str, ...] = ()  # 消えた行の全部


@dataclass
class Compared:
    """前にあった物と、今ある物。"""

    before: list[Item] = field(default_factory=list)
    now: list[Item] = field(default_factory=list)
    hunks: list[Hunk] = field(default_factory=list)
    lost: dict[str, Lost] = field(default_factory=dict)  # 前にあった物の key ごと
    refused: dict[str, str] = field(default_factory=dict)  # `commit` を認めない理由
    errors: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    unchecked: str = ""  # 前の版のテストを確かめられなかった理由


def _criterion_name(feature: str, text: str) -> str:
    """末尾の出どころの印と、空白の違いを除いて、同じ条件かを見分ける名前。"""
    words = MARK.sub("", text).split()
    return f"{feature}:{''.join(words)}"  # pragma: no mutate: どちらの側でも、間に同じ文が入る


def _criteria_in(number: int, body: str) -> list[Criterion]:
    """要件 1 つの本文(題の行から)にある条件。現行仕様の本文も、要件の書類の形に直して切り出す。"""
    return criteria_of(f"## Requirements\n### Requirement {number}: {body}")


def _twice(file: str, criteria: list[Criterion]) -> list[str]:
    """番号の重なり。重なると、1 つの行き先が 2 つの条件に効いてしまう。"""
    counts = Counter(criterion.id for criterion in criteria)
    return [TWICE.format(file=file, id=number) for number, n in counts.items() if n > 1]


def compare_criteria(spec: Spec, requirements_md: str, compared: Compared) -> None:
    """書き換えるか消す現行仕様の条件と、このスペックの要件の条件を加える。"""
    file = spec.path(REQUIREMENTS_FILE)
    scan = scan_marks(requirements_md)
    # 現行仕様を先に読み、読めなければ「確かめられない」にする
    touched = [r.mark for r in scan.requirements if r.mark and r.mark[1] is not None]
    touched += [(r.feature, r.id) for r in scan.removals]
    try:
        baselines = {feature: load_feature(spec.project, feature) for feature, _ in touched}
    except UnicodeDecodeError as error:
        raise Unreadable(NOT_TEXT_BASELINE) from error
    # 誤りが無ければ、どの要件にも印があり、印の指す現行仕様の要件もある
    errors = [f"{file}: {e}" for e in check_baseline_marks(spec.project, requirements_md)]
    counts = Counter(requirement.number for requirement in scan.requirements)
    errors += [REQUIREMENT_TWICE.format(file=file, number=n) for n, c in counts.items() if c > 1]
    errors += [f"{file}: {e}" for e in behavior_doc.unread_parts(requirements_md, scan)]
    compared.errors.extend(errors)
    if errors:
        return
    for feature, number in touched:
        baseline = baselines[feature]
        entries = baseline.entries if baseline else ()
        bodies = [entry.body for entry in entries if entry.id == number]
        if not bodies:  # 印の検査は、番号 0 を見逃す
            compared.errors.append(NOT_CURRENT.format(file=file, feature=feature, number=number))
            continue
        old = _criteria_in(number, bodies[0])
        source = f"{BASELINE_DIR}/{feature}/{REQUIREMENTS_FILE}"
        compared.errors.extend(_twice(source, old))
        if not old:
            compared.errors.append(NO_CRITERIA.format(file=source, number=number))
        for criterion in old:
            key = f"{feature} R-{criterion.id}"
            compared.before.append(Item(CRITERION, key, _criterion_name(feature, criterion.text)))
            compared.lost[key] = Lost(
                CRITERION,
                OLD_CRITERION.format(text=" ".join(criterion.text.split())),
                f"{feature} R-{number}.",
                lines=(" ".join(criterion.text.split()),),
            )
    for requirement in scan.requirements:
        assert requirement.mark is not None
        # 取り込みが読む本文だけから切り出す。ほかの所にある条件は、取り込まれずに消える
        current = _criteria_in(requirement.number, requirement.body)
        compared.errors += _twice(file, current)
        for criterion in current:
            name = _criterion_name(requirement.mark[0], criterion.text)
            found = Item(
                CRITERION,  # pragma: no mutate: 今ある物の種類は使わない
                criterion.id,
                name,
            )
            compared.now.append(found)


def _inside(project: Path, path: str) -> bool:
    """プロジェクトの中に、そのファイルがあるか。"""
    try:
        target = files.resolve(project / path)
        return target.is_relative_to(files.resolve(project)) and files.is_file(target)
    except (OSError, ValueError):  # 長すぎる名前と、使えない文字
        return False


def compare_sources(
    spec: Spec, documents: Documents, before: Container[str], compared: Compared
) -> None:
    """現行仕様の無い機能の、ソースの場所の記録を確かめる。

    before は、開始時点のファイル。このスペックが移すか消したファイルは、今は無くてよい。
    """
    file = spec.path(BEHAVIOR_FILE)
    places, errors = behavior_doc.read_sources(documents.behavior)
    compared.errors += [f"{file}: {error}" for error in errors]
    marks = [r.mark[0] for r in scan_marks(documents.requirements).requirements if r.mark]
    for feature in dict.fromkeys(marks):
        if files.is_dir(spec.project / BASELINE_DIR / feature):
            continue
        place = places.get(feature)
        if place is None:
            compared.errors.append(NO_SOURCES.format(file=file, feature=feature))
            continue
        if place.reason:
            compared.reads.append(READ_NEW_FEATURE.format(feature=feature, reason=place.reason))
        compared.errors += [
            SOURCE_GONE.format(file=file, line=place.line, feature=feature, path=path)
            for path in place.paths
            if path not in before and not _inside(spec.project, path)
        ]


def _rewrites(label: str, block: Block, targets: Sequence[int | None]) -> list[str]:
    """差分の 1 か所の、書き換えと見なした行の前と後。"""
    rows = [row for row in block.removed if row.text.strip()]
    pairs = [
        (row, block.added[at])
        for row, at in _paired(rows, targets)
        if at is not None and at != LOST
    ]
    if not pairs:
        return []
    texts = [line for old, new in pairs for line in (f"- {old.text}", f"+ {new.text}")]
    before, now = (behavior_diff.ranges(row.number for row in side) for side in _paired(*pairs))
    path = f"{label}{block.path}"
    return [READ_REWRITTEN.format(path=path, before=before, now=now, pairs=_indented(texts))]


def _line(row: Row) -> Line:
    return Line(row.words if row.counted else (), row.moved, row.others)


def _shown(rows: Sequence[Row]) -> str:
    """消えた行の、初めの方。"""
    texts = [row.text.strip() for row in rows[:SHOWN_LINES]]
    cut = [text[:SHOWN_LENGTH] + "…" * (len(text) > SHOWN_LENGTH) for text in texts]
    more = MORE_LINES.format(count=len(rows) - SHOWN_LINES) if len(rows) > SHOWN_LINES else ""
    return LINES_GONE.format(lines="、".join(f"`{text}`" for text in cut), more=more)


def open_history(repo: Repo, spec: Spec, data: dict) -> History:
    """スペック開始時点から今のコミットまでの履歴。今のファイルがコミットと違えば、比べられない。"""
    dirty = [path for path in repo.uncommitted() if not path.startswith(behavior_diff.SPECS)]
    if dirty:
        raise Unreadable(NOT_COMMITTED.format(paths="、".join(dirty)))
    start = data.get(START_KEY)
    found = repo.resolve(str(start))
    if found is None:
        raise Unreadable(NO_START.format(start=start or "ありません"))
    return History(repo, found, spec.name)


def _gone(key: str) -> Item:
    """無くなったソースの物。名前は、今ある物のどれとも同じにしない。"""
    return Item(
        CODE,
        key,
        f"gone {key}",  # pragma: no mutate: None でも、同じ物は無い
    )


class Sources:
    """最終の段階で比べる、ソースの差分。"""

    def __init__(self, repo: Repo, spec: Spec, data: dict, documents: Documents) -> None:
        self.repo = repo
        self.spec = spec
        self.history = open_history(repo, spec, data)
        self.pairs: list[tuple[Origin, list[behavior_tests.Pair]]] = []
        self.numbers = {criterion.id for criterion in criteria_of(documents.requirements)}

    def compare(self, compared: Compared) -> None:
        """無くなった物と、読む物を加える。"""
        for origin in self.history.rounds():
            self._compare(origin, compared)
        compared.reads += self._changed_baselines()

    def _compare(self, origin: Origin, compared: Compared) -> None:
        reading = behavior_diff.read(origin)
        changes = reading.diff.changes
        compared.reads += reading.notes()
        with_tests = self._compare_tests(origin, changes, compared)
        compared.reads += behavior_diff.mark_others(reading)
        with_lines = self._compare_lines(reading, compared)
        # 数えないファイルが、先に移した先を使う
        lost = {c.path: origin.counts_file(c.path) for c in behavior_diff.deleted(changes)}
        gone = sorted(behavior_diff.deleted(changes), key=lambda change: lost[change.path])
        moved = behavior_diff.moved_files(changes, gone)
        for path in (path for path, counts in lost.items() if counts and not is_lock(path)):
            if path in moved:
                before = f"{origin.label}{path}"
                compared.reads.append(READ_MOVED_FILE.format(before=before, after=moved[path]))
            elif path not in (with_tests if is_test(path) else with_lines):
                self._lose_file(origin, path, path, compared)
        for path in behavior_diff.lost_modes(changes):
            if origin.counts_mode(path):
                self._lose_file(origin, path, f"{path}:mode", compared)

    def compare_old_tests(self, compared: Compared) -> None:
        """書き換えたテストのうち、前の版が今のソースで通らない物を加える。"""
        found = behavior_tests.rewritten(self.history, self.pairs)
        olds = [old for old in found if old.changed]
        if not olds:
            return
        try:
            checked = self._read_record(olds, compared)
        except behavior_tests.BadRecord as error:
            compared.unchecked = RECORD_FAULT.format(
                file=self.spec.path(RECORD_FILE), fault=error, spec=self.spec.name
            )
        except Unreadable as error:
            compared.unchecked = str(error)
        else:
            for old, outcome in checked.results:
                self._add_old_test(old, outcome, compared)
            compared.reads += [READ_SAME.format(key=key) for key in checked.same]

    def _read_record(
        self, olds: Sequence[behavior_tests.Old], compared: Compared
    ) -> behavior_tests.Checked:
        settings = behavior_tests.read_settings(self.spec.project)
        if settings.reason:
            keys = _indented(old.key for old in olds)
            compared.reads.append(READ_NOT_RUN.format(reason=settings.reason, keys=keys))
            return behavior_tests.Checked()
        parts = behavior_tests.sort_out(olds, settings)
        compared.reads += [
            READ_EXCLUDED.format(key=old.key, reason=reason) for old, reason in parts.excluded
        ]
        running = [old for group in parts.groups.values() for old in group]
        if not running:
            return behavior_tests.Checked()
        text = self.spec.read(RECORD_FILE)
        return behavior_tests.read_record(text, running, behavior_tests.source_value(self.repo))

    def _add_old_test(
        self, old: behavior_tests.Old, outcome: behavior_tests.Outcome, compared: Compared
    ) -> None:
        reason = f"({outcome.reason})" if outcome.reason else ""
        if outcome.result == behavior_tests.FAILED_BEFORE:
            compared.reads.append(READ_BEFORE.format(key=old.key, reason=reason))
        elif outcome.result != behavior_tests.PASSED:
            key = f"old {old.key}"
            texts = [
                _indented(f"    {line}" for line in t.split("\n")) for t in (old.before, old.now)
            ]
            compared.reads.append(
                READ_OLD.format(key=key, place=old.place, before=texts[0], now=texts[1])
            )
            compared.before.append(_gone(key))
            detail = OLD_LOST.format(result=OLD_RESULTS[outcome.result], reason=reason)
            bodies = behavior_tests.bodies(self.repo, old)
            loss = Loss(
                old.path,
                bodies,
                (),  # pragma: no mutate: 空と同じに扱う
                old.ancestors,
            )
            compared.lost[key] = Lost(OLD_TEST, detail, loss=loss)

    def _lose_file(self, origin: Origin, path: str, name: str, compared: Compared) -> None:
        """消えたファイルか、外れた実行の権限。"""
        key = f"{origin.label}{name}"
        names = behavior_diff.the_file if name == path else behavior_diff.the_mode
        loss = Loss(path, names, tuple(names(FULL)), origin.before)
        [commits] = self.history.by_another_spec(loss)
        if commits:
            compared.reads.append(behavior_diff.OTHERS.format(place=key, commits=commits))
        else:
            compared.before.append(_gone(key))
            detail = FILE_GONE if name == path else MODE_GONE
            compared.lost[key] = Lost(FILE, detail, loss=loss)

    def _changed_baselines(self) -> list[str]:
        """このスペックのコミットが変えた、現行仕様の書類。"""
        paths = {
            change.path
            for commit in self.history.commits.values()
            if self.history.ours(commit)
            for change in commit.changes
            if change.path.startswith(behavior_diff.BASELINES)
        }
        return [BASELINE_CHANGED.format(path=path) for path in sorted(paths)]

    def _compare_tests(
        self, origin: Origin, changes: Sequence[Change], compared: Compared
    ) -> set[str]:
        """変わったテストのファイルのテスト。前の版にテストのあるファイルの場所を返す。"""
        pairs = behavior_tests.pair_tests(origin, changes)
        self.pairs.append((origin, pairs))
        lost: defaultdict[Change, list[TestCase]] = defaultdict(list)
        for one in pairs:
            if one.counted and one.now is None:
                lost[one.change].append(one.test)
            elif one.counted and one.now and one.path != one.change.path:
                key = f"{origin.label}{one.change.path}::{one.test.title}"
                place = f"{one.path}::{one.now.title}"
                compared.reads.append(READ_FOUND_TEST.format(key=key, place=place))
        for change, tests in lost.items():
            self._lose_tests(origin, change, tests, compared)
        return {one.change.path for one in pairs}

    def _lose_tests(
        self, origin: Origin, change: Change, tests: Sequence[TestCase], compared: Compared
    ) -> None:
        """1 つのファイルの、無くなったテスト。"""
        place = f"{origin.label}{change.path}::"
        makers = self.history.by_another_spec(self._loss(origin, change.path, tests))
        for test, commits in _paired(tests, makers):
            key = f"{place}{test.title}"
            if commits:
                compared.reads.append(behavior_diff.OTHERS.format(place=key, commits=commits))
                continue
            compared.before.append(_gone(key))
            group = place * (not change.after.exists)
            loss = self._loss(origin, change.path, [test])
            compared.lost[key] = Lost(TEST, TEST_GONE, group, loss)

    def _loss(self, origin: Origin, path: str, tests: Sequence[TestCase]) -> Loss:
        def names(version: Version) -> list[str]:
            return [test.name for test in self._tests(path, version)]

        return Loss(path, names, tuple(test.name for test in tests), origin.before)

    def _compare_lines(self, reading: Reading, compared: Compared) -> set[str]:
        """消えた行のまとまり。語のある行が消えたファイルの場所を返す。"""
        deleted = {change.path for change in behavior_diff.deleted(reading.diff.changes)}
        label = reading.origin.label
        with_lines: set[str] = set()
        for block in reading.blocks:
            self.repo.tick()
            pieces = [(f"{label}{key}", rows) for key, rows in block.pieces()]
            hunk = Hunk(
                tuple(Piece(key, tuple(_line(row) for row in rows)) for key, rows in pieces),
                tuple(row.words for row in block.added),
            )
            compared.hunks.append(hunk)
            settled = settle(hunk)
            compared.reads += _rewrites(label, block, [at for piece in settled for at in piece])
            for (key, rows), targets in _paired(pieces, settled):
                gone = [row for row, at in _paired(rows, targets) if at == LOST]
                group = f"{label}{block.path}:" * (block.path in deleted)
                loss = behavior_diff.lost_lines(reading.origin, block.path, gone)
                lines = tuple(row.text for row in gone)
                compared.lost[key] = Lost(LINES, _shown(gone), group, loss, lines)
            with_lines |= {block.path for row in block.removed if row.words}
        return with_lines

    def _tests(self, path: str, version: Version) -> list[TestCase]:
        return self.repo.read(behavior_doc.tests_in, path, version)

    def _has(self, kind: str, place: str) -> bool:
        """移した先に書かれた物が、今あるか。無くなった物の種類ごとに、書ける形が決まっている。"""
        tree = self.repo.tree
        if kind == OLD_TEST:
            return False
        if kind == FILE:
            return place in tree
        if kind == TEST:
            path, _, title = place.partition("::")
            tests = self._tests(path, tree[path]) if path in tree else []
            return title in {test.title for test in tests}
        found = _TEXT_PLACE.fullmatch(place)
        return bool(found and found[1] in tree and found[2] in self.repo.text(tree[found[1]]))

    def fate(self, key: str, target: Target, compared: Compared) -> Fate:
        """ソースの物の行き先を、判定に渡す形にする。移した先があれば、今ある物に加える。"""
        match target:
            case ToCriterion(text):
                there = text in self.numbers
            case ToPlace(text):
                there = self._has(compared.lost[key].kind, text)
            case ToCommit(sha):
                loss = compared.lost[key].loss
                assert loss is not None
                reason = self.history.refuses(sha, loss)
                if reason:
                    compared.refused[key] = NOT_FOREIGN.format(sha=sha, reason=reason)
                return Foreign(not reason)
            case _:
                return _fate(target)
        if there:
            place = f"{PLACE}{text}"
            compared.now.append(Item(CODE, place, place))  # pragma: no mutate: 使うのは key だけ
        return Moved(f"{PLACE}{text}")


# --- 検査 -------------------------------------------------------------------------------------


def _removals(
    decisions: Sequence[Decision], unfounded: Mapping[int, list[str]], approved: Documents | None
) -> list[Removal]:
    """消すと決めた項目。承認のあとに加えた物は、質問の回答を根拠に持つときだけ認める。"""
    before = behavior_doc.read_removals(approved.requirements)[0] if approved else decisions
    agreed = {(decision.id, behavior_doc.squeeze(decision.text)) for decision in before}
    return [
        Removal(
            decision.id,
            sourced=not unfounded[decision.id],
            agreed=(decision.id, behavior_doc.squeeze(decision.text)) in agreed
            or any(isinstance(source, Question) for source in decision.sources),
        )
        for decision in decisions
    ]


def _check(spec: Spec, data: dict, stage: str, past: Past) -> Report:
    documents = Documents(spec.requirements(), spec.behavior())
    text = documents.requirements
    decisions, errors = behavior_doc.read_removals(text)
    evidence = Evidence(spec, text)
    unfounded = {decision.id: evidence.problems(decision) for decision in decisions}
    # 要件の段階では、まだ承認の前なので、どの項目も承認された物と見る
    approved = past.approved() if stage == FINAL else None
    removals = _removals(decisions, unfounded, approved)
    compared = Compared()
    if data.get(BASELINE_KEY) is True:
        compare_criteria(spec, text, compared)
        compare_sources(spec, documents, past.started(data), compared)
    if stage == FINAL:
        sources = Sources(past.repo, spec, data, documents)
        sources.compare(compared)
        sources.compare_old_tests(compared)
    # 行き先が 1 つも無いとした判定で、無くなった物の全部が挙がる
    missing = judge(compared.before, compared.now, _timed(compared.hunks, past.repo.tick), [], [])
    accounts = behavior_doc.match_accounts(
        behavior_doc.read_accounts(documents.behavior),
        {problem.key: compared.lost[problem.key].group for problem in missing},
    )
    claims = [
        Claim(key, sources.fate(key, target, compared) if lost.loss else _fate(target))
        for key, target in accounts.targets.items()
        for lost in [compared.lost[key]]
    ]
    found = judge(
        compared.before,
        compared.now,
        _timed(compared.hunks, past.repo.tick),
        claims,
        removals,
    )
    behavior = spec.path(BEHAVIOR_FILE)
    report = Report([f"{spec.path(REQUIREMENTS_FILE)}: {error}" for error in errors])
    report.problems += compared.errors
    report.problems += [f"{behavior}: {error}" for error in accounts.errors]
    for problem in found:
        if problem.key:
            lost = compared.lost[problem.key]
            reason = compared.refused.get(problem.key) or _reason(
                lost.kind, accounts.targets.get(problem.key)
            )
            report.problems.append(f"{problem.key}: {reason}{lost.detail}{FATES[lost.kind]}")
            report.how = WHERE.format(file=behavior)
        else:
            reasons = unfounded[problem.id] or [NOT_AGREED]
            report.problems += [f"D-{problem.id}: {why}" for why in reasons]
    wrong = {problem.key for problem in found}
    later = changes_after(approved, documents) if approved else []
    report.reads = [
        *compared.reads,
        *later,
        *_accounts_to_read(accounts, documents, compared, wrong),
    ]
    report.unchecked = compared.unchecked
    report.notes = [f"{behavior}: {note}" for note in _unused(accounts, stage)]
    return report


def _accounts_to_read(
    accounts: Accounts, documents: Documents, compared: Compared, wrong: set[str]
) -> list[str]:
    """正しいかを別の AI が確かめる行き先と、その消えた行。消すと決めた物は、項目ごとに並べる。"""
    texts = {criterion.id: criterion.text for criterion in criteria_of(documents.requirements)}
    notes: list[str] = []
    removed: defaultdict[int, list[str]] = defaultdict(list)
    for key, target in accounts.targets.items():
        if key in wrong:
            continue
        if isinstance(target, ToRemoval):
            removed[target.id].append(key)
            continue
        text = (
            f"「{' '.join(texts[target.id].split())}」" if isinstance(target, ToCriterion) else ""
        )
        lines = _indented(compared.lost[key].lines)
        notes.append(READ_ACCOUNT.format(key=key, text=f"{target}{text}", lines=lines))
    decisions, _ = behavior_doc.read_removals(documents.requirements)
    return notes + [
        READ_REMOVED.format(id=d.id, text=" ".join(d.text.split()), keys=_indented(removed[d.id]))
        for d in decisions
        if d.id in removed
    ]


def _indented(lines: Iterable[str]) -> str:
    return "".join(f"\n    {line}" for line in lines)


def _fate(target: Target) -> Fate:
    """行き先の記録の右を、判定に渡す形にする。"""
    match target:
        case ToRemoval(number):
            return Removed(number)
        case ToCriterion(text):
            return Moved(text)
        case ToInternal():
            return Internal()
        case ToCommit():
            return Foreign(False)  # pragma: no mutate: 現行仕様の条件では、どの値でも認めない
        case ToPlace(text):
            return Moved(text)  # pragma: no mutate: 現行仕様の条件では、どの場所でも認めない


def _reason(kind: str, target: Target | None) -> str:
    """行き先が認められない理由。"""
    criterion = kind == CRITERION
    match target:
        case None:
            return NO_FATE
        case ToRemoval(number):
            return NO_REMOVAL.format(id=number)
        case ToInternal():
            return NOT_FOR_CRITERIA.format(word="internal")
        case ToCommit():
            return NOT_FOR_CRITERIA.format(word="commit")
        case ToCriterion(text):
            return (NOT_FRESH if criterion else NOT_REQUIRED).format(target=text)
        case ToPlace() if kind == OLD_TEST:
            return NOT_FOR_OLD
        case ToPlace(text):
            return (NOT_FRESH if criterion else NOT_THERE).format(target=text)


def _unused(accounts: Accounts, stage: str) -> list[str]:
    """無くなっていない物の行き先。要件の段階では、条件の物だけを知らせる。"""
    return [
        behavior_doc.ACCOUNT_UNUSED.format(line=account.line, key=account.splits[0][0])
        for account in accounts.unused
        if stage == FINAL or _CRITERION_KEY.fullmatch(account.splits[0][0])
    ]


def _run_tests(spec: Spec, data: dict, past: Past) -> str:
    """書き換えたテストの前の版を走らせて、結果を書く。合否は、行き先を見る最終の段階が決める。"""
    repo = past.repo
    history = open_history(repo, spec, data)
    pairs = [
        (origin, behavior_tests.pair_tests(origin, repo.diff(origin.sha).changes))
        for origin in history.rounds()
    ]
    olds = behavior_tests.rewritten(history, pairs)
    if not olds:
        return NOTHING_REWRITTEN.format(spec=spec.name)
    settings = behavior_tests.read_settings(spec.project)
    record = behavior_tests.run_old_tests(repo, past.top, olds, settings, Runner)
    file = spec.path(RECORD_FILE)
    text = _dump(record.data())
    files.write_text_atomic(spec.project / file, f"{text}\n")
    if record.reason:
        return TESTS_NOT_RUN.format(spec=spec.name, reason=record.reason)
    counts = Counter(one["result"] for one in record.results)
    totals = [(what, counts[result]) for result, what in TEST_RESULTS.items()]
    totals.append((TESTS_EXCLUDED, len(record.excluded)))
    shown = "、".join(COUNT.format(what=what, count=n) for what, n in totals if n)
    return TESTS_RUN.format(spec=spec.name, counts=shown, file=file) + "".join(
        OLD_FAILED.format(
            test=one["test"],
            result=OLD_RESULTS[one["result"]],
            reason=f"({one['reason']})" if "reason" in one else "",
        )
        for one in record.results
        if one["result"] in OLD_RESULTS
    )


def _timed(hunks: Iterable[Hunk], tick: Callable[[], None]) -> Iterator[Hunk]:
    """差分の 1 か所ごとに、時間の上限を確かめながら渡す。"""
    for hunk in hunks:
        tick()
        yield hunk


def time_limit() -> float:
    """今から始める検査の、時間の上限の時刻。"""
    return clock() + LIMIT_SECONDS


def examine(spec: Spec, data: dict, stage: str, deadline: float | None) -> tuple[int, str, str]:
    """1 つのスペックの検査。data は `spec.json` の中身。終了コードと、標準出力と標準エラーの文。"""
    try:
        return _examine(spec, data, stage, deadline)
    except PackagesUnavailable as error:  # YAML を読めないので、合否を決められない
        raise Unreadable(str(error)) from error


def _examine(spec: Spec, data: dict, stage: str, deadline: float | None) -> tuple[int, str, str]:
    past = _open_past(spec, data, deadline)
    problems = past.problems(data) if past else []
    if past is None or not (problems or data.get(TARGET_KEY) is True):
        return 0, NOT_TARGET.format(spec=spec.name), ""
    if data.get(REFLECTED_KEY) and not problems:
        return 0, REFLECTED.format(spec=spec.name), ""
    if stage == TESTS:
        _drop_record(spec)
        if problems:
            raise Unreadable("".join(problems))
        return 0, _run_tests(spec, data, past), ""
    report = Report(problems) if problems else _check(spec, data, stage, past)
    err = NOT_CHECKED.format(spec=spec.name, reason=report.unchecked) if report.unchecked else ""
    return report.code, report.text(spec.name, stage), err


def _drop_record(spec: Spec) -> None:
    """前からある、前の版のテストの結果を消す。"""
    files.remove(spec.project / spec.path(RECORD_FILE), missing_ok=True)


def _open_past(spec: Spec, data: dict, deadline: float | None) -> Past | None:
    """`spec.json` の履歴。対象でないスペックが、git の外か消えたフォルダにあれば、履歴は無い。"""
    if data.get(TARGET_KEY) is not True and not files.is_dir(spec.project):
        return None
    try:
        return Past(*open_repo(spec.project, deadline), spec)
    except GitFailed:
        if data.get(TARGET_KEY) is True:
            raise
        return None


def command(stage: str, name: str) -> int:
    if not re.fullmatch(SPEC_NAME, name):
        sys.stderr.write(NOT_CHECKED.format(spec=name, reason=BAD_NAME))
        return 2
    spec = Spec(files.cwd(), name)
    deadline = None if stage == TESTS else time_limit()
    try:
        code, out, err = examine(spec, load_spec_json(spec.project, name), stage, deadline)
    except Unreadable as error:
        if stage == TESTS:  # 確かめられなかったときは、前の結果も残さない
            _drop_record(spec)
        code, out, err = 2, "", NOT_CHECKED.format(spec=name, reason=error)
    sys.stdout.write(_printable(out))
    sys.stderr.write(_printable(err))
    return code


def _printable(text: str) -> str:
    """UTF-8 でない文字を、`\\xff` の形で書いた文。"""
    return text.encode(errors="backslashreplace").decode()


# --- フック: 記録の書き込みの前 ---------------------------------------------------------------


def _flags(data: dict) -> set[str]:
    """`spec.json` にある、検査に合格してから書く記録。"""
    approvals = data.get("approvals")
    requirements = approvals.get("requirements") if isinstance(approvals, dict) else None
    generated = isinstance(requirements, dict) and requirements.get("generated") is True
    phase = data.get("phase")
    phases = {name for name in (WRITTEN_PHASE, COMPLETE_PHASE) if phase == name}
    return phases | ({GENERATED} if generated else set())


def new_record(befores: Iterable[dict], after: dict) -> str | None:
    """新しく書かれた記録に要る検査の段階。前のどれかに同じ記録があれば、新しくない。"""
    new = _flags(after).difference(*map(_flags, befores))
    if COMPLETE_PHASE in new:
        return FINAL
    return REQUIREMENTS if new else None


def _written(tool: str, tool_input: Mapping, before: str | None) -> object:
    """書き込んだあとの中身。道具が断る書き換えなら None。"""
    if tool == "Write":
        return tool_input.get("content")
    text = before
    for edit in tool_input.get("edits") or [] if tool == "MultiEdit" else [tool_input]:
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str):
            return None
        if text is None or not old:  # 無いファイルは、空の文の書き換えで作られる
            if text or old:
                return None
            text = new
            continue
        count = text.count(old)
        if not count or (count > 1 and edit.get("replace_all") is not True):
            return None
        text = text.replace(old, new)
    return text


def _failure(spec: Spec, data: dict, stage: str, deadline: float) -> str:
    """検査に合格しないか、確かめられないときの、検査の結果の文。合格か対象外なら空。"""
    try:
        code, out, err = examine(spec, data, stage, deadline)
    except Unreadable as error:
        return NOT_CHECKED.format(spec=spec.name, reason=error)
    return out + err if code else ""


def _refused(what: str, spec: Spec, data: dict, stage: str, deadline: float) -> str:
    """検査に合格しないときの、断る理由。合格か対象外なら空。"""
    said = _failure(spec, data, stage, deadline)
    return said and STOPPED.format(what=what, stage=STAGES[stage], told=TOLD[what]) + said


def _spec_of(path: Path) -> Spec | None:
    """`spec.json` の場所から決まるスペック。ほかのファイルなら None。"""
    plain = Path(os.path.normpath(path))
    for one in (plain, files.real_path(plain.parent) / plain.name):  # リンクの先も見る
        folder = one.parent
        project = folder.parent.parent.parent
        if one == project / SPECS_DIR / folder.name / SPEC_FILE:
            return Spec(project, folder.name)
    return None


def _judge_write(tool: str, tool_input: Mapping, cwd: Path, deadline: float) -> str:
    """書き込みを断る理由。通すなら空。"""
    name = tool_input.get("file_path")
    if not isinstance(name, str):
        return ""
    spec = _spec_of(cwd / name)
    if spec is None:
        return ""
    try:
        before = spec.read(SPEC_FILE)
    except Unreadable:
        before = None  # pragma: no mutate: 空の文と同じに扱う
    old, data = _as_data(before), _as_data(_written(tool, tool_input, before))
    stage = new_record([old], data)
    if stage is None:
        return ""
    reason = _refused(WRITE, spec, data, stage, deadline)
    if not reason and old.get(TARGET_KEY) is True:  # 印を消す書き込みでも、検査を飛ばさない
        reason = _refused(WRITE, spec, data | {TARGET_KEY: True}, stage, deadline)
    return reason


# --- フック: コマンドの文を読む ---------------------------------------------------------------


class Word(NamedTuple):
    """コマンドの文の語。known が False なら、変数や記号を含み、走らせるまで値が決まらない。"""

    text: str
    known: bool = False


def _joined(words: Sequence[Word]) -> Word:
    """続けて書かれた物を、1 つの語にする。"""
    return Word("".join(word.text for word in words), all(word.known for word in words))


# コマンドの並び。`(` と `)` は、中の `cd` が外に効かない範囲(サブシェル)の始まりと終わり
Commands = list[list[Word] | str]


class ShellReader:
    """シェルの文を、コマンドの並びに分ける。

    引用符の中の文、コメント、ヒアドキュメントの中身をコマンドと間違えないために読む。
    `$( )` と `` ` ` `` の中は、走るコマンドなので読む。
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0
        self.found: Commands = []
        self.documents: list[re.Pattern[str]] = []  # 続くヒアドキュメントの終わりの印

    def read(
        self,
        end: str = "",  # pragma: no mutate: どの 1 文字とも違えばよい
    ) -> Commands:
        """end か、文の終わりまで。"""
        words: list[Word] = []
        while self.at < len(self.text):
            char = self.text[self.at]
            if blank := _BLANKS.match(self.text, self.at):
                self.at = blank.end()
            elif char in _ENDS_COMMAND:
                self.at += 1
                self._add(words)
                words = []
                if char == end:
                    return self.found
                if char == "\n":
                    self._skip_documents()
                elif char == "(":
                    self._inside()
            elif char in "<>":
                self._redirect()
            else:
                words.append(self._word())
        self._add(words)
        return self.found

    def _add(self, words: list[Word]) -> None:
        if words:
            self.found.append(words)

    def _inside(self) -> None:
        """`(` の次から `)` まで。"""
        self.found.append("(")
        self.read(")")
        self.found.append(")")

    def _skip_documents(self) -> None:
        """ヒアドキュメントの中身を飛ばす。終わりの印が無ければ、計算の `<<` と見る。"""
        for mark in self.documents:
            if found := mark.search(self.text, self.at):
                self.at = found.end()
        self.documents = []

    def _redirect(self) -> None:
        """`>` などと、その後ろの場所。"""
        found = _REDIRECT.match(self.text, self.at)
        assert found is not None
        self.at = found.end()
        place = self._word().text
        if place and found[1] in ("<<", "<<-"):
            tabs = "\t*" * (found[1] == "<<-")
            self.documents.append(re.compile(f"^{tabs}{re.escape(place)}$", re.MULTILINE))

    def _word(self) -> Word:
        parts: list[Word] = []
        while self.at < len(self.text) and self.text[self.at] not in _ENDS_WORD:
            char = self.text[self.at]
            if char in _PIECES:
                parts.append(_PIECES[char](self))
            else:
                parts.append(Word(char, char not in "*?[{"))
                self.at += 1
        return _joined(parts)

    def _single(self) -> Word:
        """`' '` の中。"""
        body, _, _ = self.text[self.at + 1 :].partition("'")
        self.at += len(body) + 2
        return Word(body, True)

    def _escaped(self) -> Word:
        char = self.text[self.at + 1 : self.at + 2]
        self.at += 2
        return Word("" if char == "\n" else char, True)

    def _double(self) -> Word:
        """`" "` の中。"""
        parts: list[Word] = []
        self.at += 1
        while self.at < len(self.text) and self.text[self.at] != '"':
            char = self.text[self.at]
            if char == "\\" and self.text[self.at + 1 : self.at + 2] in _ESCAPED_IN_QUOTES:
                parts.append(self._escaped())
            elif char in "$`":
                parts.append(_PIECES[char](self))
            else:
                parts.append(Word(char, True))
                self.at += 1
        self.at += 1
        return _joined(parts)

    def _dollar(self) -> Word:
        """変数か `$( )`。文は、もう一度シェルに渡されたときのために、そのまま残す。"""
        start = self.at
        if self.text.startswith("$(", start):
            self.at += 2
            self._inside()
        else:
            found = _VARIABLE.match(self.text, start)
            assert found is not None
            self.at = found.end()
        return Word(self.text[start : self.at])

    def _backquote(self) -> Word:
        found = _BACKQUOTED.match(self.text, self.at)
        body = found[1] if found else self.text[self.at + 1 :]
        self.at = found.end() if found else len(self.text)
        self.found += ["(", *ShellReader(body.replace("\\`", "`")).read(), ")"]
        return Word(f"`{body}`")


_PIECES: dict[str, Callable[[ShellReader], Word]] = {
    "'": ShellReader._single,
    '"': ShellReader._double,
    "\\": ShellReader._escaped,
    "$": ShellReader._dollar,
    "`": ShellReader._backquote,
}


def _name(word: Word) -> str:
    """コマンドの、場所を除いた名前。"""
    return PurePosixPath(word.text).name


class CommandPlaces:
    """コマンドの文の中で、調べるコマンドが走る場所。読めない場所は None。"""

    def __init__(self, home: str | None) -> None:
        self.home = home
        self.commits: list[Path | None] = []
        self.baselines: list[tuple[Path | None, str | None]] = []  # 場所と、スペックの名前

    def read(self, text: str, place: Path | None) -> Path | None:
        """文を読み、終わったときの場所を返す。"""
        outside: list[Path | None] = []
        for one in ShellReader(text).read():
            if one == "(":
                outside.append(place)
            elif one == ")":
                place = outside.pop()
            elif isinstance(one, list):
                place = self._command(one, place)
        return place

    def _command(self, words: list[Word], place: Path | None) -> Path | None:
        """1 つのコマンド。終わったときの場所を返す。"""
        here = place
        while words and (_SETS.match(words[0].text) or words[0].text in _RESERVED):
            here = None if words[0].text.startswith(_GIT_PLACES) else here
            words = words[1:]
        if words and _name(words[0]) in _WRAPPERS:
            words = list(dropwhile(lambda word: _name(word) not in _READ_COMMANDS, words))
        match [_name(word) for word in words]:
            case ["cd" | "pushd", *_]:
                return self._moved(words[1:], place)
            case ["popd", *_]:
                return None
            case ["git", *_]:
                self._git(words[1:], here)
            case ["kiro-baseline", *_]:
                self._baseline(words[1:], here)
            case ["eval", *_]:
                return self.read(" ".join(word.text for word in words[1:]), place)
            case ["bash" | "sh" | "zsh" | "dash", *_]:
                self._shell(words[1:], place)
        return place

    def _shell(self, words: list[Word], place: Path | None) -> None:
        """`bash -c '…'` の中の文。"""
        for option, body in pairwise(words):
            if _RUNS_TEXT.fullmatch(option.text):
                self.read(body.text, place)
                return

    def _moved(self, words: list[Word], place: Path | None) -> Path | None:
        """`cd` の着く場所。"""
        places = [word for word in words if not _CD_OPTION.fullmatch(word.text)]
        return self._at(places[0] if places else Word("~", True), place)

    def _at(self, word: Word, place: Path | None) -> Path | None:
        text = word.text
        if self.home and (text == "~" or text.startswith("~/")):
            text = f"{self.home}{text[1:]}"
        if not word.known or text == "-" or text.startswith("~"):
            return None
        if place is None:
            return Path(os.path.normpath(text)) if text.startswith("/") else None
        return Path(os.path.normpath(place / text))

    def _git(self, words: list[Word], place: Path | None) -> None:
        """`git` の全体の指定を読み飛ばし、`commit` なら場所を加える。"""
        rest = iter(words)
        for word in rest:
            if word.text == "-C":
                place = self._at(next(rest, word), place)
            elif word.text.startswith(_GIT_PLACES_OPTIONS) or not word.known:
                place = None
            if word.text in _GIT_OPTIONS_WITH_VALUE:
                next(rest, None)
            elif word.known and not word.text.startswith("-"):
                self.commits += [place] if word.text == "commit" else []
                return

    def _baseline(self, words: list[Word], place: Path | None) -> None:
        """現行仕様に取り込むコマンドなら、場所とスペックの名前を加える。"""
        if any(word.text in ("-h", "--help") for word in words):
            return
        what, spec = [*words, None, None][:2]
        if what and (what.text in ("apply", "archive") or not what.known):
            readable = what.known and spec and spec.known and re.fullmatch(SPEC_NAME, spec.text)
            self.baselines.append((place, spec.text if spec and readable else None))


# --- フック: コミットの前 ---------------------------------------------------------------------

Pending = tuple[Spec, dict, str]  # スペックと、`spec.json` の中身と、要る検査の段階


def _pending(place: Path, deadline: float) -> list[Pending]:
    """place のリポジトリの、まだコミットしていない、新しい記録。"""
    if not files.is_dir(place):
        return []
    try:
        inner, top = open_repo(place, deadline)
    except GitFailed:  # リポジトリの外
        return []
    repo = Repo(
        inner.run,
        "",
        inner.tick,  # pragma: no mutate: 長く続く計算が無いので、ここでは呼ばれない
    )
    commits = [sha for name in ("HEAD", "MERGE_HEAD") if (sha := repo.resolve(name))]
    trees = [repo.tree_at(sha) for sha in commits]
    # コミットのある所と、着いたフォルダから一番上までの、プロジェクトのフォルダ
    projects = {
        top / found[1] for tree in trees for one in tree if (found := _SPEC_JSON.match(one))
    }
    real = files.resolve(place)
    projects |= {one for one in (real, *real.parents) if one.is_relative_to(top)}
    written = _written_specs(projects)
    written += [one for one in _staged_specs(repo, top) if one not in written]
    recorded = []
    for spec, data in written:
        if _flags(data):
            path = (spec.project / spec.path(SPEC_FILE)).relative_to(top).as_posix()
            recorded.append((path, spec, data, [tree[path] for tree in trees if path in tree]))
    repo.load(version for *_, versions in recorded for version in versions)
    found = [
        (path, (spec, data, stage))
        for path, spec, data, versions in recorded
        if (stage := new_record([_as_data(repo.text(one)) for one in versions], data))
    ]
    known = _on_branches(repo, {path for path, _ in found})
    return [one for path, one in found if (path, one[1]) not in known]


def _on_branches(repo: Repo, paths: Collection[str]) -> list[tuple[str, dict]]:
    """場所ごとの、ブランチかタグからたどれるコミットにある中身。

    `git merge --squash` や `git cherry-pick` で取り込む、別のスペックの記録を見分けるため。
    履歴の全部を読むので、新しい記録があるとき(paths が空でないとき)だけ調べる。
    """
    if not paths:
        return []
    commits = repo.commits(behavior_diff.BRANCHES, *sorted(paths))
    changes = [change for commit in commits for change in commit.changes]
    repo.load(change.after for change in changes)
    return [(change.path, _as_data(repo.text(change.after))) for change in changes]


def _written_specs(projects: Iterable[Path]) -> list[tuple[Spec, dict]]:
    """今のファイルの、`spec.json` の中身。"""
    specs = [
        Spec(project, folder.name)
        for project in sorted(projects)
        if files.is_dir(project / SPECS_DIR)
        for folder in files.list_dir(project / SPECS_DIR)
    ]
    return [(spec, _written_data(spec)) for spec in specs]


def _staged_specs(repo: Repo, top: Path) -> list[tuple[Spec, dict]]:
    """`git add` した `spec.json` の中身。今のファイルと違っていても、コミットされる。"""
    staged = [
        (Spec(top / found[1], found[2]), version)
        for path, version in repo.staged().items()
        if (found := _SPEC_JSON.fullmatch(path))
    ]
    repo.load(version for _, version in staged)
    return [(spec, _as_data(repo.text(version))) for spec, version in staged]


def _written_data(spec: Spec) -> dict:
    """今の `spec.json` の中身。無いか読めなければ、何も書かれていない物と見る。"""
    try:
        return _as_data(spec.read(SPEC_FILE))
    except Unreadable:
        return {}


def _first(reasons: Iterable[str]) -> str:
    """初めの、空でない理由。どれも空なら空。"""
    return next(filter(None, reasons), "")  # pragma: no mutate: None でも通す


def _judge_commit(place: Path | None, cwd: Path, deadline: float) -> str:
    """`git commit` を断る理由。通すなら空。"""
    if place is not None:
        reasons = (_refused(COMMIT, *one, deadline) for one in _pending(place, deadline))
        return _first(reasons)
    if not files.is_dir(cwd):
        return ""
    try:
        repo, _ = open_repo(cwd, deadline)
    except GitFailed:
        return ""
    roots = _WORKTREE.findall(behavior_diff.decode(repo.run(["worktree", "list", *_PORCELAIN])))
    return _first(_judge_worktree(Path(root), deadline) for root in roots)


def _judge_worktree(root: Path, deadline: float) -> str:
    """場所の読めない `git commit` を、1 つのワークツリーの記録のために断る理由。通すなら空。

    記録を書いたのは別の会話かもしれないので、記録を元に戻すようには伝えない。
    """
    told = UNKNOWN_PLACE.format(what=COMMIT) + "{waits}" + WRITE_PLACE
    try:
        pending = _pending(root, deadline)
    except Unreadable as error:
        return told.format(waits=RECORDS_UNREAD.format(root=root)) + f"{error}\n"
    for spec, data, stage in pending:
        if said := _failure(spec, data, stage, deadline):
            waits = RECORD_WAITS.format(file=spec.project / spec.path(SPEC_FILE))
            return told.format(waits=waits) + said
    return ""


def _judge_baseline(place: Path | None, name: str | None, deadline: float) -> str:
    """`kiro-baseline apply|archive` を断る理由。通すなら空。"""
    if place is None or name is None:
        return UNKNOWN_SPEC
    if not files.is_file(place / SPECS_DIR / name / SPEC_FILE):
        return ""  # 取り込むコマンドが、自分で断る
    return _refused(APPLY, Spec(place, name), load_spec_json(place, name), FINAL, deadline)


def _judge_command(command: str, cwd: Path, home: str | None, deadline: float) -> str:
    """コマンドを断る理由。通すなら空。"""
    places = CommandPlaces(home)
    places.read(command, cwd)
    reasons = chain(
        (_judge_commit(place, cwd, deadline) for place in dict.fromkeys(places.commits)),
        (_judge_baseline(*one, deadline) for one in dict.fromkeys(places.baselines)),
    )
    return _first(reasons)


# --- フックの入口 -----------------------------------------------------------------------------


def run_hook(text: str, environ: Mapping[str, str]) -> HookResult:
    """道具を使う前のフック。記録を書く前に検査し、合格でなければ、終了コード 2 と理由で断る。"""
    data = _as_data(text)
    tool, tool_input = data.get("tool_name"), data.get("tool_input")
    if not isinstance(tool_input, dict):
        return HookResult(2, BAD_INPUT)
    cwd = Path(str(data.get("cwd") or files.cwd()))
    command = tool_input.get("command")
    reason = ""  # pragma: no mutate: None でも通す
    deadline = time_limit()  # 1 回の呼び出しで何を調べても、上限は合わせて 1 つ
    try:
        if tool in WRITE_TOOLS:
            reason = _judge_write(tool, tool_input, cwd, deadline)
        elif tool == "Bash" and isinstance(command, str):
            reason = _judge_command(command, cwd, environ.get("HOME"), deadline)
    except Unreadable as error:
        reason = CANNOT_JUDGE.format(reason=error)
    return HookResult(2, reason) if reason else HookResult()


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["hook"]:
        result = run_hook(sys.stdin.read(), os.environ)
        sys.stderr.write(result.stderr)
        return result.code
    if len(args) != 2 or args[0] not in STAGES:
        sys.stderr.write(USAGE)
        return 2
    return command(args[0], args[1])


if __name__ == "__main__":
    sys.exit(main())
