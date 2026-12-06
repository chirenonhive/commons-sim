"""Synthetic experiments: adversary gains and honest-population metrics.

    uv run python -m commons_sim.experiments                    # full run, configs/default.toml
    uv run python -m commons_sim.experiments --quick            # 1 seed, fewer epochs

Writes results/synthetic/{attacks.csv,honest.csv,sweep.csv}.
"""

from __future__ import annotations

import argparse
import os
import time
import tomllib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .engine import CommonsEngine, Params
from .hive_rules import HiveEngine
from .metrics import gini, top_share
from .synthetic import World, WorldConfig

WEEKS_PER_YEAR = 365 / 7


def load_config(path: str | Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def make_engine(rule: str, accounts: pd.DataFrame, eng: dict):
    if rule == "hive":
        return HiveEngine(accounts)
    if rule == "whitepaper":  # whitepaper rules, including its 5% discovery reward
        return CommonsEngine(Params.from_dict({**eng, "variant": "whitepaper", "discovery_share": 0.05}), accounts)
    if rule == "v0.1":
        return CommonsEngine(Params.from_dict({**eng, "variant": "v0.1"}), accounts)
    if rule == "v0.1-propdisc":  # first v0.1 draft: 5% discovery, weight-proportional payout
        return CommonsEngine(Params.from_dict({**eng, "variant": "v0.1", "discovery_share": 0.05,
                                               "discovery_scoring": "proportional"}), accounts)
    if rule == "v0.1-excessdisc":  # second draft: 5% discovery, scored against the average new post
        return CommonsEngine(Params.from_dict({**eng, "variant": "v0.1", "discovery_share": 0.05,
                                               "discovery_scoring": "excess"}), accounts)
    if rule == "v0.1+context":  # rejected like-buying defense (LIKE_BUYING.md, attempt 1)
        return CommonsEngine(Params.from_dict({**eng, "variant": "v0.1", "like_context": "affinity"}), accounts)
    if rule == "v0.2":  # private ballots (PRIVATE_ALLOCATION.md): v0.1 + at most K authors per voter per epoch
        k = eng.get("ballot_max_authors") or eng.get("v02_ballot_max_authors", 20)
        return CommonsEngine(Params.from_dict({**eng, "variant": "v0.1", "ballot_max_authors": k}), accounts)
    if rule == "v0.1-noring":
        return CommonsEngine(
            Params.from_dict({**eng, "variant": "v0.1", "pair_discount": 0.0, "enable_clusters": False}), accounts
        )
    if rule in FIX_RULES:  # red-team fix prototypes (REDTEAM_1.md, REDTEAM_2.md)
        base, ov = FIX_RULES[rule]
        # `_ovr` is applied after the v0.3 table, so fix rules and job overrides can change v0.3 keys
        return make_engine(base, accounts, {**eng, **ov, "_ovr": {**ov, **eng.get("_ovr", {})}})
    if rule == "v0.3":  # v0.2 plus the fixes adopted after red team 1 (configs/default.toml [engine.v03])
        return make_engine("v0.2", accounts, {**eng, **eng.get("v03", {}), **eng.get("_ovr", {})})
    if rule == "v0.4":  # v0.3 plus the fixes adopted after red team 2 (configs/default.toml [engine.v04])
        return make_engine("v0.3", accounts, {**eng, "_ovr": {**eng.get("v04", {}), **eng.get("_ovr", {})}})
    raise ValueError(rule)


# Red-team candidate fixes and behaviour variants (REDTEAM_1.md); each is a base rule plus overrides.
FIX_RULES = {
    "v0.2-envelope": ("v0.2", {"ballot_envelope": True}),  # ballot entry <= the author's v0.1 weight
    "v0.2-fans": ("v0.2", {"ballot_fans": True}),  # every voter splits D_v by like counts (spec-legal)
    "v0.1-covliked": ("v0.1", {"ring_cov_mode": "liked"}),  # coverage over posts with an internal like
    "v0.1-twoway": ("v0.1", {"ring_two_way": True}),  # cluster members must also receive likes from inside
    "v0.1-tier1authors": ("v0.1", {"author_min_tier": 1}),  # Tier 0 authors earn no pool income
    "v0.2-tier1authors": ("v0.2", {"author_min_tier": 1}),
    "v0.2-minsup5": ("v0.2", {"min_author_supporters": 5}),  # authors need 5 distinct supporters per epoch
    "v0.1-ringsplit": ("v0.1", {"ring_member_mode": "split"}),  # core judged alone; pure likers still caught
    "v0.1-decayexp": ("v0.1", {"decay_mode": "exp"}),  # exponentially weighted pair-decay count
    "v0.1-decayexp30": ("v0.1", {"decay_mode": "exp", "decay_half_life_days": 30.0, "decay_horizon_days": 90.0}),
    # red team 2 candidates on top of v0.3 (REDTEAM_2.md)
    "v0.3-sup1": ("v0.3", {"supporter_ratio": 1.0}),  # no person gives an author more than all others
    "v0.3-sup3": ("v0.3", {"supporter_ratio": 3.0}),  # ... more than 3x all others
    "v0.3-covliked": ("v0.3", {"ring_cov_mode": "liked"}),
    "v0.3-rep115": ("v0.3", {"rep_max": 1.15}),
    "v0.3-mutual": ("v0.3", {"ring_mutual_pass": True}),  # second ring pass on reciprocated likes only
    "v0.3-ins95": ("v0.3", {"ring_insularity_alone": 0.95}),  # flag insularity > 0.95 whatever the coverage
    "v0.3-mutual-ins95": ("v0.3", {"ring_mutual_pass": True, "ring_insularity_alone": 0.95}),
    # the red team 2 package that held up: reciprocal ring pass, one voting budget per person
    "v0.3-rt2": ("v0.3", {"ring_mutual_pass": True, "person_single_budget": True}),
    "v0.3-rt2-t1q": ("v0.3", {"ring_mutual_pass": True, "person_single_budget": True,
                              "tier_mult": (0.0, 0.25, 1.0, 1.0)}),  # ... and Tier 1 weighs 0.25, not 0.5
    # v0.4 with ring rules off (no reciprocity discount, no clusters): the gate 3 baseline
    "v0.4-noring": ("v0.4", {"pair_discount": 0.0, "enable_clusters": False}),
}


def world_config(cfg: dict, **kw) -> WorldConfig:
    w = {k: (tuple(v) if isinstance(v, list) else v) for k, v in cfg["world"].items()}
    w.update(kw)
    return WorldConfig(**w)


def _give_follows(world, engines: dict) -> None:
    """The synthetic follow graph is fixed at world creation; rules with `rep_follows` put it in G."""
    fr, fo = np.nonzero(world.follow)
    f = pd.DataFrame({"follower": fr, "following": fo, "t_on": -np.inf})
    for en in engines.values():
        if isinstance(en, CommonsEngine) and en.p.rep_follows:
            en.set_follows(f)


def simulate(wcfg: WorldConfig, rules, eng: dict, epochs: int, warmup: int, pool_per_account: float):
    """Run one world through several rule sets. Returns (world, {rule: per-account mean income per epoch})."""
    world = World(wcfg)
    pool = pool_per_account * world.N
    engines = {r: make_engine(r, world.accounts, eng) for r in rules}
    _give_follows(world, engines)
    acc = {r: pd.DataFrame(0.0, index=world.accounts.index, columns=["author", "other"]) for r in rules}
    flagged = {r: 0 for r in rules}
    for e in range(epochs):
        likes, posts = world.epoch_activity(e)
        for r, en in engines.items():
            if isinstance(en, CommonsEngine):
                res = en.run_epoch(likes, posts, pool, ballots=world.last_ballots)
            else:
                res = en.run_epoch(likes, posts, pool)
            if e < warmup:
                continue
            acc[r]["author"] += res.author_income.to_numpy()
            other = res.curation_income if r == "hive" else res.discovery_income
            acc[r]["other"] += other.to_numpy()
            if r != "hive":
                flagged[r] += len(res.diagnostics.get("flagged_clusters", []))
    n = max(1, epochs - warmup)
    out = {}
    for r in rules:
        df = acc[r] / n
        df["total"] = df.author + df.other
        df["kind"] = world.accounts.kind
        out[r] = df
    return world, out, flagged


# ---------------------------------------------------------------------------
def attack_job(args):
    cfg, strategy, capital, seed, overrides = args
    e_ov = {k: v for k, v in overrides.items() if not k.startswith("world.")}
    eng = {**cfg["engine"], **e_ov, "_ovr": e_ov}
    wov = {k[6:]: v for k, v in overrides.items() if k.startswith("world.")}
    ex = cfg["experiments"]
    rules = ex["rules"]
    rows = []
    base = dict(strategy=strategy, capital=capital, seed=seed, **wov)
    paid = World(world_config(cfg, **base)).paid_actions_per_epoch()
    w_att, inc_att, flag_att = simulate(world_config(cfg, **base), rules, eng, ex["epochs"], ex["warmup_epochs"],
                                        ex["pool_per_account"])
    _, inc_twin, flag_twin = simulate(world_config(cfg, **base, honest_twin=True), rules, eng, ex["epochs"],
                                      ex["warmup_epochs"], ex["pool_per_account"])
    members = w_att.accounts_of(strategy)
    probes = w_att.accounts_of("probe")
    niche = w_att.accounts_of("niche")
    n_sybils = cfg["world"]["n_sybils"] if strategy.startswith("sybil") else 0
    wc = w_att.cfg
    extra = {"self_alt": wc.n_alts, "buyer_pen": wc.buy_likes_per_epoch, "grief": wc.n_griefers}.get(strategy, n_sybils)
    cost = n_sybils * ex["sybil_cost_per_year"] / WEEKS_PER_YEAR
    for r in rules:
        a = inc_att[r].loc[members, "total"].sum()
        t = inc_twin[r].loc[members, "total"].sum()
        gain = a - t
        net = gain - (cost if r != "hive" else 0.0)  # Hive has no personhood cost
        na, nt = inc_att[r].loc[niche, "total"].sum(), inc_twin[r].loc[niche, "total"].sum()
        rows.append(dict(
            **base, rule=r, accounts=len(members), attack_income=a, twin_income=t, gain=gain,
            sybil_cost=cost if r != "hive" else 0.0, net_gain=net,
            gain_pct_of_twin=100 * gain / t if t > 0 else np.nan,
            probe_income=inc_twin[r].loc[probes, "total"].mean(),
            annual_net_roi_pct=100 * net * WEEKS_PER_YEAR / capital,
            breakeven_sybil_cost_per_year=gain * WEEKS_PER_YEAR / n_sybils if n_sybils else np.nan,
            paid_actions=paid,
            breakeven_price_per_bought_like=gain / paid if paid else np.nan,
            extra_accounts=extra,
            breakeven_per_extra_account_per_year=gain * WEEKS_PER_YEAR / extra if extra else np.nan,
            flagged_attack=flag_att.get(r, 0), flagged_twin=flag_twin.get(r, 0),
            niche_income_attack=na, niche_income_twin=nt,
            niche_change_pct=100 * (na / nt - 1) if nt > 0 else np.nan,
            **{f"ovr_{k}": v for k, v in overrides.items()},
        ))
    for row in rows:
        for k in wov:
            row.pop(k, None)
    return rows


def honest_job(args):
    cfg, seed, overrides, rules = (list(args) + [{}, None])[:4] if len(args) < 4 else args
    ex = cfg["experiments"]
    if rules is None:
        rules = ["hive", "whitepaper", "v0.1", "v0.1-noring"] if not overrides else ["v0.1", "v0.1-noring"]
    eng = {**cfg["engine"], **overrides, "_ovr": dict(overrides)}
    world, inc, flagged = simulate(world_config(cfg, strategy="none", seed=seed), rules, eng,
                                   ex["epochs"], ex["warmup_epochs"], ex["pool_per_account"])
    rows = []
    # Population: accounts that earned author income under any rule (authors who got likes).
    authors = np.zeros(world.N, dtype=bool)
    for r in rules:
        authors |= inc[r].author.to_numpy() > 0
    base = inc.get("v0.1-noring")
    for r in rules:
        df = inc[r]
        x = df.author.to_numpy()[authors]
        tot = df.total.to_numpy()
        honest = (df.kind == "honest").to_numpy()
        niche = (df.kind == "niche").to_numpy()
        row = dict(seed=seed, rule=r, authors=int(authors.sum()), **{f"ovr_{k}": v for k, v in overrides.items()},
                   top1_author_share=top_share(x, 0.01), top10_author_share=top_share(x, 0.10),
                   gini_author=gini(x), top1_total_share=top_share(tot[tot > 0], 0.01),
                   flagged_clusters=flagged.get(r, 0))
        if (r in ("v0.2", "v0.1+context", "v0.3") or r in FIX_RULES) and "v0.1" in inc:
            b = inc["v0.1"].total.to_numpy()
            ok = honest & (b > 0)
            ch = (tot[ok] - b[ok]) / b[ok]
            row["vs_v01_median_honest_change_pct"] = 100 * float(np.median(ch))
            row["vs_v01_honest_losing_over_10pct_share"] = 100 * float((ch < -0.10).mean())
            row["vs_v01_honest_losing_over_25pct_share"] = 100 * float((ch < -0.25).mean())
            row["vs_v01_niche_change_pct"] = 100 * (tot[niche].sum() / b[niche].sum() - 1)
        if r.startswith("v0.3-") and "v0.3" in inc:  # red team 2 candidates: honest cost against v0.3
            b = inc["v0.3"].total.to_numpy()
            ok = honest & (b > 0)
            ch = (tot[ok] - b[ok]) / b[ok]
            row["vs_v03_median_honest_change_pct"] = 100 * float(np.median(ch))
            row["vs_v03_honest_losing_over_10pct_share"] = 100 * float((ch < -0.10).mean())
            row["vs_v03_honest_losing_over_25pct_share"] = 100 * float((ch < -0.25).mean())
            row["vs_v03_niche_change_pct"] = 100 * (tot[niche].sum() / b[niche].sum() - 1)
        if r == "v0.4" and "v0.3-rt2" in inc:  # same rules on the deterministic partition: what moved
            b = inc["v0.3-rt2"].total.to_numpy()
            ok = honest & (b > 0)
            ch = (tot[ok] - b[ok]) / b[ok]
            row["vs_rt2_max_abs_honest_change_pct"] = 100 * float(np.abs(ch).max()) if ok.any() else 0.0
            row["vs_rt2_honest_losing_over_10pct_share"] = 100 * float((ch < -0.10).mean())
            row["vs_rt2_niche_change_pct"] = 100 * (tot[niche].sum() / b[niche].sum() - 1)
        if r in ("v0.3-rt2", "v0.4") and "v0.4-noring" in inc:  # gate 3: income lost to ring rules
            b = inc["v0.4-noring"].total.to_numpy()
            loss = np.maximum(0.0, b - tot)
            row["honest_loss_pct"] = 100 * loss[honest].sum() / b[honest].sum()
            row["niche_loss_pct"] = 100 * (b[niche].sum() - tot[niche].sum()) / b[niche].sum()
            row["honest_accounts_losing_over_10pct"] = int(((b - tot) > 0.1 * b)[honest & (b > 0)].sum())
        if r.startswith("v0.1") and base is not None:
            b = base.total.to_numpy()
            loss = np.maximum(0.0, b - tot)
            row["honest_loss_pct"] = 100 * loss[honest].sum() / b[honest].sum()
            row["niche_loss_pct"] = 100 * (b[niche].sum() - tot[niche].sum()) / b[niche].sum()
            row["honest_accounts_losing_over_10pct"] = int(((b - tot) > 0.1 * b)[honest & (b > 0)].sum())
        rows.append(row)
    return rows


BUYING_STRATEGIES = ["self", "ring", "ring_camo", "ring_spam", "sybil", "sybil_camo", "spray",
                     "buyer", "buyer_topic", "buyer_pool"]
CONTEXT_GRID = [{"ctx_new": 0.1}, {"ctx_new": 0.5}, {"ctx_lift": 2.0}, {"ctx_lift": 5.0},
                {"ctx_window_days": 60.0}]


def run_buying(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """Like-buying defense (SPEC §3a): every attack under Hive, v0.1 and v0.2, honest cost, context sweep."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    b_cfg = {**cfg, "experiments": {**ex, "rules": ["hive", "v0.1", "v0.1+context"]}}
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, ["hive", "v0.1", "v0.1+context"]) for s in ex["seeds"]])
             for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_v02.csv", index=False)
        print(f"buying/honest done {time.time() - t0:.0f}s", flush=True)
        jobs = [(b_cfg, s, c, seed, {}) for s in BUYING_STRATEGIES for c in ex["capitals"] for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_v02.csv", index=False)
        print(f"buying/attacks done {time.time() - t0:.0f}s", flush=True)
        if sweep:
            s_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.1+context"]}}
            jobs = [(s_cfg, s, ex["capitals"][0], seed, o) for s in ("buyer", "buyer_topic", "buyer_pool")
                    for o in CONTEXT_GRID for seed in ex["seeds"][:2]]
            rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
            pd.DataFrame(rows).to_csv(out / "sweep_context.csv", index=False)
            hj = [(cfg, seed, o, ["v0.1", "v0.1+context"]) for o in CONTEXT_GRID for seed in ex["seeds"][:2]]
            rows = [r for rs in pool.map(honest_job, hj) for r in rs]
            pd.DataFrame(rows).to_csv(out / "sweep_context_honest.csv", index=False)
            print(f"buying/sweep done {time.time() - t0:.0f}s", flush=True)


PRIVATE_STRATEGIES = ["self", "ring", "ring_camo", "ring_spam", "sybil", "sybil_camo", "spray",
                      "buyer", "buyer_topic", "buyer_pool"]
COMPLIANCE = [1.0, 0.5, 0.25, 0.1]


def run_private(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """Private ballots (PRIVATE_ALLOCATION.md): every attack under v0.1 vs v0.2 (top-K ballots),
    honest cost of the ballot cap, and like-buying as paid sellers defect (bribe compliance)."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    p_cfg = {**cfg, "experiments": {**ex, "rules": ["hive", "v0.1", "v0.2"]}}
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, ["v0.1", "v0.2"]) for s in ex["seeds"]]) for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_private.csv", index=False)
        print(f"private/honest done {time.time() - t0:.0f}s", flush=True)
        jobs = [(p_cfg, s, c, seed, {}) for s in PRIVATE_STRATEGIES for c in ex["capitals"] for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_private.csv", index=False)
        print(f"private/attacks done {time.time() - t0:.0f}s", flush=True)
        c_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.2"]}}
        jobs = [(c_cfg, s, ex["capitals"][0], seed, {"world.bribe_compliance": c})
                for s in ("buyer", "buyer_topic", "buyer_pool") for c in COMPLIANCE for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "compliance.csv", index=False)
        print(f"private/compliance done {time.time() - t0:.0f}s", flush=True)


REDTEAM_STRATEGIES = ["ring_burst", "ring_spam_flood", "self_alt", "sybil_ballot", "ring_ballot", "buyer_alloc",
                      "buyer_pen", "grief"]
REDTEAM_BASELINES = ["ring", "ring_spam", "sybil_camo", "buyer"]  # known attacks, re-run under the fix rules
REDTEAM_RULES = ["hive", "v0.1", "v0.2", "v0.2-envelope", "v0.1-covliked", "v0.2-tier1authors"]
REDTEAM_HONEST_RULES = ["v0.1", "v0.1-noring", "v0.2", "v0.2-envelope", "v0.2-fans", "v0.1-covliked",
                        "v0.1-tier1authors", "v0.2-minsup5"]


def receipt_job(args):
    """buyer_pen: can the buyer tell, from public per-author income alone, which hired sellers
    delivered in their private ballot? A seller counts as 'delivered' iff their pen-name earned."""
    cfg, seed, compliance, rules = args[:4]
    wov = args[4] if len(args) > 4 else {}
    ex = cfg["experiments"]
    world = World(world_config(cfg, strategy="buyer_pen", seed=seed, bribe_compliance=compliance, **wov))
    pool = ex["pool_per_account"] * world.N
    engines = {r: make_engine(r, world.accounts, cfg["engine"]) for r in rules}
    _give_follows(world, engines)
    pens = [m for m in world.accounts_of("buyer_pen") if world.accounts.role[m] == "pen"]
    seller_pen = {sv: pens[j % len(pens)] for j, sv in enumerate(world.pool_sellers)}
    st = {r: dict(correct=0, total=0, delivered=0, false_pos=0, false_neg=0, sole=0, sole_correct=0) for r in rules}
    for e in range(ex["epochs"]):
        likes, posts = world.epoch_activity(e)
        truth = dict(world.last_compliance)
        for r, en in engines.items():
            res = en.run_epoch(likes, posts, pool, ballots=world.last_ballots)
            if e < ex["warmup_epochs"]:
                continue
            lk = res.likes[res.likes.valid]
            likers = lk.groupby("author").voter.agg(lambda x: set(x.tolist()))
            for sv, c in truth.items():
                got = bool(res.author_income[seller_pen[sv]] > 0)
                s = st[r]
                s["correct"] += got == c
                s["total"] += 1
                s["delivered"] += c
                s["false_pos"] += got and not c
                s["false_neg"] += c and not got
                if likers.get(seller_pen[sv], set()) == {sv}:  # the seller is the pen's only public liker
                    s["sole"] += 1
                    s["sole_correct"] += got == c
    return [dict(seed=seed, compliance=compliance, rule=r, **s, accuracy=s["correct"] / max(1, s["total"]),
                 sole_share=s["sole"] / max(1, s["total"]), sole_accuracy=s["sole_correct"] / max(1, s["sole"]))
            for r, s in st.items()]


def run_redteam(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """REDTEAM_1.md: new attacks and known baselines under Hive, v0.1, v0.2 and candidate fixes;
    honest cost of each fix; griefing and compliance sweeps; private-ballot receipt check."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    r_cfg = {**cfg, "experiments": {**ex, "rules": REDTEAM_RULES}}
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, REDTEAM_HONEST_RULES) for s in ex["seeds"]])
             for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_redteam.csv", index=False)
        print(f"redteam/honest done {time.time() - t0:.0f}s", flush=True)
        rows = [r for rs in pool.map(receipt_job, [(cfg, seed, 0.5, ["v0.1", "v0.2", "v0.2-envelope", "v0.2-minsup5"])
                                                   for seed in ex["seeds"]]) for r in rs]
        pd.DataFrame(rows).to_csv(out / "receipt_redteam.csv", index=False)
        print(f"redteam/receipt done {time.time() - t0:.0f}s", flush=True)
        jobs = [(r_cfg, s, c, seed, {}) for s in REDTEAM_STRATEGIES + REDTEAM_BASELINES
                for c in ex["capitals"] for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_redteam.csv", index=False)
        print(f"redteam/attacks done {time.time() - t0:.0f}s", flush=True)
        if sweep:
            g_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.1", "v0.1-covliked"]}}
            jobs = [(g_cfg, "grief", ex["capitals"][0], seed, {"world.n_griefers": n})
                    for n in (3, 5, 10, 25) for seed in ex["seeds"]]
            c_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.2", "v0.2-envelope"]}}
            jobs += [(c_cfg, "buyer_alloc", ex["capitals"][0], seed, {"world.bribe_compliance": c})
                     for c in (0.5, 0.25, 0.1) for seed in ex["seeds"]]
            rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
            pd.DataFrame(rows).to_csv(out / "sweep_redteam.csv", index=False)
            print(f"redteam/sweep done {time.time() - t0:.0f}s", flush=True)


def run_redteam2(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """REDTEAM_1.md follow-up: the two-way membership fix against griefing, its side effects on
    the known ring/sybil detections and on honest accounts; rings too small to be clusters."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    rules = ["v0.1", "v0.1-twoway"]
    t_cfg = {**cfg, "experiments": {**ex, "rules": rules}}
    c0 = ex["capitals"][0]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, rules + ["v0.1-noring"]) for s in ex["seeds"]])
             for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_redteam2.csv", index=False)
        jobs = [(t_cfg, s, c0, seed, {}) for s in ("grief", "ring_spam", "ring_spam_flood", "sybil", "sybil_camo", "ring")
                for seed in ex["seeds"]]
        jobs += [(t_cfg, "grief", c0, seed, {"world.n_griefers": n}) for n in (5, 10) for seed in ex["seeds"]]
        jobs += [(t_cfg, "ring_spam", c0, seed, {"world.n_ring": n}) for n in (2, 3) for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_redteam2.csv", index=False)
        print(f"redteam2 done {time.time() - t0:.0f}s", flush=True)


def run_redteam3(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """Decisions 5 and 6 after red team 1: griefing fix (two-way vs split membership) and
    pair-decay counting (30-day window vs exponential), incl. a burst attacker that adapts its period."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    rules = ["v0.1", "v0.1-twoway", "v0.1-ringsplit", "v0.1-decayexp", "v0.1-decayexp30"]
    t_cfg = {**cfg, "experiments": {**ex, "rules": rules}}
    c0 = ex["capitals"][0]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, rules + ["v0.1-noring"]) for s in ex["seeds"]])
             for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_redteam3.csv", index=False)
        jobs = [(t_cfg, s, c0, seed, {}) for s in ("grief", "sybil", "sybil_camo", "ring_spam", "ring_spam_flood",
                                                   "ring", "ring_camo", "ring_burst", "buyer")
                for seed in ex["seeds"]]
        jobs += [(t_cfg, "ring_burst", c0, seed, {"world.burst_period": k}) for k in (3, 8, 12) for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_redteam3.csv", index=False)
        print(f"redteam3 done {time.time() - t0:.0f}s", flush=True)
    run_redteam3_delta(cfg, out, workers)


def run_redteam3_delta(cfg: dict, out: Path, workers: int) -> None:
    """Burst timing vs the decay strength δ (the lever already pending in RESULTS.md)."""
    ex = cfg["experiments"]
    d_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.1"]}}
    c0 = ex["capitals"][0]
    jobs = [(d_cfg, s, c0, seed, {"delta": d, **w}) for d in (0.6, 0.7, 0.8)
            for s, w in (("ring", {}), ("ring_burst", {}), ("ring_burst", {"world.burst_period": 8}),
                         ("sybil_camo", {}), ("ring_spam_flood", {}))
            for seed in ex["seeds"]]
    with ProcessPoolExecutor(workers) as pool:
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
    pd.DataFrame(rows).to_csv(out / "attacks_redteam3_delta.csv", index=False)
    print("redteam3 delta done", flush=True)


V03_STRATEGIES = REDTEAM_STRATEGIES + REDTEAM_BASELINES + ["self", "ring_camo", "sybil", "spray", "buyer_topic",
                                                           "buyer_pool"]


def run_v03(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    """The v0.3 package (v0.2 + fixes adopted after red team 1) against every attack, honest cost,
    and the pen-name receipt check."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    rules = ["v0.1", "v0.2", "v0.3"]
    v_cfg = {**cfg, "experiments": {**ex, "rules": rules}}
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, rules) for s in ex["seeds"]]) for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_v03.csv", index=False)
        rows = [r for rs in pool.map(receipt_job, [(cfg, seed, 0.5, rules) for seed in ex["seeds"]]) for r in rs]
        rows += [{**r, "pen_tier": 1} for rs in pool.map(receipt_job, [(cfg, seed, 0.5, rules, {"pen_tier": 1})
                                                                       for seed in ex["seeds"]]) for r in rs]
        pd.DataFrame(rows).to_csv(out / "receipt_v03.csv", index=False)
        jobs = [(v_cfg, s, c, seed, {}) for s in V03_STRATEGIES for c in ex["capitals"] for seed in ex["seeds"]]
        # residual attacks once pen-names / alts must be persons (the attacker pays personhood for each)
        jobs += [(v_cfg, "buyer_pen", ex["capitals"][0], seed, {"world.pen_tier": 1}) for seed in ex["seeds"]]
        jobs += [(v_cfg, "self_alt", ex["capitals"][0], seed, {"world.alt_tier": 1}) for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_v03.csv", index=False)
        print(f"v03 done {time.time() - t0:.0f}s", flush=True)


def run_v04(cfg: dict, out: Path, workers: int) -> None:
    """Rule v0.4 on the spec's deterministic partition (SPEC §5c) against the same rules on seeded
    igraph (v0.3-rt2, what red team 2 measured): the full v0.3 battery at both capitals, the attacks
    priced by Tier 1, red team 2's attacks on v0.3's mechanisms, and gate 3's false positives."""
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    rules = ["v0.3-rt2", "v0.4"]
    v_cfg = {**cfg, "experiments": {**ex, "rules": rules}}
    c0 = ex["capitals"][0]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, rules + ["v0.4-noring"]) for s in ex["seeds"]])
             for r in rows]
        pd.DataFrame(h).to_csv(out / "honest_v04.csv", index=False)
        print(f"v04/honest done {time.time() - t0:.0f}s", flush=True)
        attacks = [(s, {}, c) for s in V03_STRATEGIES for c in ex["capitals"]]
        attacks += [("self_alt", {"world.alt_tier": 1, **({"world.alt_mutual_likes": k} if k else {})}, c0)
                    for k in (0, 2, 5, 10, 20)]
        attacks += [("buyer_pen", {"world.pen_tier": 1}, c0), ("sybil", {"world.sybil_stake_mode": "shared"}, c0)]
        attacks += [(s, o, c) for s, o in (("ring_burst", {"world.burst_period": 8}),
                                           ("ring_burst", {"world.burst_period": 12}),
                                           ("grief_core", {}), ("sybil_core", {}))
                    for c in ex["capitals"]]
        jobs = [(v_cfg, s, c, seed, o) for s, o, c in attacks for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / "attacks_v04.csv", index=False)
    print(f"v04 done {time.time() - t0:.0f}s", flush=True)


