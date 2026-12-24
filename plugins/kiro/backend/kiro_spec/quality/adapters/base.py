"""道具とのつなぎの約束。そろえた 3 つの形と、起動の助け。

つなぎは、道具を走らせ、出力を道具によらない形にそろえる。返すパスは、どれもリポジトリの
最上位からの相対。起動の失敗、時間切れ、結果のファイルが無い・読めない、は Unreadable で返し、
例外にしない。道具の終了コードは、合否に使わない。
"""

import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Literal, NotRequired, Protocol, TypedDict

from kiro_spec import files as file_io
from kiro_spec.quality.model import Kind, Limits, Tool

if TYPE_CHECKING:
    from kiro_spec.quality.functions import FunctionUnit

# pending は走らなかった(範囲で走らせたときだけ。結果が付いていない)
MutantStatus = Literal[
    "killed", "survived", "no_coverage", "timeout", "invalid", "ignored", "pending"
]
Metric = Literal["complexity", "statements", "arguments", "nesting"]
# 標準エラーの終わりの、理由に載せる行数
TAIL_LINES = 5


class FileCoverage(TypedDict):
    covered: set[int]  # 試験が通った行
    missed: set[int]  # 数えられるが、通っていない行


class Mutant(TypedDict):
    file: str
    start: int  # 行(始まり)
    # 行(終わり)。StrykerJS の書き換えを単位に当てるときだけ使う(mutmut の結果は単位の名前で当てる)
    end: NotRequired[int]
    status: MutantStatus
    description: str  # 壊し方(道具の言葉のまま)
    unit: NotRequired[str | None]  # 属する単位(範囲で走らせたとき。単位の `ファイル::鍵`)


class FunctionSpan(TypedDict):
    file: str
    name: str
    start: int
    end: int


class SizeViolation(TypedDict):
    file: str
    line: int
    metric: Metric
    value: int
    limit: int


class SizeReport(TypedDict):
    functions: list[FunctionSpan]
    violations: list[SizeViolation]


@dataclass(frozen=True)
class Unreadable:
    """道具の結果から確かめられなかった理由。"""

    detail: str


@dataclass(frozen=True)
class Launch:
    """対象の 1 つの計測の設定と、プロジェクトの最上位のパス。"""

    root: Path
    tool: Tool

    @property
    def cwd(self) -> Path:
        return self.root / self.tool["cwd"]

    def report(self, default: str) -> Path:
        """結果のファイル(または道具の作るフォルダ)の場所。cwd からの相対。"""
        return self.cwd / (self.tool["report"] or default)


@dataclass(frozen=True)
class Marker:
    """道具の除外の書き方(コメントの中)の 1 つ。

    pattern は、除外の書き方とその引数に合う。名前つきの組 `codes` があれば、止める規則の並びで、
    `only` のどれかを含む(または規則の名前が無い)ときだけ、除外コメントとして数える。
    """

    kind: Kind
    name: str  # 結果に載せる書き方
    pattern: re.Pattern[str]
    only: frozenset[str] = frozenset()


class CoverageAdapter(Protocol):
    markers: ClassVar[Sequence[Marker]]

    def available(self, launch: Launch) -> bool: ...
    def measure(self, launch: Launch) -> dict[str, FileCoverage] | Unreadable: ...


class MutationAdapter(Protocol):
    markers: ClassVar[Sequence[Marker]]

    def available(self, launch: Launch) -> bool: ...
    def measure(self, launch: Launch, files: Sequence[str]) -> list[Mutant] | Unreadable: ...


class ScopedMutationAdapter(MutationAdapter, Protocol):
    """範囲(関数の単位)で走らせられるつなぎ。範囲が「差分」のときは、これを持つつなぎだけを使う。"""

    def run_units(
        self, launch: Launch, units: Sequence["FunctionUnit"]
    ) -> list[Mutant] | Unreadable:
        """走らせた単位のファイルの書き換え。走らなかった物は status "pending"。"""
        ...


def unit_ref(unit: "FunctionUnit") -> str:
    """単位を、書き換えの `unit` で指す文字列(ファイルと鍵)。"""
    return f"{unit['file']}::{unit['key']}"


