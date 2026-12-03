import math

import pytest

from commons_sim.personhood import required_vouch_bond, tier1_cost_per_year


def test_unlimited_vouching_makes_tier1_free_without_detection():
    assert tier1_cost_per_year(50.0, math.inf, 0.0, 100.0) == 0.0


def test_vouch_limit_spreads_the_voucher_cost():
    assert tier1_cost_per_year(30.0, 10, 0.0, 0.0) == pytest.approx(9.0)


def test_required_bond_meets_the_target_exactly():
    b = required_vouch_bond(22.0, 20.0, 10, 0.1)
    assert tier1_cost_per_year(20.0, 10, 0.1, b) == pytest.approx(22.0)
    assert required_vouch_bond(22.0, 100.0, 3, 0.1) == 0.0  # vouchers alone cost enough
    assert required_vouch_bond(22.0, 0.0, math.inf, 0.0) == math.inf
