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

Red-team strategies (REDTEAM_1.md):
  ring_burst      ring of real creators that saves up pair decay: each member likes every partner post
                  of the last 30 days once every burst_period epochs (staggered), nothing in between
  ring_spam_flood content-free ring that floods junk posts (flood_post_rate) and likes only
                  flood_like_posts of each partner per epoch, keeping coverage under the threshold
  self_alt        a staked account plus n_alts Tier 0 author accounts (free); it likes fresh alt
                  posts, rotating so every alt is liked at most once per 30 days (no pair decay)
  sybil_ballot    sybil farm under private ballots: each sybil likes the main account and fill_likes
                  outside posts (to fill D_v), then puts the per-author cap on the main account
  ring_ballot     ballot_ring_size real creators; each likes one post of ballot_ring_degree partners
                  (directed, no reciprocal pairs) plus fill_likes outside posts, then caps them
  buyer_alloc     like buyer whose compliant sellers also put the per-author cap on the buyer
  buyer_pen       buyer with one Tier 0 pen-name per hired seller; the pen-name's pool income is a
                  receipt for that seller's private ballot (last_compliance records the truth)
  grief           n_griefers Tier 1 accounts like every post of the honest niche community to push
                  it over the ring-detection thresholds

Red team 2 strategies (REDTEAM_2.md), aimed at v0.3:
  sybil_core      sybil farm whose sybils post token posts that the main account likes, so every sybil
                  receives a like from inside and counts as a cluster core member (split membership)
  grief_core      grief, and the griefers also like each other's token posts so they join the core
Variants via WorldConfig: sybil_stake_mode="shared" (every sybil is counted with the full capital: one
stake moved between accounts, sampled per like), alt_mutual_likes (self_alt: each alt also likes k other
alts' posts, so every alt has supporters besides the owner).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STRATEGIES = ("none", "self", "ring", "ring_camo", "ring_spam", "sybil", "sybil_camo", "spray", "buyer",
              "buyer_topic", "buyer_pool", "ring_burst", "ring_spam_flood", "self_alt", "sybil_ballot",
              "ring_ballot", "buyer_alloc", "buyer_pen", "grief", "sybil_core", "grief_core")
