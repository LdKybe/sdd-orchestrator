"""StrykerJS(JavaScript・TypeScript のミューテーションテスト)のつなぎ(`tool: stryker`)。

起動は `command` + `--mutate <ファイル,…>` + `--reporters json`(範囲が「差分」のときは、ファイルの
代わりに範囲の単位の行の範囲 `<ファイル>:<開始>-<終わり>` を並べる)。結果は、JSON の報告
(設定の `report`。書かれていなければ `reports/mutation/mutation.json`。cwd からの相対)の
`files[].mutants[]` の `status` と `location` を読む。StrykerJS は、ミュータントが 0 個でも
終了コード 0 で終わるので、道具の閾値と終了コードは合否に使わない。

StrykerJS は、書き換えを 1 つも作らなかったファイル(型だけのファイルなど)を報告に載せない。
範囲の単位のファイルが報告に無いときは、標準出力の info の 2 行(見つけたファイルの数と、作った
書き換えの数)が、渡したファイルの数と報告の書き換えの数に合うときだけ、書き換え 0 個として扱う。
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar

from kiro_spec import files as file_io
from kiro_spec.quality.adapters import base
from kiro_spec.quality.adapters.base import (
    Launch,
    Marker,
    Mutant,
    MutantStatus,
    Unreadable,
    unit_ref,
)
from kiro_spec.quality.functions import FunctionUnit

DEFAULT_REPORT = "reports/mutation/mutation.json"
# StrykerJS の状態。表に無い値(走っていない、など)は、気づいたと言えないので、生き残ったとして数える
_STATUS: dict[str, MutantStatus] = {
    "Killed": "killed",
    "Survived": "survived",
    "NoCoverage": "no_coverage",
    "Timeout": "timeout",
    "CompileError": "invalid",
    "RuntimeError": "invalid",
    "Ignored": "ignored",
}
# 標準出力の info のログ: 書き換えるファイルとして見つけた数と、作った書き換えの数
_FOUND = re.compile(r"Found (\d+) of \d+ file\(s\) to be mutated")
_INSTRUMENTED = re.compile(r"Instrumented (\d+) source file\(s\) with (\d+) mutant\(s\)")
# `Stryker disable [next-line] [ミューテータの並び | all]`。`Stryker restore` は入れない
_DISABLE = re.compile(r"Stryker\s+disable(?:\s+next-line)?(?:\s+[A-Za-z]+(?:\s*,\s*[A-Za-z]+)*)?")


class Stryker:
    markers: ClassVar[Sequence[Marker]] = (Marker("mutation", "Stryker disable", _DISABLE),)

    def available(self, launch: Launch) -> bool:
        return base.available(launch)

    def measure(self, launch: Launch, files: Sequence[str]) -> list[Mutant] | Unreadable:
        local = ",".join(base.cwd_path(launch, path) for path in files)
        found = _run(launch, local, _STATUS)
        if isinstance(found, Unreadable):
            return found
        return [mutant for mutants in found.files.values() for mutant in mutants]

    def run_units(self, launch: Launch, units: Sequence[FunctionUnit]) -> list[Mutant] | Unreadable:
        """範囲の単位を、行の範囲(`--mutate <ファイル>:<開始>-<終わり>,…`)で 1 度走らせる。

        書き換えは、行の範囲に入る単位に当てる。状態 `Pending` は pending(走らなかった)。
        範囲の単位のファイルが報告に無ければ、その単位の結果が無いので確かめられなかった。
        ただし、ログの数から、そのファイルに書き換えが 1 つも作られなかったと言えるときは、
        書き換え 0 個として扱う(`_made_none`)。
        """
        local = ",".join(
            f"{base.cwd_path(launch, unit['file'])}:{unit['start']}-{unit['end']}" for unit in units
        )
        found = _run(launch, local, {**_STATUS, "Pending": "pending"})
        if isinstance(found, Unreadable):
            return found
        files = {unit["file"] for unit in units}
        absent = sorted(files - set(found.files))
        if absent and not _made_none(found, len(files)):
            return Unreadable(
                f"範囲の単位のファイル {'、'.join(absent)} が、StrykerJS の報告に載っていません。"
            )
        mutants: list[Mutant] = []
        for path, made in found.files.items():
            mine = [unit for unit in units if unit["file"] == path]
            for mutant in made:
                inside = (
                    u for u in mine if u["start"] <= mutant["start"] <= mutant["end"] <= u["end"]
                )
                owner = next(inside, None)
                mutants.append({**mutant, "unit": unit_ref(owner) if owner else None})
        return mutants


@dataclass
class _Report:
    """StrykerJS の報告の、ファイルごとの書き換えの並び。"""

    files: dict[str, list[Mutant]]
    made: int  # 報告に載った書き換えの数(リポジトリの外のファイルの物も数える)
    output: str  # 標準出力


def _run(launch: Launch, mutate: str, states: dict[str, MutantStatus]) -> _Report | Unreadable:
    """前の報告を消してから `--mutate <mutate>` で走らせ、報告の書き換えをファイルごとに読む。"""
    report = launch.report(DEFAULT_REPORT)
    try:
        # 前の報告を消す(走らなかったときに、古い報告を読んで合格にしない)
        file_io.remove(report, missing_ok=True)
    except OSError:
        return Unreadable(f"前の報告 {report} を削除できません。")
    command = ["--mutate", mutate, "--reporters", "json"]
    done = base.run(launch, command)
    if isinstance(done, Unreadable):
        return done
    try:
        data = json.loads(base.read_text(report))
        found: dict[str, list[Mutant]] = {}
        for name, entry in data["files"].items():
            path = base.repo_path(launch, name)
            if path is None:
                continue
            found[path] = [
                {
                    "file": path,
                    "start": mutant["location"]["start"]["line"],
                    "end": mutant["location"]["end"]["line"],
                    # 表に無い状態は、気づいたと言えないので、生き残ったとして数える
                    "status": states.get(mutant["status"], "survived"),
                    "description": f"{mutant['mutatorName']}: {mutant.get('replacement', '')}",
                }
                for mutant in entry["mutants"]
            ]
        made = sum(len(entry["mutants"]) for entry in data["files"].values())
        return _Report(found, made, done.stdout)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        what = f"StrykerJS の報告 {report} を読み込めません"
        return base.failed([*launch.tool["command"], *command], done, what)


def _made_none(report: _Report, files: int) -> bool:
    """報告に無いファイルに、書き換えが 1 つも作られなかったと言えるか。

    渡したファイルが全部見つかり(`Found`・`Instrumented` のファイルの数が渡した数)、作った
    書き換えが全部報告に載っている(`Instrumented` の書き換えの数が報告の数)ときだけ真。
    ログが無い・読めないときは偽(確かめられない)。
    """
    found = _FOUND.search(report.output)
    made = _INSTRUMENTED.search(report.output)
    if found is None or made is None:
        return False
    return int(found[1]) == int(made[1]) == files and int(made[2]) == report.made
