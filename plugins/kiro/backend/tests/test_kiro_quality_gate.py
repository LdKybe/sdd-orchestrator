"""品質の確かめの判定の試験。

quality-gate の要件 2.6、4.1、5.1、6.1、6.2、7.2、7.3、7.5〜7.7、8.1〜8.3。

コマンドの入口 `kiro_spec.quality.cli.main` を通す。はかった結果(判定のモデルの入力の形)から、
それを出す変更と偽の道具を作り(quality_project.judged_project)、結果の JSON の理由と除外コメントの
一覧を読む。10 の理由の 1 つずつについて、出る入力と出ない入力(境目の値)を確かめる。
基準を緩めた変更は、基準のコミットと先のコミットの設定のファイルを変えて確かめる。
Lean のモデルとの突き合わせは test_kiro_quality_lean.py。
"""

from __future__ import annotations

import copy
from typing import Any

import pytest
from quality_project import Project, judged, judged_project

DEFAULT_SETTINGS: dict[str, Any] = {
    "coverage": {"task": "diff", "final": "all", "threshold": 90},
    "mutation": {"task": "diff", "final": "diff"},
    "function_size": {"complexity": 10, "statements": 50, "arguments": 5, "nesting": 5},
    "rules": {
        "exclusion_reason": True,
        "lint_suppression": True,
        "loosened_settings": True,
        "function_size_tool": True,
    },
}
SCOPES = ("all", "diff", "none")
PHASES = ("task", "final")


def settings(**changes: Any) -> Any:
    """既定の設定に、`塊__キー=値` の形で書いた変更を当てた物。"""
    result = copy.deepcopy(DEFAULT_SETTINGS)
    for name, value in changes.items():
        block, key = name.split("__")
        result[block][key] = value
    return result


def facts(**changes: Any) -> Any:
    """どの理由も出ない結果(道具が全部あり、はかった物が無い)に、変更を当てた物。"""
    result: dict[str, Any] = {
        "cov_tool": True,
        "mut_tool": True,
        "size_tool": True,
        "cov_unreadable": False,
        "mut_unreadable": False,
        "size_unreadable": False,
        "covered": 0,
        "total": 0,
        "survivors": 0,
        "fns": [],
        "exclusions": [],
    }
    result.update(changes)
    return result


def exclusion(kind: str = "coverage", is_new: bool = True, has_reason: bool = False) -> Any:
    return {"kind": kind, "is_new": is_new, "has_reason": has_reason}


@pytest.fixture
def project(mem_dir, monkeypatch) -> Project:
    return Project(mem_dir, monkeypatch)


def judge_all(project: Project, s: Any, phase: str, targets: list[Any]) -> Any:
    """はかった結果を出す変更を作って入口で確かめ、判定の形(合否、対象ごとの理由と一覧)を返す。"""
    return judged(project, phase, judged_project(project, s, targets))


def reasons(project: Project, s: Any, phase: str, f: Any) -> list[str]:
    verdict = judge_all(project, s, phase, [f])
    assert verdict["passed"] is (verdict["targets"][0]["reasons"] == [])
    return verdict["targets"][0]["reasons"]


def loosened(project: Project, old: Any, new: Any) -> list[str]:
    """基準のコミットの設定を old、先のコミットの設定を new にして確かめ、緩めた変更のキー。"""
    project.settings(old)
    base = project.commit()
    project.settings(new)
    project.commit()
    run = project.check(base)
    assert run.result["settings_problems"] == []
    return [entry["key"] for entry in run.result["loosened"]]


# --- 合格 ----------


@pytest.mark.parametrize("phase", PHASES)
def test_nothing_measured_passes(project, phase):
    verdict = judge_all(project, settings(), phase, [facts()])
    assert verdict == {"passed": True, "targets": [{"reasons": [], "listed": []}]}


# --- カバレッジ(4.1、2.4) ----------


