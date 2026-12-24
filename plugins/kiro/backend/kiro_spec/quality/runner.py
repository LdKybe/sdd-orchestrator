"""1 回の確かめを進める。対象ごと・計測ごとに、はかった結果を作り、判定に渡して、結果にまとめる。

返す物は、結果の JSON にそのまま載る形(result は、これを JSON と要約にするだけで、数え直さない)。
設定に問題があるときは、道具を走らせず、理由 settings_invalid を付けて返す。
"""

import json
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache, cached_property, partial
from typing import Literal, TypedDict

from kiro_spec.quality import adapters, diff, exclusions, functions, gate, scope, settings
from kiro_spec.quality.adapters.base import (
    FileCoverage,
    FunctionSpan,
    Launch,
    Marker,
    Mutant,
    ScopedMutationAdapter,
    SizeReport,
    SizeViolation,
    Unreadable,
    unit_ref,
)
from kiro_spec.quality.functions import FunctionUnit
from kiro_spec.quality.model import (
    RELATIVE,
    SETTINGS_INVALID,
    Cut,
    Facts,
    Loaded,
    MutantResult,
    Phase,
    Scope,
    ScopedMutant,
    Settings,
    Target,
    Tool,
    Unit,
)

# 対象が 0 個のときに作る、道具が 3 つとも無い対象の名前
NO_TARGET = "(none)"
Section = dict[str, object]
# 範囲の設定がある計測
Gauge = Literal["coverage", "mutation"]
# 見逃しに数える状態と、気づいたに数える状態(時間切れは「気づいた」)
MISSED = ("survived", "no_coverage")
CAUGHT = ("killed", "timeout")
# 道具の状態を、範囲の規則の結果に分ける(pending は走らなかった)
RESULTS: dict[str, MutantResult] = {
    "killed": "caught",
    "timeout": "caught",
    "survived": "missed",
    "no_coverage": "missed",
    "invalid": "other",
    "ignored": "other",
    "pending": None,
}
# 結果の欄 range に載せる、範囲の単位のキー
RANGE_KEYS = ("file", "name", "start", "end")
# 結果に載せる、除外コメントのキー
EXCLUSION_KEYS = ("file", "line", "kind", "marker", "reason")
# 関数の範囲を取る走らせの結果を、同じ道具での大きさの計測の結果と分けて使い回す印
SPANS = "functions"
# 関数の範囲に入らない違反の、関数の名前の代わり
OUTSIDE = "(module)"


class Outcome(TypedDict):
    """1 回の確かめの結果。"""

    passed: bool
    reasons: list[str]
    settings: Settings
    settings_problems: list[str]
    targets: list[Section]
    loosened: list[Section]


@dataclass(frozen=True)
class _Run:
    """1 回の確かめの間、変わらない物。"""

    repo: diff.Repo
    phase: Phase
    settings: Settings
    added: dict[str, set[int]]  # 差分で足した・変えた行(ファイルごと)
    tracked: list[str]  # 先のコミットの時点のファイル
    base: str  # 基準のコミット
    head: str  # 先のコミット
    # 道具が入っているかを確かめた結果と、道具を走らせた結果。
    # 同じ起動(フォルダ・コマンド・環境変数など)は、1 度だけ行う
    probed: dict[str, bool] = field(default_factory=dict)
    cache: dict[object, object] = field(default_factory=dict)

    def available(self, tool: Tool, probe: Callable[[], bool]) -> bool:
        """同じ計測の設定の道具が入っているかは、1 度だけ確かめる。"""
        key = json.dumps(tool)
        if key not in self.probed:
            self.probed[key] = probe()
        return self.probed[key]

    def once[R](self, tool: Tool, files: Sequence[str], compute: Callable[[], R]) -> R:
        """同じ計測の設定での、同じファイルへの計測は、1 度だけ行い、結果を使い回す。"""
        key = (json.dumps(tool), *files)
        if key not in self.cache:
            self.cache[key] = compute()
        return self.cache[key]  # type: ignore[return-value]

    def changed(self, files: Sequence[str]) -> list[str]:
        """対象のファイルのうち、差分で足した行のある物。"""
        return [path for path in files if path in self.added]

    @cached_property
    def cuts(self) -> dict[str, list[Cut]]:
        """差分で行を消した所(ファイルごと)。ミューテーションテストの範囲だけが使う。"""
        return self.repo.cuts(self.base, self.head)

    def in_scope(self, measure: Gauge, files: Sequence[str]) -> list[str]:
        """対象のファイルのうち、計測の範囲に入る物。「差分」なら、足した行のある物
        (ミューテーションテストは、行を消しただけの物も)。"""
        if self.settings[measure][self.phase] == "all":
            return list(files)
        if measure == "mutation":
            return [path for path in files if path in self.added or path in self.cuts]
        return self.changed(files)

    def wanted(self, scope: Scope, path: str, lines: set[int]) -> set[int]:
        """行のうち、範囲に入る物(「差分」なら、足した行)。"""
        return lines if scope == "all" else lines & self.added[path]


