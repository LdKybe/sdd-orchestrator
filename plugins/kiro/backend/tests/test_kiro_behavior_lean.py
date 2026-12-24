"""既存の動きが勝手に消えていないかの判定の差分テスト(keep-existing-behavior)。

Lean のモデル(lean/Models/BehaviorKeep)の操作 `judge` と、コマンドとフックの両方が使う判定
`kiro_spec.behavior.judge` に、Hypothesis で作った同じ入力を流し、返ってきた理由の並びを比べる。
コマンドがこの判定を使うことは test_kiro_behavior.py が確かめる。

作る入力は、名前・語・番号の種類を少なくし、同じ名前の物、同じ物の行き先が 2 つある記録、
1 つの足された行を取り合う消えた行が、よく出るようにする。

食い違いが出たら、入力とモデルの結果と実装の結果を示して失敗する。Lean の無い場所では
(lake が無い・ビルドできない)飛ばさずに失敗する。
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from kiro_places import LEAN_DIR
from kiro_spec import behavior

from tests.lean_oracle import LeanOracle, session_oracle

behavior_oracle = session_oracle("behavior_keep", lean_dir=LEAN_DIR)

Data = dict[str, Any]

KEYS = ["a", "b", "c", "d", "p", "q"]
WORDS = ["if", "x", "&&"]
PROBLEMS = {
    "noFate",
    "badTarget",
    "notInternal",
    "notForeign",
    "noRemoval",
    "unsourced",
    "notAgreed",
}

common = settings(
    max_examples=500,
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

keys = st.sampled_from(KEYS)
ids = st.integers(1, 3)
items = st.fixed_dictionaries(
    {
        "kind": st.sampled_from(["criterion", "code"]),
        "key": keys,
        "name": st.sampled_from(["n", "m", "o"]),
    }
)
fates = st.one_of(
    st.fixed_dictionaries({"fate": st.just("moved"), "target": keys}),
    st.just({"fate": "internal"}),
    st.fixed_dictionaries({"fate": st.just("foreign"), "confirmed": st.booleans()}),
    st.fixed_dictionaries({"fate": st.just("removed"), "id": ids}),
)
claims = st.builds(lambda key, fate: {"key": key, **fate}, keys, fates)
removals = st.fixed_dictionaries({"id": ids, "sourced": st.booleans(), "agreed": st.booleans()})
words = st.lists(st.sampled_from(WORDS), max_size=3)
# 移った行と別のスペックが消した行は、どちらの印も付かない行より少なく作る
flags = st.sampled_from([(False, False)] * 3 + [(True, False), (False, True)])
lines = st.builds(lambda ws, f: {"words": ws, "elsewhere": f[0], "others": f[1]}, words, flags)
pieces = st.fixed_dictionaries({"key": keys, "lines": st.lists(lines, max_size=3)})
hunks = st.fixed_dictionaries(
    {"pieces": st.lists(pieces, max_size=3), "added": st.lists(words, max_size=3)}
)
cases = st.fixed_dictionaries(
    {
        "before": st.lists(items, max_size=4),
        "now": st.lists(items, max_size=4),
        "hunks": st.lists(hunks, max_size=2),
        "claims": st.lists(claims, max_size=5),
        "removals": st.lists(removals, max_size=2),
    }
)


def fate_of(claim: Data) -> behavior.Fate:
    match claim["fate"]:
        case "moved":
            return behavior.Moved(claim["target"])
        case "internal":
            return behavior.Internal()
        case "foreign":
            return behavior.Foreign(claim["confirmed"])
        case _:
            return behavior.Removed(claim["id"])


def hunk_of(hunk: Data) -> behavior.Hunk:
    return behavior.Hunk(
        tuple(
            behavior.Piece(
                piece["key"],
                tuple(
                    behavior.Line(tuple(line["words"]), line["elsewhere"], line["others"])
                    for line in piece["lines"]
                ),
            )
            for piece in hunk["pieces"]
        ),
        tuple(tuple(added) for added in hunk["added"]),
    )


def implementation(case: Data) -> list[Data]:
    problems = behavior.judge(
        [behavior.Item(**item) for item in case["before"]],
        [behavior.Item(**item) for item in case["now"]],
        [hunk_of(hunk) for hunk in case["hunks"]],
        [behavior.Claim(claim["key"], fate_of(claim)) for claim in case["claims"]],
        [behavior.Removal(**removal) for removal in case["removals"]],
    )
    return [
        {"kind": p.kind, "id": p.id}
        if p.kind in ("unsourced", "notAgreed")
        else {"kind": p.kind, "key": p.key}
        for p in problems
    ]


def compare(oracle: LeanOracle, case: Data) -> list[Data]:
    model = oracle.call("judge", **case)["problems"]
    actual = implementation(case)
    assert actual == model, (
        f"モデルと実装が食い違いました\n  入力: {json.dumps(case, ensure_ascii=False)}\n"
        f"  モデルの結果: {model}\n  実装の結果: {actual}"
    )
    return model


@common
@given(case=cases)
def test_judge_matches_the_model(behavior_oracle: LeanOracle, case: Data) -> None:
    compare(behavior_oracle, case)


def without(case: Data, change: Data, *, line: bool) -> Data:
    """差分のどの 1 か所(line なら、どの消えた行)も、change の値に替えた入力。"""

    def of_hunk(hunk: Data) -> Data:
        if not line:
            return {**hunk, **change}
        changed = [
            {**p, "lines": [{**one, **change} for one in p["lines"]]} for p in hunk["pieces"]
        ]
        return {**hunk, "pieces": changed}

    return {**case, "hunks": [of_hunk(hunk) for hunk in case["hunks"]]}


def test_generated_inputs_reach_every_result(behavior_oracle: LeanOracle) -> None:
    """7 種類の理由と合格、結果を左右した書き換え・移動・別のスペックが消した行が、どれも出る。

    入力は毎回同じ(derandomize)。乱数のせいで、まれに落ちることは無い。
    """
    seen: Counter[str] = Counter()

    @settings(common, derandomize=True, database=None)
    @given(case=cases)
    def collect(case: Data) -> None:
        result = compare(behavior_oracle, case)
        seen.update({problem["kind"] for problem in result} or {"合格"})
        for name, other in {
            "書き換え": without(case, {"added": []}, line=False),
            "移動": without(case, {"elsewhere": False}, line=True),
            "別のスペック": without(case, {"others": False}, line=True),
        }.items():
            seen[name] += compare(behavior_oracle, other) != result

    collect()
    assert {k for k, n in seen.items() if n} == {
        *PROBLEMS,
        "合格",
        "書き換え",
        "移動",
        "別のスペック",
    }, seen
