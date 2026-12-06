"""Red-team attacker strategies (REDTEAM_1.md) behave as specified."""

import numpy as np
import pandas as pd
import pytest

from commons_sim.engine import CommonsEngine, Params
from commons_sim.experiments import FIX_RULES, make_engine
from commons_sim.synthetic import World, WorldConfig


def small(strategy, **kw):
    cfg = WorldConfig(n_honest=200, niche_size=8, n_probes=3, strategy=strategy, seed=1, **kw)
    return World(cfg)


def test_v03_bundles_every_adopted_decision():
    from commons_sim.experiments import load_config

    eng = load_config("configs/default.toml")["engine"]
    p = make_engine("v0.3", pd.DataFrame({"tier": [1], "stake": [0.0]}), eng).p
    assert (p.ballot_envelope, p.author_min_tier, p.person_keyed) == (True, 1, True)
    assert (p.ring_member_mode, p.decay_mode, p.delta, p.ballot_max_authors) == ("split", "window", 0.6, 50)
    # the published rules don't move
    assert make_engine("v0.1", pd.DataFrame({"tier": [1], "stake": [0.0]}), eng).p.delta == 0.8


def run(w, epochs):
    out = []
    for e in range(epochs):
        likes, posts = w.epoch_activity(e)
        out.append((likes, posts, w.last_ballots.copy()))
    return out


def test_ring_burst_members_like_partners_once_per_period_with_likes_that_leave_the_window():
    w = small("ring_burst", n_ring=5, burst_period=5)
    ring = w.accounts_of("ring_burst")
    hist = run(w, 6)
    for e, (likes, posts, _) in enumerate(hist):
        rl = likes[likes.voter.isin(ring)].merge(posts, on="post")
        assert rl.author.isin(ring).all() and (rl.voter != rl.author).all()
        bursting = {ring[i] for i in range(5) if (e + i) % 5 == 0}
        assert set(rl.voter) <= bursting
        # likes fall in the first 5 days of the epoch, so they are outside the window 5 epochs later
        assert (rl.t < e * 7 + 5).all() and (rl.t >= rl.created).all()
    # every member bursts exactly once in 5 epochs
    voters = [set(likes[likes.voter.isin(ring)].voter) for likes, _, _ in hist[:5]]
    assert sorted(v for s in voters for v in s) == sorted(ring)


def test_ring_spam_flood_likes_few_posts_of_many():
    w = small("ring_spam_flood", n_ring=4, flood_post_rate=20.0, flood_like_posts=2)
    ring = w.accounts_of("ring_spam_flood")
    likes, posts, _ = run(w, 1)[0]
    rl = likes[likes.voter.isin(ring)].merge(posts, on="post")
    per_pair = rl.groupby(["voter", "author"]).size()
    assert (per_pair <= 2).all() and len(per_pair) == 4 * 3
    assert (posts.author.isin(ring)).sum() > 4 * 10  # flooded


def test_self_alt_rotates_over_free_tier0_alts():
    w = small("self_alt", n_alts=50, fill_likes=10, alt_post_rate=3.0)
    acc = w.accounts
    members = w.accounts_of("self_alt")
    main = [m for m in members if acc.role[m] == "main"][0]
    alts = [m for m in members if acc.role[m] == "alt"]
    assert (acc.tier[alts] == 0).all() and (acc.stake[alts] == 0).all() and acc.tier[main] == 2
    liked = []
    for likes, posts, _ in run(w, 5):
        ml = likes[likes.voter == main].merge(posts, on="post")
        assert ml.author.isin(alts).all() and len(ml) <= 10
        assert ml.author.is_unique
        liked += ml.author.tolist()
    assert len(liked) == len(set(liked))  # no alt liked twice within 5 epochs (50 alts / 10 per epoch)


def test_sybil_ballot_sybils_fill_d_v_and_cap_the_main_account():
    w = small("sybil_ballot", n_sybils=4, fill_likes=10)
    acc = w.accounts
    main = [m for m in w.accounts_of("sybil_ballot") if acc.role[m] == "main"][0]
    sybils = [m for m in w.accounts_of("sybil_ballot") if acc.role[m] == "sybil"]
    likes, posts, ballots = run(w, 1)[0]
    assert sorted(ballots.voter) == sorted(sybils) and (ballots.author == main).all()
    assert not ballots.keep_rest.any()
    for s in sybils:
        sl = likes[likes.voter == s].merge(posts, on="post")
        outside = sl[sl.author != main]
        assert len(outside) == 10 and outside.author.is_unique


