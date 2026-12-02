"""Tests for the simplified Hive reward rules used as the synthetic baseline."""

import pandas as pd
import pytest

from commons_sim.hive_rules import HiveEngine

POOL = 1000.0


def acc(stakes):
    return pd.DataFrame({"tier": [2] * len(stakes), "stake": stakes})


def test_self_vote_pays_author_and_curation_to_self():
    eng = HiveEngine(acc([100.0, 1.0]))
    res = eng.run_epoch(
        pd.DataFrame({"voter": [0], "post": [1], "t": [1.0]}),
        pd.DataFrame({"post": [1], "author": [0], "created": [0.5]}),
        POOL,
    )
    assert res.author_income[0] + res.curation_income[0] == pytest.approx(POOL)
    assert res.author_income[0] == pytest.approx(POOL / 2)


def test_payout_is_linear_in_stake():
    eng = HiveEngine(acc([300.0, 100.0, 0.0, 0.0]))
    res = eng.run_epoch(
        pd.DataFrame({"voter": [0, 1], "post": [10, 11], "t": [1.0, 1.0]}),
        pd.DataFrame({"post": [10, 11], "author": [2, 3], "created": [0.0, 0.0]}),
        POOL,
    )
    assert res.author_income[2] / res.author_income[3] == pytest.approx(3.0)


def test_votes_after_seven_days_pay_nothing():
    eng = HiveEngine(acc([100.0, 0.0]))
    res = eng.run_epoch(
        pd.DataFrame({"voter": [0], "post": [1], "t": [8.0]}),
        pd.DataFrame({"post": [1], "author": [1], "created": [0.5]}),
        POOL,
    )
    assert res.author_income.sum() == 0


def test_voting_mana_limits_votes_beyond_seventy_per_week():
    # voter 0 casts 140 votes, voter 1 casts 1; equal stake -> each of voter 0's votes is half strength
    n = 140
    likes = pd.DataFrame({"voter": [0] * n + [1], "post": list(range(n)) + [n], "t": [1.0] * (n + 1)})
    posts = pd.DataFrame({"post": range(n + 1), "author": [2] * (n + 1), "created": [0.5] * (n + 1)})
    eng = HiveEngine(acc([100.0, 100.0, 0.0]))
    res = eng.run_epoch(likes, posts, POOL)
    r = res.likes.groupby("voter")["rshares"].sum()
    assert r[0] / r[1] == pytest.approx(70.0)
