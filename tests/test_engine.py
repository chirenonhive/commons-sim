"""Behavioural tests for the Commons reward engine (SPEC.md v0.1)."""

import math

import pandas as pd
import pytest

from commons_sim.engine import CommonsEngine, Params, stake_factor

POOL = 1000.0


def accounts(n, tier=2, stake=0.0):
    return pd.DataFrame({"tier": [tier] * n, "stake": [stake] * n})


def posts(rows):
    """rows: list of (post_id, author, created_day)."""
    return pd.DataFrame(rows, columns=["post", "author", "created"])


def likes(rows):
    """rows: list of (voter, post, t_day)."""
    return pd.DataFrame(rows, columns=["voter", "post", "t"])


def params(**kw):
    base = dict(discovery_share=0.0, pair_discount=0.0, enable_clusters=False)
    base.update(kw)
    return Params(**base)


def test_single_like_pays_whole_author_pool_to_author():
    eng = CommonsEngine(params(), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0)]), posts([(10, 1, 0.5)]), POOL)
    assert res.author_income[1] == pytest.approx(POOL)
    assert res.author_income[0] == 0


def test_self_like_has_zero_weight():
    eng = CommonsEngine(params(), accounts(2))
    res = eng.run_epoch(likes([(1, 10, 1.0)]), posts([(10, 1, 0.5)]), POOL)
    assert res.author_income.sum() == 0
    assert res.unallocated == pytest.approx(POOL)


def test_tier_zero_voter_has_zero_weight():
    acc = accounts(3)
    acc.loc[0, "tier"] = 0
    eng = CommonsEngine(params(), acc)
    res = eng.run_epoch(likes([(0, 10, 1.0), (2, 11, 1.0)]), posts([(10, 1, 0.0), (11, 0, 0.0)]), POOL)
    assert res.author_income[1] == 0
    assert res.author_income[0] == pytest.approx(POOL)


def test_stake_factor_has_floor_one_and_cap():
    p = Params()
    assert stake_factor(0.0, p) == 1.0
    assert stake_factor(9000.0, p) == pytest.approx(4.0)
    assert stake_factor(1e9, p) == pytest.approx(4.0)
    wp = Params(variant="whitepaper")
    assert stake_factor(0.0, wp) == 0.0
    assert stake_factor(100.0, wp) == pytest.approx(10.0)


def _one_like_vs_twenty(variant):
    # Voter 0 likes one post by author 1. Voter 2 likes 20 posts by 20 different authors.
    acc = accounts(30, stake=0.0 if variant == "v0.1" else 100.0)
    ps = [(100, 1, 0.0)] + [(200 + i, 3 + i, 0.0) for i in range(20)]
    ls = [(0, 100, 1.0)] + [(2, 200 + i, 1.0) for i in range(20)]
    eng = CommonsEngine(params(variant=variant), acc)
    return eng.run_epoch(likes(ls), posts(ps), POOL)


def test_ceiling_normalization_does_not_inflate_a_single_like():
    res = _one_like_vs_twenty("v0.1")
    assert res.author_income[1] == pytest.approx(POOL / 21)


def test_whitepaper_full_normalization_inflates_a_single_like():
    res = _one_like_vs_twenty("whitepaper")
    assert res.author_income[1] == pytest.approx(POOL / 2)


def test_pair_decay_within_epoch():
    eng = CommonsEngine(params(), accounts(3))
    res = eng.run_epoch(
        likes([(0, 10, 1.0), (0, 11, 2.0), (2, 12, 1.0)]),
        posts([(10, 1, 1.0), (11, 1, 2.0), (12, 0, 1.0)]),  # same age at like time
        POOL,
    )
    w = res.likes.set_index("post")["w"]
    assert w[11] / w[10] == pytest.approx(0.8)