def test_ring_ballot_has_no_reciprocal_pairs_and_ballots_its_partners():
    w = small("ring_ballot", ballot_ring_size=9, ballot_ring_degree=4, fill_likes=5)
    ring = w.accounts_of("ring_ballot")
    likes, posts, ballots = run(w, 2)[1]
    rl = likes[likes.voter.isin(ring)].merge(posts, on="post")
    inner = rl[rl.author.isin(ring)]
    pairs = set(zip(inner.voter, inner.author))
    assert not any((b, a) in pairs for a, b in pairs)
    assert inner.groupby("voter").author.nunique().max() == 4
    assert set(zip(ballots.voter, ballots.author)) == pairs


def test_buyer_alloc_ballots_only_for_compliant_sellers():
    w = small("buyer_alloc", buy_likes_per_epoch=30, bribe_compliance=0.5)
    (buyer,) = w.accounts_of("buyer_alloc")
    likes, posts, ballots = run(w, 1)[0]
    bought = likes[likes.post.isin(posts.post[posts.author == buyer])]
    assert set(ballots.voter) <= set(bought.voter)
    assert (ballots.author == buyer).all() and ballots.keep_rest.all()
    assert 5 <= len(ballots) <= 25


def test_buyer_pen_records_truth_and_pen_income_is_a_receipt():
    w = small("buyer_pen", buy_likes_per_epoch=20, bribe_compliance=0.5)
    eng = CommonsEngine(Params(ballot_max_authors=50), w.accounts)
    pens = [m for m in w.accounts_of("buyer_pen") if w.accounts.role[m] == "pen"]
    seller_pen = dict(zip(w.pool_sellers, pens))
    assert (w.accounts.tier[pens] == 0).all() and len(w.pool_sellers) == 20
    checked = 0
    for e in range(3):
        likes, posts = w.epoch_activity(e)
        res = eng.run_epoch(likes, posts, 1000.0, ballots=w.last_ballots)
        assert 0 < sum(w.last_compliance.values()) < len(w.last_compliance)
        lk = res.likes[res.likes.valid]
        for sv, c in w.last_compliance.items():
            if set(lk.voter[lk.author == seller_pen[sv]]) != {sv}:
                continue  # someone else also liked the pen publicly; the buyer sees that and skips it
            assert (res.author_income[seller_pen[sv]] > 0) == c
            checked += 1
    assert checked >= 40


def test_grief_likes_every_new_niche_post():
    w = small("grief", n_griefers=5)
    g = w.accounts_of("grief")
    assert (w.accounts.tier[g] == 1).all()
    likes, posts, _ = run(w, 1)[0]
    niche_posts = set(posts.post[posts.author.isin(w.accounts_of("niche"))])
    for x in g:
        assert set(likes.post[likes.voter == x]) == niche_posts


def test_twin_has_no_ballots():
    w = small("sybil_ballot", honest_twin=True)
    _, _, ballots = run(w, 1)[0]
    assert ballots.empty


@pytest.mark.parametrize("rule", sorted(FIX_RULES))
def test_fix_rules_build_engines(rule):
    eng = make_engine(rule, pd.DataFrame({"tier": [2, 2], "stake": [0.0, 0.0]}), {"v02_ballot_max_authors": 50})
    base, ov = FIX_RULES[rule]
    for k, v in ov.items():
        assert getattr(eng.p, k) == v
    assert (eng.p.ballot_max_authors > 0) == (base in ("v0.2", "v0.3", "v0.4"))  # v0.3/v0.4 build on v0.2's ballots


def test_author_min_tier_drops_tier0_authors():
    acc = pd.DataFrame({"tier": [2, 0, 2], "stake": [0.0, 0.0, 0.0]})
    L = pd.DataFrame([(0, 10, 1.0), (0, 11, 1.0)], columns=["voter", "post", "t"])
    P = pd.DataFrame([(10, 1, 1.0), (11, 2, 1.0)], columns=["post", "author", "created"])
    res = CommonsEngine(Params(author_min_tier=1, enable_clusters=False), acc).run_epoch(L, P, 100.0)
    assert res.author_income[1] == 0.0 and res.author_income[2] == pytest.approx(100.0)