# Red team 2 (REDTEAM_2.md): parts run separately with --part; each writes <part>_rt2.csv files.
RT2_PARTS = {
    # step 1, spec gap M6.5: one stake hopped between sybils and sampled per like ("shared") vs split
    "spec": (["v0.1", "v0.3"], [("sybil", {}), ("sybil", {"world.sybil_stake_mode": "shared"})], True),
    # step 2: can a supporter-ratio rule lower the Tier 1 price bar? Paid alts / pen-names / sybils
    "tier": (["v0.1", "v0.3", "v0.3-sup1", "v0.3-sup3"],
             [("self_alt", {"world.alt_tier": 1}), ("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 2}),
              ("buyer_pen", {"world.pen_tier": 1}), ("sybil", {}), ("sybil_camo", {}), ("ring", {}), ("buyer", {})],
             True),
    # step 5: residual attacks (flooding coverage, rings of 2 and 3, reputation cap)
    "residual": (["v0.1", "v0.3", "v0.3-covliked", "v0.3-rep115"],
                 [("ring_spam_flood", {}), ("ring_spam", {}), ("ring", {"world.n_ring": 2}),
                  ("ring", {"world.n_ring": 3}), ("ring_camo", {"world.n_ring": 2})], False),
    # step 6: attacks aimed at v0.3's own mechanisms
    "attack": (["v0.1", "v0.3"],
               [("sybil_core", {}), ("grief_core", {}), ("grief", {}), ("ring_burst", {"world.burst_period": 8}),
                ("ring_burst", {"world.burst_period": 12}), ("sybil", {"world.sybil_stake_mode": "shared"}),
                ("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 2})], True),
    # step 2 follow-up: the worst case of paid alts that also spend their own budgets on each other
    "tierbar": (["v0.3", "v0.3-covliked"],
                [("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": k}) for k in (5, 10, 20)], False),
    # the candidate package against every attack in the v0.3 battery (one capital; all seeds)
    "candidate": (["v0.3", "v0.3-rt2"], [(s, {}) for s in V03_STRATEGIES], False),
    # the camouflaged ring (grief_core) and its neighbours under the two coverage fixes
    "mutual": (["v0.3", "v0.3-covliked", "v0.3-mutual"],
               [("grief_core", {}), ("grief", {}), ("ring_spam_flood", {}), ("ring_spam", {}), ("ring", {}),
                ("ring_camo", {}), ("sybil", {}), ("sybil_core", {}), ("ring", {"world.n_ring": 2})], True),
    # sparse content-free rings (paid alts liking each other) under an insularity-only rule
    "sparse": (["v0.3", "v0.3-mutual", "v0.3-ins95", "v0.3-mutual-ins95"],
               [("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 20}),
                ("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 5}), ("grief_core", {}), ("grief", {}),
                ("ring_spam_flood", {}), ("ring_ballot", {}), ("sybil", {})], False),
    # the price lever: a lower Tier 1 multiplier against every attack priced by Tier 1
    "tiermult": (["v0.3", "v0.3-rt2", "v0.3-rt2-t1q"],
                 [("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 20}),
                  ("self_alt", {"world.alt_tier": 1, "world.alt_mutual_likes": 5}), ("buyer_pen", {"world.pen_tier": 1}),
                  ("sybil", {}), ("sybil_core", {}), ("grief_core", {}), ("buyer", {})], False),
}


def run_rt2(cfg: dict, out: Path, workers: int, part: str) -> None:
    rules, attacks, both_capitals = RT2_PARTS[part]
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    r_cfg = {**cfg, "experiments": {**ex, "rules": rules}}
    caps = ex["capitals"] if both_capitals else ex["capitals"][:1]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        h = [r for rows in pool.map(honest_job, [(cfg, s, {}, rules) for s in ex["seeds"]]) for r in rows]
        pd.DataFrame(h).to_csv(out / f"honest_{part}_rt2.csv", index=False)
        jobs = [(r_cfg, s, c, seed, o) for s, o in attacks for c in caps for seed in ex["seeds"]]
        rows = [r for rs in pool.map(attack_job, jobs) for r in rs]
        pd.DataFrame(rows).to_csv(out / f"attacks_{part}_rt2.csv", index=False)
    print(f"rt2/{part} done {time.time() - t0:.0f}s", flush=True)


def run_all(cfg: dict, out: Path, workers: int, sweep: bool = True) -> None:
    out.mkdir(parents=True, exist_ok=True)
    ex = cfg["experiments"]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as pool:
        honest = [r for rows in pool.map(honest_job, [(cfg, s) for s in ex["seeds"]]) for r in rows]
        pd.DataFrame(honest).to_csv(out / "honest.csv", index=False)
        print(f"honest done {time.time() - t0:.0f}s", flush=True)
        jobs = [(cfg, s, c, seed, {}) for s in ex["strategies"] for c in ex["capitals"] for seed in ex["seeds"]]
        attacks = [r for rows in pool.map(attack_job, jobs) for r in rows]
        pd.DataFrame(attacks).to_csv(out / "attacks.csv", index=False)
        print(f"attacks done {time.time() - t0:.0f}s", flush=True)
        # Content-free farming ring, with and without ring detection, to isolate the cluster rule.
        sp_cfg = {**cfg, "experiments": {**ex, "rules": ["hive", "whitepaper", "v0.1-noring", "v0.1"]}}
        jobs = [(sp_cfg, "ring_spam", c, seed, {}) for c in ex["capitals"] for seed in ex["seeds"]]
        spam = [r for rows in pool.map(attack_job, jobs) for r in rows]
        pd.DataFrame(spam).to_csv(out / "attacks_ring_spam.csv", index=False)
        print(f"ring_spam done {time.time() - t0:.0f}s", flush=True)
        if sweep:
            sw_cfg = {**cfg, "experiments": {**ex, "rules": ["v0.1"]}}
            grid = ([{"delta": d} for d in (0.6, 0.8, 0.9, 1.0)]
                    + [{"stake_cap": c} for c in (2.0, 8.0)]
                    + [{"full_likes_per_epoch": k} for k in (10.0, 40.0)]
                    + [{"ring_coverage": c} for c in (0.3, 0.4)]
                    + [{"ring_floor": f} for f in (0.0, 0.1)]
                    + [{"pair_discount": d} for d in (0.0, 0.75)])
            jobs = [(sw_cfg, s, ex["capitals"][0], seed, o)
                    for s in ("ring", "ring_camo", "sybil_camo", "buyer") for o in grid for seed in ex["seeds"][:2]]
            sweep_rows = [r for rows in pool.map(attack_job, jobs) for r in rows]
            pd.DataFrame(sweep_rows).to_csv(out / "sweep.csv", index=False)
            hgrid = ([{"ring_coverage": c} for c in (0.3, 0.4, 0.5)] + [{"ring_floor": f} for f in (0.0, 0.1)]
                     + [{"pair_discount": d} for d in (0.0, 0.75)])
            hjobs = [(cfg, seed, o) for o in hgrid for seed in ex["seeds"][:2]]
            hrows = [r for rows in pool.map(honest_job, hjobs) for r in rows]
            pd.DataFrame(hrows).to_csv(out / "sweep_honest.csv", index=False)
            print(f"sweep done {time.time() - t0:.0f}s", flush=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.toml")
    ap.add_argument("--out", default="results/synthetic")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--quick", action="store_true", help="1 seed, 8 epochs, no sweep")
    ap.add_argument("--stage", choices=["all", "phase0", "buying", "private", "redteam", "redteam2", "redteam3",
                                        "v03", "rt2", "v04"], default="all")
    ap.add_argument("--part", choices=list(RT2_PARTS), nargs="*", help="rt2 stage: parts to run (default all)")
    ap.add_argument("--strategies", nargs="*", help="redteam stage: only these strategies (smoke tests)")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    if args.quick:
        cfg["experiments"].update(seeds=[0], epochs=8, warmup_epochs=3)
    if args.stage == "rt2":
        for part in args.part or list(RT2_PARTS):
            run_rt2(cfg, Path(args.out), args.workers, part)
        return
    if args.stage == "redteam":  # not part of "all": run explicitly
        if args.strategies:
            global REDTEAM_STRATEGIES, REDTEAM_BASELINES
            REDTEAM_STRATEGIES, REDTEAM_BASELINES = list(args.strategies), []
        run_redteam(cfg, Path(args.out), args.workers, sweep=not args.quick)
        return
    if args.stage == "redteam2":
        run_redteam2(cfg, Path(args.out), args.workers)
        return
    if args.stage == "redteam3":
        run_redteam3(cfg, Path(args.out), args.workers)
        return
    if args.stage == "v03":
        run_v03(cfg, Path(args.out), args.workers)
        return
    if args.stage == "v04":
        run_v04(cfg, Path(args.out), args.workers)
        return
    if args.stage in ("all", "phase0"):
        run_all(cfg, Path(args.out), args.workers, sweep=not args.quick)
    if args.stage in ("all", "buying"):
        run_buying(cfg, Path(args.out), args.workers, sweep=not args.quick)
    if args.stage in ("all", "private"):
        run_private(cfg, Path(args.out), args.workers, sweep=not args.quick)


if __name__ == "__main__":
    main()
