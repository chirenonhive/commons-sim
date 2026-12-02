"""Tables for REDTEAM_1.md from the red-team result files.

    uv run python -m commons_sim.redteam_tables            # prints markdown tables
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .hive_replay import summarize

SYN = Path("results/synthetic")
HIVE = Path("results/hive")


def _md(df: pd.DataFrame, floatfmt: str = "{:.2f}") -> str:
    cols = [str(c) for c in df.columns]
    out = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(floatfmt.format(x) if isinstance(x, float) else str(x) for x in r) + " |")
    return "\n".join(out)


def attacks() -> str:
    a = pd.read_csv(SYN / "attacks_redteam.csv")
    g = a.groupby(["strategy", "capital", "rule"]).agg(
        gain=("gain", "mean"), gain_min=("gain", "min"), gain_max=("gain", "max"),
        gain_pct=("gain_pct_of_twin", "mean"), twin=("twin_income", "mean"),
        flagged=("flagged_attack", "mean"), niche_pct=("niche_change_pct", "mean"),
        be_extra=("breakeven_per_extra_account_per_year", "mean"),
        be_like=("breakeven_price_per_bought_like", "mean")).reset_index()
    parts = []
    for cap in sorted(g.capital.unique()):
        piv = g[g.capital == cap].pivot(index="strategy", columns="rule", values="gain_pct")
        parts.append(f"Gain over honest twin, % (capital {cap:,.0f}, mean of seeds)\n\n" + _md(piv.reset_index(), "{:+.1f}"))
        piv = g[g.capital == cap].pivot(index="strategy", columns="rule", values="gain")
        parts.append(f"Gain over honest twin, COM/week (capital {cap:,.0f})\n\n" + _md(piv.reset_index(), "{:+.2f}"))
    rng = g[g.rule.isin(["v0.1", "v0.2"])][["strategy", "capital", "rule", "gain_min", "gain_max", "flagged", "niche_pct",
                                              "be_extra", "be_like"]]
    parts.append("Seed range, flags, niche change, break-evens (v0.1 / v0.2)\n\n" + _md(rng))
    return "\n\n".join(parts)


def sweep() -> str:
    s = pd.read_csv(SYN / "sweep_redteam.csv")
    out = []
    gr = s[s.strategy == "grief"].groupby(["ovr_world.n_griefers", "rule"]).agg(
        niche_change_pct=("niche_change_pct", "mean"), flagged=("flagged_attack", "mean")).reset_index()
    out.append("Griefing: niche community income vs twin, by number of Tier 1 griefers\n\n" + _md(gr))
    b = s[s.strategy == "buyer_alloc"].groupby(["ovr_world.bribe_compliance", "rule"]).agg(
        gain=("gain", "mean"), per_paid_like=("breakeven_price_per_bought_like", "mean")).reset_index()
    out.append("buyer_alloc by seller compliance (capital 10,000)\n\n" + _md(b))
    return "\n\n".join(out)


def honest() -> str:
    h = pd.read_csv(SYN / "honest_redteam.csv")
    cols = ["top1_author_share", "flagged_clusters", "vs_v01_median_honest_change_pct",
            "vs_v01_honest_losing_over_10pct_share", "vs_v01_honest_losing_over_25pct_share",
            "vs_v01_niche_change_pct", "honest_loss_pct", "niche_loss_pct"]
    return "Honest world (mean of seeds)\n\n" + _md(h.groupby("rule")[cols].mean().reset_index())


def receipt() -> str:
    r = pd.read_csv(SYN / "receipt_redteam.csv")
    g = r.groupby("rule")[["total", "delivered", "accuracy", "sole_share", "sole_accuracy"]].mean().reset_index()
    return "buyer_pen receipts at 50% compliance (seller-epochs per seed)\n\n" + _md(g, "{:.3f}")


def redteam2() -> str:
    p = SYN / "attacks_redteam2.csv"
    if not p.exists():
        return ""
    a = pd.read_csv(p)
    a["variant"] = a.strategy + a.get("ovr_world.n_griefers", pd.Series(dtype=float)).map(
        lambda x: f" n_griefers={int(x)}" if pd.notna(x) else "") + a.get("ovr_world.n_ring", pd.Series(dtype=float)).map(
        lambda x: f" n_ring={int(x)}" if pd.notna(x) else "")
    g = a.groupby(["variant", "rule"]).agg(gain=("gain", "mean"), gain_pct=("gain_pct_of_twin", "mean"),
                                          flagged=("flagged_attack", "mean"), niche_pct=("niche_change_pct", "mean"),
                                          accounts=("accounts", "first")).reset_index()
    g["per_member"] = g.gain / g.accounts
    h = pd.read_csv(SYN / "honest_redteam2.csv")
    hh = h.groupby("rule")[["honest_loss_pct", "niche_loss_pct", "flagged_clusters"]].mean().reset_index()
    return ("Two-way membership fix and small rings (capital 10,000)\n\n" + _md(g) + "\n\nHonest world\n\n" + _md(hh))


def replays() -> str:
    out = []
    for tag in ("rt_pen_top1", "rt_self_alt3"):
        p = HIVE / tag / "split_summary.json"
        if p.exists():
            out.append(f"{tag}\n\n" + _md(pd.DataFrame([json.loads(p.read_text())]).T.reset_index().rename(
                columns={"index": "metric", 0: "value"}), "{:.4f}"))
    tags = [t for t in ("v0.1_heuristic", "ballot_k50", "rt_v02_fans") if (HIVE / t).exists()]
    out.append("Concentration, real Hive likes\n\n" + _md(summarize(tags), "{:.4f}"))
    return "\n\n".join(out)


def main() -> None:
    for f in (attacks, sweep, honest, receipt, redteam2, replays):
        try:
            print(f(), "\n")
        except FileNotFoundError as e:
            print(f"({f.__name__}: missing {e.filename})\n")


if __name__ == "__main__":
    main()