@pytest.mark.parametrize(
    ("covered", "total", "threshold", "below"),
    [
        (90, 100, 90, False),  # ちょうど基準
        (89, 100, 90, True),
        (91, 100, 90, False),
        (0, 0, 90, False),  # 数えられる行が 0
        (0, 1, 90, True),
        (9, 10, 90, False),
        (899, 1000, 90, True),  # 89.9%。割り算で丸めると 90 に見える値
        (0, 5, 0, False),  # 基準が 0
        (99, 100, 100, True),
        (100, 100, 100, False),
    ],
)
def test_coverage_below_threshold(project, covered, total, threshold, below):
    s = settings(coverage__threshold=threshold)
    got = reasons(project, s, "task", facts(covered=covered, total=total))
    assert got == (["coverage_below"] if below else [])


def test_coverage_uses_the_scope_of_the_phase(project):
    s = settings(coverage__task="none", coverage__final="all")
    low = facts(covered=0, total=10)
    assert reasons(project, s, "task", low) == []
    assert reasons(project, s, "final", low) == ["coverage_below"]
    s = settings(coverage__task="diff", coverage__final="none")
    assert reasons(project, s, "task", low) == ["coverage_below"]
    assert reasons(project, s, "final", low) == []


# カバレッジが読めないと、範囲が「差分」の Python のミューテーションテストも、試験の記録が無いので
# 確かめられない(mutation-by-function。test_kiro_quality_by_function.py)。カバレッジの理由だけを
# 確かめる試験では、ミューテーションテストを「なし」にする
NO_MUTATION = {"mutation__task": "none", "mutation__final": "none"}


@pytest.mark.parametrize("scope", ["all", "diff"])
def test_coverage_unreadable_fails_and_hides_the_ratio(project, scope):
    s = settings(coverage__task=scope, **NO_MUTATION)
    assert reasons(project, s, "task", facts(cov_unreadable=True)) == ["coverage_unreadable"]
    low = facts(cov_unreadable=True, covered=0, total=10)
    assert reasons(project, s, "task", low) == ["coverage_unreadable"]


def test_coverage_unreadable_is_ignored_in_a_skipped_phase(project):
    s = settings(coverage__task="none", **NO_MUTATION)
    assert reasons(project, s, "task", facts(cov_unreadable=True, covered=0, total=10)) == []


# --- ミューテーションテスト(5.1) ----------


@pytest.mark.parametrize(("survivors", "fails"), [(0, False), (1, True), (40, True)])
def test_survivors(project, survivors, fails):
    got = reasons(project, settings(), "task", facts(survivors=survivors))
    assert got == (["survivors"] if fails else [])


def test_mutation_uses_the_scope_of_the_phase(project):
    s = settings(mutation__task="none", mutation__final="all")
    assert reasons(project, s, "task", facts(survivors=3)) == []
    assert reasons(project, s, "final", facts(survivors=3)) == ["survivors"]
    s = settings(mutation__task="all", mutation__final="none")
    assert reasons(project, s, "task", facts(survivors=3)) == ["survivors"]
    assert reasons(project, s, "final", facts(survivors=3)) == []


def test_mutation_unreadable_fails_and_hides_the_survivors(project):
    assert reasons(project, settings(), "task", facts(mut_unreadable=True)) == [
        "mutation_unreadable"
    ]
    both = facts(mut_unreadable=True, survivors=2)
    assert reasons(project, settings(), "task", both) == ["mutation_unreadable"]


def test_mutation_unreadable_is_ignored_in_a_skipped_phase(project):
    s = settings(mutation__task="none")
    assert reasons(project, s, "task", facts(mut_unreadable=True, survivors=2)) == []


# --- 道具が無い(8.1、8.2): 範囲の全部の組 ----------


@pytest.mark.parametrize("task", SCOPES)
@pytest.mark.parametrize("final", SCOPES)
@pytest.mark.parametrize("phase", PHASES)
def test_coverage_tool_missing_for_every_scope_pair(project, task, final, phase):
    s = settings(coverage__task=task, coverage__final=final, **NO_MUTATION)
    # 道具が無いときは、値や「確かめられなかった」より先に、道具が無いことを理由にする
    missing = facts(cov_tool=False, cov_unreadable=True, covered=0, total=10)
    skipped_everywhere = task == "none" and final == "none"
    assert reasons(project, s, phase, missing) == (
        [] if skipped_everywhere else ["coverage_tool_missing"]
    )