def test_two_way_membership_stops_pure_likers_from_flagging_a_community():
    """3 authors like one post of each other per epoch (coverage 1/3); 6 griefers like every post.
    Spec: the griefers join the cluster and push it over both thresholds. Two-way: they don't count."""
    acc = pd.DataFrame({"tier": [2, 2, 2] + [1] * 6, "stake": [0.0] * 9})
    posts, likes = [], []
    for e in range(3):
        for a in range(3):
            for j in range(3):
                pid = 1000 * e + 10 * a + j
                posts.append((pid, a, 7.0 * e + j))
                likes += [(g, pid, 7.0 * e + j + 0.1) for g in range(3, 9)]
                if j == 0:
                    likes += [(v, pid, 7.0 * e + 0.2) for v in range(3) if v != a]
    P = pd.DataFrame(posts, columns=["post", "author", "created"])
    L = pd.DataFrame(likes, columns=["voter", "post", "t"])
    flags = {}
    for two_way in (False, True):
        eng = CommonsEngine(Params(ring_two_way=two_way, pair_discount=0.0), acc)
        for e in range(3):
            res = eng.run_epoch(L[(L.t >= 7 * e) & (L.t < 7 * e + 7)], P[P.created < 7 * e + 7], 100.0)
        flags[two_way] = res.diagnostics["flagged_clusters"]
    assert len(flags[False]) == 1 and flags[True] == []


def _sybil_star(n_sybils=6, epochs=3):
    """Account 0 posts 3 times a week; sybils 1..n like every post (and nothing else)."""
    posts, likes = [], []
    for e in range(epochs):
        for j in range(3):
            pid = 100 * e + j
            posts.append((pid, 0, 7.0 * e + j))
            likes += [(s, pid, 7.0 * e + j + 0.1) for s in range(1, n_sybils + 1)]
    return (pd.DataFrame(posts, columns=["post", "author", "created"]),
            pd.DataFrame(likes, columns=["voter", "post", "t"]))


def _run_epochs(eng, L, P, epochs=3):
    res = None
    for e in range(epochs):
        res = eng.run_epoch(L[(L.t >= 7 * e) & (L.t < 7 * e + 7)], P[P.created < 7 * e + 7], 100.0)
    return res


@pytest.mark.parametrize("mode,flagged", [("spec", True), ("two_way", False), ("split", True)])
def test_sybil_star_is_flagged_unless_pure_likers_are_ignored(mode, flagged):
    P, L = _sybil_star()
    acc = pd.DataFrame({"tier": [2] + [1] * 6, "stake": [0.0] * 7})
    res = _run_epochs(CommonsEngine(Params(ring_member_mode=mode, pair_discount=0.0), acc), L, P)
    assert (res.likes.m_cluster < 1).any() == flagged


def test_split_membership_protects_the_griefed_community_but_discounts_the_griefers():
    acc = pd.DataFrame({"tier": [2, 2, 2] + [1] * 6, "stake": [0.0] * 9})
    posts, likes = [], []
    for e in range(3):
        for a in range(3):
            for j in range(3):
                pid = 1000 * e + 10 * a + j
                posts.append((pid, a, 7.0 * e + j))
                likes += [(g, pid, 7.0 * e + j + 0.1) for g in range(3, 9)]
                if j == 0:
                    likes += [(v, pid, 7.0 * e + 0.2) for v in range(3) if v != a]
    P = pd.DataFrame(posts, columns=["post", "author", "created"])
    L = pd.DataFrame(likes, columns=["voter", "post", "t"])
    res = _run_epochs(CommonsEngine(Params(ring_member_mode="split", pair_discount=0.0), acc), L, P)
    lk = res.likes
    assert (lk.m_cluster[lk.voter < 3] == 1).all()  # members' likes of each other untouched
    assert (lk.m_cluster[lk.voter >= 3] < 1).all()  # griefers' likes discounted


def test_person_keyed_self_likes_through_an_alt_count_nothing():
    acc = pd.DataFrame({"tier": [2, 0, 2], "stake": [0.0] * 3, "person": [0, 0, 2]})
    L = pd.DataFrame([(0, 10, 1.0), (0, 11, 1.0)], columns=["voter", "post", "t"])
    P = pd.DataFrame([(10, 1, 1.0), (11, 2, 1.0)], columns=["post", "author", "created"])
    on = CommonsEngine(Params(person_keyed=True, enable_clusters=False), acc).run_epoch(L, P, 100.0)
    off = CommonsEngine(Params(enable_clusters=False), acc).run_epoch(L, P, 100.0)
    assert on.author_income[1] == 0.0 and off.author_income[1] > 0


