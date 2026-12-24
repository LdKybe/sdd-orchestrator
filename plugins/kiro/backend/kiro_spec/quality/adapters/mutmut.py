"""mutmut(Python のミューテーションテスト)を走らせ、結果を読むつなぎ(`tool: mutmut`)。

起動は `command` + `run` + 範囲のファイルに当たるミュータントの名前の型。結果は、mutmut が
結果のフォルダ(設定の `report`。書かれていなければ `mutants`。cwd からの相対)に書く
`<ファイル>.meta` の `exit_code_by_key`(ミュータントごとの試験の終了コード)と
`source_span_by_key`(元のファイルの行)を読む。mutmut は見逃しがあっても終了コード 0 で終わるので、
終了コードは合否に使わない。ミュータントの名前(番号)はソースを直すと振り直されるので、
ファイルと行で返す。

結果のフォルダは、走らせる前に削除する(結果のファイルだけを削除すると、mutmut は作り直さない)。
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import ClassVar

from kiro_spec import files as file_io
from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import (
    Launch,
    Marker,
    Mutant,
    MutantStatus,
    Unreadable,
)
from kiro_spec.quality.functions import FunctionUnit

DEFAULT_DIR = "mutants"
# ミュータントの名前の末尾の番号(`<モジュール>.<鍵>__mutmut_<番号>`)
_NUMBER = re.compile(r"__mutmut_\d+$")
# mutmut が結果のフォルダの直下に書くファイル。これがあるフォルダだけを、mutmut の物として削除する
STATS = "mutmut-stats.json"
# mutmut の、ミュータントごとの試験の終了コード(mutmut 3.10 の表)。
# 表に無い値(どちらとも言えない、など)は、気づいたと言えないので、生き残ったとして数える
_STATUS: dict[int, MutantStatus] = {
    1: "killed",
    3: "killed",  # pytest の内部の誤り
    37: "killed",  # 型検査が気づいた
    -11: "killed",  # プロセスが落ちた
    -9: "killed",
    0: "survived",
    5: "no_coverage",  # どの試験も通らない
    33: "no_coverage",
    34: "ignored",  # 飛ばした
    36: "timeout",
    24: "timeout",
    -24: "timeout",
    152: "timeout",
    255: "timeout",
}


class Mutmut:
    markers: ClassVar[Sequence[Marker]] = (
        Marker("mutation", "pragma: no mutate", re.compile(r"pragma[:\s]\s*no\s*mutate", re.I)),
    )

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(self, launch: Launch, files: Sequence[str]) -> list[Mutant] | Unreadable:
        folder = _cleared(launch)
        if isinstance(folder, Unreadable):
            return folder
        local = {path: base.cwd_path(launch, path) for path in files}
        command = ["run", *(pattern for name in local.values() for pattern in _patterns(name))]
        done = base.run(launch, command)
        if isinstance(done, Unreadable):
            return done
        mutants: list[Mutant] = []
        for path, name in local.items():
            found = _read(folder / f"{name}.meta", path)
            if found is None:
                what = f"mutmut の結果 {folder / name}.meta を読み込めません"
                return base.failed([*launch.tool["command"], *command], done, what)
            mutants.extend(found)
        return mutants

    def run_units(self, launch: Launch, units: Sequence[FunctionUnit]) -> list[Mutant] | Unreadable:
        """範囲の単位だけを、関数の名前の型(`<モジュール>.<鍵>__mutmut_*`)で 1 度走らせる。

        結果は、走らせた単位のファイルの `.meta` の全部の書き換え。範囲の単位に当たる物には
        その単位を付け、終了コードが null(走らなかった)の物は pending にする。
        """
        folder = _cleared(launch)
        if isinstance(folder, Unreadable):
            return folder
        names: dict[str, str] = {}  # mutmut の名前 → 単位
        for unit in units:
            for module in _modules(base.cwd_path(launch, unit["file"])):
                names[f"{module}.{unit['key']}"] = base.unit_ref(unit)
        command = ["run", *(f"{name}__mutmut_*" for name in names)]
        done = base.run(launch, command)
        if isinstance(done, Unreadable):
            return done
        mutants: list[Mutant] = []
        for path in dict.fromkeys(unit["file"] for unit in units):
            meta = folder / f"{base.cwd_path(launch, path)}.meta"
            found = _read_scoped(meta, path, names)
            if found is None:
                what = f"mutmut の結果 {meta} を読み込めません"
                return base.failed([*launch.tool["command"], *command], done, what)
            mutants.extend(found)
        return mutants


def _cleared(launch: Launch) -> Path | Unreadable:
    """結果のフォルダを、mutmut の物と分かるときだけ削除する(走らなかったときに、古い結果を
    読んで合格にしない)。"""
    folder = launch.report(DEFAULT_DIR)
    if file_io.exists(folder) and not file_io.is_file(folder / STATS):
        return Unreadable(
            f"mutmut の結果のフォルダ {folder} は、mutmut が作ったフォルダではないので"
            "削除しません。設定の report を確認してください。"
        )
    file_io.remove_tree(folder, ignore_errors=True)
    return folder


def _modules(path: str) -> list[str]:
    """ファイルのモジュールの名前(mutmut の書き方)。パッケージの __init__.py は 2 つの形。"""
    module, *package = _patterns(path)
    names = [module.removesuffix(".*")]
    if package:  # パッケージの __init__.py。名前に __init__ が入らない形(`pkg.x_*` の頭)も
        names.append(package[0].removesuffix(".x_*"))
    return names


def _read_scoped(meta: Path, path: str, names: dict[str, str]) -> list[Mutant] | None:
    """範囲で走らせた 1 つのファイルの結果。終了コード null は pending。読めなければ None。"""
    try:
        data = json.loads(base.read_text(meta))
        codes: dict[str, int | None] = data["exit_code_by_key"]
        spans: dict[str, list[int]] = data["source_span_by_key"]
        found: list[Mutant] = []
        for key, code in codes.items():
            owner = _NUMBER.sub("", key)
            found.append(
                {
                    "file": path,
                    "start": spans[key][0],
                    "status": "pending" if code is None else _STATUS.get(int(code), "survived"),
                    "description": key.rpartition(".")[2],
                    "unit": names.get(owner),
                }
            )
        return found
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def _patterns(path: str) -> list[str]:
    """ファイルに当たるミュータントの名前の型(`pkg/mod.py` → `pkg.mod.*`)。"""
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[:1] == ["src"]:  # mutmut は、名前の頭の `src.` を落とす
        parts = parts[1:]
    module = ".".join(parts)
    if parts[-1:] != ["__init__"]:
        return [module + ".*"]
    # パッケージの __init__.py。名前に __init__ が入る形と入らない形の両方に当てる。
    # 入らない形は、下のモジュールに当たらないよう、関数(x_)とメソッド(xǁ)の頭までを書く
    package = ".".join(parts[:-1])
    return [module + ".*", package + ".x_*", package + ".xǁ*"]


def _read(meta: Path, path: str) -> list[Mutant] | None:
    """1 つのファイルの結果。読めない、または走っていないミュータントがあれば None。

    ミュータントを 1 つも作れないファイル(関数の無いファイルなど)は、空の並び。
    """
    try:
        data = json.loads(base.read_text(meta))
        codes: dict[str, int | None] = data["exit_code_by_key"]
        spans: dict[str, list[int]] = data["source_span_by_key"]
        return [
            {
                "file": path,
                "start": spans[key][0],
                "status": _STATUS.get(int(str(code)), "survived"),
                "description": key.rpartition(".")[2],
            }
            for key, code in codes.items()
        ]
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None
