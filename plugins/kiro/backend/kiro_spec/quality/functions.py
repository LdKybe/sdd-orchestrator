"""単位の表: 変えたファイルの関数(範囲を決める単位)の場所・名前・道具の鍵。

範囲が「差分」のミューテーションテストで、範囲の規則(scope)に渡す表を、言語ごとに作る。
Python は標準の ast で、mutmut が入口を作る単位(最上位の関数と、最上位のクラスの直下のメソッド)を
単位にする。入れ子の関数とラムダは外側の単位に入る。関数の外の行は単位にしない
(mutmut は書き換えない)。TypeScript は oxlint が報告する関数の範囲のうちいちばん外側の関数と、
関数の外の続いた変えた行を単位にする(StrykerJS は関数の外も書き換える)。
"""

import ast
from collections.abc import Callable, Mapping, Sequence
from typing import TypedDict

from kiro_spec.quality.adapters.base import FunctionSpan, Unreadable
from kiro_spec.quality.diff import depth


class FunctionUnit(TypedDict):
    file: str  # リポジトリの最上位からの相対
    name: str  # 結果に出す名前(関数、クラス.メソッド)
    key: str  # 道具に渡す鍵(mutmut はモジュールの後ろの名前 `x_関数`・`xǁクラスǁメソッド`)
    start: int
    end: int
    indent: int  # 始まりの行の字下げの深さ
    reach: int  # 終わりの行のあとに続く、空の行と深い行の最後(範囲の規則が使う)


MODULE = "(module)"  # 関数の外の行の単位の名前


def python_units(
    files: Sequence[str], read: Callable[[str], str]
) -> list[FunctionUnit] | Unreadable:
    """Python のファイルの単位の表。構文木が読めなければ Unreadable。"""
    units: list[FunctionUnit] = []
    for path in files:
        text = read(path)
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError) as error:
            return Unreadable(f"{path} の構文木を読めません({type(error).__name__})。")
        rows = text.split("\n")
        for node, owner in _defined(tree):
            name = node.name if owner is None else f"{owner}.{node.name}"
            key = f"x_{node.name}" if owner is None else f"xǁ{owner}ǁ{node.name}"
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            units.append(_unit((path, name, key), start, node.end_lineno or start, rows))
    return units


def typescript_units(
    spans: Sequence[FunctionSpan],
    files: Sequence[str],
    read: Callable[[str], str],
    added: Mapping[str, set[int]],
) -> list[FunctionUnit] | Unreadable:
    """TypeScript のファイルの単位の表。spans は関数の範囲(oxlint の複雑度 0 の結果)。

    いちばん外側の関数を単位にし(入れ子の関数は外側に入る)、関数の外の変えた行は、ファイルごとに
    続いた行をまとめて 1 つの単位にする。鍵は StrykerJS の `--mutate` に渡す行の範囲
    `ファイル:開始-終わり`(ファイルはリポジトリの最上位からの相対)。oxlint は作業ツリーを読むので、
    関数の範囲がコミットの中身(read)の行に収まらなければ Unreadable。
    """
    units: list[FunctionUnit] = []
    for path in files:
        mine = [span for span in spans if span["file"] == path]
        outer = [span for span in mine if not any(_inside(span, other) for other in mine)]
        found = [(span["start"], span["end"], span["name"]) for span in outer]
        rows = read(path).split("\n")
        if any(end > len(rows) for _, end, _ in found):
            return Unreadable(
                f"{path} の関数の範囲が、コミットの中身と合いません(コミットしていない変更)。"
            )
        outside = sorted(
            line
            for line in added.get(path, set())
            if not any(start <= line <= end for start, end, _ in found)
        )
        found += [(start, end, MODULE) for start, end in _runs(outside)]
        units += [
            _unit((path, name, f"{path}:{start}-{end}"), start, end, rows)
            for start, end, name in sorted(found)  # ファイルの中は行の順
        ]
    return units


def _unit(named: tuple[str, str, str], start: int, end: int, rows: Sequence[str]) -> FunctionUnit:
    """単位の 1 つ。named は (ファイル, 名前, 鍵)、rows はファイルの全部の行。"""
    path, name, key = named
    indent = depth(rows[start - 1])
    return {
        "file": path,
        "name": name,
        "key": key,
        "start": start,
        "end": end,
        "indent": indent,
        "reach": _reach(rows, end, indent),
    }


def _reach(rows: Sequence[str], end: int, indent: int) -> int:
    """終わりの行 end のあとに、空の行か、indent より深く字下げした行が続く間の、最後の行の番号。"""
    for line, row in enumerate(rows[end:], start=end):  # row は line の次の行
        if row.strip() and depth(row) <= indent:
            return line
    return len(rows)


def _inside(span: FunctionSpan, other: FunctionSpan) -> bool:
    """span が other の中に入る(同じ範囲の物は入らない)。"""
    same = (span["start"], span["end"]) == (other["start"], other["end"])
    return not same and other["start"] <= span["start"] and span["end"] <= other["end"]


def _runs(lines: Sequence[int]) -> list[tuple[int, int]]:
    """並んだ行の番号を、続いた行のまとまり (始まり, 終わり) にする。"""
    runs: list[tuple[int, int]] = []
    for line in lines:
        if runs and runs[-1][1] == line - 1:
            runs[-1] = (runs[-1][0], line)
        else:
            runs.append((line, line))
    return runs


Function = ast.FunctionDef | ast.AsyncFunctionDef


def _defined(tree: ast.Module) -> list[tuple[Function, str | None]]:
    """最上位の関数(持ち主 None)と、最上位のクラスの直下のメソッド(持ち主はクラスの名前)。"""
    found: list[tuple[Function, str | None]] = []
    for node in tree.body:
        if isinstance(node, Function):
            found.append((node, None))
        elif isinstance(node, ast.ClassDef):
            found += [(item, node.name) for item in node.body if isinstance(item, Function)]
    return found
