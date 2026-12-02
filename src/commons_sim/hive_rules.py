"""Simplified Hive (HF28-era) reward rules, used as the baseline in the synthetic world.

- Vote strength is linear in stake: rshares = 0.02 * S * min(1, 70 / votes_this_week)
  (a 100% vote uses 2% of mana; mana regenerates 20% per day, so about 70 full votes per week).
- Only votes cast within 7 days of post creation count (payout window).
- The pool is split by rshares; 50% to the author, 50% to curators pro rata to their rshares
  (the early-voting curve is ignored). Self-votes count in full. Downvotes are not modelled.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class HiveResult:
    author_income: pd.Series
    curation_income: pd.Series
    likes: pd.DataFrame
    unallocated: float


class HiveEngine:
    payout_window = 7.0
    full_votes_per_week = 70.0
    vote_cost = 0.02

    def __init__(self, accounts: pd.DataFrame, author_share: float = 0.5):
        self.N = len(accounts)
        self.stake = accounts["stake"].to_numpy(dtype=float).copy()
        self.author_share = author_share

    def set_stake(self, stake):
        self.stake = np.asarray(stake, dtype=float).copy()

    def run_epoch(self, likes: pd.DataFrame, posts: pd.DataFrame, pool: float) -> HiveResult:
        L = likes[["voter", "post", "t"]].merge(posts[["post", "author", "created"]], on="post", how="inner")
        L = L.sort_values("t", kind="stable").drop_duplicates(["voter", "post"]).reset_index(drop=True)
        v = L.voter.to_numpy(dtype=np.int64)
        a = L.author.to_numpy(dtype=np.int64)
        n_votes = np.bincount(v, minlength=self.N).astype(float) if len(v) else np.zeros(self.N)
        mana = np.minimum(1.0, np.divide(self.full_votes_per_week, n_votes, out=np.ones(self.N), where=n_votes > 0))
        in_window = (L.t - L.created).to_numpy() <= self.payout_window
        r = np.where(in_window, self.vote_cost * self.stake[v] * mana[v], 0.0) if len(v) else np.zeros(0)
        L["rshares"] = r
        total = r.sum()
        if total <= 0:
            z = pd.Series(np.zeros(self.N))
            return HiveResult(z, z.copy(), L, pool)
        value = pool * r / total
        ainc = np.bincount(a, weights=self.author_share * value, minlength=self.N)
        cinc = np.bincount(v, weights=(1 - self.author_share) * value, minlength=self.N)
        return HiveResult(pd.Series(ainc), pd.Series(cinc), L, 0.0)
