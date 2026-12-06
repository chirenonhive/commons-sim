"""Red team 2 (REDTEAM_2.md): new attacker strategies and fix prototypes aimed at v0.3."""

import dataclasses

import numpy as np
import pandas as pd
import pytest

from commons_sim.engine import CommonsEngine, Params
from commons_sim.experiments import FIX_RULES, load_config, make_engine
from commons_sim.synthetic import World, WorldConfig

ACC1 = pd.DataFrame({"tier": [1], "stake": [0.0]})


def small(strategy, **kw):
    return World(WorldConfig(n_honest=200, niche_size=8, n_probes=3, strategy=strategy, seed=1, **kw))


def likes_of(w, epochs=1):
    out = []
    for e in range(epochs):
        likes, posts = w.epoch_activity(e)
        out.append(likes.merge(posts, on="post"))
    return out


# --- harness ----------------------------------------------------------------
def test_job_overrides_reach_v03_keys():
    eng = load_config("configs/default.toml")["engine"]
    assert make_engine("v0.3", ACC1, {**eng, "_ovr": {"delta": 0.5}}).p.delta == 0.5
    assert make_engine("v0.3", ACC1, eng).p.delta == 0.6


def test_v04_is_the_measured_candidate_package_on_the_spec_partition():
    eng = load_config("configs/default.toml")["engine"]
    p4, cand = make_engine("v0.4", ACC1, eng).p, make_engine("v0.3-rt2", ACC1, eng).p
    # red team 2 measured v0.4's rules as v0.3-rt2 on seeded igraph without follows; v0.4 adds the spec's
    # deterministic Louvain (SPEC §5c) and follow edges in the reputation graph (SPEC §16.8)
    assert p4 == dataclasses.replace(cand, ring_partition="louvain_det", rep_follows=True)
    assert cand.ring_partition == "igraph" and not cand.rep_follows
    assert p4.ring_mutual_pass and p4.person_single_budget and p4.ballot_envelope and p4.delta == 0.6
    assert make_engine("v0.4", ACC1, {**eng, "_ovr": {"delta": 0.5}}).p.delta == 0.5
    p3 = make_engine("v0.3", ACC1, eng).p  # v0.3 doesn't move
    assert not p3.ring_mutual_pass and not p3.person_single_budget and p3.ring_partition == "igraph"


def test_fix_rules_on_top_of_v03_keep_the_v03_package():
    eng = load_config("configs/default.toml")["engine"]
    for rule, (base, ov) in FIX_RULES.items():
        if base != "v0.3":
            continue
        p = make_engine(rule, ACC1, eng).p
        assert p.ballot_envelope and p.person_keyed and p.author_min_tier == 1, rule
        for k, val in ov.items():
            assert getattr(p, k) == val, (rule, k)


# --- supporter_ratio --------------------------------------------------------
def _one_epoch(params, acc, likes, posts):
    return CommonsEngine(params, acc).run_epoch(
        pd.DataFrame(likes, columns=["voter", "post", "t"]),
        pd.DataFrame(posts, columns=["post", "author", "created"]), 100.0)


def test_supporter_ratio_zeroes_an_author_backed_by_one_person_only():
    acc = pd.DataFrame({"tier": [2, 1, 2, 2], "stake": [0.0] * 4})
    posts = [(10, 1, 1.0), (11, 2, 1.0)]
    likes = [(0, 10, 1.0), (0, 11, 1.0), (3, 11, 1.0)]  # author 1: only voter 0; author 2: voters 0 and 3
    on = _one_epoch(Params(supporter_ratio=1.0, enable_clusters=False), acc, likes, posts)
    off = _one_epoch(Params(enable_clusters=False), acc, likes, posts)
    assert off.author_income[1] > 0 and on.author_income[1] == 0.0
    assert on.author_income[2] == pytest.approx(100.0)  # two equal supporters: untouched, gets the pool


def test_supporter_ratio_limits_a_dominant_supporter_to_c_times_the_rest():
    acc = pd.DataFrame({"tier": [2, 2, 1], "stake": [8000.0, 0.0, 0.0]})  # voter 0 budget 1+sqrt(8) ~ 3.8x
    posts = [(10, 2, 1.0), (11, 2, 1.0)]
    likes = [(0, 10, 1.0), (1, 11, 1.0)]
    res = _one_epoch(Params(supporter_ratio=2.0, enable_clusters=False), acc, likes, posts)
    lk = res.likes.set_index("voter").w
    assert lk[0] == pytest.approx(2.0 * lk[1])