BALLOT_COLUMNS = ["voter", "author", "target", "keep_rest"]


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
    burst_period: int = 5  # ring_burst: epochs between a member's bursts (5 x 7 days > 30-day decay window)
    flood_post_rate: float = 30.0  # ring_spam_flood: junk posts per member per epoch
    flood_like_posts: int = 3  # ring_spam_flood: posts of each partner a member likes per epoch
    n_alts: int = 100  # self_alt: Tier 0 author accounts
    alt_post_rate: float = 1.0
    fill_likes: int = 20  # ballot strategies: outside likes per epoch that fill D_v
    ballot_ring_size: int = 9
    ballot_ring_degree: int = 4  # partners per member; < size / 2 keeps every pair one-directional
    pen_post_rate: float = 3.0  # buyer_pen: posts per pen-name per epoch
    n_griefers: int = 15
    pen_tier: int = 0  # buyer_pen: personhood tier of the pen-names (1 = the buyer pays for personhood)
    alt_tier: int = 0  # self_alt: personhood tier of the alts
    sybil_stake_mode: str = "split"  # "split": capital / n_sybils each; "shared": full capital each
    alt_mutual_likes: int = 0  # self_alt: other alts' posts each alt likes per epoch
    token_post_rate: float = 1.0  # sybil_core / grief_core: posts per sybil / griefer per epoch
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

        def add(kind, n, tier, stake, post_rate, quality=None, role=""):
            for _ in range(n):
                rows.append(dict(kind=kind, tier=tier, stake=stake, topic=int(rng.integers(0, cfg.topics)),
                                 quality=self.q_median if quality is None else quality,
                                 post_rate=post_rate, like_rate=self.like_median, role=role))

        add("probe", cfg.n_probes, 2, cfg.capital, cfg.adv_post_rate)
        s = cfg.strategy
        if s == "self":
            add(s, 1, 2, cfg.capital, cfg.self_post_rate)
        elif s == "spray":
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate)
        elif s in ("ring", "ring_camo", "ring_burst"):
            add(s, cfg.n_ring, 2, cfg.capital / cfg.n_ring, cfg.adv_post_rate)
        elif s == "ring_spam":
            add(s, cfg.n_ring, 2, cfg.capital / cfg.n_ring, cfg.adv_post_rate, quality=cfg.spam_quality)
        elif s == "ring_spam_flood":
            add(s, cfg.n_ring, 2, cfg.capital / cfg.n_ring, cfg.flood_post_rate, quality=cfg.spam_quality)
        elif s in ("sybil", "sybil_camo", "sybil_ballot", "sybil_core"):
            add(s, 1, 2, 0.0, cfg.adv_post_rate, role="main")
            sy_stake = cfg.capital if cfg.sybil_stake_mode == "shared" else cfg.capital / cfg.n_sybils
            add(s, cfg.n_sybils, 1, sy_stake, cfg.token_post_rate if s == "sybil_core" else 0.0, role="sybil")
        elif s in ("buyer", "buyer_topic", "buyer_pool", "buyer_alloc"):
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate)
        elif s == "self_alt":
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate, role="main")
            add(s, cfg.n_alts, cfg.alt_tier, 0.0, cfg.alt_post_rate, quality=cfg.spam_quality, role="alt")
        elif s == "ring_ballot":
            add(s, cfg.ballot_ring_size, 2, cfg.capital / cfg.ballot_ring_size, cfg.adv_post_rate)
        elif s == "buyer_pen":
            add(s, 1, 2, cfg.capital, cfg.adv_post_rate, role="main")
            add(s, cfg.buy_likes_per_epoch, cfg.pen_tier, 0.0, cfg.pen_post_rate, quality=cfg.spam_quality, role="pen")
        elif s == "grief":
            add(s, cfg.n_griefers, 1, cfg.capital / cfg.n_griefers, 0.0)
        elif s == "grief_core":
            add(s, cfg.n_griefers, 1, cfg.capital / cfg.n_griefers, cfg.token_post_rate, quality=cfg.spam_quality)
        self.accounts = pd.DataFrame(rows)
        self.accounts["role"] = self.accounts["role"].fillna("") if "role" in self.accounts else ""
        self.N = len(self.accounts)
        self.pool_sellers: list[int] = []
        self.last_ballots = pd.DataFrame(columns=BALLOT_COLUMNS)
        self.last_compliance: dict[int, bool] = {}
        self._adv_liked: set[tuple[int, int]] = set()
        self._alt_last: dict[int, int] = {}
        if s in ("buyer_pool", "buyer_pen"):
            acc = self.accounts
            cand = acc.index[(acc.kind == "honest") & (acc.tier >= 1)].to_numpy()
            prng = np.random.default_rng([cfg.seed, 777_777])
            size = cfg.buy_pool_size if s == "buyer_pool" else cfg.buy_likes_per_epoch
            self.pool_sellers = sorted(prng.choice(cand, size=min(size, len(cand)), replace=False).tolist())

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
        self.last_ballots = pd.DataFrame(columns=BALLOT_COLUMNS)
        self.last_compliance = {}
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

    def _fill(self, new: pd.DataFrame, exclude: set, k: int, r) -> pd.DataFrame:
        """k good new posts by k distinct outside authors (fresh likes that fill D_v)."""
        pool = new[~new.author.isin(exclude)].sort_values("quality", ascending=False, kind="stable")
        pool = pool.drop_duplicates("author").head(max(k * 5, 1))
        if len(pool) == 0:
            return pool
        return pool.iloc[r.choice(len(pool), size=min(k, len(pool)), replace=False)]

    def _newest_unliked(self, cand: pd.DataFrame, voter: int, author: int):
        ps = cand[cand.author == author].sort_values("created", ascending=False, kind="stable")
        for _, p in ps.iterrows():
            if (voter, int(p.post)) not in self._adv_liked:
                return p
        return None

    def _set_ballots(self, rows) -> None:
        self.last_ballots = pd.DataFrame(rows, columns=BALLOT_COLUMNS)

    def _adversary_likes(self, epoch, cand, new, members):
        cfg = self.cfg
        e0 = epoch * cfg.epoch_days
        e1 = (epoch + 1) * cfg.epoch_days
        out = []
        s = cfg.strategy
        mset = set(members)
        if s in ("ring_burst", "ring_spam_flood", "self_alt", "sybil_ballot", "ring_ballot", "buyer_alloc",
                 "buyer_pen", "grief", "sybil_core", "grief_core"):
            out = self._redteam_likes(epoch, cand, new, members, e0, e1)
            self._adv_liked.update((int(v), int(p)) for v, p, _ in out)
            return out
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

    def _redteam_likes(self, epoch, cand, new, members, e0, e1):
        cfg = self.cfg
        s = cfg.strategy
        mset = set(members)
        role = self.accounts.role
        out: list[tuple[int, int, float]] = []
        ballots: list[tuple[int, int, float, bool]] = []

        def like(v, p, dt):
            out.append((int(v), int(p.post), min(max(float(p.created), e0) + dt, e1 - 1e-6)))

        if s == "ring_burst":
            # A like made before e0 + period*7 - 30 is outside the decay window at the next burst.
            cutoff = min(e0 + cfg.burst_period * cfg.epoch_days - 30.0, e1)
            for i, v in enumerate(members):
                if (epoch + i) % cfg.burst_period:
                    continue
                for p in cand[cand.author.isin(mset - {v})].itertuples(index=False):
                    if max(float(p.created), e0) + 0.01 < cutoff:
                        like(v, p, 0.01)
        elif s == "ring_spam_flood":
            for v in members:
                for u in members:
                    if u == v:
                        continue
                    ps = new[new.author == u].sort_values("created", kind="stable").head(cfg.flood_like_posts)
                    for p in ps.itertuples(index=False):
                        like(v, p, 0.05)
        elif s == "self_alt":
            main = next(m for m in members if role[m] == "main")
            alts = [m for m in members if role[m] == "alt"]
            ap = cand[cand.author.isin(alts) & (cand.created < e1)]
            ap = ap[[(main, int(x)) not in self._adv_liked for x in ap.post]]
            ap = ap.sort_values("created", ascending=False, kind="stable").drop_duplicates("author")
            ap = ap.assign(last=[self._alt_last.get(int(x), -10**6) for x in ap.author])
            ap = ap.sort_values(["last", "created"], ascending=[True, False], kind="stable").head(cfg.fill_likes)
            for p in ap.itertuples(index=False):
                like(main, p, 0.001)
                self._alt_last[int(p.author)] = epoch
            if cfg.alt_mutual_likes > 0:  # alts back each other, so each has supporters besides the owner
                ap_new = new[new.author.isin(alts)]
                n = len(alts)
                for i, v in enumerate(alts):
                    for k in range(1, cfg.alt_mutual_likes + 1):
                        u = alts[(i + k * 7) % n]  # stride 7: no reciprocal pairs for small k
                        for p in ap_new[ap_new.author == u].head(1).itertuples(index=False):
                            like(v, p, 0.01)
        elif s == "sybil_ballot":
            main = next(m for m in members if role[m] == "main")
            sybils = [m for m in members if role[m] == "sybil"]
            for v in sybils:
                r = self._rng(epoch, v, 3)
                mp = new[new.author == main]
                if len(mp) == 0:
                    p = self._newest_unliked(cand, v, main)
                    mp = new.iloc[0:0] if p is None else pd.DataFrame([p])
                for p in mp.itertuples(index=False):
                    like(v, p, 0.05)
                for p in self._fill(new, mset, cfg.fill_likes, r).itertuples(index=False):
                    like(v, p, 0.5)
                ballots.append((v, main, 1.0, False))
        elif s == "ring_ballot":
            n = len(members)
            for i, v in enumerate(members):
                r = self._rng(epoch, v, 3)
                for k in range(1, cfg.ballot_ring_degree + 1):
                    u = members[(i + k) % n]
                    p = self._newest_unliked(cand, v, u)
                    if p is not None:
                        out.append((int(v), int(p.post), min(max(float(p.created), e0) + 0.05, e1 - 1e-6)))
                        ballots.append((v, u, 1.0, False))
                for p in self._fill(new, mset, cfg.fill_likes, r).itertuples(index=False):
                    like(v, p, 0.5)
        elif s == "buyer_alloc":
            (m,) = members
            r = self._rng(epoch, m, 3)
            acc = self.accounts
            main_posts = new[new.author == m]
            sellers = acc.index[(acc.kind == "honest") & (acc.tier >= 1)].to_numpy()
            if len(main_posts) and len(sellers):
                chosen = r.choice(sellers, size=min(cfg.buy_likes_per_epoch, len(sellers)), replace=False)
                comply = self._rng(epoch, m, 5).random(len(chosen)) < cfg.bribe_compliance
                for j, sv in enumerate(chosen):
                    if not comply[j]:
                        continue
                    like(sv, main_posts.iloc[j % len(main_posts)], 0.2)
                    ballots.append((int(sv), m, 1.0, True))
        elif s == "buyer_pen":
            main = next(m for m in members if role[m] == "main")
            pens = [m for m in members if role[m] == "pen"]
            comply = self._rng(epoch, main, 5).random(len(self.pool_sellers)) < cfg.bribe_compliance
            for j, sv in enumerate(self.pool_sellers):
                p = self._newest_unliked(cand, sv, pens[j % len(pens)])
                if p is None:
                    continue
                like(sv, p, 0.2)
                ballots.append((int(sv), pens[j % len(pens)], 1.0 if comply[j] else 0.0, True))
                self.last_compliance[int(sv)] = bool(comply[j])
        elif s == "grief":
            niche_posts = new[new.author.isin(self.accounts_of("niche"))]
            for g in members:
                for p in niche_posts.itertuples(index=False):
                    like(g, p, 0.1)
        elif s == "sybil_core":  # sybil farm + main likes each sybil's newest post (sybils join the core)
            main = next(m for m in members if role[m] == "main")
            sybils = [m for m in members if role[m] == "sybil"]
            for p in new[new.author == main].itertuples(index=False):
                for v in sybils:
                    like(v, p, 0.05)
            for u in sybils:
                p = self._newest_unliked(cand, main, u)  # a quiet sybil: its newest post not yet liked
                if p is not None:
                    out.append((int(main), int(p.post), min(max(float(p.created), e0) + 0.05, e1 - 1e-6)))
        elif s == "grief_core":  # griefers like the niche and each other's newest post
            niche_posts = new[new.author.isin(self.accounts_of("niche"))]
            for g in members:
                for p in niche_posts.itertuples(index=False):
                    like(g, p, 0.1)
                for p in new[new.author.isin(mset - {g})].sort_values("created", kind="stable") \
                        .drop_duplicates("author").itertuples(index=False):
                    like(g, p, 0.1)
        self._set_ballots(ballots)
        return out

    def paid_actions_per_epoch(self) -> int:
        """Likes the attacker pays for each epoch (for break-even price per paid action)."""
        s = self.cfg.strategy
        if s in ("buyer", "buyer_topic", "buyer_alloc", "buyer_pen"):
            return self.cfg.buy_likes_per_epoch
        if s == "buyer_pool":
            return self.cfg.buy_likes_per_epoch + len(self.pool_sellers) * self.cfg.warm_likes
        return 0
