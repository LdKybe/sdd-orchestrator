from shop.pricing import total


def test_total_adds_the_prices():
    assert total([100, 250]) == 350


def test_total_of_nothing_is_zero():
    assert total([]) == 0
