"""Personhood cost model (REDTEAM_2.md, step 2). Not a simulation of behaviour: an explicit cost
formula for what one Tier 1 or Tier 2 account costs an attacker per year, under the whitepaper's
tier rules plus the candidate limits Phase 1 could add. Every input is a parameter, because none of
them can be measured before a live network exists.

Tier rules (whitepaper, Identity): Tier 1 = 3 vouches from Tier 2+ accounts, who lose reputation if
the vouchee is later proven a sybil; Tier 2 = 90 days of activity plus one external stamp; Tier 3 =
Tier 2 plus a bonded deposit slashed on a duplicate ruling.

Attacker cost of one Tier 1 sybil per year:
    3 * tier2_cost_per_year / vouches_per_voucher      (share of the attacker's own vouchers)
  + detection_rate * (3 * vouch_bond + held_rewards)  (expected loss when a jury proves it)
Reputation lost by a voucher costs a farm account nothing (it earns nothing), so it isn't counted.
"""

from __future__ import annotations

import math


def tier1_cost_per_year(tier2_cost_per_year: float, vouches_per_voucher: float, detection_rate: float,
                        vouch_bond: float, held_rewards: float = 0.0) -> float:
    """Yearly cost of one Tier 1 sybil to an attacker who owns the three Tier 2 vouchers.
    vouches_per_voucher = math.inf models the whitepaper as written (no limit)."""
    share = 0.0 if math.isinf(vouches_per_voucher) else 3.0 * tier2_cost_per_year / vouches_per_voucher
    return share + detection_rate * (3.0 * vouch_bond + held_rewards)


def required_vouch_bond(target: float, tier2_cost_per_year: float, vouches_per_voucher: float,
                        detection_rate: float, held_rewards: float = 0.0) -> float:
    """Smallest bond per vouch that makes a Tier 1 sybil cost at least `target` per year (0 if the
    voucher share alone reaches it; inf if nothing is ever detected)."""
    share = tier1_cost_per_year(tier2_cost_per_year, vouches_per_voucher, 0.0, 0.0)
    gap = target - share - detection_rate * held_rewards
    if gap <= 0:
        return 0.0
    if detection_rate <= 0:
        return math.inf
    return gap / (3.0 * detection_rate)


def table(target: float = 22.0, tier2_costs=(5.0, 20.0, 50.0), limits=(math.inf, 10, 3),
          rates=(0.05, 0.1, 0.25, 0.5)) -> list[dict]:
    rows = []
    for c2 in tier2_costs:
        for k in limits:
            for q in rates:
                rows.append(dict(tier2_cost=c2, vouches_per_voucher=k, detection_rate=q,
                                 bond=required_vouch_bond(target, c2, k, q)))
    return rows


if __name__ == "__main__":
    import pandas as pd

    # 84 COM / year: break-even of paid Tier 1 alts that spend their whole budget on each other (REDTEAM_2 H1)
    for target in (22.0, 84.0):
        df = pd.DataFrame(table(target=target, tier2_costs=(20.0, 50.0, 150.0)))
        print(f"bond per vouch for a Tier 1 sybil to cost {target:g} COM / year")
        print(df.pivot_table(index=["tier2_cost", "vouches_per_voucher"], columns="detection_rate", values="bond")
              .round(1).to_string())