@dataclass
class _Measured:
    """1 つの対象の、判定に渡す結果と、結果に載せる計測ごとの欄。"""

    name: str
    facts: Facts
    sections: Section


def check(repo: diff.Repo, phase: Phase, base: str, head: str) -> Outcome:
    """基準のコミット `base` から `head` までの変更を確かめる(どちらも SHA)。"""
    loaded = settings.read(repo.root)
    outcome: Outcome = {
        "passed": False,
        "reasons": [SETTINGS_INVALID],
        "settings": loaded["settings"],
        "settings_problems": loaded["problems"],
        "targets": [],
        "loosened": [],
    }
    if loaded["problems"]:
        return outcome
    added, tracked = repo.changed(base, head), repo.files(head)
    run = _Run(repo, phase, loaded["settings"], added, tracked, base, head)
    measured = [_measure(run, target) for target in loaded["targets"]] or [_measure(run, None)]
    verdict = gate.judge_all(run.settings, phase, [one.facts for one in measured])
    reasons: list[str] = []
    for index, one in enumerate(measured):
        judged = verdict["targets"][index]
        outcome["targets"].append(
            {
                "name": one.name,
                "reasons": list(judged["reasons"]),
                **one.sections,
                "exclusions": [
                    {key: entry[key] for key in EXCLUSION_KEYS}  # type: ignore[literal-required]
                    for entry in judged["listed"]
                ],
            }
        )
        reasons.extend(reason for reason in judged["reasons"] if reason not in reasons)
    outcome["reasons"] = reasons
    outcome["passed"] = verdict["passed"]
    outcome["loosened"] = _loosened(settings.parse(repo.show(base, RELATIVE)), loaded)
    return outcome


def _loosened(before: Loaded, now: Loaded) -> list[Section]:
    """基準のコミットの設定と比べた、基準を緩めた変更と、対象を狭めた変更。合否は変えない。

    基準のコミットの側の決まり(rules.loosened_settings)が無効なら、どちらも載せない。
    """
    if not before["settings"]["rules"]["loosened_settings"]:
        return []
    changes: list[Section] = []
    for key in gate.loosened(before["settings"], now["settings"]):
        block, name = key.split(".")
        old, new = before["settings"][block][name], now["settings"][block][name]  # type: ignore[literal-required]
        changes.append({"key": key, "old": old, "new": new})
    return [*changes, *({**entry} for entry in settings.narrowed(before, now))]


def _measure(run: _Run, target: Target | None) -> _Measured:
    """1 つの対象をはかる。target が None なら、道具が 3 つとも無い対象。"""
    facts: Facts = {
        "cov_tool": True,
        "mut_tool": True,
        "size_tool": False,  # 道具が見つかったら、真にする
        "cov_unreadable": False,
        "mut_unreadable": False,
        "size_unreadable": False,
        "covered": 0,
        "total": 0,
        "survivors": 0,
        "fns": [],
        "exclusions": [],
    }
    files = _files(target, run.tracked) if target else []
    sections: Section = {
        "coverage": _coverage(run, target, files, facts),
        "mutation": _mutation(run, target, files, facts),
        "function_size": _function_size(run, target, files, facts),
    }
    if target:
        # 判定には、見つけた物をそのまま渡す(判定が見るのは kind・is_new・has_reason)
        facts["exclusions"] = _exclusions(run, target, files)  # type: ignore[typeddict-item]
    return _Measured(target["name"] if target else NO_TARGET, facts, sections)


def _exclusions(run: _Run, target: Target, files: Sequence[str]) -> list[exclusions.Found]:
    """対象のファイルの足した行から、対象に設定した道具の書き方の除外コメントを見つける。"""
    tables: tuple[tuple[Tool | None, Mapping[str, object]], ...] = (
        (target["coverage"], adapters.COVERAGE),
        (target["mutation"], adapters.MUTATION),
        (target["function_size"], adapters.SIZE),
    )
    markers: list[Marker] = []
    for tool, table in tables:
        if tool is not None and tool["tool"] in table:
            markers += table[tool["tool"]].markers  # type: ignore[attr-defined]
    lines = {path: run.added[path] for path in run.changed(files)}
    return exclusions.scan(lines, lambda path: run.repo.show(run.head, path), markers)


