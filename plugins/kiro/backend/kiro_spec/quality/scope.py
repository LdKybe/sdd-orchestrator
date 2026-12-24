"""範囲が「差分」のときの、ミューテーションテストの範囲の規則と数え方。

Lean のモデル MutationScope の写し。道具もファイルも読まない純粋な関数で、入力の順を保つ。
単位の表(関数の場所)は functions が、足した行と消した所は diff が、それぞれ作る。
"""

from collections.abc import Collection, Sequence

from kiro_spec.quality.model import Cut, RangeTally, ScopedMutant, Unit


def select(units: Sequence[Unit], added: Collection[int], cuts: Sequence[Cut]) -> list[int]:
    """1 つのファイルの単位の表から、変えた単位の番号を選ぶ(表の順)。

    足した・変えた行か、行を消した所が中にある単位だけ。同じ試験で動く関数や、ほかから呼ばれる
    関数には広げない。
    """
    return [
        unit["id"]
        for unit in units
        if any(_holds(unit, line) for line in added) or any(_cut_in(unit, cut) for cut in cuts)
    ]


def _holds(unit: Unit, line: int) -> bool:
    """行が、単位の始まりから終わりまでにある。"""
    return unit["start"] <= line <= unit["end"]


def _cut_in(unit: Unit, cut: Cut) -> bool:
    """行を消した所が、単位の中か。

    前の行も次の行も単位の中なら、中。前の行が終わりの行から `reach` までの行なら、消した行が
    始まりの行より深く字下げされていたときだけ中とする(関数の終わりの文を消した)。
    """
    after = cut["after"]
    if after < unit["start"]:
        return False
    return after < unit["end"] or (after <= unit["reach"] and unit["indent"] < cut["indent"])


def tally(range_: Sequence[int], mutants: Sequence[ScopedMutant]) -> RangeTally:
    """範囲の書き換えを数える。範囲の外の書き換えは見ない。

    範囲の書き換えに走らなかった物(結果が None)が 1 つでもあれば、確かめられなかった。
    そうでなければ、見逃しと気づいた数。範囲に書き換えが 1 つも無ければ、どちらも 0。
    """
    inside = [mutant for mutant in mutants if mutant["fn"] in range_]
    if any(mutant["result"] is None for mutant in inside):
        return {"tally": "unreadable", "survived": 0, "killed": 0}
    return {
        "tally": "measured",
        "survived": sum(mutant["result"] == "missed" for mutant in inside),
        "killed": sum(mutant["result"] == "caught" for mutant in inside),
    }
