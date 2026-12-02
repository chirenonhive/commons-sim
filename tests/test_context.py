"""Like context (SPEC §3a, v0.2 proposal): likes from strangers to the author and the topic count less."""

import pandas as pd
import pytest

from commons_sim.engine import CommonsEngine, Params

POOL = 1000.0


def accounts(n):
    return pd.DataFrame({"tier": [2] * n, "stake": [0.0] * n})


def posts(rows):
    """rows: (post, author, created, category)."""
    return pd.DataFrame(rows, columns=["post", "author", "created", "category"])


def likes(rows):
    return pd.DataFrame(rows, columns=["voter", "post", "t"])


def params(**kw):
    base = dict(pair_discount=0.0, enable_clusters=False, like_context="affinity",
                ctx_new=0.25, ctx_lift=3.0, ctx_min_likes=3)
    base.update(kw)
    return Params(**base)


def raw_of(res, post):
    return res.likes.set_index("post").loc[post, "raw"]


def test_stranger_like_is_discounted():
    eng = CommonsEngine(params(), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0)]), posts([(10, 1, 1.0, 5)]), POOL)
    assert raw_of(res, 10) == pytest.approx(0.25)


def test_context_off_leaves_weight_unchanged():
    eng = CommonsEngine(params(like_context="none"), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0)]), posts([(10, 1, 1.0, 5)]), POOL)
    assert raw_of(res, 10) == pytest.approx(1.0)


def test_earlier_like_on_author_gives_full_context():
    eng = CommonsEngine(params(), accounts(2))
    ps = posts([(10, 1, 1.0, 5), (11, 1, 8.0, 5)])
    eng.run_epoch(likes([(0, 10, 1.0)]), ps, POOL)
    res = eng.run_epoch(likes([(0, 11, 8.0)]), ps, POOL)
    assert raw_of(res, 11) == pytest.approx(0.8)  # context 1, pair decay δ^1


def _history(voter_cats, background_cats):
    """Epoch-0 likes. voter_cats: categories liked by voter 0 (one post each, distinct authors).
    background_cats: categories liked by voter 30 (the rest of the population)."""
    rows, ls = [], []
    pid = 100
    for v, cats in ((0, voter_cats), (30, background_cats)):
        for c in cats:
            rows.append((pid, 2 + (pid % 25), 1.0, c))
            ls.append((v, pid, 1.0))
            pid += 1
    return rows, ls


def test_topic_lift_gives_full_context():
    rows, ls = _history([5] * 10, [6] * 100)  # voter likes cat 5 far more than the population
    ps = posts(rows + [(50, 1, 8.0, 5), (51, 39, 8.0, 6)])
    eng = CommonsEngine(params(), accounts(40))
    eng.run_epoch(likes(ls), ps, POOL)
    res = eng.run_epoch(likes([(0, 50, 8.0), (0, 51, 8.0)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(1.0)
    assert raw_of(res, 51) == pytest.approx(0.25)


def test_average_interest_in_a_big_category_gives_no_context():
    # Voter likes cat 5 as often as everyone else does (lift 1): a random member of the public.
    rows, ls = _history([5] * 5 + [6] * 5, [5] * 50 + [6] * 50)
    ps = posts(rows + [(50, 1, 8.0, 5)])
    eng = CommonsEngine(params(), accounts(40))
    eng.run_epoch(likes(ls), ps, POOL)
    res = eng.run_epoch(likes([(0, 50, 8.0)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(0.25)


def test_partial_lift_interpolates():
    # voter share of cat 5 = 0.5, population share = 4/16 = 0.25 -> lift 2, halfway to ctx_lift 3
    rows, ls = _history([5] * 4 + [6] * 4, [6] * 8)
    ps = posts(rows + [(50, 1, 8.0, 5)])
    eng = CommonsEngine(params(), accounts(40))
    eng.run_epoch(likes(ls), ps, POOL)
    res = eng.run_epoch(likes([(0, 50, 8.0)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(0.25 + 0.75 * 0.5)


def test_too_few_likes_in_category_give_no_context():
    rows, ls = _history([5] * 2, [6] * 100)  # huge lift but only 2 likes
    ps = posts(rows + [(50, 1, 8.0, 5)])
    eng = CommonsEngine(params(), accounts(40))
    eng.run_epoch(likes(ls), ps, POOL)
    res = eng.run_epoch(likes([(0, 50, 8.0)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(0.25)


def test_same_epoch_warmup_does_not_build_context():
    rows, ls = _history([5] * 10, [6] * 100)
    ps = posts(rows + [(50, 1, 1.5, 5)])
    eng = CommonsEngine(params(), accounts(40))
    res = eng.run_epoch(likes(ls + [(0, 50, 1.5)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(0.25)


def test_affinity_window_forgets_old_history():
    rows, ls = _history([5] * 10, [6] * 100)
    ps = posts(rows + [(50, 1, 63.5, 5)])
    eng = CommonsEngine(params(ctx_window_days=30.0), accounts(40))
    eng.run_epoch(likes(ls), ps, POOL)
    for _ in range(8):  # epochs 1..8 with no activity; epoch 9 starts at day 63
        eng.run_epoch(likes([]), ps, POOL)
    res = eng.run_epoch(likes([(0, 50, 63.5)]), ps, POOL)
    assert raw_of(res, 50) == pytest.approx(0.25)


def test_missing_category_column_means_no_topic_context():
    eng = CommonsEngine(params(), accounts(2))
    ps = pd.DataFrame({"post": [10], "author": [1], "created": [1.0]})
    res = eng.run_epoch(likes([(0, 10, 1.0)]), ps, POOL)
    assert raw_of(res, 10) == pytest.approx(0.25)


def test_flag_mode_reports_context_without_changing_weight():
    eng = CommonsEngine(params(like_context="flag"), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0)]), posts([(10, 1, 1.0, 5)]), POOL)
    row = res.likes.set_index("post").loc[10]
    assert row.raw == pytest.approx(1.0) and row.ctx == pytest.approx(0.25)
