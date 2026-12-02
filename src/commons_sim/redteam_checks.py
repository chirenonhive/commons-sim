"""Small red-team checks behind REDTEAM_1.md that are not attacker strategies.

    uv run python -m commons_sim.redteam_checks rep          # reputation an honest account reaches vs a farmer
    uv run python -m commons_sim.redteam_checks subsetsum    # decoding several sellers on one pen-name
"""

from __future__ import annotations

import argparse
import itertools

import numpy as np

from .experiments import load_config, make_engine, world_config
from .synthetic import World


def rep_check(seed: int = 0, epochs: int = 12) -> dict:
    """Honest reputation distribution after `epochs` and the steady state a farmer reaches with c
    distinct distant confirmers per week: R - 1 = rep_gain * c / (1 - drift)."""
    cfg = load_config("configs/default.toml")
    w = World(world_config(cfg, strategy="none", seed=seed))
    eng = make_engine("v0.1", w.accounts, cfg["engine"])
    for e in range(epochs):
        likes, posts = w.epoch_activity(e)
        res = eng.run_epoch(likes, posts, 10.0 * w.N)
    r = eng.rep[(w.accounts.kind == "honest").to_numpy()]
    c = res.likes[res.likes.confirm].drop_duplicates(["voter", "author"]).groupby("author").size()
    p = eng.p
    d = (1 - p.rep_drift_per_month) ** (p.epoch_days / 30.0)
    out = dict(honest_R_median=float(np.median(r)), honest_R_p99=float(np.percentile(r, 99)), honest_R_max=float(r.max()),
               confirmers_per_author_median=float(c.median()), confirmers_per_author_p90=float(c.quantile(0.9)),
               farmer_R_minus_1_per_weekly_confirmer=p.rep_gain / (1 - d),
               confirmers_per_week_for_R_max=(p.rep_max - 1) * (1 - d) / p.rep_gain)
    print(out)
    return out


def subset_sum_check(seed: int = 0, epochs: int = 6, trials: int = 2000, sizes=(2, 5, 8)) -> dict:
    """A buyer puts s sellers on one pen-name. Each seller's full-delivery entry min(cap * B_v, D_v)
    is computable from public data, so the pen's total reveals who delivered whenever all 2^s subset
    sums differ. Share of random seller groups where that holds, using real budgets from the world."""
    cfg = load_config("configs/default.toml")
    w = World(world_config(cfg, strategy="none", seed=seed))
    eng = make_engine("v0.2", w.accounts, cfg["engine"])
    for e in range(epochs):
        likes, posts = w.epoch_activity(e)
        res = eng.run_epoch(likes, posts, 10.0 * w.N)
    D = res.likes.groupby("voter").w.sum()
    x = np.minimum(eng.p.per_author_cap * eng.budget()[D.index.to_numpy()], D.to_numpy())
    x = x[x > 0]
    rng = np.random.default_rng(seed)
    out = {}
    for s in sizes:
        ok = 0
        for _ in range(trials):
            xs = rng.choice(x, size=s, replace=False)
            sums = [round(float(np.dot(m, xs)), 9) for m in itertools.product((0, 1), repeat=s)]
            ok += len(set(sums)) == len(sums)
        out[f"unique_decode_share_group_{s}"] = ok / trials
    print(out)
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("check", choices=["rep", "subsetsum"])
    a = ap.parse_args(argv)
    rep_check() if a.check == "rep" else subset_sum_check()


if __name__ == "__main__":
    main()
