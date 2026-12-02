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
