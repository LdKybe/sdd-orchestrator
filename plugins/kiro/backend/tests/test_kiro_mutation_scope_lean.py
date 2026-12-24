"""ミューテーションテストの範囲の規則の差分テスト(mutation-scope-review の要件 1.1〜1.3)。

Lean のモデル MutationScope の操作 select・tally と、実装の範囲の規則(kiro_spec.quality.scope)に、
Hypothesis で作った同じ入力を流して比べる。範囲の規則は道具もファイルも読まない純粋な関数なので、
コマンド kiro-quality が呼ぶのと同じ入口(scope.select・scope.tally)を直に呼ぶ。

Lean の無い場所では(lake が無い・ビルドできない)飛ばさずに失敗する(tests.lean_oracle)。
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec.quality import scope

from tests.lean_oracle import LeanOracle, session_oracle

lean = session_oracle("mutation_scope", lean_dir=LEAN_DIR)

EXAMPLES = 400
FIXED = settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

lines_strategy = st.integers(min_value=0, max_value=12)
# 行と字下げの深さは小さい数にし、足した行が単位の中・外の両方に当たるようにする
unit_strategy = st.builds(
    lambda start, length, tail, indent: {
        "start": start,
        "end": start + length,
        "indent": indent,
        "reach": start + length + tail,
    },
    st.integers(min_value=1, max_value=10),
    st.integers(min_value=0, max_value=4),
    st.integers(min_value=0, max_value=2),
    st.sampled_from([0, 4]),
)
units_strategy = st.lists(unit_strategy, max_size=5).map(
    # 番号は表の中で重ならない。わざと飛び飛びにする
    lambda found: [{"id": 3 * index + 1, **one} for index, one in enumerate(found)]
)
added_strategy = st.lists(lines_strategy, max_size=3, unique=True)
# 字下げの深さは、単位(0 と 4)より浅い・同じ・深いの全部に当たるようにする
cuts_strategy = st.lists(
    st.fixed_dictionaries({"after": lines_strategy, "indent": st.sampled_from([0, 4, 8])}),
    max_size=2,
)
result_strategy = st.sampled_from(["caught", "missed", "other", None])
mutants_strategy = st.lists(
    st.fixed_dictionaries({"fn": st.integers(min_value=0, max_value=6), "result": result_strategy}),
    max_size=10,
)
range_strategy = st.lists(st.integers(min_value=0, max_value=6), max_size=5, unique=True)


def test_select_once(lean: LeanOracle) -> None:
    units = [
        {"id": 1, "start": 1, "end": 3, "indent": 0, "reach": 5},
        {"id": 4, "start": 6, "end": 9, "indent": 0, "reach": 9},
        {"id": 7, "start": 11, "end": 12, "indent": 0, "reach": 12},
    ]
    assert lean.call("select", fns=units, added=[2, 10, 11], cuts=[]) == {"range": [1, 7]}
    assert scope.select(units, {2, 10, 11}, []) == [1, 7]  # type: ignore[arg-type]
    # 1 番は終わりの文(reach の中の深い行)、4 番は中の行。7 番の前の、浅い行は入らない
    cuts = [{"after": 5, "indent": 4}, {"after": 8, "indent": 0}, {"after": 9, "indent": 0}]
    assert lean.call("select", fns=units, added=[], cuts=cuts) == {"range": [1, 4]}
    assert scope.select(units, set(), cuts) == [1, 4]  # type: ignore[arg-type]


def reasons(unit: dict[str, Any], added: list[int], cuts: list[dict[str, int]]) -> set[str]:
    """単位が範囲に入る理由の全部(入力が、どの場合に届いたかを数えるため)。"""
    start, end, reach = unit["start"], unit["end"], unit["reach"]
    found = {"added" for line in added if start <= line <= end}
    for cut in cuts:
        if start <= cut["after"] < end:
            found.add("cut-inside")
        elif end <= cut["after"] <= reach and unit["indent"] < cut["indent"]:
            found.add("cut-last")
    return found


def between(units: list[dict[str, Any]], cuts: list[dict[str, int]]) -> bool:
    """2 つの単位の間を消した所があるか。"""
    return any(
        before["end"] <= cut["after"] < after["start"]
        for cut in cuts
        for before in units
        for after in units
    )


# 乱数ではまれに 1 度も作られない場合の入力。毎回かならず流す
APART = [
    {"id": 1, "start": 1, "end": 3, "indent": 0, "reach": 3},
    {"id": 4, "start": 6, "end": 9, "indent": 0, "reach": 9},
]


def test_select_matches_model(lean: LeanOracle) -> None:
    reached: Counter[str] = Counter()

    @FIXED
    @given(units_strategy, added_strategy, cuts_strategy)
    @example(APART, [], [{"after": 4, "indent": 4}])
    @example(APART, [], [])
    def run(units: list[dict[str, Any]], added: list[int], cuts: list[dict[str, int]]) -> None:
        expected = lean.call("select", fns=units, added=added, cuts=cuts)["range"]
        actual = scope.select(units, set(added), cuts)  # type: ignore[arg-type]
        assert actual == expected, (
            f"単位 {units}、足した行 {added}、消した所 {cuts}: モデル {expected}、実装 {actual}"
        )
        # 理由が 1 つだけの単位を数える(ほかの理由に隠れて、その規則を比べていない入力を除く)
        for unit in units:
            why = reasons(unit, added, cuts)
            if len(why) == 1 and unit["id"] in expected:
                reached[why.pop()] += 1
        if units and expected == []:
            if not added and not cuts:
                reached["nothing"] += 1
            if not added and between(units, cuts):
                reached["cut-between"] += 1

    run()
    # 足した行・関数の中を消した・終わりの文を消した・関数の間を消した・何も変えていない
    must = ["added", "cut-inside", "cut-last", "cut-between", "nothing"]
    missing = [name for name in must if reached[name] == 0]
    assert missing == [], f"作った入力が届かなかった場合: {missing}"


def test_tally_once(lean: LeanOracle) -> None:
    mutants = [
        {"fn": 1, "result": "missed"},
        {"fn": 1, "result": "caught"},
        {"fn": 2, "result": None},
    ]
    assert lean.call("tally", range=[1], mutants=mutants) == {
        "tally": "measured",
        "survived": 1,
        "killed": 1,
    }
    assert lean.call("tally", range=[1, 2], mutants=mutants) == {"tally": "unreadable"}
    assert scope.tally([1], mutants) == {"tally": "measured", "survived": 1, "killed": 1}  # type: ignore[arg-type]


def shown(counted: dict[str, Any]) -> dict[str, Any]:
    """実装の結果を、モデルの返事の形にする(unreadable は数を持たない)。"""
    if counted["tally"] == "unreadable":
        assert (counted["survived"], counted["killed"]) == (0, 0)
        return {"tally": "unreadable"}
    return dict(counted)


def test_tally_matches_model(lean: LeanOracle) -> None:
    reached: Counter[str] = Counter()

    @FIXED
    @given(range_strategy, mutants_strategy)
    def run(range_: list[int], mutants: list[dict[str, Any]]) -> None:
        expected = lean.call("tally", range=range_, mutants=mutants)
        actual = shown(scope.tally(range_, mutants))  # type: ignore[arg-type]
        assert actual == expected, (
            f"範囲 {range_}、書き換え {mutants}: モデル {expected}、実装 {actual}"
        )
        inside = [mutant for mutant in mutants if mutant["fn"] in range_]
        outside = [mutant for mutant in mutants if mutant["fn"] not in range_]
        if expected["tally"] == "unreadable":
            reached["unreadable"] += 1
        elif not inside:
            reached["empty"] += 1
        elif expected["survived"] == 0:
            reached["measured-0"] += 1
        else:
            reached["measured-1+"] += 1
        if any(mutant["result"] is None for mutant in outside):
            reached[f"outside-none:{expected['tally']}"] += 1

    run()
    # 確かめられなかった・範囲に書き換えが無い・測れた(見逃し 0 と 1 以上)と、
    # 範囲の外の走らなかった書き換えのある測れた結果に届いた
    must = ["unreadable", "empty", "measured-0", "measured-1+", "outside-none:measured"]
    missing = [name for name in must if reached[name] == 0]
    assert missing == [], f"作った入力が届かなかった場合: {missing}"
