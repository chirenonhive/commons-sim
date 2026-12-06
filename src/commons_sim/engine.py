"""Commons Creator Pool engine. Implements SPEC.md v0.1 (and the whitepaper rules
for comparison, ``variant="whitepaper"``).

Accounts are integer ids 0..N-1. Time is in days (float). Epoch e covers
[e * epoch_days, (e + 1) * epoch_days).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, fields
from typing import Any

import igraph as ig
import numpy as np
import pandas as pd
import scipy.sparse as sp

from commons_sim.clustering import louvain_det


@dataclass
class Params:
    variant: str = "v0.1"  # "v0.1" or "whitepaper"
    epoch_days: float = 7.0
    tier_mult: tuple = (0.0, 0.5, 1.0, 1.0)
    stake_unit: float = 1000.0
    stake_cap: float = 4.0
    wp_stake_cap: float = 316.0  # whitepaper: min(sqrt(S), C), C = sqrt(100k COM)
    delta: float = 0.8
    decay_window_days: float = 30.0
    age_half_life: float = 30.0
    full_likes_per_epoch: float = 20.0
    per_author_cap: float = 0.25
    pair_discount: float = 0.5
    enable_clusters: bool = True
    ring_window_days: float = 30.0
    ring_min_edge_likes: int = 2
    ring_min_size: int = 3
    ring_insularity: float = 0.7
    ring_coverage: float = 0.5
    ring_floor: float = 0.2
    discovery_share: float = 0.0  # v0.1: removed (SPEC §7); 0.05 in the whitepaper
    discovery_max_likers: int = 20
    discovery_min_confirmers: int = 3
    discovery_min_degree: int = 5
    discovery_max_age_days: float = 30.0
    discovery_scoring: str = "excess"  # "excess" (v0.1), "proportional" (v0.1 draft); whitepaper = equal split
    discovery_hub_degree: int = 1000  # accounts with more partners than this are "near" everyone
    rep_gain: float = 0.002
    rep_drift_per_month: float = 0.10
    rep_max: float = 1.5
    rep_min: float = 0.5
    like_context: str = "none"  # "none" (v0.1) or "affinity" (v0.2 proposal, SPEC §3a)
    ctx_new: float = 0.25  # weight of a like with no context (stranger to author and topic)
    ctx_lift: float = 3.0  # voter's category share / population share that gives full context
    ctx_min_likes: int = 3  # likes in the category (window) needed for any topic context
    ctx_window_days: float = 30.0
    ballot_max_authors: int = 0  # v0.2 private ballots: max authors a voter supports per epoch (0 = no limit)
    # Red-team prototypes (REDTEAM_1.md). All default off; existing rules are unchanged.
    ballot_envelope: bool = False  # fix: a private ballot can't give an author more than v0.1's default weight
    ballot_fans: bool = False  # every voter edits their ballot: D_v split by like counts (no pair decay), capped
    min_author_supporters: int = 0  # fix: authors with fewer distinct supporting voters in the epoch get nothing
    author_min_tier: int = 0  # fix: authors below this personhood tier receive no pool income
    ring_cov_mode: str = "all"  # "all" (SPEC §5b) or "liked": coverage over member posts with >= 1 internal like
    ring_two_way: bool = False  # fix: a cluster member counts only if it also receives likes from the cluster
    # "spec" | "two_way" (= ring_two_way) | "split": flag the core (members who receive likes from
    # inside) on its own; pure likers' likes are discounted when the full cluster is flagged
    ring_member_mode: str = "spec"
    person_keyed: bool = False  # decision 2: pair decay, per-author cap and self-likes keyed to the person
    decay_mode: str = "window"  # "window" (SPEC §3: count in the last 30 days) or "exp" (weighted count)
    decay_half_life_days: float = 20.79  # exp: 30 * ln 2, so a steady like rate gives the same count
    decay_horizon_days: float = 60.0  # exp: likes older than this are forgotten
    # Red team 2 prototypes (REDTEAM_2.md). All default off.
    # A person's support for an author over the ring window counts at most supporter_ratio x what all
    # other persons gave that author (0 = off). Targets paid alts / pen-names backed by one owner.
    supporter_ratio: float = 0.0
    # SPEC §14.3: one voting budget per person; only the person's primary (lowest-id) account votes
    person_single_budget: bool = False
    # REDTEAM_2 (camouflaged rings): a second detection pass on the graph of reciprocated likes only
    ring_mutual_pass: bool = False
    # REDTEAM_2 (sparse rings): also flag clusters whose insularity exceeds this, whatever their coverage
    # (0 = off). Sparse content-free rings keep coverage low by liking only a few members each.
    ring_insularity_alone: float = 0.0
    # Partition algorithm for ring detection: "igraph" (seeded igraph multilevel, every result up to
    # red team 2) or "louvain_det" (SPEC §5c deterministic Louvain, rule v0.4 and the chain)
    ring_partition: str = "igraph"
    # Reputation graph G (SPEC_v0.4 §6.11): also connect follower and followed account (Yan, after the
    # Phase 0 review); follows come from set_follows()
    rep_follows: bool = False
    seed: int = 0

    @property
    def wp(self) -> bool:
        return self.variant == "whitepaper"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Params":
        names = {f.name for f in fields(cls)}
        kw = {k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k in names}
        return cls(**kw)


def stake_factor(stake, p: Params):
    s = np.maximum(np.asarray(stake, dtype=float), 0.0)
    if p.wp:
        out = np.minimum(np.sqrt(s), p.wp_stake_cap)
    else:
        out = np.minimum(1.0 + np.sqrt(s / p.stake_unit), p.stake_cap)
    return float(out) if out.ndim == 0 else out


@dataclass
class EpochResult:
    author_income: pd.Series
    discovery_income: pd.Series
    likes: pd.DataFrame
    unallocated: float
    diagnostics: dict = field(default_factory=dict)


class CommonsEngine:
    def __init__(self, params: Params, accounts: pd.DataFrame):
        self.p = params
        self.N = len(accounts)
        self.tier = accounts["tier"].to_numpy(dtype=int).copy()
        self.stake = accounts["stake"].to_numpy(dtype=float).copy()
        self.rep = (
            accounts["rep"].to_numpy(dtype=float).copy() if "rep" in accounts else np.ones(self.N)
        )
        # person behind each account (decision 2, `person_keyed`); default: every account its own person
        self.person = (accounts["person"].to_numpy(dtype=np.int64).copy() if "person" in accounts
                       else np.arange(self.N, dtype=np.int64))
        self.epoch = 0
        self.history = pd.DataFrame(
            {
                "voter": pd.Series(dtype="int64"),
                "post": pd.Series(dtype="int64"),
                "author": pd.Series(dtype="int64"),
                "t": pd.Series(dtype="float64"),
                "w": pd.Series(dtype="float64"),
                "valid": pd.Series(dtype="bool"),
                "category": pd.Series(dtype="int64"),
            }
        )
        self.recent_posts = pd.DataFrame(
            {"post": pd.Series(dtype="int64"), "author": pd.Series(dtype="int64"),
             "created": pd.Series(dtype="float64")}
        )
        self._tmult = np.asarray(self.p.tier_mult, dtype=float)
        self.follows = pd.DataFrame({"follower": pd.Series(dtype="int64"), "following": pd.Series(dtype="int64"),
                                     "t_on": pd.Series(dtype="float64"), "t_off": pd.Series(dtype="float64")})

    # -- helpers -----------------------------------------------------------
    def budget(self) -> np.ndarray:
        return self._tmult[self.tier] * self.rep * stake_factor(self.stake, self.p)

    def set_stake(self, stake: np.ndarray) -> None:
        self.stake = np.asarray(stake, dtype=float).copy()

    def set_tier(self, tier: np.ndarray) -> None:
        self.tier = np.asarray(tier, dtype=int).copy()

    def set_person(self, person: np.ndarray) -> None:
        self.person = np.asarray(person, dtype=np.int64).copy()

    def set_follows(self, follows: pd.DataFrame) -> None:
        """Follow intervals: columns follower, following, t_on (day the follow was made) and optionally
        t_off (day it was removed; missing = never). Used for G when `rep_follows`."""
        f = follows.copy()
        if "t_off" not in f:
            f["t_off"] = np.inf
        self.follows = f[["follower", "following", "t_on", "t_off"]].astype(
            {"follower": "int64", "following": "int64", "t_on": "float64", "t_off": "float64"})

    def _follow_edges(self, e0: float) -> pd.DataFrame:
        """Follows in effect at e0 whose follower has tier >= 1 this epoch, as voter/author pairs."""
        f = self.follows
        if f.empty:
            return pd.DataFrame({"voter": pd.Series(dtype="int64"), "author": pd.Series(dtype="int64")})
        f = f[(f.t_on < e0) & (f.t_off >= e0) & (f.follower != f.following)]
        f = f[self._tmult[self.tier[f.follower.to_numpy()]] > 0]
        return pd.DataFrame({"voter": f.follower.to_numpy(), "author": f.following.to_numpy()})

    def _adjacency(self, df: pd.DataFrame) -> sp.csr_matrix:
        if df.empty:
            return sp.csr_matrix((self.N, self.N), dtype=np.float32)
        pairs = df[["voter", "author"]].drop_duplicates().to_numpy()
        r = np.concatenate([pairs[:, 0], pairs[:, 1]])
        c = np.concatenate([pairs[:, 1], pairs[:, 0]])
        A = sp.csr_matrix((np.ones(len(r), dtype=np.float32), (r, c)), shape=(self.N, self.N))
        A.data[:] = 1.0  # duplicates summed -> clamp to 1
        return A

    @staticmethod
    def _pair_key(a, b):
        return np.asarray(a, dtype=np.int64) * (1 << 31) + np.asarray(b, dtype=np.int64)

    # -- main --------------------------------------------------------------
    def run_epoch(self, likes: pd.DataFrame, posts: pd.DataFrame, pool: float,
                  ballots: pd.DataFrame | None = None) -> EpochResult:
        """`ballots` (v0.2 only, ignored unless ballot_max_authors > 0): edited private ballots,
        columns voter, author, target (requested weight as a share of B_v; 0 drops the author),
        keep_rest (True: the rest of D_v stays on the voter's other liked authors, scaled down;
        False: it is not allocated). Rows are in priority order. Voters not listed keep the
        automatic default ballot (v0.1 weights)."""
        p = self.p
        e0 = self.epoch * p.epoch_days
        e1 = e0 + p.epoch_days
        zeros = pd.Series(np.zeros(self.N), index=pd.RangeIndex(self.N))

        if "category" in posts:
            posts = posts[["post", "author", "created", "category"]]
        else:
            posts = posts[["post", "author", "created"]].assign(category=-1)
        new_recent = posts[(posts.created >= e1 - p.ring_window_days) & (posts.created < e1)]
        self.recent_posts = (
            pd.concat([self.recent_posts, new_recent], ignore_index=True)
            .drop_duplicates("post")
        )
        self.recent_posts = self.recent_posts[self.recent_posts.created >= e1 - p.ring_window_days]

        L = likes[["voter", "post", "t"]].merge(posts, on="post", how="inner")
        L = L.sort_values("t", kind="stable").drop_duplicates(["voter", "post"])
        if not self.history.empty and not L.empty:
            seen = self._pair_key(self.history.voter, self.history.post)
            L = L[~np.isin(self._pair_key(L.voter, L.post), seen)]
        L = L.reset_index(drop=True)
        v = L.voter.to_numpy(dtype=np.int64)
        a = L.author.to_numpy(dtype=np.int64)
        # decision 2: one decay counter, one per-author cap and the self-like rule per *person*
        ak = self.person[a] if p.person_keyed else a
        vk = self.person[v] if p.person_keyed else v
        valid = (self._tmult[self.tier[v]] > 0) & (vk != ak)
        if p.person_single_budget and len(v):
            primary = pd.Series(np.arange(self.N)).groupby(self.person).transform("min").to_numpy()
            valid &= primary[v] == v
        L["valid"] = valid
        L["ak"] = ak

        # --- pair decay count n(v, a) ---------------------------------------
        H = self.history
        if p.decay_mode == "exp":  # weighted count: each earlier like counts 0.5^(age / half-life)
            hv = H[H.valid & (H.t >= e0 - p.decay_horizon_days)]
            hv = hv.assign(ak=self.person[hv.author.to_numpy()] if p.person_keyed else hv.author,
                           x=0.5 ** ((e0 - hv.t) / p.decay_half_life_days))
            prev = hv.groupby(["voter", "ak"]).x.sum().rename("n_prev")
        else:
            hv = H[H.valid & (H.t >= e0 - p.decay_window_days)]
            hv = hv.assign(ak=self.person[hv.author.to_numpy()] if p.person_keyed else hv.author)
            prev = hv.groupby(["voter", "ak"]).size().rename("n_prev")
        L = L.join(prev, on=["voter", "ak"])
        L["n_prev"] = L["n_prev"].fillna(0)
        L["n_cur"] = 0
        if valid.any():
            L.loc[L.valid, "n_cur"] = L[L.valid].groupby(["voter", "ak"]).cumcount()
        n = (L.n_prev + L.n_cur).to_numpy(dtype=float)
        age = np.maximum(0.0, L.t.to_numpy() - L.created.to_numpy())
        raw = np.where(valid, p.delta ** n * 0.5 ** (age / p.age_half_life), 0.0)
        ctx = np.ones(len(L))
        if p.like_context in ("affinity", "flag") and len(L):
            ctx = self._context(L, v, a, e0)
            if p.like_context == "affinity":  # "flag": compute and report only (jury trigger)
                raw = raw * ctx
        L["ctx"] = ctx
        L["raw"] = raw

        # --- budget normalization (§4) -------------------------------------
        B = self.budget()
        u = raw / p.full_likes_per_epoch
        U = np.bincount(v, weights=u, minlength=self.N) if len(v) else np.zeros(self.N)
        if p.wp:
            scale = np.divide(1.0, U, out=np.zeros(self.N), where=U > 0)
        else:
            scale = 1.0 / np.maximum(1.0, U)
        w = B[v] * u * scale[v] if len(v) else np.zeros(0)
        if not p.wp and len(v):
            L["w0"] = w
            pair_sum = L.groupby(["voter", "ak"])["w0"].transform("sum").to_numpy()
            limit = p.per_author_cap * B[v]
            over = pair_sum > limit
            factor = np.ones_like(w)
            factor[over] = limit[over] / pair_sum[over]
            w = w * factor
            L = L.drop(columns="w0")
        if p.ballot_max_authors > 0 and len(v) and not p.wp:
            if p.ballot_fans:
                w = self._fan_ballots(v, a, w, B, valid)
            if ballots is not None and len(ballots):
                w = self._apply_ballots(v, a, w, B, ballots)
        if p.ballot_max_authors > 0 and len(v):
            # Private-ballot size limit: each voter keeps only their top-K authors this epoch.
            pa = pd.DataFrame({"voter": v, "author": a, "w": w}).groupby(["voter", "author"], sort=True).w.sum()
            pa = pa.reset_index().sort_values(["voter", "w", "author"], ascending=[True, False, True], kind="stable")
            keep = pa[pa.groupby("voter").cumcount() < p.ballot_max_authors]
            ok = np.isin(self._pair_key(v, a), self._pair_key(keep.voter, keep.author))
            w = np.where(ok, w, 0.0)

        # --- ring detection (§5) --------------------------------------------
        win = pd.concat(
            [H[H.valid & (H.t >= e1 - p.ring_window_days)][["voter", "post", "author"]],
             L[L.valid][["voter", "post", "author"]]],
            ignore_index=True,
        )
        m_pair = np.ones(len(L))
        if p.pair_discount > 0 and len(win):
            cnt = win.groupby(["voter", "author"]).size()
            c_va = cnt.reindex(pd.MultiIndex.from_arrays([v, a])).to_numpy()
            c_av = cnt.reindex(pd.MultiIndex.from_arrays([a, v])).to_numpy()
            c_va = np.nan_to_num(c_va, nan=0.0)
            c_av = np.nan_to_num(c_av, nan=0.0)
            recip = np.divide(np.minimum(c_va, c_av), c_va, out=np.zeros(len(L)), where=c_va > 0)
            m_pair = np.where(valid, 1.0 - p.pair_discount * recip, 1.0)
        m_cluster = np.ones(len(L))
        flagged = []
        if p.enable_clusters and len(win):
            m_cluster, flagged = self._cluster_multipliers(win, v, a, e1)
        L["m_pair"] = m_pair
        L["m_cluster"] = m_cluster
        w = w * m_pair * m_cluster
        if p.supporter_ratio > 0 and len(w):
            w = w * self._supporter_factor(H, L, v, w, e1)
        if p.author_min_tier > 0 and len(w):
            w = np.where(self.tier[a] >= p.author_min_tier, w, 0.0)
        if p.min_author_supporters > 0 and len(w):
            sup = pd.DataFrame({"voter": v[w > 0], "author": a[w > 0]}).drop_duplicates().groupby("author").size()
            ok_auth = sup[sup >= p.min_author_supporters].index.to_numpy()
            w = np.where(np.isin(a, ok_auth), w, 0.0)
        L["w"] = w

        # --- discovery (§6, §7) ---------------------------------------------
        disc = np.zeros(self.N)
        disc_pool = p.discovery_share * pool
        confirmers_per_author = np.zeros(self.N)
        paid = 0.0
        if len(L):
            G = H[H.valid & (H.t >= e0 - p.ring_window_days) & (H.t < e0)]
            if p.rep_follows:
                G = pd.concat([G[["voter", "author"]], self._follow_edges(e0)], ignore_index=True)
            A = self._adjacency(G)
            deg = np.asarray(A.sum(axis=1)).ravel()
            cand = L.valid.to_numpy() & (w > 0)
            if not p.wp:
                cand &= deg[v] >= p.discovery_min_degree
                cand &= (deg[v] <= p.discovery_hub_degree) & (deg[a] <= p.discovery_hub_degree)
            far = np.zeros(len(L), dtype=bool)
            idx = np.flatnonzero(cand)
            if len(idx):
                far[idx] = self._is_far(A, v[idx], a[idx])
            L["confirm"] = far
            conf = L[far]
            # reputation input: distinct distant confirmers per author
            if len(conf):
                dc = conf.drop_duplicates(["voter", "author"]).groupby("author").size()
                confirmers_per_author[dc.index.to_numpy()] = dc.to_numpy()
            if not p.wp and p.discovery_scoring == "excess":
                disc, paid = self._discovery_excess(L, conf, posts, e0, e1, disc_pool)
                conf = conf.iloc[0:0]  # handled
            else:
                conf = conf[conf.created >= e1 - p.discovery_max_age_days]
            if len(conf) and disc_pool > 0:
                g = conf.groupby("post").agg(nconf=("voter", "nunique"), D=("w", "sum"), t_first=("t", "min"))
                g = g[g.nconf >= p.discovery_min_confirmers]
                if len(g):
                    allv = pd.concat(
                        [H[H.valid][["voter", "post", "t", "w"]], L[L.valid][["voter", "post", "t", "w"]]],
                        ignore_index=True,
                    )
                    allv = allv[allv.post.isin(g.index)].sort_values("t", kind="stable")
                    allv["rank"] = allv.groupby("post").cumcount()
                    allv = allv.join(g, on="post")
                    dsc = allv[(allv["rank"] < p.discovery_max_likers) & (allv.t < allv.t_first)]
                    if len(dsc):
                        if p.wp:
                            per_post = dsc.groupby("post").size()
                            share = dsc.D / per_post.reindex(dsc.post).to_numpy()
                        else:
                            share = dsc.w * dsc.D
                        tot = share.sum()
                        if tot > 0:
                            amt = disc_pool * share / tot
                            disc = np.bincount(dsc.voter.to_numpy(dtype=np.int64), weights=amt.to_numpy(), minlength=self.N)
                            paid = disc_pool
        else:
            L["confirm"] = False

        # --- author pool (§7) -------------------------------------------------
        author_pool = pool - paid
        Wsum = w.sum() if len(w) else 0.0
        if Wsum > 0:
            ainc = np.bincount(a, weights=author_pool * w / Wsum, minlength=self.N)
            unallocated = 0.0
        else:
            ainc = np.zeros(self.N)
            unallocated = author_pool

        # --- reputation (§8) ---------------------------------------------------
        drift = (1 - p.rep_drift_per_month) ** (p.epoch_days / 30.0)
        self.rep = 1.0 + (self.rep - 1.0) * drift
        self.rep = np.clip(self.rep + p.rep_gain * confirmers_per_author, p.rep_min, p.rep_max)

        # --- history ---------------------------------------------------------
        keep = max(p.decay_window_days, p.ring_window_days, p.discovery_max_age_days, p.ctx_window_days,
                   p.decay_horizon_days if p.decay_mode == "exp" else 0.0) + p.epoch_days
        if len(L):
            self.history = pd.concat(
                [self.history, L[["voter", "post", "author", "t", "w", "valid", "category"]]], ignore_index=True
            )
        self.history = self.history[self.history.t >= e1 - keep].reset_index(drop=True)
        self.epoch += 1

        return EpochResult(
            author_income=pd.Series(ainc, index=zeros.index),
            discovery_income=pd.Series(disc, index=zeros.index),
            likes=L,
            unallocated=unallocated,
            diagnostics={"flagged_clusters": flagged, "discovery_paid": paid},
        )

    # -- internals ---------------------------------------------------------
    def _supporter_factor(self, H: pd.DataFrame, L: pd.DataFrame, v: np.ndarray, w: np.ndarray,
                          e1: float) -> np.ndarray:
        """REDTEAM_2 candidate: over the ring window (history + this epoch), one person's support for
        an author (by person when person_keyed) counts at most supporter_ratio x the support from
        everyone else. Returns a factor per current like."""
        p = self.p
        hw = H[H.valid & (H.t >= e1 - p.ring_window_days) & (H.w > 0)]
        pk = (lambda x: self.person[np.asarray(x, dtype=np.int64)]) if p.person_keyed else \
            (lambda x: np.asarray(x, dtype=np.int64))
        cur = pd.DataFrame({"vp": pk(v), "ap": L.ak.to_numpy(), "w": w})
        past = pd.DataFrame({"vp": pk(hw.voter.to_numpy()), "ap": pk(hw.author.to_numpy()), "w": hw.w.to_numpy()})
        own = pd.concat([past, cur], ignore_index=True).groupby(["vp", "ap"]).w.sum()
        tot = own.groupby(level=1).sum()
        o = own.reindex(pd.MultiIndex.from_arrays([cur.vp, cur.ap])).to_numpy()
        t = tot.reindex(cur.ap).to_numpy()
        f = np.divide(p.supporter_ratio * (t - o), o, out=np.ones(len(cur)), where=o > 0)
        return np.clip(f, 0.0, 1.0)

    def _apply_ballots(self, v: np.ndarray, a: np.ndarray, w: np.ndarray, B: np.ndarray,
                       ballots: pd.DataFrame) -> np.ndarray:
        """PRIVATE_ALLOCATION.md rules 1-3 for voters who edit their ballot: support only for
        authors liked (validly) this epoch, total <= D_v (the voter's v0.1 weight), at most
        per_author_cap * B_v per author. With ballot_envelope, also at most the author's
        default (v0.1) weight. Self-support is not allowed (the spec is silent, see REDTEAM_1.md).
        Returns per-like weights rescaled so each (voter, author) sums to the ballot entry."""
        p = self.p
        pa = pd.DataFrame({"voter": v, "author": a, "w": w}).groupby(["voter", "author"], sort=False).w.sum()
        D = pa.groupby(level=0).sum()
        bal = ballots[ballots.voter.isin(D.index)]
        if bal.empty:
            return w
        fk, fv = [], []
        for u, g in bal.groupby("voter", sort=True):
            d_u = pa.loc[u]
            Du = float(D[u])
            used = 0.0
            b: dict[int, float] = {}
            for row in g.itertuples(index=False):
                au = int(row.author)
                if au == u or au in b or au not in d_u.index or d_u[au] <= 0:
                    continue
                x = min(max(float(row.target), 0.0), p.per_author_cap) * B[u]
                if p.ballot_envelope:
                    x = min(x, float(d_u[au]))
                x = max(0.0, min(x, Du - used))
                b[au] = x
                used += x
            keep = bool(g.keep_rest.iloc[0]) if "keep_rest" in g else False
            others = d_u.drop(list(b.keys()))
            osum = float(others.sum())
            rest = min(1.0, (Du - used) / osum) if keep and osum > 0 else 0.0
            for au, x in b.items():
                fk.append(self._pair_key(u, au))
                fv.append(x / float(d_u[au]))
            for au in others.index:
                fk.append(self._pair_key(u, au))
                fv.append(rest)
        fac = pd.Series(fv, index=np.asarray(fk, dtype=np.int64))
        f = fac.reindex(self._pair_key(v, a)).to_numpy()
        return np.where(np.isnan(f), w, w * np.nan_to_num(f))

    def _fan_ballots(self, v: np.ndarray, a: np.ndarray, w: np.ndarray, B: np.ndarray,
                     valid: np.ndarray) -> np.ndarray:
        """Every voter edits their ballot the way a fan would: D_v is split over liked authors in
        proportion to how many of their posts the voter liked this epoch (no pair decay), each
        author capped at per_author_cap * B_v (water-filling). Allowed by rules 1-3 as written."""
        p = self.p
        df = pd.DataFrame({"voter": v, "author": a, "w": w, "c": valid.astype(float)})
        pa = df.groupby(["voter", "author"], sort=False).agg(d=("w", "sum"), c=("c", "sum")).reset_index()
        pa = pa[(pa.d > 0) & (pa.c > 0)].copy()
        if pa.empty:
            return w
        pa["D"] = pa.groupby("voter").d.transform("sum")
        if p.ballot_max_authors > 0:  # the fan spreads D_v over their K most-liked authors, not more
            pa = pa.sort_values(["voter", "c", "d"], ascending=[True, False, False], kind="stable")
            pa = pa[pa.groupby("voter").cumcount() < p.ballot_max_authors].reset_index(drop=True)
        pa["cap"] = p.per_author_cap * B[pa.voter.to_numpy()]
        b = np.zeros(len(pa))
        active = np.ones(len(pa), dtype=bool)
        vox = pa.voter.to_numpy()
        for _ in range(50):
            fixed = pd.Series(np.where(active, 0.0, b)).groupby(vox).transform("sum").to_numpy()
            csum = pd.Series(np.where(active, pa.c.to_numpy(), 0.0)).groupby(vox).transform("sum").to_numpy()
            rem = np.maximum(0.0, pa.D.to_numpy() - fixed)
            x = np.divide(rem * pa.c.to_numpy(), csum, out=np.zeros(len(pa)), where=csum > 0)
            over = active & (x > pa.cap.to_numpy() + 1e-15)
            b = np.where(active, np.minimum(x, pa.cap.to_numpy()), b)
            if not over.any():
                break
            active &= ~over
        if p.ballot_envelope:  # fix: no author above their default (v0.1) weight; the rest is unallocated
            b = np.minimum(b, pa.d.to_numpy())
        fac = pd.Series(b / pa.d.to_numpy(), index=self._pair_key(pa.voter.to_numpy(), pa.author.to_numpy()))
        f = fac.reindex(self._pair_key(v, a)).to_numpy()
        fans = np.isin(v, vox)  # authors a fan left off their ballot get nothing
        return np.where(np.isnan(f), np.where(fans, 0.0, w), w * np.nan_to_num(f))

    def _context(self, L: pd.DataFrame, v: np.ndarray, a: np.ndarray, e0: float) -> np.ndarray:
        """SPEC §3a: 1 if the voter liked this author in the window before the epoch;
        otherwise ctx_new, raised toward 1 by the voter's interest in the post's category
        relative to the population (lift; full at ctx_lift, none at lift <= 1 or with fewer
        than ctx_min_likes likes there). Current-epoch likes never count."""
        p = self.p
        H = self.history
        hw = H[H.valid & (H.t >= e0 - p.ctx_window_days) & (H.t < e0)]
        if hw.empty:
            return np.full(len(L), p.ctx_new)
        prior = np.isin(self._pair_key(v, a), np.unique(self._pair_key(hw.voter, hw.author)))
        cat = L.category.to_numpy(dtype=np.int64)
        per_vc = hw.groupby(["voter", "category"]).size()
        per_v = hw.groupby("voter").size()
        c = per_vc.reindex(pd.MultiIndex.from_arrays([v, cat])).fillna(0.0).to_numpy()
        tot = per_v.reindex(v).fillna(0.0).to_numpy()
        share_v = np.divide(c, tot, out=np.zeros(len(L)), where=tot > 0)
        share_all = (hw.groupby("category").size() / len(hw)).reindex(cat).fillna(0.0).to_numpy()
        lift = np.divide(share_v, share_all, out=np.zeros(len(L)), where=share_all > 0)
        lift[(cat < 0) | (c < p.ctx_min_likes)] = 0.0
        topic = p.ctx_new + (1 - p.ctx_new) * np.clip((lift - 1.0) / (p.ctx_lift - 1.0), 0.0, 1.0)
        return np.where(prior, 1.0, topic)

    def _discovery_excess(self, L, conf, posts, e0, e1, disc_pool):
        """SPEC §7: pay early likers of this epoch's new posts for picking better than the
        average new post. A voter who likes every new post scores zero."""
        p = self.p
        new_ids = posts.post[(posts.created >= e0) & (posts.created < e1)].unique()
        if len(new_ids) == 0 or disc_pool <= 0:
            return np.zeros(self.N), 0.0
        c = conf[conf.post.isin(new_ids)]
        g = c.groupby("post").agg(nconf=("voter", "nunique"), D=("w", "sum"), t_first=("t", "min"))
        g = g[g.nconf >= p.discovery_min_confirmers]
        if g.empty:
            return np.zeros(self.N), 0.0
        s = pd.Series(0.0, index=pd.Index(new_ids, name="post"))
        s[g.index] = g.D
        s_bar = s.mean()
        early = L[L.valid & L.post.isin(new_ids) & (L.w > 0)].sort_values("t", kind="stable")
        early = early.assign(rank=early.groupby("post").cumcount())
        early = early[early["rank"] < p.discovery_max_likers]
        t_first = g.t_first.reindex(early.post).to_numpy()
        early = early[np.isnan(t_first) | (early.t.to_numpy() < t_first)]
        x = early.w.to_numpy() * (s.reindex(early.post).to_numpy() - s_bar)
        score = np.bincount(early.voter.to_numpy(dtype=np.int64), weights=x, minlength=self.N)
        tol = 1e-9 * (np.abs(x).sum() + 1e-300)
        score = np.where(score > tol, score, 0.0)
        if score.sum() <= 0:
            return np.zeros(self.N), 0.0
        return disc_pool * score / score.sum(), disc_pool

    def _is_far(self, A: sp.csr_matrix, x: np.ndarray, y: np.ndarray, chunk: int = 50_000) -> np.ndarray:
        """True where x and y are not adjacent and share no neighbour in A."""
        keys = self._pair_key(x, y)
        uniq, inv = np.unique(keys, return_inverse=True)
        ux = (uniq >> 31).astype(np.int64)
        uy = (uniq & ((1 << 31) - 1)).astype(np.int64)
        out = np.ones(len(uniq), dtype=bool)
        for s in range(0, len(uniq), chunk):
            xs, ys = ux[s : s + chunk], uy[s : s + chunk]
            adj = np.asarray(A[xs, ys]).ravel() > 0
            common = np.asarray(A[xs].multiply(A[ys]).sum(axis=1)).ravel() > 0
            out[s : s + chunk] = ~(adj | common)
        return out[inv]

    def _cluster_multipliers(self, win: pd.DataFrame, v: np.ndarray, a: np.ndarray, e1: float):
        p = self.p
        m = np.ones(len(v))
        directed = win[win.voter != win.author].groupby(["voter", "author"]).size()
        if directed.empty:
            return m, []
        und = directed.copy()
        und.index = pd.MultiIndex.from_arrays(
            [np.minimum(directed.index.get_level_values(0), directed.index.get_level_values(1)),
             np.maximum(directed.index.get_level_values(0), directed.index.get_level_values(1))]
        )
        und = und.groupby(level=[0, 1]).sum()
        und = und[und >= p.ring_min_edge_likes]
        if und.empty:
            return m, []
        nodes = np.unique(np.concatenate([und.index.get_level_values(0), und.index.get_level_values(1)]))
        src = np.searchsorted(nodes, und.index.get_level_values(0))
        dst = np.searchsorted(nodes, und.index.get_level_values(1))
        comms = [set(nodes[c].tolist()) for c in self._partition(len(nodes), src, dst, und.to_numpy())]
        m, flagged = self._level_multipliers(comms, win, v, a)
        if p.ring_mutual_pass:
            # second pass on reciprocated pairs only: one-way likes (into a real community, or by
            # griefers) can't merge a ring into others or pull an honest group over the thresholds
            rev = directed.reindex(pd.MultiIndex.from_arrays([directed.index.get_level_values(1),
                                                               directed.index.get_level_values(0)]))
            mutual = directed[(rev.fillna(0).to_numpy() > 0)]
            mu = mutual.copy()
            mu.index = pd.MultiIndex.from_arrays(
                [np.minimum(mutual.index.get_level_values(0), mutual.index.get_level_values(1)),
                 np.maximum(mutual.index.get_level_values(0), mutual.index.get_level_values(1))])
            mu = mu.groupby(level=[0, 1]).sum()
            mu = mu[mu >= p.ring_min_edge_likes]
            if len(mu):
                mn = np.unique(np.concatenate([mu.index.get_level_values(0), mu.index.get_level_values(1)]))
                part2 = self._partition(len(mn), np.searchsorted(mn, mu.index.get_level_values(0)),
                                        np.searchsorted(mn, mu.index.get_level_values(1)), mu.to_numpy())
                m2, fl2 = self._flag_clusters([set(mn[c].tolist()) for c in part2], win, v, a, cov_mode="liked")
                m = np.minimum(m, m2)
                flagged += [{**f, "mutual_pass": True} for f in fl2]
        return m, flagged

    def _partition(self, n: int, src: np.ndarray, dst: np.ndarray, w: np.ndarray) -> list:
        """Communities (lists of node indices) of the undirected graph on nodes 0..n-1, node i being
        the i-th smallest account id. "louvain_det" is the spec's algorithm (SPEC §5c,
        clustering.py); "igraph" reproduces every result published before it."""
        if self.p.ring_partition == "louvain_det":
            lab = louvain_det(n, src, dst, w.astype(np.int64))
            order = np.argsort(lab, kind="stable")
            return np.split(order, np.flatnonzero(np.diff(lab[order])) + 1)
        if self.p.ring_partition != "igraph":
            raise ValueError(self.p.ring_partition)
        g = ig.Graph(n=n, edges=list(zip(src.tolist(), dst.tolist())))
        ig.set_random_number_generator(random.Random(self.p.seed))
        return list(g.community_multilevel(weights=w.astype(float).tolist()))

    def _level_multipliers(self, comms: list, win: pd.DataFrame, v: np.ndarray, a: np.ndarray):
        p = self.p
        mode = "two_way" if p.ring_two_way else p.ring_member_mode
        if mode == "spec":
            return self._flag_clusters(comms, win, v, a)
        # members who receive likes from inside their own community (the core)
        cid = {node: ci for ci, c in enumerate(comms) for node in c}
        wv, wa = win.voter.map(cid), win.author.map(cid)
        inside = wv.notna().to_numpy() & (wv.to_numpy() == wa.to_numpy()) & (win.voter != win.author).to_numpy()
        recv = set(win.author[inside].tolist())
        m_core, fl_core = self._flag_clusters([c & recv for c in comms], win, v, a)
        if mode == "two_way":  # pure likers don't count as members at all
            return m_core, fl_core
        # "split": the core is judged on its own; a pure liker's likes into a cluster flagged with
        # its likers counted still get that cluster's multiplier (sybil farms stay caught)
        m_full, fl_full = self._flag_clusters(comms, win, v, a)
        liker = ~np.isin(v, np.fromiter(recv, dtype=np.int64, count=len(recv)))
        m = np.where(liker, m_full, m_core)
        core_ids = {f["cluster"] for f in fl_core}
        return m, fl_core + [{**f, "likers_only": True} for f in fl_full if f["cluster"] not in core_ids]

    def _flag_clusters(self, comms: list, win: pd.DataFrame, v: np.ndarray, a: np.ndarray, cov_mode: str | None = None):
        """SPEC §5b insularity/coverage test on the given communities; multipliers for likes (v, a)."""
        p = self.p
        cov_mode = cov_mode or p.ring_cov_mode
        m = np.ones(len(v))
        comm_of = {}
        for ci, c in enumerate(comms):
            if len(c) >= p.ring_min_size:
                for node in c:
                    comm_of[node] = ci
        if not comm_of:
            return m, []
        cv = win.voter.map(comm_of)
        ca = win.author.map(comm_of)
        recv_all = win[ca.notna().to_numpy()].assign(c=ca.dropna().astype(int).to_numpy())
        internal = recv_all[cv[ca.notna()].to_numpy() == recv_all.c.to_numpy()]
        I = internal.groupby("c").size() / recv_all.groupby("c").size()
        rp = self.recent_posts
        rp = rp[rp.author.isin(comm_of.keys())]
        internal_recent = internal[internal.post.isin(rp.post)]
        if cov_mode == "liked":  # posts nobody inside liked can't dilute coverage
            rp = rp[rp.post.isin(internal_recent.post)]
        posts_per_c = rp.assign(c=rp.author.map(comm_of)).groupby("c").size()
        cov_num = internal_recent.drop_duplicates(["voter", "post"]).groupby("c").size()
        sizes = pd.Series({ci: len(c) for ci, c in enumerate(comms) if len(c) >= p.ring_min_size})
        denom = posts_per_c.reindex(sizes.index).fillna(0) * (sizes - 1)
        cov = (cov_num.reindex(sizes.index).fillna(0) / denom.replace(0, np.nan)).fillna(0)
        I = I.reindex(sizes.index).fillna(0)
        hit = I > p.ring_insularity
        if not p.wp:
            hit &= cov > p.ring_coverage
            if p.ring_insularity_alone > 0:
                hit |= I > p.ring_insularity_alone
        flagged = []
        mult = {}
        for ci in sizes.index[hit.to_numpy()]:
            mc = max(p.ring_floor, 1 - (I[ci] - p.ring_insularity) / (1 - p.ring_insularity))
            mult[ci] = mc
            flagged.append({"cluster": int(ci), "size": int(sizes[ci]), "insularity": float(I[ci]),
                            "coverage": float(cov[ci]), "multiplier": float(mc)})
        if mult:
            cvv = np.array([comm_of.get(x, -1) for x in v])
            caa = np.array([comm_of.get(x, -2) for x in a])
            same = cvv == caa
            for ci, mc in mult.items():
                m[same & (cvv == ci)] = mc
        return m, flagged
