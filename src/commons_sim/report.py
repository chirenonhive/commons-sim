"""Build results/report.md (all tables) and results/figures/*.png from the results directory.

    uv run python -m commons_sim.report
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .hive_replay import summarize  # noqa: E402

RES = Path("results")
FIG = RES / "figures"
RULE_ORDER = ["hive", "whitepaper", "v0.1-propdisc", "v0.1-excessdisc", "v0.1"]
RULE_LABEL = {"hive": "Hive rules", "whitepaper": "Whitepaper", "v0.1-propdisc": "v0.1 + discovery (proportional)",
              "v0.1-excessdisc": "v0.1 + discovery (excess)",
              "v0.1": "Spec v0.1"}
STRAT_LABEL = {
    "self": "Self-voter", "ring": "Voting ring (5)", "ring_camo": "Camouflaged ring (5)",
    "sybil": "Sybil farm (20)", "sybil_camo": "Camouflaged sybil farm (20)", "spray": "Discovery spray bot",
    "buyer": "Like buyer (50/week)",
}


def md(df: pd.DataFrame, floatfmt: str = "{:.1f}") -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if isinstance(v, (float, np.floating)):
                cells.append("–" if np.isnan(v) else floatfmt.format(v))
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def synthetic_section() -> str:
    d = RES / "synthetic"
    parts = ["## Synthetic world\n"]
    a = pd.read_csv(d / "attacks.csv")
    for cap in sorted(a.capital.unique()):
        sub = a[a.capital == cap]
        g = sub.groupby(["strategy", "rule"]).gain_pct_of_twin.mean().unstack()
        g = g[[r for r in RULE_ORDER if r in g.columns]]
        g.index = [STRAT_LABEL.get(s, s) for s in g.index]
        g.columns = [RULE_LABEL[c] for c in g.columns]
        parts.append(f"### Attack gain over the same accounts behaving honestly, capital {cap:,.0f} COM (% of honest income, mean of seeds)\n")
        parts.append(md(g.reset_index().rename(columns={"index": "Attack"}), "{:+.1f}%"))
        parts.append("")
        n = sub.groupby(["strategy", "rule"]).net_gain.mean().unstack()
        n = n[[r for r in RULE_ORDER if r in n.columns]]
        n.index = [STRAT_LABEL.get(s, s) for s in n.index]
        n.columns = [RULE_LABEL[c] for c in n.columns]
        parts.append(f"Net gain per epoch after sybil costs (COM), capital {cap:,.0f}:\n")
        parts.append(md(n.reset_index().rename(columns={"index": "Attack"}), "{:+.2f}"))
        parts.append("")
        seeds = sub[sub.rule == "v0.1"].groupby("strategy").gain_pct_of_twin.agg(["min", "max"])
        seeds.index = [STRAT_LABEL.get(s, s) for s in seeds.index]
        parts.append(f"Spec v0.1 seed range of gain %, capital {cap:,.0f}:\n")
        parts.append(md(seeds.reset_index().rename(columns={"index": "Attack", "min": "min %", "max": "max %"}), "{:+.1f}"))
        parts.append("")
    be = a[a.strategy.str.startswith("sybil")].groupby(["strategy", "capital", "rule"]).breakeven_sybil_cost_per_year.mean().unstack()
    be = be[[r for r in RULE_ORDER if r in be.columns]].reset_index()
    be["strategy"] = be.strategy.map(STRAT_LABEL)
    be = be.rename(columns=RULE_LABEL)
    parts.append("### Break-even cost per sybil per year (COM): the attack pays if a Tier 1 account costs less\n")
    parts.append(md(be, "{:.1f}"))
    parts.append("")
    bp = a[a.strategy == "buyer"].groupby(["capital", "rule"]).breakeven_price_per_bought_like.mean().unstack()
    bp = bp[[r for r in RULE_ORDER if r in bp.columns]].reset_index().rename(columns=RULE_LABEL)
    parts.append("### Like buying: income per bought like (COM), i.e. the break-even price\n")
    parts.append(md(bp, "{:.2f}"))
    parts.append("")
    probe = a.groupby("rule").probe_income.mean().reindex(RULE_ORDER).dropna()
    parts.append("Reference: an honest account posting 3 times a week earns "
                 + ", ".join(f"{RULE_LABEL[r]} {v:.1f}" for r, v in probe.items())
                 + " COM per epoch (pool = 10 COM per account per epoch).\n")
    if (d / "attacks_ring_spam.csv").exists():
        sp = pd.read_csv(d / "attacks_ring_spam.csv")
        t = sp.groupby(["capital", "rule"])[["attack_income", "twin_income", "gain"]].mean().reset_index()
        t["rule"] = t.rule.map({**RULE_LABEL, "v0.1-noring": "v0.1 without ring detection"})
        parts.append("### Content-free farming ring (5 members post junk that only the ring likes), COM per epoch for the whole ring\n")
        parts.append(md(t, "{:.2f}"))
        parts.append("")

    h = pd.read_csv(d / "honest.csv")
    hg = h.groupby("rule").mean(numeric_only=True).reindex(["hive", "whitepaper", "v0.1-noring", "v0.1"]).dropna(how="all")
    hg = hg[["top1_author_share", "top10_author_share", "gini_author", "flagged_clusters", "honest_loss_pct", "niche_loss_pct"]]
    hg[["top1_author_share", "top10_author_share"]] *= 100
    hg = hg.rename(columns={"top1_author_share": "top 1% share %", "top10_author_share": "top 10% share %",
                            "gini_author": "Gini", "flagged_clusters": "clusters flagged (8 epochs)",
                            "honest_loss_pct": "honest income lost to ring rules %",
                            "niche_loss_pct": "niche community income lost %"})
    parts.append("### Honest population (no attacker)\n")
    parts.append(md(hg.reset_index(), "{:.2f}"))
    parts.append("")

    if (d / "sweep.csv").exists():
        s = pd.read_csv(d / "sweep.csv")
        ov = [c for c in s.columns if c.startswith("ovr_")]
        s["setting"] = s[ov].apply(lambda r: ", ".join(f"{c[4:]}={v:g}" for c, v in r.items() if pd.notna(v)), axis=1)
        piv = s.pivot_table(index="setting", columns="strategy", values="gain_pct_of_twin")
        piv.columns = [STRAT_LABEL.get(c, c) for c in piv.columns]
        parts.append("### Sensitivity: v0.1 attack gain % when one parameter changes (capital 10,000, 2 seeds)\n")
        parts.append(md(piv.reset_index(), "{:+.1f}"))
        parts.append("")
    if (d / "sweep_honest.csv").exists():
        s = pd.read_csv(d / "sweep_honest.csv")
        s = s[s.rule == "v0.1"]
        ov = [c for c in s.columns if c.startswith("ovr_")]
        s["setting"] = s[ov].apply(lambda r: ", ".join(f"{c[4:]}={v:g}" for c, v in r.items() if pd.notna(v)), axis=1)
        piv = s.groupby("setting")[["honest_loss_pct", "niche_loss_pct", "flagged_clusters"]].mean()
        parts.append("### Sensitivity: false positives on the honest population\n")
        parts.append(md(piv.reset_index(), "{:.2f}"))
        parts.append("")
    return "\n".join(parts)


def attack_chart() -> None:
    a = pd.read_csv(RES / "synthetic" / "attacks.csv")
    a = a[a.capital == a.capital.min()]
    g = a.groupby(["strategy", "rule"]).gain_pct_of_twin.mean().unstack()
    rules = [r for r in ["hive", "whitepaper", "v0.1"] if r in g.columns]
    g = g[rules].reindex([s for s in STRAT_LABEL if s in g.index])
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(g))
    wdt = 0.8 / len(rules)
    for i, r in enumerate(rules):
        raw = g[r].to_numpy()
        vals = np.clip(raw, None, 300)
        xs = x + i * wdt - 0.4 + wdt / 2
        ax.bar(xs, vals, wdt, label=RULE_LABEL[r])
        for xx, rv in zip(xs, raw):
            if rv > 300:
                ax.text(xx, 305, f"{rv:,.0f}%", ha="center", va="bottom", fontsize=7, rotation=90)
    ax.set_ylim(top=420)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(x, [STRAT_LABEL[s] for s in g.index], rotation=20, ha="right")
    ax.set_ylabel("gain over honest behaviour (%, clipped at 300)")
    ax.set_title("What each attack earns above behaving honestly (capital 10,000 COM)")
    ax.legend()
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "attack_gain.png", dpi=130)
    plt.close(fig)


def hive_section(tags: list[str]) -> str:
    hv = RES / "hive"
    if not (hv / "baseline.json").exists():
        return "## Hive replay\n\nNot run yet.\n"
    base = json.loads((hv / "baseline.json").read_text())
    sp = Path("data") / os.environ.get("COMMONS_PREP", "prepared") / "stats.json"
    stats = json.loads(sp.read_text()) if sp.exists() else {}
    parts = ["## Hive replay (real data)\n"]
    if stats:
        parts.append("Data: " + ", ".join(f"{k} = {v:,}" for k, v in stats.items()) + "\n")
    parts.append("Baseline check: correlation between a post's net rshares and its actual payout = "
                 f"{base['rshares_vs_payout_corr_post']:.3f} per post, {base['rshares_vs_payout_corr_author']:.4f} per author; "
                 f"top-1% share by rshares {100 * base['top1_share_by_rshares']:.1f}% vs by payout "
                 f"{100 * base['top1_share_by_payout_same_posts']:.1f}%.\n")
    s = summarize(tags)
    pct = [c for c in s.columns if "share" in c]
    s[pct] = 100 * s[pct]
    s = s.rename(columns={
        "top1_share": "top 1 % (all)", "top10_share": "top 10 % (all)", "gini": "Gini (all)",
        "top_author_share": "largest author % (all)", "top1_share_excl": "top 1 % (excl. pool-routing)",
        "top10_share_excl": "top 10 % (excl.)", "gini_excl": "Gini (excl.)",
        "top_author_share_excl": "largest author % (excl.)",
        "pool_routing_accounts": "pool-routing accounts", "pool_routing_share": "pool-routing share %"})
    parts.append(md(s, "{:.2f}"))
    parts.append("")
    for tag in tags:
        e = hv / tag / "epochs.csv"
        if e.exists():
            ep = pd.read_csv(e)
            parts.append(
                f"- `{tag}`: {len(ep)} epochs, {ep.likes.mean():,.0f} likes/epoch of which {ep.counted.mean():,.0f} counted; "
                f"{ep.flagged_clusters.mean():.1f} clusters flagged/epoch ({ep.flagged_members.mean():.0f} accounts), "
                f"{ep.ring_reduced_likes.mean():,.0f} likes/epoch reduced by cluster rule, "
                f"{ep.pair_reduced_likes.mean():,.0f} by reciprocity; discovery paid in "
                f"{(ep.discovery_paid > 0).sum()} epochs.")
    parts.append("")
    fi = hv / "flagged_impact.json"
    if fi.exists():
        f = json.loads(fi.read_text())
        parts.append(f"Largest flagged cluster (re-detected on epochs 8–12): {f['cluster_size']} accounts, insularity "
                     f"{f['insularity']:.3f}; its members' 12-month author income changes by "
                     f"{f['cluster_income_change_pct']:+.1f}% with ring detection on. Ring rules move "
                     f"{100 * f['pool_moved_by_ring_rules']:.2f}% of the yearly pool in total.\n")
    return "\n".join(parts)


def lorenz_chart(tags: list[str]) -> None:
    hv = RES / "hive"
    if not (hv / "voted_authors.parquet").exists():
        return
    voted = pd.read_parquet(hv / "voted_authors.parquet").author
    ha = pd.read_parquet(hv / "hive_actual_per_author.parquet").set_index("author")
    sinks = ha[(ha.author_value == 0) & (ha.beneficiary_value > 0)].index
    voted = voted[~voted.isin(sinks)]  # drop pool-routing accounts (see summarize)
    actual = ha.post_value.reindex(voted).fillna(0)
    series = {"Hive actual payouts": actual.to_numpy()}
    for tag in tags:
        p = hv / tag / "per_account.parquet"
        if p.exists():
            df = pd.read_parquet(p).set_index("name")
            series[tag] = df.author_income.reindex(voted).fillna(0).to_numpy()
    labels = {"v0.1_heuristic": "Commons v0.1 (heuristic personhood)",
              "v0.1_all_human": "Commons v0.1 (every account human)",
              "whitepaper_all_human": "Whitepaper rules (every account human)"}
    fig, ax = plt.subplots(figsize=(7, 4.8))
    for name, x in series.items():
        x = np.sort(x)[::-1]
        c = np.cumsum(x) / x.sum()
        frac = np.arange(1, len(c) + 1) / len(c)
        ax.plot(100 * frac, 100 * c, label=labels.get(name, name))
    ax.set_xscale("log")
    ax.axvline(1, color="grey", lw=0.6, ls="--")
    ax.axhline(15, color="grey", lw=0.6, ls=":")
    ax.text(1.1, 16.5, "15% target", fontsize=8, color="grey")
    ax.set_xlabel("top X% of authors (log scale)")
    ax.set_ylabel("% of yearly rewards they receive")
    ax.set_title("Who gets the rewards: same 71M Hive likes, 12 months\n(pool-routing accounts excluded)")
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "lorenz_hive.png", dpi=130)
    plt.close(fig)


def main() -> None:
    tags = sorted(p.name for p in (RES / "hive").glob("*") if (p / "per_account.parquet").exists() and not p.name.startswith("test"))
    text = ["# Phase 0 result tables (generated by `python -m commons_sim.report`)\n", hive_section(tags), synthetic_section()]
    (RES / "report.md").write_text("\n".join(text), encoding="utf-8")
    attack_chart()
    lorenz_chart([t for t in tags if t in ("v0.1_heuristic", "v0.1_all_human", "whitepaper_all_human")])
    print((RES / "report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