def test_person_keyed_pen_names_share_one_decay_counter():
    acc = pd.DataFrame({"tier": [2, 2, 2], "stake": [0.0] * 3, "person": [0, 1, 1]})
    P = pd.DataFrame([(10 + i, 1 + i % 2, 1.0) for i in range(4)], columns=["post", "author", "created"])
    L = pd.DataFrame([(0, 10 + i, 1.0) for i in range(4)], columns=["voter", "post", "t"])
    on = CommonsEngine(Params(person_keyed=True, enable_clusters=False), acc).run_epoch(L, P, 100.0)
    off = CommonsEngine(Params(enable_clusters=False), acc).run_epoch(L, P, 100.0)
    assert on.likes.w.sum() == pytest.approx((1 + .8 + .64 + .512) / 20)
    assert off.likes.w.sum() == pytest.approx(2 * (1 + .8) / 20)


def test_exponential_decay_remembers_a_like_from_five_weeks_ago():
    acc = pd.DataFrame({"tier": [2, 2], "stake": [0.0, 0.0]})
    P = pd.DataFrame([(10, 1, 1.0), (11, 1, 36.0)], columns=["post", "author", "created"])
    empty = pd.DataFrame({"voter": pd.Series(dtype="int64"), "post": pd.Series(dtype="int64"), "t": 0.0})
    out = {}
    for mode in ("window", "exp"):
        eng = CommonsEngine(Params(decay_mode=mode, enable_clusters=False, pair_discount=0.0), acc)
        eng.run_epoch(pd.DataFrame([(0, 10, 1.0)], columns=["voter", "post", "t"]), P, 100.0)
        for _ in range(4):
            eng.run_epoch(empty, P, 100.0)
        res = eng.run_epoch(pd.DataFrame([(0, 11, 36.0)], columns=["voter", "post", "t"]), P, 100.0)
        out[mode] = float(res.likes.raw.iloc[0])
    assert out["window"] == pytest.approx(1.0)  # 35 days ago: outside the 30-day window
    assert out["exp"] == pytest.approx(0.8 ** (0.5 ** (34.0 / 20.79)), rel=1e-6)  # e0 = 35, like at day 1


@pytest.mark.xfail(strict=True, reason="REDTEAM_1.md L2: engine forgets likes after ~37 days, so a re-like counts again")
def test_a_relike_of_the_same_post_never_counts_again():
    acc = pd.DataFrame({"tier": [2, 2], "stake": [0.0, 0.0]})
    P = pd.DataFrame([(10, 1, 0.0)], columns=["post", "author", "created"])
    eng = CommonsEngine(Params(enable_clusters=False, pair_discount=0.0), acc)
    empty = pd.DataFrame({"voter": pd.Series(dtype="int64"), "post": pd.Series(dtype="int64"), "t": 0.0})
    eng.run_epoch(pd.DataFrame([(0, 10, 1.0)], columns=["voter", "post", "t"]), P, 100.0)
    for e in range(1, 6):
        eng.run_epoch(empty, P, 100.0)
    res = eng.run_epoch(pd.DataFrame([(0, 10, 43.0)], columns=["voter", "post", "t"]), P, 100.0)
    assert res.author_income[1] == 0.0  # SPEC §1: only the first like by v on p counts


def test_coverage_over_liked_posts_catches_a_flooding_ring():
    """Content-free ring of 4: each member posts 20 junk posts, partners like 2 of each.
    Spec coverage = 2/20 -> not flagged; coverage over liked posts = 1 -> flagged."""
    n = 4
    acc = pd.DataFrame({"tier": [2] * n, "stake": [0.0] * n})
    posts, likes = [], []
    for e in range(3):
        for a in range(n):
            for j in range(20):
                pid = 1000 * e + 100 * a + j
                posts.append((pid, a, 7.0 * e + 0.1 * j))
                if j < 2:
                    likes += [(v, pid, 7.0 * e + 0.1 * j + 0.01) for v in range(n) if v != a]
    P = pd.DataFrame(posts, columns=["post", "author", "created"])
    L = pd.DataFrame(likes, columns=["voter", "post", "t"])
    flags = {}
    for mode in ("all", "liked"):
        eng = CommonsEngine(Params(ring_cov_mode=mode, pair_discount=0.0), acc)
        for e in range(3):
            res = eng.run_epoch(L[(L.t >= 7 * e) & (L.t < 7 * e + 7)], P[P.created < 7 * e + 7], 100.0)
        flags[mode] = res.diagnostics["flagged_clusters"]
    assert flags["all"] == [] and len(flags["liked"]) == 1
