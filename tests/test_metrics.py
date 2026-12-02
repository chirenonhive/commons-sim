import numpy as np
import pytest

from commons_sim.metrics import gini, top_share


def test_gini_equal_is_zero():
    assert gini(np.ones(10)) == pytest.approx(0.0)


def test_gini_one_holder_is_near_one():
    x = np.zeros(1000)
    x[0] = 1.0
    assert gini(x) == pytest.approx(0.999)


def test_top_share_one_percent():
    x = np.ones(100)
    x[0] = 99.0
    assert top_share(x, 0.01) == pytest.approx(0.5)


def test_top_share_rounds_count_up_and_ignores_order():
    x = np.array([1.0, 3.0, 2.0])
    assert top_share(x, 0.01) == pytest.approx(0.5)