def _files(target: Target, tracked: Sequence[str]) -> list[str]:
    """対象のファイル。root の下で、include に合い、exclude に合わない物。"""
    root = os.path.normpath(target["root"])
    prefix = "" if root == "." else root + "/"
    return [
        path
        for path in tracked
        if path.startswith(prefix)
        and _matches(target["include"], path[len(prefix) :])
        and not _matches(target["exclude"], path[len(prefix) :])
    ]


def _matches(patterns: Sequence[str], path: str) -> bool:
    return any(_pattern(pattern).fullmatch(path) for pattern in patterns)


@cache
def _pattern(glob: str) -> re.Pattern[str]:
    """パスの型を正規表現にする。`**` は 0 個以上のフォルダ、`*` と `?` は `/` を越えない。"""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", glob)
    special = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(special.get(part) or re.escape(part) for part in parts))


def _adapter[A](run: _Run, tool: Tool | None, table: Mapping[str, A]) -> tuple[A, Launch] | str:
    """計測のつなぎと起動。道具が無ければ、そう見なした理由の文。"""
    if tool is None:
        return "対象に、この計測の設定がありません。"
    launch = Launch(run.repo.root, tool)
    adapter = table.get(tool["tool"])
    if adapter is None or not run.available(tool, lambda: adapter.available(launch)):  # type: ignore[attr-defined]
        probe = " ".join(tool["probe"] or [*tool["command"], "--version"])
        return f"ツールが入っていません(`{probe}` が終了コード 0 で終わりません)。"
    return adapter, launch


def _ready[A](
    run: _Run, measure: Gauge, tool: Tool | None, table: Mapping[str, A], files: Sequence[str]
) -> tuple[A, Launch, list[str]] | Section:
    """はかる前の段。はかるなら、つなぎ・起動・範囲のファイル。はからないなら、状態(と理由)。"""
    scopes = run.settings[measure]
    if scopes["task"] == "none" and scopes["final"] == "none":
        return {"status": "unused"}
    found = _adapter(run, tool, table)
    if isinstance(found, str):
        return {"status": "tool_missing", "detail": found}
    if scopes[run.phase] == "none":
        return {"status": "skipped"}
    wanted = run.in_scope(measure, files)
    if not wanted:
        return {"status": "empty"}
    return (*found, wanted)


def _coverage(run: _Run, target: Target | None, files: Sequence[str], facts: Facts) -> Section:
    scopes = run.settings["coverage"]
    scope: Section = {"scope": scopes[run.phase]}
    blank: Section = {"covered": 0, "total": 0, "threshold": scopes["threshold"], "missed": []}
    tool = target["coverage"] if target else None
    ready = _ready(run, "coverage", tool, adapters.COVERAGE, files)
    if isinstance(ready, dict):
        facts["cov_tool"] = ready["status"] != "tool_missing"
        return {**scope, **ready, **blank}
    adapter, launch, wanted = ready
    report = run.once(launch.tool, (), lambda: adapter.measure(launch))
    absent = [path for path in wanted if not isinstance(report, Unreadable) and path not in report]
    if absent:
        report = Unreadable(
            f"範囲のファイル {'、'.join(absent)} が、カバレッジの報告に載っていません。"
        )
    if isinstance(report, Unreadable):
        facts["cov_unreadable"] = True
        return {**scope, "status": "unreadable", "detail": report.detail, **blank}
    missed = _count_coverage(run, wanted, report, facts)
    return {
        **scope,
        "status": "measured",
        **blank,
        "covered": facts["covered"],
        "total": facts["total"],
        "missed": missed,
    }


def _count_coverage(
    run: _Run, files: Sequence[str], report: Mapping[str, FileCoverage], facts: Facts
) -> list[Section]:
    """範囲のファイルの、数えられる行と通った行を数える。返すのは、通っていない行(ファイルごと)。"""
    scope = run.settings["coverage"][run.phase]
    missed: list[Section] = []
    for path in sorted(files):
        entry = report[path]
        covered = run.wanted(scope, path, entry["covered"])
        uncovered = run.wanted(scope, path, entry["missed"])
        facts["covered"] += len(covered)
        facts["total"] += len(covered) + len(uncovered)
        if uncovered:
            missed.append({"file": path, "lines": sorted(uncovered)})
    return missed


