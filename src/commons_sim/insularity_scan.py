"""How many real Hive communities would a coverage-free insularity rule flag? (REDTEAM_2, sparse rings)"""
import json
import random
import sys

import igraph as ig
import numpy as np
import pandas as pd

from commons_sim.hive_replay import _cluster_stats, _ring_window

inc = pd.read_parquet("results/hive/v0.3_heuristic/per_account.parquet").set_index("id").author_income
out = {}
for last in (12, 25, 38, 51):
    p, L, u, nodes, recent, eps = _ring_window(last)
    g = ig.Graph(n=len(nodes), edges=list(zip(np.searchsorted(nodes, u.index.get_level_values(0)).tolist(),
                                              np.searchsorted(nodes, u.index.get_level_values(1)).tolist())))
    ig.set_random_number_generator(random.Random(p.seed))
    part = g.community_multilevel(weights=u.to_numpy(float).tolist())
    rows = []
    for c in part:
        if len(c) < p.ring_min_size:
            continue
        m = set(nodes[c].tolist())
        I, cov, R, *_ = _cluster_stats(m, L, recent)
        if R == 0:
            continue
        rows.append(dict(size=len(m), I=I, cov=cov, flagged_now=bool(I > p.ring_insularity and cov > p.ring_coverage),
                         share=float(inc.reindex(list(m)).fillna(0).sum() / inc.sum())))
    df = pd.DataFrame(rows)
    res = {"clusters": len(df), "flagged_now": int(df.flagged_now.sum()),
           "flagged_now_share": float(df[df.flagged_now].share.sum())}
    for t in (0.9, 0.95, 0.98):
        new = df[(df.I > t) & ~df.flagged_now]
        res[f"newly_flagged_I>{t}"] = {"clusters": int(len(new)), "members": int(new["size"].sum()),
                                       "pool_share": float(new.share.sum()),
                                       "sizes": sorted(new["size"].tolist())[-8:]}
    out[f"e{last}"] = res
    print(last, json.dumps(res), flush=True)
json.dump(out, open("results/hive/insularity_scan.json", "w", newline="\n"), indent=1)
