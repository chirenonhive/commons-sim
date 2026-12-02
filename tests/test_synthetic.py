import pandas as pd
import pytest

from commons_sim.synthetic import World, WorldConfig


def small(strategy="none", **kw):
    cfg = WorldConfig(n_honest=200, niche_size=8, n_probes=3, strategy=strategy, seed=1, **kw)
    return World(cfg)


def test_world_is_deterministic_for_a_seed():
    a, b = small(), small()
    la, pa = a.epoch_activity(0)
    lb, pb = b.epoch_activity(0)
    pd.testing.assert_frame_equal(la, lb)
    pd.testing.assert_frame_equal(pa, pb)


def test_likes_fall_inside_the_epoch_and_after_post_creation():
    w = small()
    w.epoch_activity(0)
    likes, posts = w.epoch_activity(1)
    m = likes.merge(posts, on="post")
    assert (m.t >= 7.0).all() and (m.t < 14.0).all()
    assert (m.t >= m.created).all()


@pytest.mark.parametrize("strategy", ["ring", "ring_spam"])
def test_ring_members_like_every_post_of_other_members(strategy):
    w = small(strategy)
    likes, posts = w.epoch_activity(0)
    ring = w.accounts_of(strategy)
    rp = posts[posts.author.isin(ring)]
    rl = likes[likes.voter.isin(ring) & likes.post.isin(rp.post)]
    assert len(rl) == len(rp) * (len(ring) - 1)


def test_spray_bot_likes_every_new_post():
    w = small("spray")
    likes, posts = w.epoch_activity(0)
    bot = w.accounts_of("spray")[0]
    new = posts[(posts.created >= 0) & (posts.created < 7) & (posts.author != bot)]
    assert set(likes[likes.voter == bot].post) >= set(new.post)


def test_sybils_are_tier_one_and_like_the_main_account():
    w = small("sybil", n_sybils=5)
    main, *sybils = w.accounts_of("sybil")
    assert (w.accounts.loc[sybils, "tier"] == 1).all()
    likes, posts = w.epoch_activity(0)
    main_posts = set(posts[posts.author == main].post)
    for s in sybils:
        assert main_posts <= set(likes[likes.voter == s].post)


def test_posts_carry_their_author_topic_as_category():
    w = small()
    _, posts = w.epoch_activity(0)
    topic = w.accounts.topic
    assert (posts.category.to_numpy() == topic[posts.author].to_numpy()).all()


def _bought(strategy, epochs=1, **kw):
    """Likes on the buyer's posts that are not there when the buyer behaves honestly."""
    att, twin = small(strategy, **kw), small(strategy, honest_twin=True, **kw)
    for e in range(epochs):
        la, posts = att.epoch_activity(e)
        lt, _ = twin.epoch_activity(e)
    buyer = att.accounts_of(strategy)[0]
    mine = set(posts[posts.author == buyer].post)
    key = ["voter", "post"]
    a, t = la[la.post.isin(mine)], lt[lt.post.isin(mine)]
    extra = a.merge(t[key], on=key, how="left", indicator=True)
    return extra[extra["_merge"] == "left_only"], buyer, att


def test_topic_buyer_buys_only_from_same_topic_sellers():
    bought, buyer, w = _bought("buyer_topic")
    acc = w.accounts
    n_sellers = int(((acc.kind == "honest") & (acc.tier >= 1) & (acc.topic == acc.topic[buyer])).sum())
    expected = min(w.cfg.buy_likes_per_epoch, n_sellers)
    assert expected - 3 <= len(bought) <= expected  # a seller may already have liked organically
    assert (acc.topic[bought.voter].to_numpy() == acc.topic[buyer]).all()


def test_pool_buyer_uses_fixed_pool_with_warmup_likes():
    bought, buyer, w = _bought("buyer_pool", epochs=2, buy_pool_size=40, warm_likes=3)
    assert len(w.pool_sellers) == 40
    assert set(bought.voter) <= set(w.pool_sellers)
    assert w.paid_actions_per_epoch() == w.cfg.buy_likes_per_epoch + 40 * 3


def test_paid_actions_for_plain_buyer():
    w = small("buyer")
    assert w.paid_actions_per_epoch() == w.cfg.buy_likes_per_epoch


@pytest.mark.parametrize("compliance,expected", [(1.0, 1.0), (0.0, 0.0)])
def test_bribe_compliance_controls_delivered_paid_likes(compliance, expected):
    bought, _, w = _bought("buyer", bribe_compliance=compliance)
    assert len(bought) == pytest.approx(expected * w.cfg.buy_likes_per_epoch, abs=3)


def test_partial_compliance_delivers_about_that_share():
    bought, _, w = _bought("buyer", epochs=1, bribe_compliance=0.5, buy_likes_per_epoch=100)
    assert 30 <= len(bought) <= 70
