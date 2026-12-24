"""品質の確かめの判定の差分テスト。

quality-gate の要件 2.3〜2.6、3.3、4.1、5.1、6.1、6.2、7.2、7.3、7.5〜7.7、8.1〜8.3。

Lean のモデル QualityGate と実装の決まりの関数に、Hypothesis で作った同じ入力を流して比べる。
実装の側は、コマンド kiro-quality が使う決まりの関数(gate.judge_all・gate.loosened・
settings.parse)を、読み取った後の値で直に呼ぶ(ファイルの読み書き・git・道具の起動を通さない)。
モデルの操作、比べる関数、入口(`quality.cli.main`)がその結果を出すことを確かめる試験(Lean なし):

- judge(設定・検証の種類・対象の並び → 合否、対象ごとの理由の並びと一覧): `gate.judge_all`。
  test_kiro_quality_check.py::test_diff_coverage_below_the_threshold_fails、
  test_kiro_quality_check.py::test_new_python_exclusion_without_reason_fails_and_is_listed
- loosened(前の設定と今の設定 → 基準を緩めた変更の並び): `gate.loosened`。
  test_kiro_quality_check.py::test_lowered_threshold_is_listed_and_does_not_change_the_verdict
- defaults(設定に書かれていないときの値): `settings.parse(None)`。
  test_kiro_quality_check.py::test_default_settings_without_targets_fail_with_three_missing_tools

食い違いが出たら、入力とモデルの結果と実装の結果を示して失敗する。Lean の無い場所では
(lake が無い・ビルドできない)飛ばさずに失敗する。
"""

from __future__ import annotations

from typing import Any

from hypothesis import HealthCheck, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec.quality import gate, settings

from tests.lean_oracle import LeanOracle, session_oracle

EXAMPLES = 400
REASONS = {
    "coverage_tool_missing",
    "mutation_tool_missing",
    "size_tool_missing",
    "coverage_unreadable",
    "mutation_unreadable",
    "size_unreadable",
    "coverage_below",
    "survivors",
    "function_too_large",
    "exclusion_without_reason",
}
CHANGES = {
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
}