def _mutation(run: _Run, target: Target | None, files: Sequence[str], facts: Facts) -> Section:
    scopes = run.settings["mutation"]
    scope = scopes[run.phase]
    blank: Section = {"killed": 0, "survived": 0, "survivors": []}
    tool = target["mutation"] if target else None
    ready = _ready(run, "mutation", tool, adapters.MUTATION, files)
    if isinstance(ready, dict):
        facts["mut_tool"] = ready["status"] != "tool_missing"
        return {"scope": scope, **ready, **blank}
    adapter, launch, wanted = ready
    if scope == "diff":
        return _mutation_diff(run, target, (adapter, launch), wanted, facts)
    mutants = run.once(launch.tool, wanted, lambda: adapter.measure(launch, wanted))
    if not isinstance(mutants, Unreadable):
        mutants = [mutant for mutant in mutants if mutant["file"] in wanted]
        if not mutants:
            mutants = Unreadable("範囲のファイルがあるのに、結果のミュータントが 0 個でした。")
    if isinstance(mutants, Unreadable):
        facts["mut_unreadable"] = True
        return {"scope": scope, "status": "unreadable", "detail": mutants.detail, **blank}
    # 範囲が「差分」は _mutation_diff、「なし」は _ready が受け持つので、ここは「全体」
    survivors = sorted(
        (mutant for mutant in mutants if mutant["status"] in MISSED),
        key=lambda mutant: (mutant["file"], mutant["start"]),
    )
    facts["survivors"] = len(survivors)
    return {
        "scope": scope,
        "status": "measured",
        "killed": sum(mutant["status"] in CAUGHT for mutant in mutants),
        "survived": len(survivors),
        "survivors": [
            {
                "file": mutant["file"],
                "line": mutant["start"],
                "status": mutant["status"],
                "description": mutant["description"],
            }
            for mutant in survivors
        ],
    }


def _mutation_diff(
    run: _Run, target: Target, found_tool: tuple[object, Launch], files: Sequence[str], facts: Facts
) -> Section:
    """範囲が「差分」のミューテーションテスト。変えたファイル files の単位の表から範囲を選び、
    範囲だけを走らせて数える。"""
    blank: Section = {"scope": "diff", "killed": 0, "survived": 0, "survivors": []}
    found = _ranged(run, target, found_tool, files)
    if isinstance(found, Unreadable):
        facts["mut_unreadable"] = True
        return {**blank, "status": "unreadable", "detail": found.detail}
    table, range_, mutants = found
    by_ref = {unit_ref(unit): index for index, unit in enumerate(table)}
    # 単位の付かない書き換え(範囲の単位の外)は、範囲の規則が数えないので渡さない
    placed = [
        (by_ref[mutant["unit"]], mutant) for mutant in mutants if mutant.get("unit") in by_ref
    ]
    scoped: list[ScopedMutant] = [
        {"fn": index, "result": RESULTS[mutant["status"]]} for index, mutant in placed
    ]
    counted = scope.tally(range_, scoped)
    # 状態と数は、数えた結果のまま載せる(確かめられなかったときは、どちらも 0)
    tallied = {
        **blank,
        "status": counted["tally"],
        "killed": counted["killed"],
        "survived": counted["survived"],
    }
    if counted["tally"] == "unreadable":
        facts["mut_unreadable"] = True
        detail = "範囲の書き換えのうち、道具の結果が付いていない(走らなかった)物があります。"
        return {**tallied, "detail": detail}
    inside = [mutant for index, mutant in placed if index in range_]
    survivors = sorted(
        (mutant for mutant in inside if mutant["status"] in MISSED),
        key=lambda mutant: (mutant["file"], mutant["start"]),
    )
    facts["survivors"] = counted["survived"]
    return {
        **tallied,
        "survivors": [_survivor(mutant) for mutant in survivors],
        "range": [{key: table[index][key] for key in RANGE_KEYS} for index in range_],
    }


def _ranged(
    run: _Run, target: Target, found_tool: tuple[object, Launch], files: Sequence[str]
) -> tuple[list[FunctionUnit], list[int], list[Mutant]] | Unreadable:
    """変えたファイルの単位の表、範囲(表の番号)、範囲を 1 回走らせた書き換え。

    範囲が空なら、道具を起動しない(範囲を渡さずに起動すると、道具は全部のファイルを試す)。
    """
    # つなぎ(adapters.MUTATION の mutmut と stryker)は、どれも範囲で走らせられる
    adapter: ScopedMutationAdapter = found_tool[0]  # type: ignore[assignment]
    launch = found_tool[1]
    if launch.tool["tool"] == "stryker":
        table = _typescript_table(run, target, files)
    else:
        python = [path for path in files if path.endswith(".py")]
        table = functions.python_units(python, partial(run.repo.show, run.head))
    if isinstance(table, Unreadable):
        return table
    range_ = _select(run, table)
    if not range_:
        return table, [], []
    units = [table[index] for index in range_]
    keys = [unit_ref(unit) for unit in units]
    ran = run.once(launch.tool, keys, lambda: adapter.run_units(launch, units))
    return ran if isinstance(ran, Unreadable) else (table, range_, ran)