class SizeAdapter(Protocol):
    markers: ClassVar[Sequence[Marker]]

    def available(self, launch: Launch) -> bool: ...
    def measure(
        self, launch: Launch, files: Sequence[str], limits: Limits
    ) -> SizeReport | Unreadable: ...


# 出力は UTF-8 の文字列で受ける。読めないバイトは、置き換えて進む。終了コードは、呼んだ側が見る
_CAPTURE = {"capture_output": True, "encoding": "utf-8", "errors": "replace", "check": False}


def read_text(path: Path) -> str:
    """道具の書いたファイルや対象のファイルを、UTF-8 で読む。"""
    return file_io.read_text(path)


def run(launch: Launch, args: Sequence[str]) -> subprocess.CompletedProcess[str] | Unreadable:
    """設定の `command` に引数を続けて、シェルを通さずに起動する。"""
    return spawn_tool(launch, [*launch.tool["command"], *args])


def available(launch: Launch) -> bool:
    """道具が入っているか。`probe`(無ければ `command` に `--version`)が終了コード 0 で終わるか。"""
    command = launch.tool["probe"] or [*launch.tool["command"], "--version"]
    done = spawn_tool(launch, command)
    return not isinstance(done, Unreadable) and done.returncode == 0


def spawn_tool(
    launch: Launch, command: Sequence[str]
) -> subprocess.CompletedProcess[str] | Unreadable:
    """道具を起動するつなぎ目(試験は偽物に替える)。時間切れと起動できないときは Unreadable。"""
    shown = " ".join(command)
    try:
        return subprocess.run(
            list(command),
            cwd=launch.cwd,
            env={**os.environ, **launch.tool["env"]},
            timeout=launch.tool["timeout_seconds"],
            **_CAPTURE,
        )
    except subprocess.TimeoutExpired:
        seconds = launch.tool["timeout_seconds"]
        return Unreadable(f"`{shown}` が {seconds} 秒で終わりませんでした(時間切れ)。")
    except OSError as error:
        return Unreadable(f"`{shown}` を起動できません({type(error).__name__})。")


def failed(command: Sequence[str], done: subprocess.CompletedProcess[str], what: str) -> Unreadable:
    """道具が結果を残さなかったときの理由(起動したコマンド、終了コード、標準エラーの終わり)。"""
    tail = "\n".join((done.stderr or done.stdout).strip().splitlines()[-TAIL_LINES:])
    shown = " ".join(command)
    return Unreadable(f"{what}(`{shown}`、終了コード {done.returncode})。\n{tail}".strip())


def repo_path(launch: Launch, path: str) -> str | None:
    """道具の出力のパス(絶対、または cwd からの相対)を、リポジトリの最上位からの相対にする。

    リポジトリの外を指すパスは None。
    """
    root = file_io.resolve(launch.root)
    absolute = Path(os.path.normpath(file_io.resolve(launch.cwd) / path))
    if not absolute.is_relative_to(root):
        return None
    return absolute.relative_to(root).as_posix()


def cwd_path(launch: Launch, path: str) -> str:
    """リポジトリの最上位からの相対のパスを、道具に渡す形(cwd からの相対)にする。"""
    return os.path.relpath(launch.root / path, launch.cwd)


def fresh_report(launch: Launch, default: str) -> str | Unreadable:
    """前の報告を消してから `command` を走らせ、書かれた報告の中身を返す。

    前の報告を消すのは、道具が報告を書かずに終わったときに、古い報告を読んで合格にしないため。
    道具の終了コードは見ない(試験が落ちても、報告が書かれていれば読む)。
    """
    report = launch.report(default)
    try:
        file_io.remove(report, missing_ok=True)
    except OSError:
        return Unreadable(f"前の報告 {report} を削除できません。")
    done = run(launch, [])
    if isinstance(done, Unreadable):
        return done
    try:
        return read_text(report)
    except (OSError, UnicodeDecodeError):
        return failed(launch.tool["command"], done, f"報告 {report} がありません")