@pytest.mark.parametrize("task", SCOPES)
@pytest.mark.parametrize("final", SCOPES)
@pytest.mark.parametrize("phase", PHASES)
def test_mutation_tool_missing_for_every_scope_pair(project, task, final, phase):
    s = settings(mutation__task=task, mutation__final=final)
    missing = facts(mut_tool=False, mut_unreadable=True, survivors=4)
    skipped_everywhere = task == "none" and final == "none"
    assert reasons(project, s, phase, missing) == (
        [] if skipped_everywhere else ["mutation_tool_missing"]
    )


@pytest.mark.parametrize("phase", PHASES)
def test_skipped_everywhere_ignores_every_value(project, phase):
    s = settings(
        coverage__task="none", coverage__final="none", mutation__task="none", mutation__final="none"
    )
    bad = facts(
        cov_tool=False,
        mut_tool=False,
        cov_unreadable=True,
        mut_unreadable=True,
        covered=0,
        total=10,
        survivors=9,
    )
    assert reasons(project, s, phase, bad) == []


# --- 関数の大きさ(6.1、6.2、8.3、2.6) ----------


@pytest.mark.parametrize(
    ("fns", "fails"),
    [
        ([], False),
        ([{"changed": True, "over": 1}], True),
        ([{"changed": True, "over": 4}], True),
        ([{"changed": True, "over": 0}], False),
        ([{"changed": False, "over": 3}], False),  # 変えていない関数は見ない
        ([{"changed": False, "over": 3}, {"changed": True, "over": 0}], False),
        ([{"changed": False, "over": 0}, {"changed": True, "over": 2}], True),
    ],
)
@pytest.mark.parametrize("phase", PHASES)
def test_function_too_large(project, fns, fails, phase):
    got = reasons(project, settings(), phase, facts(fns=fns))
    assert got == (["function_too_large"] if fails else [])


def test_function_size_does_not_depend_on_the_scopes(project):
    s = settings(
        coverage__task="none", coverage__final="none", mutation__task="none", mutation__final="none"
    )
    assert reasons(project, s, "task", facts(fns=[{"changed": True, "over": 1}])) == [
        "function_too_large"
    ]


@pytest.mark.parametrize(("rule", "expected"), [(True, ["size_tool_missing"]), (False, [])])
def test_size_tool_missing_follows_the_rule(project, rule, expected):
    s = settings(rules__function_size_tool=rule)
    # 道具が無いときは、関数の違反を見ない
    f = facts(size_tool=False, fns=[{"changed": True, "over": 1}])
    assert reasons(project, s, "task", f) == expected


def test_size_tool_rule_off_still_judges_functions_when_the_tool_exists(project):
    s = settings(rules__function_size_tool=False)
    assert reasons(project, s, "task", facts(fns=[{"changed": True, "over": 1}])) == [
        "function_too_large"
    ]


@pytest.mark.parametrize("rule", [True, False])
def test_size_unreadable_fails_whatever_the_rule_and_hides_the_functions(project, rule):
    s = settings(rules__function_size_tool=rule)
    assert reasons(project, s, "task", facts(size_unreadable=True)) == ["size_unreadable"]
    over = facts(size_unreadable=True, fns=[{"changed": True, "over": 1}])
    assert reasons(project, s, "final", over) == ["size_unreadable"]


@pytest.mark.parametrize(("rule", "expected"), [(True, ["size_tool_missing"]), (False, [])])
def test_size_unreadable_is_ignored_when_the_tool_is_missing(project, rule, expected):
    s = settings(rules__function_size_tool=rule)
    assert reasons(project, s, "task", facts(size_tool=False, size_unreadable=True)) == expected