common = hypothesis_settings(
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

quality_oracle = session_oracle("quality_gate", lean_dir=LEAN_DIR)


# --- 入力を作る ----------

scopes = st.sampled_from(["all", "diff", "none"])
limits = st.integers(min_value=1, max_value=60)


@st.composite
def gate_settings(draw: st.DrawFn) -> dict[str, Any]:
    return {
        "coverage": {
            "task": draw(scopes),
            "final": draw(scopes),
            "threshold": draw(st.integers(min_value=0, max_value=100)),
        },
        "mutation": {"task": draw(scopes), "final": draw(scopes)},
        "function_size": {
            "complexity": draw(limits),
            "statements": draw(limits),
            "arguments": draw(limits),
            "nesting": draw(limits),
        },
        "rules": {
            "exclusion_reason": draw(st.booleans()),
            "lint_suppression": draw(st.booleans()),
            "loosened_settings": draw(st.booleans()),
            "function_size_tool": draw(st.booleans()),
        },
    }


@st.composite
def facts(draw: st.DrawFn) -> dict[str, Any]:
    small = st.integers(min_value=0, max_value=20)
    return {
        "cov_tool": draw(st.booleans()),
        "mut_tool": draw(st.booleans()),
        "size_tool": draw(st.booleans()),
        "cov_unreadable": draw(st.booleans()),
        "mut_unreadable": draw(st.booleans()),
        "size_unreadable": draw(st.booleans()),
        "covered": draw(small),
        "total": draw(small),
        "survivors": draw(st.integers(min_value=0, max_value=3)),
        "fns": draw(
            st.lists(
                st.fixed_dictionaries(
                    {"changed": st.booleans(), "over": st.integers(min_value=0, max_value=4)}
                ),
                max_size=3,
            )
        ),
        "exclusions": draw(
            st.lists(
                st.fixed_dictionaries(
                    {
                        "kind": st.sampled_from(["coverage", "mutation", "lint"]),
                        "is_new": st.booleans(),
                        "has_reason": st.booleans(),
                    }
                ),
                max_size=4,
            )
        ),
    }


judge_cases = st.tuples(
    gate_settings(), st.sampled_from(["task", "final"]), st.lists(facts(), max_size=3)
)


@st.composite
def setting_pairs(draw: st.DrawFn) -> tuple[dict[str, Any], dict[str, Any]]:
    """前の設定と今の設定。同じ設定どうし(何も挙がらない場合)も作る。"""
    old = draw(gate_settings())
    return old, draw(st.one_of(st.just(old), gate_settings()))


# --- judge(3.3、4.1、5.1、6.1、6.2、7.2、7.3、7.5、7.6、8.1〜8.3) ----------


def compare_judge(oracle: LeanOracle, case: tuple[dict[str, Any], str, list[Any]]) -> set[str]:
    """同じ入力を実装とモデルに流して比べ、出た結果の種類(理由の名前と pass)を返す。"""
    s, phase, targets = case
    model = oracle.call("judge", settings=s, phase=phase, targets=targets)
    real = gate.judge_all(s, phase, targets)  # type: ignore[arg-type]
    assert real == model, f"入力: {case}\nモデル: {model}\n実装: {real}"
    kinds = {reason for target in real["targets"] for reason in target["reasons"]}
    if any(not target["reasons"] for target in real["targets"]):
        kinds.add("pass")
    if any(target["listed"] for target in real["targets"]):
        kinds.add("listed")
    return kinds


@hypothesis_settings(common, max_examples=EXAMPLES)
@given(case=judge_cases)
def test_judge_matches_model(quality_oracle: LeanOracle, case: Any) -> None:
    compare_judge(quality_oracle, case)


def test_generated_judge_inputs_reach_every_reason_and_pass(quality_oracle: LeanOracle) -> None:
    """作る入力が、10 の理由のどれもが出る場合と、合格の場合と、一覧に載る場合に届く。"""
    seen: set[str] = set()

    # derandomize: 届くかどうかが乱数で変わらないよう、入力の列を固定する
    @hypothesis_settings(max_examples=EXAMPLES, database=None, deadline=None, derandomize=True)
    @given(case=judge_cases)
    def collect(case: Any) -> None:
        seen.update(compare_judge(quality_oracle, case))

    collect()
    assert REASONS | {"pass", "listed"} <= seen, f"出ていない種類: {REASONS - seen}"


# --- loosened(2.6、7.7) ----------


def compare_loosened(oracle: LeanOracle, pair: tuple[dict[str, Any], dict[str, Any]]) -> set[str]:
    old, new = pair
    model = oracle.call("loosened", old=old, new=new)["changes"]
    real = gate.loosened(old, new)  # type: ignore[arg-type]
    assert real == model, f"入力: {pair}\nモデル: {model}\n実装: {real}"
    return set(real) or {"none"}


@hypothesis_settings(common, max_examples=EXAMPLES)
@given(pair=setting_pairs())
def test_loosened_matches_model(quality_oracle: LeanOracle, pair: Any) -> None:
    compare_loosened(quality_oracle, pair)


def test_generated_setting_pairs_reach_every_change_and_none(quality_oracle: LeanOracle) -> None:
    """作る入力が、13 の変更のどれもが出る場合と、何も出ない場合に届く。"""
    seen: set[str] = set()

    # derandomize: 届くかどうかが乱数で変わらないよう、入力の列を固定する
    @hypothesis_settings(max_examples=EXAMPLES, database=None, deadline=None, derandomize=True)
    @given(pair=setting_pairs())
    def collect(pair: Any) -> None:
        seen.update(compare_loosened(quality_oracle, pair))

    collect()
    assert CHANGES | {"none"} <= seen, f"出ていない種類: {CHANGES - seen}"


# --- defaults(2.3〜2.6) ----------


def test_defaults_match_model(quality_oracle: LeanOracle) -> None:
    """設定のファイルが無いときに設定の入口が返す設定は、モデルの既定の値と同じ。"""
    model = quality_oracle.call("defaults")["settings"]
    assert settings.parse(None)["settings"] == model
