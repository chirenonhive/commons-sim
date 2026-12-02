"""Private-ballot edits (PRIVATE_ALLOCATION.md rules 1-3) and red-team prototypes (REDTEAM_1.md)."""

import pandas as pd
import pytest

from commons_sim.engine import CommonsEngine, Params

POOL = 1000.0


def params(**kw):
    base = dict(discovery_share=0.0, pair_discount=0.0, enable_clusters=False, ballot_max_authors=50)
    base.update(kw)
    return Params(**base)


def accounts(n, tier=2, stake=0.0):
    return pd.DataFrame({"tier": [tier] * n, "stake": [stake] * n})


def world(n_fill=14):
    """Voter 0 likes 5 posts by author 1 and one post by each of n_fill other authors.
    Voter 40 likes one post by author 41 (a reference)."""
    ps = [(100 + i, 1, 1.0) for i in range(5)] + [(200 + i, 2 + i, 1.0) for i in range(n_fill)] + [(300, 41, 1.0)]
    ls = [(0, 100 + i, 1.0) for i in range(5)] + [(0, 200 + i, 1.0) for i in range(n_fill)] + [(40, 300, 1.0)]
    return (pd.DataFrame(ls, columns=["voter", "post", "t"]),
            pd.DataFrame(ps, columns=["post", "author", "created"]))


def ballot(rows, keep_rest=False):
    return pd.DataFrame([(v, a, t, keep_rest) for v, a, t in rows], columns=["voter", "author", "target", "keep_rest"])


def test_default_ballot_equals_v01():
    L, P = world()
    a = CommonsEngine(params(), accounts(50)).run_epoch(L, P, POOL)
    b = CommonsEngine(params(ballot_max_authors=0), accounts(50)).run_epoch(L, P, POOL)
    pd.testing.assert_series_equal(a.author_income, b.author_income)


def test_edited_ballot_moves_up_to_the_per_author_cap_ignoring_pair_decay():
    L, P = world()
    eng = CommonsEngine(params(), accounts(50))
    res = eng.run_epoch(L, P, POOL, ballots=ballot([(0, 1, 1.0)]))
    # v0.1 gives author 1: (1 + .8 + .64 + .512 + .4096) / 20 = 0.168 of B; the ballot gives the 25% cap.
    w = res.likes.groupby("author").w.sum()
    assert w[1] == pytest.approx(0.25)
    assert w.drop([1, 41]).sum() == pytest.approx(0.0)  # rest dropped
    assert w[41] == pytest.approx(0.05)


def test_keep_rest_scales_other_authors_down_to_fit_d_v():
    L, P = world()
    eng = CommonsEngine(params(), accounts(50))
    res = eng.run_epoch(L, P, POOL, ballots=ballot([(0, 1, 0.25)], keep_rest=True))
    w = res.likes[res.likes.voter == 0].groupby("author").w.sum()
    d_v = (1 + .8 + .64 + .512 + .4096) / 20 + 14 / 20
    assert w.sum() == pytest.approx(d_v)
    assert w[1] == pytest.approx(0.25)


def test_envelope_fix_caps_the_ballot_at_the_default_weight():
    L, P = world()
    eng = CommonsEngine(params(ballot_envelope=True), accounts(50))
    res = eng.run_epoch(L, P, POOL, ballots=ballot([(0, 1, 1.0)]))
    w = res.likes.groupby("author").w.sum()
    assert w[1] == pytest.approx((1 + .8 + .64 + .512 + .4096) / 20)


def test_ballot_cannot_exceed_d_v_or_support_unliked_or_self():
    # Voter 0 likes only 2 posts by author 1: D_v = 0.09 < cap.
    L = pd.DataFrame([(0, 100, 1.0), (0, 101, 1.0), (0, 500, 1.0)], columns=["voter", "post", "t"])
    P = pd.DataFrame([(100, 1, 1.0), (101, 1, 1.0), (500, 0, 1.0)], columns=["post", "author", "created"])
    eng = CommonsEngine(params(), accounts(10))
    res = eng.run_epoch(L, P, POOL, ballots=ballot([(0, 0, 1.0), (0, 7, 1.0), (0, 1, 1.0)]))
    w = res.likes.groupby("author").w.sum()
    assert w[1] == pytest.approx(0.09)
    assert w.get(0, 0.0) == 0.0


def test_zero_target_drops_the_author():
    L, P = world()
    res = CommonsEngine(params(), accounts(50)).run_epoch(L, P, POOL, ballots=ballot([(0, 1, 0.0)], keep_rest=True))
    assert res.author_income[1] == 0.0
    assert res.author_income[2] > 0


def test_ballots_are_ignored_without_private_ballots():
    L, P = world()
    a = CommonsEngine(params(ballot_max_authors=0), accounts(50)).run_epoch(L, P, POOL, ballots=ballot([(0, 1, 1.0)]))
    b = CommonsEngine(params(ballot_max_authors=0), accounts(50)).run_epoch(L, P, POOL)
    pd.testing.assert_series_equal(a.author_income, b.author_income)


def test_fan_ballots_split_by_like_count_with_cap():
    L, P = world(n_fill=3)
    eng = CommonsEngine(params(ballot_fans=True), accounts(50))
    res = eng.run_epoch(L, P, POOL)
    w = res.likes[res.likes.voter == 0].groupby("author").w.sum()
    d_v = (1 + .8 + .64 + .512 + .4096) / 20 + 3 / 20
    # 8 likes: author 1 would get 5/8 of D_v = 0.199 (< cap 0.25); others 1/8 each.
    assert w.sum() == pytest.approx(d_v)
    assert w[1] == pytest.approx(d_v * 5 / 8)


def test_fan_ballots_water_fill_the_cap():
    L = pd.DataFrame([(0, 100 + i, 1.0) for i in range(30)] + [(0, 200, 1.0)], columns=["voter", "post", "t"])
    P = pd.DataFrame([(100 + i, 1 + i % 2, 0.0) for i in range(30)] + [(200, 3, 0.0)], columns=["post", "author", "created"])
    res = CommonsEngine(params(ballot_fans=True), accounts(10)).run_epoch(L, P, POOL)
    w = res.likes.groupby("author").w.sum()
    assert w[1] == pytest.approx(0.25) and w[2] == pytest.approx(0.25)
    assert w.sum() <= 1.0 + 1e-9


def test_fan_ballots_under_the_envelope_never_exceed_default_weights():
    L, P = world(n_fill=3)
    fan = CommonsEngine(params(ballot_fans=True, ballot_envelope=True), accounts(50)).run_epoch(L, P, POOL)
    dflt = CommonsEngine(params(), accounts(50)).run_epoch(L, P, POOL)
    f = fan.likes.groupby("author").w.sum()
    d = dflt.likes.groupby("author").w.sum()
    assert (f <= d + 1e-12).all() and f.sum() < d.sum()


def test_min_author_supporters_zeroes_authors_with_too_few_supporters():
    L = pd.DataFrame([(0, 10, 1.0), (1, 10, 1.0), (2, 11, 1.0)], columns=["voter", "post", "t"])
    P = pd.DataFrame([(10, 5, 0.0), (11, 6, 0.0)], columns=["post", "author", "created"])
    res = CommonsEngine(params(ballot_max_authors=0, min_author_supporters=2), accounts(10)).run_epoch(L, P, POOL)
    assert res.author_income[5] == pytest.approx(POOL)
    assert res.author_income[6] == 0.0