# --- 除外コメント(7.2、7.3、7.5、7.6、2.6) ----------


@pytest.mark.parametrize("kind", ["coverage", "mutation", "lint"])
def test_new_exclusion_without_reason_fails_and_is_listed(project, kind):
    e = exclusion(kind)
    verdict = judge_all(project, settings(), "task", [facts(exclusions=[e])])
    assert verdict["targets"][0] == {"reasons": ["exclusion_without_reason"], "listed": [e]}
    assert verdict["passed"] is False


@pytest.mark.parametrize("kind", ["coverage", "mutation", "lint"])
def test_new_exclusion_with_reason_passes_and_is_listed(project, kind):
    e = exclusion(kind, has_reason=True)
    verdict = judge_all(project, settings(), "task", [facts(exclusions=[e])])
    assert verdict == {"passed": True, "targets": [{"reasons": [], "listed": [e]}]}


@pytest.mark.parametrize("has_reason", [True, False])
def test_old_exclusion_is_neither_judged_nor_listed(project, has_reason):
    e = exclusion(is_new=False, has_reason=has_reason)
    verdict = judge_all(project, settings(), "task", [facts(exclusions=[e])])
    assert verdict == {"passed": True, "targets": [{"reasons": [], "listed": []}]}


def test_lint_suppression_rule_off_drops_lint_comments_only(project):
    s = settings(rules__lint_suppression=False)
    lint = exclusion("lint")
    verdict = judge_all(project, s, "task", [facts(exclusions=[lint])])
    assert verdict == {"passed": True, "targets": [{"reasons": [], "listed": []}]}
    for kind in ("coverage", "mutation"):
        other = exclusion(kind)
        verdict = judge_all(project, s, "task", [facts(exclusions=[lint, other])])
        assert verdict["targets"][0] == {"reasons": ["exclusion_without_reason"], "listed": [other]}


def test_exclusion_reason_rule_off_lists_but_does_not_fail(project):
    s = settings(rules__exclusion_reason=False)
    e = exclusion()
    verdict = judge_all(project, s, "task", [facts(exclusions=[e])])
    assert verdict == {"passed": True, "targets": [{"reasons": [], "listed": [e]}]}


def test_listed_keeps_the_order_and_only_new_counted_ones(project):
    a = exclusion("mutation", has_reason=True)
    old = exclusion("coverage", is_new=False)
    b = exclusion("lint")
    c = exclusion("coverage", has_reason=True)
    verdict = judge_all(project, settings(), "final", [facts(exclusions=[a, old, b, c])])
    assert verdict["targets"][0]["listed"] == [a, b, c]
    assert verdict["targets"][0]["reasons"] == ["exclusion_without_reason"]


def test_one_unexplained_among_explained_fails(project):
    explained = exclusion(has_reason=True)
    verdict = judge_all(
        project,
        settings(),
        "task",
        [facts(exclusions=[explained, exclusion("mutation"), explained])],
    )
    assert verdict["targets"][0]["reasons"] == ["exclusion_without_reason"]


# --- 理由の順と、複数の対象(1.1) ----------


def test_reasons_are_ordered_coverage_mutation_size_exclusion(project):
    everything = facts(
        covered=0,
        total=10,
        survivors=1,
        fns=[{"changed": True, "over": 1}],
        exclusions=[exclusion()],
    )
    assert reasons(project, settings(), "task", everything) == [
        "coverage_below",
        "survivors",
        "function_too_large",
        "exclusion_without_reason",
    ]
    no_tools = facts(cov_tool=False, mut_tool=False, size_tool=False)
    assert reasons(project, settings(), "final", no_tools) == [
        "coverage_tool_missing",
        "mutation_tool_missing",
        "size_tool_missing",
    ]
    unreadable = facts(cov_unreadable=True, mut_unreadable=True, size_unreadable=True)
    assert reasons(project, settings(), "task", unreadable) == [
        "coverage_unreadable",
        "mutation_unreadable",
        "size_unreadable",
    ]


