"""Replay 12 months of real Hive votes under Commons rules.

Steps (each resumable, one command each):
    uv run python -m commons_sim.hive_replay prepare     # raw parquet -> integer-coded weekly likes
    uv run python -m commons_sim.hive_replay baseline    # Hive actual payouts + rshares check
    uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic
    uv run python -m commons_sim.hive_replay run --rule whitepaper --personhood all_human

Mapping from Hive to Commons (documented in RESULTS.md):
  - every upvote (rshares > 0) is a like; downvotes are dropped (Commons has no
    reward-removing downvotes); vote percent is ignored (likes are binary);
  - stake S = the voter's own HP in that month (delegations excluded);
  - personhood: `all_human` gives every account Tier 2; `heuristic` gives Tier 0 to
    accounts that authored nothing that received a vote in the window, Tier 1 to
    accounts younger than 90 days, Tier 2 to everyone else;
  - the pool is 1.0 per epoch, so incomes are shares of the pool.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .engine import CommonsEngine, Params
from .experiments import load_config
from .metrics import gini, top_share

DATA = Path(os.environ.get("COMMONS_DATA", "data"))
RAW = DATA / "raw"
PREP = DATA / "prepared"
VESTS_PER_HP = 352_862_890_101.684642 / 220_451_289.054  # dynamic global properties, 2026-12-02
BLOCK_SECONDS = 3.0


def _window():
    start, end, b0, b1 = (RAW / "window.txt").read_text().split()
    return pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"), int(b0), int(b1)


def prepare() -> None:
    PREP.mkdir(parents=True, exist_ok=True)
    start, end, b0, b1 = _window()
    days_per_block = BLOCK_SECONDS / 86400
    con = duckdb.connect()
    con.execute("set preserve_insertion_order = false")
    v = f"read_parquet('{(RAW / 'votes').as_posix()}/*.parquet')"
    print("accounts", flush=True)
    con.execute(f"""
        create table acc as
        select row_number() over (order by name) - 1 as id, name from (
            select voter as name from {v} union select author from {v}
        )""")
    print("posts", flush=True)
    con.execute(f"""
        create table pk as
        select author, permlink, min(block) as first_block from {v} group by 1, 2""")
    con.execute(f"""
        create table posts as
        select row_number() over () - 1 as post, a.id as author,
               coalesce(epoch(p.created) - epoch(timestamptz '{start.isoformat()}'),
                        (pk.first_block - {b0}) * {BLOCK_SECONDS}) / 86400.0 as created,
               p.created is not null as created_known,
               coalesce(p.is_root, false) as is_root,
               pk.author as author_name, pk.permlink
        from pk join acc a on a.name = pk.author
        left join read_parquet('{(RAW / 'posts.parquet').as_posix()}') p
               on p.author = pk.author and p.permlink = pk.permlink""")
    print("likes", flush=True)
    con.execute(f"""
        create table likes as
        select va.id as voter, p.post, ({'x.block'} - {b0}) * {days_per_block} as t,
               cast(floor((x.block - {b0}) * {days_per_block} / 7) as integer) as epoch
        from {v} x
        join acc va on va.name = x.voter
        join posts p on p.author_name = x.author and p.permlink = x.permlink
        where x.rshares > 0""")
    stats = con.execute(f"""
        select (select count(*) from {v}) as votes,
               (select count(*) from {v} where rshares < 0) as downvotes,
               (select count(*) from {v} where rshares = 0) as zero_votes,
               (select count(*) from likes) as likes,
               (select count(*) from acc) as accounts,
               (select count(*) from posts) as posts,
               (select count(*) from posts where created_known) as posts_known
    """).df().iloc[0].to_dict()
    (PREP / "stats.json").write_text(json.dumps({k: int(x) for k, x in stats.items()}, indent=1))
    print(stats, flush=True)
    con.execute(f"copy acc to '{(PREP / 'accounts_idx.parquet').as_posix()}' (format parquet)")
    con.execute(f"copy (select post, author, created, created_known, is_root from posts) "
                f"to '{(PREP / 'posts.parquet').as_posix()}' (format parquet)")
    (PREP / "likes").mkdir(exist_ok=True)
    con.execute(f"copy (select voter, post, t, epoch from likes where epoch >= 0 order by t) "
                f"to '{(PREP / 'likes').as_posix()}' (format parquet, partition_by (epoch), overwrite_or_ignore)")

    # Account attributes: creation day, authored anything, monthly own HP.
    acc = pd.read_parquet(PREP / "accounts_idx.parquet")
    meta = pd.read_parquet(RAW / "accounts.parquet")[["name", "created_at"]]
    acc = acc.merge(meta, on="name", how="left")
    acc["created_day"] = (acc.created_at - start).dt.total_seconds() / 86400
    authored = pd.read_parquet(PREP / "posts.parquet", columns=["author"]).author.unique()
    acc["authored"] = acc.id.isin(authored)
    bal = pd.read_parquet(RAW / "vests_by_month.parquet")
    months = pd.date_range(start.tz_convert(None).normalize().replace(day=1), end.tz_convert(None), freq="MS")
    hist = bal[bal.month.notna()].copy()
    hist["month"] = pd.to_datetime(hist.month).dt.tz_localize(None)
    cur = bal[bal.month.isna()].drop_duplicates("name").set_index("name").vests
    hp = pd.DataFrame(index=acc.name)
    for m in months:
        before = hist[hist.month <= m].sort_values("month").drop_duplicates("name", keep="last").set_index("name").vests
        after = hist[hist.month > m].sort_values("month").drop_duplicates("name", keep="first").set_index("name").vests
        col = before.reindex(acc.name)
        col = col.fillna(after.reindex(acc.name)).fillna(cur.reindex(acc.name)).fillna(0.0)
        hp[m.strftime("%Y-%m")] = col.to_numpy() / VESTS_PER_HP
    hp.index = acc.id
    hp.to_parquet(PREP / "hp_by_month.parquet")
    acc.drop(columns=["created_at"]).to_parquet(PREP / "accounts.parquet", index=False)
    print("prepared", flush=True)


def baseline() -> dict:
    """Hive's actual payouts in the window and a check that rshares reproduce them."""
    start, end, b0, b1 = _window()
    con = duckdb.connect()
    cr = f"read_parquet('{(RAW / 'comment_rewards').as_posix()}/*.parquet')"
    cu = f"read_parquet('{(RAW / 'curation_rewards').as_posix()}/*.parquet')"
    v = f"read_parquet('{(RAW / 'votes').as_posix()}/*.parquet')"
    per_author = con.execute(f"""
        select author, sum(payout) as post_value, sum(total_payout_value) as author_value,
               sum(beneficiary_payout_value) as beneficiary_value, sum(curator_payout_value) as curator_value
        from {cr} group by 1""").df()
    # rshares check: net rshares per paid-out post vs its actual payout
    per_post = con.execute(f"""
        with paid as (select author, permlink, payout from {cr}),
             rs as (select author, permlink, sum(rshares) as net_rshares from {v} group by 1, 2)
        select paid.author, paid.permlink, paid.payout, rs.net_rshares
        from paid join rs using (author, permlink)""").df()
    curation = con.execute(f"select curator, sum(reward_vests) as vests from {cu} group by 1").df()
    curation["value_hp"] = curation.vests / VESTS_PER_HP
    voted_authors = con.execute(f"select distinct author from {v} where rshares > 0").df().author
    out = Path("results/hive")
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"author": voted_authors}).to_parquet(out / "voted_authors.parquet", index=False)
    per_author.to_parquet(out / "hive_actual_per_author.parquet", index=False)
    pp = per_post[per_post.net_rshares > 0]
    rs_author = pp.groupby("author").net_rshares.sum()
    pay_author = pp.groupby("author").payout.sum()
    pa = per_author.set_index("author").reindex(voted_authors).fillna(0.0)
    res = {
        "authors_voted": int(len(voted_authors)),
        "authors_paid": int((per_author.post_value > 0).sum()),
        "total_post_value_hbd": float(per_author.post_value.sum()),
        "top1_post_value_share": top_share(pa.post_value, 0.01),
        "top10_post_value_share": top_share(pa.post_value, 0.10),
        "gini_post_value": gini(pa.post_value),
        "top1_author_value_share": top_share(pa.author_value, 0.01),
        "top1_curation_share": top_share(curation.value_hp, 0.01),
        "curators": int(len(curation)),
        "rshares_vs_payout_corr_post": float(np.corrcoef(pp.net_rshares, pp.payout)[0, 1]),
        "rshares_vs_payout_corr_author": float(np.corrcoef(rs_author, pay_author.reindex(rs_author.index))[0, 1]),
        "top1_share_by_rshares": top_share(rs_author.reindex(voted_authors).fillna(0), 0.01),
        "top1_share_by_payout_same_posts": top_share(pay_author.reindex(voted_authors).fillna(0), 0.01),
    }
    (out / "baseline.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return res


def assign_tiers(acc: pd.DataFrame, scenario: str, day: float) -> np.ndarray:
    if scenario == "all_human":
        return np.full(len(acc), 2)
    if scenario == "heuristic":
        age = day - acc.created_day.fillna(-1e9).to_numpy()
        tier = np.where(age < 90, 1, 2)
        return np.where(acc.authored.to_numpy(), tier, 0)
    raise ValueError(scenario)


def run(rule: str, personhood: str, overrides: dict, tag: str, epochs: int | None = None) -> Path:
    cfg = load_config("configs/default.toml")
    eng = {**cfg["engine"], **cfg.get("hive_replay", {}).get("engine", {}), **overrides,
           "variant": "whitepaper" if rule == "whitepaper" else "v0.1"}
    params = Params.from_dict(eng)
    acc = pd.read_parquet(PREP / "accounts.parquet").sort_values("id").reset_index(drop=True)
    hp = pd.read_parquet(PREP / "hp_by_month.parquet").sort_index()
    posts = pd.read_parquet(PREP / "posts.parquet", columns=["post", "author", "created"])
    start, end, *_ = _window()
    n_epochs = int((end - start).days // 7) if epochs is None else epochs
    engine = CommonsEngine(params, pd.DataFrame({"tier": np.full(len(acc), 2), "stake": np.zeros(len(acc))}))
    author_inc = np.zeros(len(acc))
    disc_inc = np.zeros(len(acc))
    log = []
    out = Path("results/hive") / tag
    out.mkdir(parents=True, exist_ok=True)
    for e in range(n_epochs):
        t0 = time.time()
        day = e * params.epoch_days
        month = (start + pd.Timedelta(days=day)).strftime("%Y-%m")
        engine.set_stake(hp[month].to_numpy())
        engine.set_tier(assign_tiers(acc, personhood, day))
        L = pd.read_parquet(PREP / "likes" / f"epoch={e}")[["voter", "post", "t"]]
        P = posts[posts.post.isin(L.post) | ((posts.created >= day + 7 - 30) & (posts.created < day + 7))]
        res = engine.run_epoch(L, P, 1.0)
        author_inc += res.author_income.to_numpy()
        disc_inc += res.discovery_income.to_numpy()
        fl = res.diagnostics.get("flagged_clusters", [])
        lk = res.likes
        log.append(dict(
            epoch=e, likes=len(L), counted=int(lk.valid.sum()), weight=float(lk.w.sum()),
            ring_reduced_likes=int((lk.m_cluster < 1).sum()), pair_reduced_likes=int((lk.m_pair < 1).sum()),
            flagged_clusters=len(fl), flagged_members=int(sum(c["size"] for c in fl)),
            flagged_max_size=int(max((c["size"] for c in fl), default=0)),
            flagged_detail=json.dumps([{k: round(v, 3) if isinstance(v, float) else v for k, v in c.items()} for c in fl]),
            discovery_paid=float(res.diagnostics.get("discovery_paid", 0.0)),
            distant_confirmations=int(lk.get("confirm", pd.Series(dtype=bool)).sum()),
            unallocated=float(res.unallocated), seconds=round(time.time() - t0, 1),
        ))
        print(log[-1], flush=True)
        pd.DataFrame(log).to_csv(out / "epochs.csv", index=False)
    pd.DataFrame({"id": acc.id, "name": acc.name, "author_income": author_inc / n_epochs,
                  "discovery_income": disc_inc / n_epochs}).to_parquet(out / "per_account.parquet", index=False)
    (out / "params.json").write_text(json.dumps(
        {"rule": rule, "personhood": personhood, "overrides": overrides, "epochs": n_epochs,
         "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in params.__dict__.items()}}, indent=1))
    return out


def summarize(tags: list[str]) -> pd.DataFrame:
    """Concentration over one population: authors who received at least one upvote in the window.

    `_excl` columns also drop "pool-routing" accounts whose Hive payouts go 100% to
    beneficiaries (e.g. posts that exist to fund the HBD stabilizer); they are protocol
    flows, not creators."""
    voted = pd.read_parquet("results/hive/voted_authors.parquet").author
    ha = pd.read_parquet("results/hive/hive_actual_per_author.parquet").set_index("author")
    sinks = ha[(ha.author_value == 0) & (ha.beneficiary_value > 0)].index
    pop = voted[~voted.isin(sinks)]

    def row(name, series_all):
        x, y = series_all.reindex(voted).fillna(0.0), series_all.reindex(pop).fillna(0.0)
        return dict(run=name, authors=int(len(x)), top1_share=top_share(x, 0.01), top10_share=top_share(x, 0.10),
                    gini=gini(x), top_author_share=float(x.max() / x.sum()),
                    top1_share_excl=top_share(y, 0.01), top10_share_excl=top_share(y, 0.10), gini_excl=gini(y),
                    top_author_share_excl=float(y.max() / y.sum()))

    rows = [row("hive_actual", ha.post_value)]
    rows[0]["pool_routing_accounts"] = int(len(sinks))
    rows[0]["pool_routing_share"] = float(ha.post_value.reindex(sinks).sum() / ha.post_value.sum())
    for tag in tags:
        p = Path("results/hive") / tag / "per_account.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p).set_index("name")
        rows.append(row(tag, df.author_income))
    return pd.DataFrame(rows)


def flagged_impact(tag_on: str, tag_off: str, epochs=range(8, 13)) -> dict:
    """Re-detect the largest insular cluster in a 30-day window and compare its members'
    income with ring detection on (tag_on) and off (tag_off)."""
    import random

    import igraph as ig

    posts = pd.read_parquet(PREP / "posts.parquet", columns=["post", "author"])
    L = pd.concat([pd.read_parquet(PREP / "likes" / f"epoch={e}") for e in epochs])[["voter", "post"]]
    L = L.merge(posts, on="post")
    L = L[L.voter != L.author]
    d = L.groupby(["voter", "author"]).size()
    a0, a1 = d.index.get_level_values(0), d.index.get_level_values(1)
    u = d.copy()
    u.index = pd.MultiIndex.from_arrays([np.minimum(a0, a1), np.maximum(a0, a1)])
    u = u.groupby(level=[0, 1]).sum()
    u = u[u >= 2]
    nodes = np.unique(np.concatenate([u.index.get_level_values(0), u.index.get_level_values(1)]))
    g = ig.Graph(n=len(nodes), edges=list(zip(np.searchsorted(nodes, u.index.get_level_values(0)).tolist(),
                                               np.searchsorted(nodes, u.index.get_level_values(1)).tolist())))
    ig.set_random_number_generator(random.Random(0))
    part = g.community_multilevel(weights=u.to_numpy(float).tolist())
    best, best_I = set(), 0.0
    for c in part:
        if len(c) < 3:
            continue
        m = set(nodes[c].tolist())
        I = L[L.author.isin(m)].voter.isin(m).mean()
        if I > 0.9 and len(m) > len(best):
            best, best_I = m, I
    on = pd.read_parquet(Path("results/hive") / tag_on / "per_account.parquet").set_index("id")
    off = pd.read_parquet(Path("results/hive") / tag_off / "per_account.parquet").set_index("id")
    ids = sorted(best)
    res = {
        "cluster_size": len(ids), "insularity": float(best_I),
        "income_on": float(on.author_income.reindex(ids).sum()),
        "income_off": float(off.author_income.reindex(ids).sum()),
        "pool_moved_by_ring_rules": float((on.author_income - off.author_income).abs().sum() / 2),
    }
    res["cluster_income_change_pct"] = 100 * (res["income_on"] / res["income_off"] - 1) if res["income_off"] else None
    (Path("results/hive") / "flagged_impact.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    sub.add_parser("baseline")
    r = sub.add_parser("run")
    r.add_argument("--rule", default="v0.1", choices=["v0.1", "whitepaper"])
    r.add_argument("--personhood", default="heuristic", choices=["heuristic", "all_human"])
    r.add_argument("--set", nargs="*", default=[], help="engine overrides, key=value")
    r.add_argument("--tag")
    r.add_argument("--epochs", type=int)
    s = sub.add_parser("summary")
    s.add_argument("tags", nargs="*")
    f = sub.add_parser("flagged")
    f.add_argument("--on", default="v0.1_heuristic")
    f.add_argument("--off", default="v0.1_heuristic_noring")
    args = ap.parse_args(argv)
    if args.cmd == "flagged":
        flagged_impact(args.on, args.off)
        return
    if args.cmd == "prepare":
        prepare()
    elif args.cmd == "baseline":
        baseline()
    elif args.cmd == "run":
        ov = {}
        for kv in args.set:
            k, val = kv.split("=", 1)
            ov[k] = json.loads(val)
        tag = args.tag or f"{args.rule}_{args.personhood}" + "".join(f"_{k}{v}" for k, v in ov.items())
        run(args.rule, args.personhood, ov, tag, args.epochs)
    elif args.cmd == "summary":
        print(summarize(args.tags).to_string(index=False))


if __name__ == "__main__":
    main()