def test_person_single_budget_only_the_primary_account_votes():
    acc = pd.DataFrame({"tier": [2, 2, 2], "stake": [0.0] * 3, "person": [0, 0, 2]})
    likes = [(0, 10, 1.0), (1, 11, 1.0)]  # accounts 0 (primary) and 1 (pen-name) of person 0
    posts = [(10, 2, 1.0), (11, 2, 1.0)]
    on = _one_epoch(Params(person_single_budget=True, enable_clusters=False), acc, likes, posts)
    off = _one_epoch(Params(enable_clusters=False), acc, likes, posts)
    assert on.likes.set_index("voter").valid.to_dict() == {0: True, 1: False}
    assert off.likes.valid.all()


def test_supporter_ratio_counts_alts_of_one_person_as_one_supporter():
    acc = pd.DataFrame({"tier": [2, 2, 1], "stake": [0.0] * 3, "person": [0, 0, 2]})
    posts = [(10, 2, 1.0), (11, 2, 1.0)]
    likes = [(0, 10, 1.0), (1, 11, 1.0)]  # accounts 0 and 1 are the same person
    on = _one_epoch(Params(supporter_ratio=1.0, person_keyed=True, enable_clusters=False), acc, likes, posts)
    assert on.author_income[2] == 0.0


# --- strategies ---------------------------------------------------------------
def _grief_core_multipliers(**kw):
    """(multipliers on griefer-to-griefer likes, on niche-to-niche likes) after 6 epochs."""
    w = small("grief_core", n_griefers=6, token_post_rate=2.0)
    g, niche = w.accounts_of("grief_core"), w.accounts_of("niche")
    eng = CommonsEngine(Params(ring_member_mode="split", **kw), w.accounts)
    for e in range(6):
        likes, posts = w.epoch_activity(e)
        res = eng.run_epoch(likes, posts, 100.0 * w.N)
    lk = res.likes
    return (lk[lk.voter.isin(g) & lk.author.isin(g)].m_cluster,
            lk[lk.voter.isin(niche) & lk.author.isin(niche)].m_cluster)


def test_a_reciprocal_pass_catches_a_ring_hidden_in_a_real_community_without_hurting_it():
    gg, nn = _grief_core_multipliers()
    assert (gg == 1.0).all() and (nn == 1.0).all()  # merged into the niche: never tested alone
    gg, nn = _grief_core_multipliers(ring_cov_mode="liked")
    assert (gg < 1.0).all() and (nn < 1.0).all()  # liked-coverage alone flags the niche too (griefing)
    gg, nn = _grief_core_multipliers(ring_mutual_pass=True)
    assert (gg < 1.0).all() and (nn == 1.0).all()  # the ring alone, coverage over the posts it likes


def test_sybil_core_sybils_post_and_receive_a_like_from_the_main_account():
    w = small("sybil_core", n_sybils=6, token_post_rate=2.0)
    m = w.accounts_of("sybil_core")
    main = [x for x in m if w.accounts.role[x] == "main"][0]
    sybils = [x for x in m if w.accounts.role[x] == "sybil"]
    lk = likes_of(w, 2)[1]
    got = set(lk[(lk.voter == main)].author)
    assert set(sybils) == got  # every sybil, even one that posted nothing this epoch
    assert set(sybils) <= set(lk[lk.author == main].voter)  # honest users may like the main too


def test_grief_core_griefers_like_the_niche_and_each_other():
    w = small("grief_core", n_griefers=5, token_post_rate=2.0)
    g = w.accounts_of("grief_core")
    niche = set(w.accounts_of("niche"))
    lk = likes_of(w, 2)[1]
    gl = lk[lk.voter.isin(g)]
    assert set(gl.author) <= niche | set(g)
    for x in g:  # each griefer receives likes from the others
        assert set(gl[gl.author == x].voter) == set(g) - {x}


def test_shared_stake_gives_every_sybil_the_full_capital():
    split = small("sybil", n_sybils=4, capital=8000.0)
    shared = small("sybil", n_sybils=4, capital=8000.0, sybil_stake_mode="shared")
    pick = lambda w: w.accounts.stake[w.accounts.role == "sybil"].to_numpy()
    assert np.allclose(pick(split), 2000.0) and np.allclose(pick(shared), 8000.0)


def test_alt_mutual_likes_gives_every_alt_backers_besides_the_owner():
    w = small("self_alt", n_alts=30, alt_mutual_likes=2, alt_tier=1)
    m = w.accounts_of("self_alt")
    alts = [x for x in m if w.accounts.role[x] == "alt"]
    lk = likes_of(w, 3)[2]
    al = lk[lk.voter.isin(alts)]
    assert len(al) > 0 and set(al.author) <= set(alts) and (al.voter != al.author).all()
