"""Synthetic social world with honest users and one adversary strategy.

Behaviour is fixed and independent of the reward rules, so the same likes can be fed to
the Hive, whitepaper and v0.1 engines. Each agent draws from its own RNG stream
(seed, epoch, agent), so an attacker and its honest twin (`honest_twin=True`) see the
same honest population and differ only in the attacker's own likes.

Strategies (``WorldConfig.strategy``):
  none        honest population only
  self        one account that posts self_post_rate times a week and likes only its own posts
  ring        n_ring members who like every post of every other member
  ring_camo   ring that likes ~40% of member posts and camouflages with outside likes
  ring_spam   ring whose posts are junk (quality spam_quality) that only the ring likes
  sybil       one main account plus n_sybils Tier 1 accounts that like all its posts
  sybil_camo  same, and each sybil also likes camo_likes popular outside posts per epoch
  spray       a bot that likes every new post within minutes (discovery farming)
  buyer       one account that buys buy_likes_per_epoch likes from random honest sellers (click farm)
  buyer_topic same, but only from honest users active in the buyer's own topic
  buyer_pool  same, from a fixed pool of buy_pool_size hired sellers who are also paid to make
              warm_likes likes on popular posts in the buyer's topic every epoch (to build context)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STRATEGIES = ("none", "self", "ring", "ring_camo", "ring_spam", "sybil", "sybil_camo", "spray", "buyer",
              "buyer_topic", "buyer_pool")


@dataclass
class WorldConfig:
    n_honest: int = 2000
    seed: int = 0
    topics: int = 8
    stake_median: float = 1500.0
    stake_sigma: float = 2.0
    tier_probs: tuple = (0.15, 0.25, 0.45, 0.15)
    poster_frac: float = 0.6
    post_rate_mean: float = 1.5
    like_rate_median: float = 12.0
    like_rate_sigma: float = 0.8
    follows_mean: float = 30.0
    niche_size: int = 15
    n_probes: int = 10
    strategy: str = "none"
    honest_twin: bool = False
    capital: float = 10_000.0
    n_ring: int = 5
    n_sybils: int = 20
    adv_post_rate: float = 3.0
    self_post_rate: float = 35.0  # a Hive-style self-voter posts many short comments to use its mana
    camo_likes: int = 10
    spam_quality: float = 0.02
    buy_likes_per_epoch: int = 50
    buy_pool_size: int = 100
    warm_likes: int = 3
    bribe_compliance: float = 1.0  # share of paid likes the seller actually allocates (private ballots)
    epoch_days: float = 7.0


class World:
    def __init__(self, cfg: WorldConfig):
        if cfg.strategy not in STRATEGIES:
            raise ValueError(f"unknown strategy {cfg.strategy!r}")
        self.cfg = cfg
        rng = np.random.default_rng([cfg.seed, 999_999])
        rows = []
        nh = cfg.n_honest
        tiers = rng.choice(4, size=nh, p=cfg.tier_probs)
        stakes = rng.lognormal(np.log(cfg.stake_median), cfg.stake_sigma, size=nh)
        topics = rng.integers(0, cfg.topics, size=nh)
        quality = rng.beta(2, 5, size=nh)
        posters = rng.random(nh) < cfg.poster_frac
        post_rate = np.where(posters, rng.gamma(1.0, cfg.post_rate_mean / cfg.poster_frac, size=nh), 0.0)
        like_rate = rng.lognormal(np.log(cfg.like_rate_median), cfg.like_rate_sigma, size=nh)
        self.niche_topic = cfg.topics  # an extra topic only niche members care about
        for i in range(nh):
            kind = "niche" if i < cfg.niche_size else "honest"
            rows.append(dict(
                kind=kind,
                tier=2 if kind == "niche" else int(tiers[i]),
                stake=float(stakes[i]),
                topic=self.niche_topic if kind == "niche" else int(topics[i]),
                quality=float(quality[i]),
                post_rate=float(max(post_rate[i], 1.0)) if kind == "niche" else float(post_rate[i]),
                like_rate=float(like_rate[i]),
            ))
        self.q_median = float(np.median(quality))
        self.like_median = cfg.like_rate_median

        def add(kind, n, tier, stake, post_rate, quality=None):
            for _ in range(n):
                rows.append(dict(kind=kind, tier=tier, stake=stake, topic=int(rng.integers(0, cfg.topics)),
                                 quality=self.q_median if quality is None else quality,
                                 post_rate=post_rate, like_rate=self.like_median))

        add("probe", cfg.n_probes, 2, cfg.capital, cfg.adv_post_rate)
        s = cfg.strategy
        if s == "self":
            add(s, 1, 2, cfg.capital, cfg.self_post_rate)
        elif s == "spray":
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate)
        elif s in ("ring", "ring_camo"):
            add(s, cfg.n_ring, 2, cfg.capital / cfg.n_ring, cfg.adv_post_rate)
        elif s == "ring_spam":
            add(s, cfg.n_ring, 2, cfg.capital / cfg.n_ring, cfg.adv_post_rate, quality=cfg.spam_quality)
        elif s in ("sybil", "sybil_camo"):
            add(s, 1, 2, 0.0, cfg.adv_post_rate)
            add(s, cfg.n_sybils, 1, cfg.capital / cfg.n_sybils, 0.0)
        elif s in ("buyer", "buyer_topic", "buyer_pool"):
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate)
        self.accounts = pd.DataFrame(rows)
        self.N = len(self.accounts)
        self.pool_sellers: list[int] = []
        if s == "buyer_pool":
            acc = self.accounts
            cand = acc.index[(acc.kind == "honest") & (acc.tier >= 1)].to_numpy()
            prng = np.random.default_rng([cfg.seed, 777_777])
            self.pool_sellers = sorted(prng.choice(cand, size=min(cfg.buy_pool_size, len(cand)), replace=False).tolist())

        # Follow graph: honest/niche/probe accounts follow ~follows_mean others,
        # preferring good and same-topic authors. Niche members follow each other.
        self.follow = np.zeros((self.N, self.N), dtype=bool)
        acc = self.accounts
        appeal = acc.quality.to_numpy() ** 2 + 0.01
        followers = acc.index[acc.kind.isin(["honest", "niche", "probe"])].to_numpy()
        targets = followers
        for v in followers:
            k = min(rng.poisson(cfg.follows_mean), len(targets) - 1)
            same = acc.topic.to_numpy()[targets] == acc.topic[v]
            p = appeal[targets] * np.where(same, 3.0, 1.0)
            p[targets == v] = 0
            p /= p.sum()
            self.follow[v, rng.choice(targets, size=k, replace=False, p=p)] = True
        niche = acc.index[acc.kind == "niche"].to_numpy()
        self.follow[np.ix_(niche, niche)] = True
        np.fill_diagonal(self.follow, False)

        self.posts = pd.DataFrame({"post": pd.Series(dtype="int64"), "author": pd.Series(dtype="int64"),
                                   "created": pd.Series(dtype="float64"), "quality": pd.Series(dtype="float64"),
                                   "topic": pd.Series(dtype="int64")})
        self._next_post = 0

    # ------------------------------------------------------------------
    def accounts_of(self, kind: str) -> list[int]:
        return self.accounts.index[self.accounts.kind == kind].tolist()

    def _rng(self, epoch: int, agent: int, salt: int = 0):
        return np.random.default_rng([self.cfg.seed, epoch, agent, salt])

    def _make_posts(self, epoch: int) -> pd.DataFrame:
        e0 = epoch * self.cfg.epoch_days
        rows = []
        acc = self.accounts
        for i in acc.index[acc.post_rate > 0]:
            r = self._rng(epoch, i, 1)
            k = r.poisson(acc.post_rate[i])
            for _ in range(k):
                q = float(np.clip(acc.quality[i] * r.lognormal(0, 0.3), 0.01, 1.0))
                rows.append((self._next_post, i, e0 + r.random() * self.cfg.epoch_days, q, int(acc.topic[i])))
                self._next_post += 1
        new = pd.DataFrame(rows, columns=["post", "author", "created", "quality", "topic"])
        return new

    def epoch_activity(self, epoch: int) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Return (likes, all posts so far) for the epoch."""
        cfg = self.cfg
        e0 = epoch * cfg.epoch_days
        e1 = e0 + cfg.epoch_days
        new = self._make_posts(epoch)
        self.posts = pd.concat([self.posts, new], ignore_index=True) if len(self.posts) else new
        cand = self.posts[self.posts.created >= e1 - 30.0].reset_index(drop=True)
        acc = self.accounts
        c_author = cand.author.to_numpy()
        c_created = cand.created.to_numpy()
        c_quality = cand.quality.to_numpy()
        c_topic = cand.topic.to_numpy()
        recency = 0.5 ** ((e1 - c_created) / 3.0) + 0.03
        base = c_quality ** 1.5 * recency
        likes = []

        adversarial = set()
        if cfg.strategy != "none" and not cfg.honest_twin:
            adversarial = set(self.accounts_of(cfg.strategy))

        def honest_likes(v: int):
            r = self._rng(epoch, v, 2)
            topic = acc.topic[v]
            if topic == self.niche_topic:
                tf = np.where(c_topic == topic, 1.0, 0.15)
            else:
                tf = np.where(c_topic == topic, 1.0, np.where(c_topic == self.niche_topic, 0.005, 0.15))
            fol = self.follow[v, c_author]
            w = base * tf * np.where(fol, 5.0, 1.0)
            w[c_author == v] = 0.0
            w[c_created >= e1] = 0.0
            nz = np.count_nonzero(w)
            k = min(r.poisson(acc.like_rate[v]), nz)
            if k == 0:
                return
            pick = r.choice(len(cand), size=k, replace=False, p=w / w.sum())
            start = np.maximum(c_created[pick], e0)
            delay = r.exponential(np.where(fol[pick], 0.3, 1.5))
            t = start + delay
            late = t >= e1
            t[late] = start[late] + r.random(late.sum()) * (e1 - start[late])
            for pp, tt in zip(pick, t):
                likes.append((v, int(cand.post[pp]), float(tt)))

        for v in acc.index:
            if v in adversarial:
                continue
            if acc.kind[v] in ("honest", "niche", "probe") or cfg.honest_twin:
                honest_likes(v)

        if adversarial:
            likes += self._adversary_likes(epoch, cand, new, sorted(adversarial))
        L = pd.DataFrame(likes, columns=["voter", "post", "t"])
        return L, self.posts[["post", "author", "created", "topic"]].rename(columns={"topic": "category"})

    def _popular(self, new: pd.DataFrame, exclude: set, k: int, r) -> pd.DataFrame:
        pool = new[~new.author.isin(exclude)].sort_values("quality", ascending=False).head(max(k * 5, 1))
        if len(pool) == 0:
            return pool
        return pool.iloc[r.choice(len(pool), size=min(k, len(pool)), replace=False)]

    def _adversary_likes(self, epoch, cand, new, members):
        cfg = self.cfg
        e1 = (epoch + 1) * cfg.epoch_days
        out = []
        s = cfg.strategy
        mset = set(members)
        if s == "self":
            (m,) = members
            for _, p in new[new.author == m].iterrows():
                out.append((m, int(p.post), float(p.created) + 0.001))
        elif s in ("ring", "ring_camo", "ring_spam"):
            for v in members:
                r = self._rng(epoch, v, 3)
                for _, p in new[new.author.isin(mset - {v})].iterrows():
                    if s != "ring_camo" or r.random() < 0.4:
                        out.append((v, int(p.post), min(float(p.created) + 0.05, e1 - 1e-6)))
                if s == "ring_camo":
                    for _, p in self._popular(new, mset, cfg.camo_likes, r).iterrows():
                        out.append((v, int(p.post), min(float(p.created) + 0.5, e1 - 1e-6)))
        elif s in ("sybil", "sybil_camo"):
            main, *sybils = members
            main_posts = new[new.author == main]
            for v in sybils:
                r = self._rng(epoch, v, 3)
                for _, p in main_posts.iterrows():
                    out.append((v, int(p.post), min(float(p.created) + 0.05, e1 - 1e-6)))
                if s == "sybil_camo":
                    for _, p in self._popular(new, mset, cfg.camo_likes, r).iterrows():
                        out.append((v, int(p.post), min(float(p.created) + 0.5, e1 - 1e-6)))
        elif s == "spray":
            (m,) = members
            for _, p in new[new.author != m].iterrows():
                out.append((m, int(p.post), float(p.created) + 0.001))
        elif s in ("buyer", "buyer_topic", "buyer_pool"):
            (m,) = members
            r = self._rng(epoch, m, 3)
            acc = self.accounts
            topic = acc.topic[m]
            main_posts = new[new.author == m]
            if s == "buyer_pool":
                sellers = np.asarray(self.pool_sellers)
                warm = new[(new.topic == topic) & (new.author != m)].sort_values("quality", ascending=False)
                warm = warm.head(max(cfg.warm_likes * 5, 1))
                for sv in sellers:
                    if len(warm):
                        pick = warm.iloc[r.choice(len(warm), size=min(cfg.warm_likes, len(warm)), replace=False)]
                        for _, p in pick.iterrows():
                            out.append((int(sv), int(p.post), min(float(p.created) + 0.5, e1 - 1e-6)))
            else:
                mask = (acc.kind == "honest") & (acc.tier >= 1)
                if s == "buyer_topic":
                    mask &= acc.topic == topic
                sellers = acc.index[mask].to_numpy()
            if len(main_posts) and len(sellers):
                chosen = r.choice(sellers, size=min(cfg.buy_likes_per_epoch, len(sellers)), replace=False)
                comply = self._rng(epoch, m, 5).random(len(chosen)) < cfg.bribe_compliance
                for j, sv in enumerate(chosen):
                    if not comply[j]:  # liked publicly, allocated nothing privately
                        continue
                    p = main_posts.iloc[j % len(main_posts)]
                    out.append((int(sv), int(p.post), min(float(p.created) + 0.2, e1 - 1e-6)))
        return out

    def paid_actions_per_epoch(self) -> int:
        """Likes the attacker pays for each epoch (for break-even price per paid action)."""
        s = self.cfg.strategy
        if s in ("buyer", "buyer_topic"):
            return self.cfg.buy_likes_per_epoch
        if s == "buyer_pool":
            return self.cfg.buy_likes_per_epoch + len(self.pool_sellers) * self.cfg.warm_likes
        return 0