def _select(run: _Run, table: Sequence[FunctionUnit]) -> list[int]:
    """範囲の規則を、変えたファイルごとに当てて、範囲(表の番号)を合わせる。"""
    chosen: list[int] = []
    for path in dict.fromkeys(unit["file"] for unit in table):
        units: list[Unit] = [
            {
                "id": index,
                "start": unit["start"],
                "end": unit["end"],
                "indent": unit["indent"],
                "reach": unit["reach"],
            }
            for index, unit in enumerate(table)
            if unit["file"] == path
        ]
        chosen += scope.select(units, run.added.get(path, set()), run.cuts.get(path, []))
    return chosen


def _typescript_table(
    run: _Run, target: Target, files: Sequence[str]
) -> list[FunctionUnit] | Unreadable:
    """files の TypeScript の単位の表。関数の範囲は、対象の関数の大きさの道具(oxlint)を複雑度の
    上限 0 で走らせて取る。"""
    tool = target["function_size"]
    if tool is None or tool["tool"] != "oxlint":
        return Unreadable(
            "TypeScript の範囲を関数の単位で決めるには、対象に関数の大きさの設定"
            "(oxlint)が要ります。"
        )
    adapter = adapters.SIZE["oxlint"]
    launch = Launch(run.repo.root, tool)
    spans = run.once(tool, (SPANS, *files), lambda: adapter.functions(launch, files))  # type: ignore[attr-defined]
    if isinstance(spans, Unreadable):
        return spans
    read = partial(run.repo.show, run.head)
    return functions.typescript_units(spans, files, read, run.added)


def _survivor(mutant: Mutant) -> Section:
    return {
        "file": mutant["file"],
        "line": mutant["start"],
        "status": mutant["status"],
        "description": mutant["description"],
    }


def _function_size(run: _Run, target: Target | None, files: Sequence[str], facts: Facts) -> Section:
    """関数の大きさ。検証の種類や範囲の設定によらず、差分で足した行のあるファイルをいつも見る。"""
    found = _adapter(run, target["function_size"] if target else None, adapters.SIZE)
    if isinstance(found, str):
        return {"status": "tool_missing", "detail": found, "violations": []}
    facts["size_tool"] = True
    changed = run.changed(files)
    if not changed:
        return {"status": "empty", "violations": []}
    adapter, launch = found
    limits = run.settings["function_size"]
    report = run.once(launch.tool, changed, lambda: adapter.measure(launch, changed, limits))
    if isinstance(report, Unreadable):
        facts["size_unreadable"] = True
        return {"status": "unreadable", "detail": report.detail, "violations": []}
    violations: list[Section] = []
    for function, found_in in _by_function(report).items():
        changed_lines = run.added[function.file]
        touched = any(function.start <= line <= function.end for line in changed_lines)
        facts["fns"].append(
            {
                "changed": touched,
                "over": len({violation["metric"] for violation in found_in}),
            }
        )
        if touched:
            violations += [{**violation, "function": function.name} for violation in found_in]
    violations.sort(key=lambda one: (one["file"], one["line"], one["metric"]))
    return {"status": "measured", "violations": violations}


@dataclass(frozen=True)
class _Function:
    file: str
    name: str
    start: int
    end: int


def _by_function(report: SizeReport) -> dict[_Function, list[SizeViolation]]:
    """違反を、それを含むいちばん内側の関数にまとめる。"""
    grouped: dict[_Function, list[SizeViolation]] = {}
    for violation in report["violations"]:
        around = [
            span
            for span in report["functions"]
            if span["file"] == violation["file"]
            and span["start"] <= violation["line"] <= span["end"]
        ]
        # 関数の範囲に入らない違反は、その行だけの範囲として扱う(落とさない)
        line = violation["line"]
        outside: FunctionSpan = {
            "file": violation["file"],
            "name": OUTSIDE,
            "start": line,
            "end": line,
        }
        inner = min(around or [outside], key=lambda span: span["end"] - span["start"])
        grouped.setdefault(_Function(**inner), []).append(violation)
    return grouped
