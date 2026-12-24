"""合否の判定。設定・検証の種類・対象ごとのはかった結果から、不合格の理由と合否を返す純粋な関数。

Lean のモデル QualityGate と同じ入力で同じ結果を返す(理由と変更は、並びの順も同じ)。
入出力のほかに何も読まず、何も書かない。
"""

from collections.abc import Sequence

from kiro_spec.quality.model import (
    Change,
    Exclusion,
    Facts,
    Phase,
    Reason,
    Rules,
    Scope,
    Settings,
    TargetVerdict,
    Verdict,
)


def judge_all(settings: Settings, phase: Phase, targets: Sequence[Facts]) -> Verdict:
    """全部の対象の判定。どの対象にも理由が無いときだけ合格。"""
    verdicts = [_judge(settings, phase, facts) for facts in targets]
    return {"passed": all(not v["reasons"] for v in verdicts), "targets": verdicts}


def loosened(old: Settings, new: Settings) -> list[Change]:
    """前の設定から今の設定へ、基準を緩めた変更。前の設定で決まりが無効なら何も挙げない。"""
    if not old["rules"]["loosened_settings"]:
        return []
    noted: list[tuple[bool, Change]] = [
        (_weaker(old["coverage"]["task"], new["coverage"]["task"]), "coverage.task"),
        (_weaker(old["coverage"]["final"], new["coverage"]["final"]), "coverage.final"),
        (_weaker(old["mutation"]["task"], new["mutation"]["task"]), "mutation.task"),
        (_weaker(old["mutation"]["final"], new["mutation"]["final"]), "mutation.final"),
        (new["coverage"]["threshold"] < old["coverage"]["threshold"], "coverage.threshold"),
        (_raised(old, new, "complexity"), "function_size.complexity"),
        (_raised(old, new, "statements"), "function_size.statements"),
        (_raised(old, new, "arguments"), "function_size.arguments"),
        (_raised(old, new, "nesting"), "function_size.nesting"),
        (_disabled(old, new, "exclusion_reason"), "rules.exclusion_reason"),
        (_disabled(old, new, "lint_suppression"), "rules.lint_suppression"),
        (_disabled(old, new, "loosened_settings"), "rules.loosened_settings"),
        (_disabled(old, new, "function_size_tool"), "rules.function_size_tool"),
    ]
    return [change for holds, change in noted if holds]


def _judge(settings: Settings, phase: Phase, facts: Facts) -> TargetVerdict:
    """1 つの対象の判定。理由の順: カバレッジ、ミューテーション、関数の大きさ、除外コメント。"""
    reasons = [
        *_coverage_reasons(settings, phase, facts),
        *_mutation_reasons(settings, phase, facts),
        *_size_reasons(settings, facts),
        *_exclusion_reasons(settings, facts),
    ]
    rules = settings["rules"]
    listed = [e for e in facts["exclusions"] if e["is_new"] and _counted(rules, e)]
    return {"reasons": reasons, "listed": listed}


def _coverage_reasons(settings: Settings, phase: Phase, facts: Facts) -> list[Reason]:
    coverage = settings["coverage"]
    if coverage["task"] == "none" and coverage["final"] == "none":
        return []
    if not facts["cov_tool"]:
        return ["coverage_tool_missing"]
    if coverage[phase] == "none":
        return []
    if facts["cov_unreadable"]:
        return ["coverage_unreadable"]
    # 割り算をしない(丸めで基準に届いたように見せない)
    if facts["covered"] * 100 < coverage["threshold"] * facts["total"]:
        return ["coverage_below"]
    return []


def _mutation_reasons(settings: Settings, phase: Phase, facts: Facts) -> list[Reason]:
    mutation = settings["mutation"]
    if mutation["task"] == "none" and mutation["final"] == "none":
        return []
    if not facts["mut_tool"]:
        return ["mutation_tool_missing"]
    if mutation[phase] == "none":
        return []
    if facts["mut_unreadable"]:
        return ["mutation_unreadable"]
    if facts["survivors"] > 0:
        return ["survivors"]
    return []


def _size_reasons(settings: Settings, facts: Facts) -> list[Reason]:
    if not facts["size_tool"]:
        return ["size_tool_missing"] if settings["rules"]["function_size_tool"] else []
    if facts["size_unreadable"]:
        return ["size_unreadable"]
    if any(fn["changed"] and fn["over"] > 0 for fn in facts["fns"]):
        return ["function_too_large"]
    return []


def _exclusion_reasons(settings: Settings, facts: Facts) -> list[Reason]:
    rules = settings["rules"]
    if not rules["exclusion_reason"]:
        return []
    unexplained = (
        e["is_new"] and not e["has_reason"] and _counted(rules, e) for e in facts["exclusions"]
    )
    return ["exclusion_without_reason"] if any(unexplained) else []


def _counted(rules: Rules, exclusion: Exclusion) -> bool:
    """除外コメントとして数えるか。検査を止めるコメントは、決まりが有効なときだけ数える。"""
    return rules["lint_suppression"] if exclusion["kind"] == "lint" else True


def _weaker(old: Scope, new: Scope) -> bool:
    """範囲が弱くなったか(全体 → 差分 → なし)。"""
    return (old, new) in {("all", "diff"), ("all", "none"), ("diff", "none")}


def _raised(old: Settings, new: Settings, key: str) -> bool:
    return old["function_size"][key] < new["function_size"][key]  # type: ignore[literal-required]


def _disabled(old: Settings, new: Settings, key: str) -> bool:
    return old["rules"][key] and not new["rules"][key]  # type: ignore[literal-required]
