import pytest

from shop.pricing import discounted, total


def test_total_adds_the_prices():
    assert total([100, 250]) == 350


def test_total_of_nothing_is_zero():
    assert total([]) == 0


def test_discounted_takes_the_percent_off():
    assert discounted(1000, 20) == 800


def test_discount_out_of_range_is_refused():
    with pytest.raises(ValueError):
        discounted(1000, 150)