@pytest.mark.parametrize("failing", [0, 1, 2])
def test_one_failing_target_fails_the_whole(project, failing):
    targets = [facts(), facts(), facts()]
    targets[failing] = facts(survivors=1)
    verdict = judge_all(project, settings(), "task", targets)
    assert verdict["passed"] is False
    assert [t["reasons"] for t in verdict["targets"]] == [
        ["survivors"] if i == failing else [] for i in range(3)
    ]


def test_all_targets_passing_passes(project):
    verdict = judge_all(project, settings(), "task", [facts(), facts()])
    assert verdict == {
        "passed": True,
        "targets": [{"reasons": [], "listed": []}, {"reasons": [], "listed": []}],
    }


# --- 基準を緩めた変更(7.7、2.6) ----------


@pytest.mark.parametrize(
    ("change", "old", "new"),
    [
        ("coverage.task", "diff", "none"),
        ("coverage.final", "all", "diff"),
        ("mutation.task", "all", "none"),
        ("mutation.final", "diff", "none"),
        ("coverage.threshold", 90, 89),
        ("function_size.complexity", 10, 11),
        ("function_size.statements", 50, 51),
        ("function_size.arguments", 5, 6),
        ("function_size.nesting", 5, 6),
        ("rules.exclusion_reason", True, False),
        ("rules.lint_suppression", True, False),
        ("rules.loosened_settings", True, False),
        ("rules.function_size_tool", True, False),
    ],
)
def test_each_loosening_is_listed_and_its_reverse_is_not(project, change, old, new):
    name = change.replace(".", "__")
    before, after = settings(**{name: old}), settings(**{name: new})
    assert loosened(project, before, after) == [change]
    if change == "rules.loosened_settings":
        return  # 逆向きは、前の設定で決まりが無効なので、下の試験で確かめる
    assert loosened(project, after, before) == []


@pytest.mark.parametrize(
    ("old", "new", "weaker"),
    [
        ("all", "all", False),
        ("all", "diff", True),
        ("all", "none", True),
        ("diff", "all", False),
        ("diff", "diff", False),
        ("diff", "none", True),
        ("none", "all", False),
        ("none", "diff", False),
        ("none", "none", False),
    ],
)
@pytest.mark.parametrize(
    "change", ["coverage.task", "coverage.final", "mutation.task", "mutation.final"]
)
def test_every_scope_pair(project, change, old, new, weaker):
    name = change.replace(".", "__")
    got = loosened(project, settings(**{name: old}), settings(**{name: new}))
    assert got == ([change] if weaker else [])


def test_same_settings_list_nothing(project):
    assert loosened(project, settings(), settings()) == []


LOOSEST = {
    "coverage__task": "none",
    "coverage__final": "none",
    "mutation__task": "none",
    "mutation__final": "none",
    "coverage__threshold": 0,
    "function_size__complexity": 99,
    "function_size__statements": 99,
    "function_size__arguments": 99,
    "function_size__nesting": 99,
    "rules__exclusion_reason": False,
    "rules__lint_suppression": False,
    "rules__loosened_settings": False,
    "rules__function_size_tool": False,
}


def test_all_loosenings_are_listed_in_the_fixed_order(project):
    assert loosened(project, settings(), settings(**LOOSEST)) == [
        "coverage.task",
        "coverage.final",
        "mutation.task",
        "mutation.final",
        "coverage.threshold",
        "function_size.complexity",
        "function_size.statements",
        "function_size.arguments",
        "function_size.nesting",
        "rules.exclusion_reason",
        "rules.lint_suppression",
        "rules.loosened_settings",
        "rules.function_size_tool",
    ]


def test_rule_disabled_on_the_base_side_lists_nothing(project):
    old = settings(rules__loosened_settings=False)
    assert loosened(project, old, settings(**LOOSEST)) == []
    # 今の側で無効にした回は挙がる(前の側の決まりで決める)
    assert "coverage.threshold" in loosened(project, settings(), settings(**LOOSEST))