def test_pair_decay_counts_previous_epochs_within_window():
    eng = CommonsEngine(params(), accounts(3))
    ps = posts([(10, 1, 0.0), (11, 1, 8.0)])
    eng.run_epoch(likes([(0, 10, 1.0)]), ps, POOL)
    res = eng.run_epoch(likes([(0, 11, 8.0)]), ps, POOL)
    assert res.likes["raw"].iloc[0] == pytest.approx(0.8)


def test_post_age_decay_half_life():
    eng = CommonsEngine(params(), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0)]), posts([(10, 1, -29.0)]), POOL)
    assert res.likes["raw"].iloc[0] == pytest.approx(0.5)


def test_relike_of_same_post_is_ignored():
    eng = CommonsEngine(params(), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0), (0, 10, 2.0)]), posts([(10, 1, 0.0)]), POOL)
    assert len(res.likes) == 1


def test_per_author_cap_limits_budget_to_one_author():
    # 20 likes on 20 posts of the same author; delta=1 so pair decay does not bind.
    eng = CommonsEngine(params(delta=1.0, per_author_cap=0.25), accounts(2))
    ps = posts([(100 + i, 1, 0.0) for i in range(20)])
    res = eng.run_epoch(likes([(0, 100 + i, 1.0) for i in range(20)]), ps, POOL)
    assert res.likes["w"].sum() == pytest.approx(0.25 * 1.0)


def test_reciprocal_likes_are_discounted():
    eng = CommonsEngine(params(pair_discount=0.5), accounts(2))
    res = eng.run_epoch(likes([(0, 10, 1.0), (1, 11, 1.0)]), posts([(10, 1, 0.0), (11, 0, 0.0)]), POOL)
    assert (res.likes["m_pair"] == 0.5).all()


def _ring_world(coverage_full):
    """5 ring members, each posts 4 times; members like every (or every other) post of the others.
    Ten outsiders like each other's posts so the rest of the graph is not insular."""
    acc = accounts(15)
    ps, ls = [], []
    pid = 0
    member_posts = {m: [] for m in range(5)}
    for m in range(5):
        for k in range(4):
            ps.append((pid, m, 0.0))
            member_posts[m].append(pid)
            pid += 1
    for v in range(5):
        for a in range(5):
            if a == v:
                continue
            for k, p in enumerate(member_posts[a]):
                if coverage_full or (k + v) % 4 == 0:
                    ls.append((v, p, 1.0 + 0.01 * len(ls)))
    for o in range(5, 15):
        ps.append((pid, o, 0.0))
        ls.append(((o + 1 - 5) % 10 + 5, pid, 2.0))
        pid += 1
    return acc, likes(ls), posts(ps)


def test_complete_insular_ring_is_reduced_to_floor():
    acc, ls, ps = _ring_world(coverage_full=True)
    eng = CommonsEngine(params(enable_clusters=True, ring_min_edge_likes=2), acc)
    res = eng.run_epoch(ls, ps, POOL)
    ring = res.likes[res.likes.voter < 5]
    assert ring["m_cluster"].max() == pytest.approx(0.2)


def test_low_coverage_community_is_not_reduced():
    acc, ls, ps = _ring_world(coverage_full=False)
    eng = CommonsEngine(params(enable_clusters=True, ring_min_edge_likes=1), acc)
    res = eng.run_epoch(ls, ps, POOL)
    assert res.likes["m_cluster"].min() == 1.0


def _discovery_world(confirmer_degree):
    """Epoch 0 builds a graph; epoch 1: account 0 likes post P early, then 3 far accounts like it."""
    n = 60
    acc = accounts(n)
    ps, ls = [], []
    pid = 1000
    # Epoch 0: confirmers 10,11,12 each like `confirmer_degree` distinct authors in 30..59.
    for c in (10, 11, 12):
        for k in range(confirmer_degree):
            a = 30 + (c * 7 + k) % 30
            ps.append((pid, a, 0.0))
            ls.append((c, pid, 1.0))
            pid += 1
    # Author 1 and discoverer 0 are connected to each other only.
    ps.append((pid, 1, 0.0))
    ls.append((0, pid, 1.0))
    pid += 1
    target = 5000
    ps.append((target, 1, 7.5))
    # three more new posts in epoch 1 that nobody far away confirms
    for j, author in enumerate((2, 3, 4)):
        ps.append((6000 + j, author, 7.4))
    e1 = [(0, target, 7.6), (10, target, 8.0), (11, target, 8.1), (12, target, 8.2)]
    return acc, likes(ls), likes(e1), posts(ps)


