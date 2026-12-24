from pkg import calc


def test_clamp():
    assert calc.clamp(1, 2, 5) == 2
    assert calc.clamp(2, 2, 5) == 2
    assert calc.clamp(9, 2, 5) == 5
    assert calc.clamp(5, 2, 5) == 5
    assert calc.clamp(3, 2, 5) == 3


def test_label():
    assert calc.label(50) == "big"
    assert calc.label(1) == "small"


def test_countdown():
    assert calc.countdown(3) == 0


def test_doubled():
    assert calc.doubled(2) == 4


def test_wide_and_walk_and_branchy_and_long():
    assert calc.wide(1, 1, 1, 1, 1, 1) == 6
    assert calc.Walker().walk([[[1, 0], []], []]) == [1, 0]
    assert [calc.branchy(n) for n in range(1, 6)] == ["a", "b", "c", "d", "e"]
    assert calc.long(0) == 6
