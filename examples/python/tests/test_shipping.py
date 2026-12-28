import pytest

from shop.shipping import shipping_cost


# Weak on purpose: no test uses exactly 50, where shipping becomes free.
def test_large_orders_are_free():
    assert shipping_cost(80) == 0
    assert shipping_cost(20) == 5


def test_express_adds_a_fee():
    assert shipping_cost(20, express=True) == 15


def test_negative_total_is_refused():
    assert shipping_cost(0) == 5
    with pytest.raises(ValueError, match="^total must not be negative$"):
        shipping_cost(-1)