def test_discovery_pays_early_liker_when_far_accounts_confirm():
    acc, l0, l1, ps = _discovery_world(confirmer_degree=5)
    eng = CommonsEngine(params(discovery_share=0.05), acc)
    eng.run_epoch(l0, ps, POOL)
    res = eng.run_epoch(l1, ps, POOL)
    assert res.discovery_income[0] == pytest.approx(0.05 * POOL)


def test_confirmers_with_unknown_distance_do_not_count():
    acc, l0, l1, ps = _discovery_world(confirmer_degree=2)
    eng = CommonsEngine(params(discovery_share=0.05), acc)
    eng.run_epoch(l0, ps, POOL)
    res = eng.run_epoch(l1, ps, POOL)
    assert res.discovery_income.sum() == 0
    # unpaid discovery share goes to authors
    assert res.author_income.sum() == pytest.approx(POOL)


def _spray_vs_picker(scoring):
    """Picker 0 likes only the post that far accounts later confirm. Bot 5 likes all four new posts first."""
    acc, l0, l1, ps = _discovery_world(confirmer_degree=5)
    bot = [(5, 5000, 7.55)] + [(5, 6000 + j, 7.45) for j in range(3)]
    l1 = pd.concat([l1, likes(bot)], ignore_index=True)
    eng = CommonsEngine(params(discovery_share=0.05, discovery_scoring=scoring), acc)
    eng.run_epoch(l0, ps, POOL)
    return eng.run_epoch(l1, ps, POOL)


def test_excess_scoring_pays_picker_and_not_spray_bot():
    res = _spray_vs_picker("excess")
    assert res.discovery_income[0] == pytest.approx(0.05 * POOL)
    assert res.discovery_income[5] == 0


def test_proportional_scoring_pays_spray_bot():
    res = _spray_vs_picker("proportional")
    assert res.discovery_income[5] > 0


def test_reputation_drifts_toward_one():
    acc = accounts(2)
    acc["rep"] = [1.5, 0.5]
    eng = CommonsEngine(params(), acc)
    eng.run_epoch(likes([]), posts([]), POOL)
    factor = (1 - 0.10) ** (7 / 30)
    assert eng.rep[0] == pytest.approx(1 + 0.5 * factor)
    assert eng.rep[1] == pytest.approx(1 - 0.5 * factor)


def test_engine_is_deterministic():
    acc, ls, ps = _ring_world(coverage_full=True)
    r1 = CommonsEngine(params(enable_clusters=True), acc).run_epoch(ls, ps, POOL)
    r2 = CommonsEngine(params(enable_clusters=True), acc).run_epoch(ls, ps, POOL)
    pd.testing.assert_series_equal(r1.author_income, r2.author_income)


def test_ballot_cap_keeps_only_top_k_authors_per_voter():
    # Voter 0 likes 5 authors; older posts weigh less (age decay), so the newest 2 are the top 2.
    ps = posts([(10 + i, 1 + i, -10.0 * i, ) for i in range(5)])
    ls = likes([(0, 10 + i, 1.0) for i in range(5)])
    full = CommonsEngine(params(), accounts(7)).run_epoch(ls, ps, POOL).likes.set_index("post").w
    capped = CommonsEngine(params(ballot_max_authors=2), accounts(7)).run_epoch(ls, ps, POOL).likes.set_index("post").w
    assert capped[10] == pytest.approx(full[10]) and capped[11] == pytest.approx(full[11])
    assert (capped[[12, 13, 14]] == 0).all()
