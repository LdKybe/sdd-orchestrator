"""値段の計算。"""


def total(prices: list[int]) -> int:
    """値段の合計。"""
    return sum(prices)


def discounted(price: int, percent: int) -> int:
    """割引した値段(端数は切り捨て)。割引率は 0〜100。"""
    if percent < 0 or percent > 100:
        raise ValueError("割引率は 0 から 100 までです")
    if price == 0:  # pragma: no cover - 0 円の品物は、いまは登録できない
        return 0
    return price * (100 - percent) // 100
