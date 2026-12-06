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

from .clustering import louvain_det
from .engine import CommonsEngine, Params
from .experiments import load_config
from .metrics import gini, top_share

DATA = Path(os.environ.get("COMMONS_DATA", "data"))
RAW = DATA / "raw"
# Prepared data directory. `prepare` now times likes, posts and follows from block timestamps
# (data/raw/block_times.parquet, `hive_fetch --block-times`). Every published result up to 65b56f2 was
# computed on data/prepared built the old way (block height x 3 s, which drifts 26.6 h behind real
# time over the window); keep that directory to reproduce them, and prepare block-time data into
# another one: COMMONS_PREP=prepared_bt. Measured effect on v0.4: top-1% share 16.837% -> 16.824%.
PREP = DATA / os.environ.get("COMMONS_PREP", "prepared")
VESTS_PER_HP = 352_862_890_101.684642 / 220_451_289.054  # dynamic global properties, 2026-12-02
BLOCK_SECONDS = 3.0


def _window():
    start, end, b0, b1 = (RAW / "window.txt").read_text().split()
    return pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"), int(b0), int(b1)


def _block_anchors() -> pd.DataFrame:
    """Every 1,000th block's timestamp (`hive_fetch --block-times`), as seconds from the window start.
    Hive misses some block slots, so height x 3 s runs 26.6 h behind real time by the window's end."""
    start = _window()[0]
    bt = pd.read_parquet(RAW / "block_times.parquet")
    ts = (pd.to_datetime(bt.created_at).dt.tz_localize("UTC") - start).dt.total_seconds()
    return pd.DataFrame({"num": bt.num.to_numpy(np.int64), "ts": ts.to_numpy(float)})


def block_days(blocks) -> np.ndarray:
    """Real time of each block in days from the window start: linear between anchors, 3 s per block
    outside them (follows made before the window)."""
    a = _block_anchors()
    num, ts = a.num.to_numpy(float), a.ts.to_numpy()
    b = np.asarray(blocks, dtype=float)
    d = np.interp(b, num, ts)
    lo, hi = b < num[0], b > num[-1]
    d[lo] = ts[0] + (b[lo] - num[0]) * BLOCK_SECONDS
    d[hi] = ts[-1] + (b[hi] - num[-1]) * BLOCK_SECONDS
    return d / 86400


def load_follows(acc: pd.DataFrame, start=None) -> pd.DataFrame:
    """Follow edges among the replay's accounts (data/raw/follows.parquet, `hive_fetch --follows`) as
    engine follow intervals: t_on = creation day relative to the window start (negative = before it).
    Hive only keeps current follows, so removed follows are missing (SPEC §16.8)."""
    f = pd.read_parquet(RAW / "follows.parquet")
    ids = dict(zip(acc.name, acc.id))
    f = f[f.follower.isin(ids) & f.following.isin(ids)]
    return pd.DataFrame({"follower": f.follower.map(ids).to_numpy(), "following": f.following.map(ids).to_numpy(),
                         "t_on": block_days(f.block.to_numpy())})


def prepare() -> None:
    PREP.mkdir(parents=True, exist_ok=True)
    start, end, b0, b1 = _window()
    con = duckdb.connect()
    con.execute("set preserve_insertion_order = false")
    anchors = _block_anchors()  # noqa: F841 (read by duckdb below)
    con.execute("""
        create table bt as
        select num, ts, lead(num) over (order by num) as num_next, lead(ts) over (order by num) as ts_next
        from anchors""")
    # real time in seconds from the window start of block column `b`, interpolated between anchors
    secs = "(bt.ts + ({b} - bt.num) * coalesce((bt.ts_next - bt.ts) / (bt.num_next - bt.num), %s))" % BLOCK_SECONDS
    v = f"read_parquet('{(RAW / 'votes').as_posix()}/*.parquet')"
    print("accounts", flush=True)
    con.execute(f"""
        create table acc as
        select row_number() over (order by name) - 1 as id, name from (
            select voter as name from {v} union select author from {v}
        )""")
    print("posts", flush=True)
    con.execute(f"""
        create table pk0 as
        select author, permlink, min(block) as first_block from {v} group by 1, 2""")
    con.execute(f"""
        create table pk as
        select pk0.author, pk0.permlink, pk0.first_block, {secs.format(b='pk0.first_block')} as first_secs
        from pk0 asof join bt on pk0.first_block >= bt.num""")
    rp = f"read_parquet('{(RAW / 'posts.parquet').as_posix()}')"
    con.execute(f"""
        create table cats as
        select category, row_number() over (order by category) - 1 as cat
        from (select distinct category from {rp} where category is not null and category <> '')""")
    con.execute(f"""
        create table posts as
        select row_number() over (order by pk.author, pk.permlink) - 1 as post, a.id as author,
               coalesce(epoch(p.created) - epoch(timestamptz '{start.isoformat()}'),
                        pk.first_secs) / 86400.0 as created,
               p.created is not null as created_known,
               coalesce(p.is_root, false) as is_root,
               coalesce(c.cat, -1) as category,
               pk.author as author_name, pk.permlink
        from pk join acc a on a.name = pk.author
        left join {rp} p on p.author = pk.author and p.permlink = pk.permlink
        left join cats c on c.category = p.category""")
    print("likes", flush=True)
    con.execute(f"""
        create table likes as
        select voter, post, t, cast(floor(t / 7) as integer) as epoch from (
            select va.id as voter, p.post, {secs.format(b='x.block')} / 86400.0 as t
            from {v} x
            asof join bt on x.block >= bt.num
            join acc va on va.name = x.voter
            join posts p on p.author_name = x.author and p.permlink = x.permlink
            where x.rshares > 0)""")
    stats = con.execute(f"""
        select (select count(*) from {v}) as votes,
               (select count(*) from {v} where rshares < 0) as downvotes,
               (select count(*) from {v} where rshares = 0) as zero_votes,
               (select count(*) from likes) as likes,
               (select count(*) from acc) as accounts,
               (select count(*) from posts) as posts,
               (select count(*) from posts where created_known) as posts_known
    """).df().iloc[0].to_dict()
    (PREP / "stats.json").write_text(json.dumps({k: int(x) for k, x in stats.items()}, indent=1), newline="\n")
    print(stats, flush=True)
    con.execute(f"copy acc to '{(PREP / 'accounts_idx.parquet').as_posix()}' (format parquet)")
    con.execute(f"copy (select post, author, created, created_known, is_root, category from posts) "
                f"to '{(PREP / 'posts.parquet').as_posix()}' (format parquet)")
    (PREP / "likes").mkdir(exist_ok=True)
    con.execute(f"copy (select voter, post, t, epoch from likes where epoch >= 0 and epoch < 52 order by t) "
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
    (out / "baseline.json").write_text(json.dumps(res, indent=1), newline="\n")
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


INJECTED = ("__buyer_random", "__buyer_topic")


def inject_buyers(e: int, day: float, L: pd.DataFrame, L_prev: pd.DataFrame, posts: pd.DataFrame,
                  tiers: np.ndarray, n_acc: int, cat_x: int, post_base: int, n_likes: int = 50,
                  n_posts: int = 3, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Two fake accounts (ids n_acc, n_acc + 1) each post n_posts times in category cat_x and
    buy n_likes likes per epoch. `__buyer_random` buys from random tier >= 1 voters active this
    epoch (a click farm); `__buyer_topic` buys only from tier >= 1 voters who liked >= 3 posts
    in cat_x during the previous epoch (real community members)."""
    rng = np.random.default_rng([seed, e, 4242])
    created = day + 0.5 + 2.0 * np.arange(n_posts)
    new_posts = pd.DataFrame({
        "post": post_base + np.arange(2 * n_posts), "author": np.repeat([n_acc, n_acc + 1], n_posts),
        "created": np.tile(created, 2), "category": cat_x})
    active = np.unique(L.voter.to_numpy())
    active = active[tiers[active] >= 1]
    pc = L_prev.merge(posts[["post", "category"]], on="post")
    counts = pc[pc.category == cat_x].groupby("voter").size()
    members = counts[counts >= 3].index.to_numpy()
    members = members[tiers[members] >= 1]
    rows = []
    for k, pool in enumerate((active, members)):
        if len(pool) == 0:
            continue
        chosen = rng.choice(pool, size=min(n_likes, len(pool)), replace=False)
        mine = new_posts[new_posts.author == n_acc + k]
        for j, sv in enumerate(chosen):
            p = mine.iloc[j % n_posts]
            rows.append((int(sv), int(p.post), float(p.created) + 0.2))
    return pd.DataFrame(rows, columns=["voter", "post", "t"]), new_posts


def split_authors(posts: pd.DataFrame, n_acc: int, mode: str, k: int,
                  base_tag: str = "v0.1_heuristic") -> tuple[pd.DataFrame, np.ndarray, pd.Series]:
    """Red-team author splitting (REDTEAM_1.md). Moves posts to new author ids n_acc.. and
    returns (posts, owner, orig): owner[i] is the real account behind new id n_acc + i, orig maps
    each moved post to its real author.
      top1:K  every post of the top-1% authors of `base_tag` goes to one of K pen-names (post % K);
              the owner keeps voting, readers' likes now spread over K authors (less pair decay).
      self:K  every post its author self-liked in the window goes to one of K alts of that author,
              so the self-like counts (Tier 0 authors can receive pool income, SPEC §1).
      selfpaid:K  as self:K, but each alt is a separate paid-for Tier 1 person (REDTEAM_2: the
              attack that sets the Tier 1 price bar under v0.3)."""
    if mode == "top1":
        pa = pd.read_parquet(Path("results/hive") / base_tag / "per_account.parquet")
        pa = pa[pa.author_income > 0].sort_values("author_income", ascending=False)
        owners_all = pa.id.to_numpy()[: max(1, int(round(0.01 * len(pa))))]
        sel = posts.author.isin(owners_all).to_numpy()
    elif mode in ("self", "selfpaid"):
        con = duckdb.connect()
        lk = f"read_parquet('{(PREP / 'likes').as_posix()}/*/*.parquet')"
        pp = f"read_parquet('{(PREP / 'posts.parquet').as_posix()}')"
        selfp = con.execute(f"select distinct l.post from {lk} l join {pp} p on p.post = l.post "
                            f"where l.voter = p.author").df().post.to_numpy()
        sel = posts.post.isin(selfp).to_numpy()
    else:
        raise ValueError(mode)
    owners = np.unique(posts.author.to_numpy()[sel])
    rank = np.searchsorted(owners, posts.author.to_numpy()[sel])
    posts = posts.copy()
    orig = pd.Series(posts.author.to_numpy()[sel], index=posts.post.to_numpy()[sel])
    posts.loc[sel, "author"] = n_acc + rank * k + (posts.post.to_numpy()[sel] % k)
    return posts, np.repeat(owners, k), orig


def run(rule: str, personhood: str, overrides: dict, tag: str, epochs: int | None = None,
        inject: bool = False, split: str | None = None) -> Path:
    cfg = load_config("configs/default.toml")
    v03 = cfg["engine"].get("v03", {}) if rule in ("v0.3", "v0.4") else {}
    v04 = cfg["engine"].get("v04", {}) if rule == "v0.4" else {}
    eng = {**cfg["engine"], **cfg.get("hive_replay", {}).get("engine", {}), **v03, **v04, **overrides,
           "variant": "whitepaper" if rule == "whitepaper" else "v0.1"}
    if rule in ("v0.2", "v0.3", "v0.4"):  # private ballots: at most K authors per voter per epoch
        eng["ballot_max_authors"] = overrides.get("ballot_max_authors", eng.get("v02_ballot_max_authors", 20))
    params = Params.from_dict(eng)
    acc = pd.read_parquet(PREP / "accounts.parquet").sort_values("id").reset_index(drop=True)
    hp = pd.read_parquet(PREP / "hp_by_month.parquet").sort_index()
    posts = pd.read_parquet(PREP / "posts.parquet", columns=["post", "author", "created", "category"])
    start, end, *_ = _window()
    n_epochs = int((end - start).days // 7) if epochs is None else epochs
    n_acc = len(acc)
    owner = np.zeros(0, dtype=np.int64)
    drop_self = None
    if split:
        if inject:
            raise ValueError("--split and --inject can't be combined")
        mode, k = split.split(":")
        posts, owner, orig = split_authors(posts, n_acc, mode, int(k))
        if mode == "top1":  # isolate the pen-name effect: the owner's likes on their own pen-names stay void
            drop_self = orig
    n_extra = len(owner)
    paid = bool(split) and split.startswith("selfpaid")  # alts are separate, paid-for Tier 1 persons
    n_tot = n_acc + (2 if inject else 0) + n_extra
    engine = CommonsEngine(params, pd.DataFrame({"tier": np.full(n_tot, 2), "stake": np.zeros(n_tot)}))
    if params.rep_follows:
        engine.set_follows(load_follows(acc, start))
    if n_extra and not paid:  # pen-names / alts belong to their owner's person (used when person_keyed)
        engine.set_person(np.concatenate([np.arange(n_tot - n_extra), owner]).astype(np.int64))
    author_inc = np.zeros(n_tot)
    disc_inc = np.zeros(n_tot)
    L_prev = pd.DataFrame({"voter": pd.Series(dtype="int64"), "post": pd.Series(dtype="int64"), "t": 0.0})
    author_epochs: list[pd.DataFrame] = []
    cat_x, post_base = -1, int(posts.post.max()) + 1
    if inject:  # buyers post in the category with the most distinct likers in epoch 0
        l0 = pd.read_parquet(PREP / "likes" / "epoch=0")[["voter", "post"]].merge(posts, on="post")
        cat_x = int(l0[l0.category >= 0].groupby("category").voter.nunique().idxmax())
    log = []
    out = Path("results/hive") / tag
    out.mkdir(parents=True, exist_ok=True)
    for e in range(n_epochs):
        t0 = time.time()
        day = e * params.epoch_days
        month = (start + pd.Timedelta(days=day)).strftime("%Y-%m")
        tiers = assign_tiers(acc, personhood, day)
        stake = hp[month].to_numpy()
        if inject:
            tiers, stake = np.append(tiers, [2, 2]), np.append(stake, [0.0, 0.0])
        if n_extra:  # pen-names / alts: no stake; Tier 0 unless bound to their owner's person or paid for
            if paid:
                extra_t = np.ones(n_extra, dtype=int)
            else:
                extra_t = tiers[owner] if params.person_keyed else np.zeros(n_extra, dtype=int)
            tiers, stake = np.append(tiers, extra_t), np.append(stake, np.zeros(n_extra))
        engine.set_stake(stake)
        engine.set_tier(tiers)
        L = pd.read_parquet(PREP / "likes" / f"epoch={e}")[["voter", "post", "t"]]
        if drop_self is not None:
            L = L[(L.voter.to_numpy() != drop_self.reindex(L.post.to_numpy()).fillna(-1).to_numpy())]
        L_real = L
        inj = {}
        if inject:
            bl, bp = inject_buyers(e, day, L, L_prev, posts, tiers, n_acc, cat_x, post_base + 6 * e)
            posts = pd.concat([posts, bp], ignore_index=True)
            L = pd.concat([L, bl], ignore_index=True)
            inj = {"inject_category": cat_x,
                   "inject_topic_sellers": int(bl.post.isin(bp[bp.author == n_acc + 1].post).sum())}
        P = posts[posts.post.isin(L.post) | ((posts.created >= day + 7 - 30) & (posts.created < day + 7))]
        res = engine.run_epoch(L, P, 1.0)
        L_prev = L_real
        if params.like_context != "none":
            lk_ = res.likes[res.likes.valid & (res.likes.w > 0)]
            stranger = lk_.ctx <= params.ctx_new + 1e-9
            g = lk_.assign(sw=lk_.w.where(stranger, 0.0)).groupby("author").agg(
                w=("w", "sum"), stranger_w=("sw", "sum"), likers=("voter", "nunique"))
            author_epochs.append(g.reset_index().assign(epoch=e))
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
            ctx_mean=float(lk.ctx[lk.valid].mean()) if lk.valid.any() else 1.0,
            ctx_discounted_share=float((lk.ctx[lk.valid] < 1).mean()) if lk.valid.any() else 0.0,
            **inj,
            **({"inject_random_income": float(res.author_income[n_acc]),
                "inject_topic_income": float(res.author_income[n_acc + 1]),
                "avg_counted_like_value": 1.0 / max(1, int((lk.w > 0).sum()))} if inject else {}),
        ))
        print(log[-1], flush=True)
        pd.DataFrame(log).to_csv(out / "epochs.csv", index=False)
    if author_epochs:
        pd.concat(author_epochs, ignore_index=True).to_parquet(out / "author_epochs.parquet", index=False)
    names = acc.name.tolist() + (list(INJECTED) if inject else []) + [f"__split{i}" for i in range(n_extra)]
    owners = np.concatenate([np.arange(n_acc + (2 if inject else 0)), owner]).astype(np.int64)
    pd.DataFrame({"id": np.arange(n_tot), "name": names, "owner": owners, "author_income": author_inc / n_epochs,
                  "discovery_income": disc_inc / n_epochs, "rep": engine.rep}).to_parquet(out / "per_account.parquet",
                                                                                         index=False)
    (out / "params.json").write_text(json.dumps(
        {"rule": rule, "personhood": personhood, "overrides": overrides, "epochs": n_epochs, "inject": inject,
         "split": split,
         "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in params.__dict__.items()}}, indent=1), newline="\n")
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


def flagged_impact(tag_on: str, tag_off: str, epochs=range(8, 13), out_name: str = "flagged_impact.json") -> dict:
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
    src = np.searchsorted(nodes, u.index.get_level_values(0))
    dst = np.searchsorted(nodes, u.index.get_level_values(1))
    params_on = json.loads((Path("results/hive") / tag_on / "params.json").read_text()).get("params", {})
    if params_on.get("ring_partition") == "louvain_det":  # the run's own partition algorithm (SPEC §5c)
        lab = louvain_det(len(nodes), src, dst, u.to_numpy(np.int64))
        part = [np.flatnonzero(lab == c) for c in range(int(lab.max()) + 1)]
    else:
        g = ig.Graph(n=len(nodes), edges=list(zip(src.tolist(), dst.tolist())))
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
    (Path("results/hive") / out_name).write_text(json.dumps(res, indent=1), newline="\n")
    print(json.dumps(res, indent=1))
    return res


def stranger_flags(df: pd.DataFrame, window: int = 4, share: float = 0.8, min_likers: float = 20) -> pd.DataFrame:
    """Jury trigger (SPEC §3a, detect-don't-discount): flag an author in epoch e when, over the
    last `window` epochs, at least `share` of their like weight came from pure strangers (no
    earlier like on the author, no above-average interest in the topic) and they averaged at
    least `min_likers` distinct likers per epoch."""
    epochs = np.arange(df.epoch.min(), df.epoch.max() + 1)
    out = []
    for col in ("w", "stranger_w", "likers"):
        piv = df.pivot_table(index="epoch", columns="author", values=col, aggfunc="sum").reindex(epochs).fillna(0.0)
        out.append(piv.rolling(window, min_periods=window).sum().stack().rename(col))
    r = pd.concat(out, axis=1).reset_index()
    r = r[r.w > 0]
    r["share"] = r.stranger_w / r.w
    r["mean_likers"] = r.likers / window
    r["flagged"] = (r.share >= share) & (r.mean_likers >= min_likers)
    return r


def detect(tag: str) -> dict:
    """Trade-off between catching the injected buyers and flagging honest authors."""
    d = Path("results/hive") / tag
    ae = pd.read_parquet(d / "author_epochs.parquet")
    acc = pd.read_parquet(d / "per_account.parquet")
    buyers = dict(zip(acc.name, acc.id))
    rnd, top = buyers.get(INJECTED[0]), buyers.get(INJECTED[1])
    rows = []
    for share in (0.5, 0.6, 0.7, 0.8, 0.9):
        for ml in (10, 20, 40):
            f = stranger_flags(ae, 4, share, ml)
            honest = f[~f.author.isin([rnd, top])]
            per_ep = honest.groupby("epoch")
            tot_w = f.groupby("epoch").w.sum()
            rows.append(dict(
                share=share, min_likers=ml,
                honest_flagged_per_week=float(per_ep.flagged.sum().mean()),
                honest_weight_held_pct=float(100 * (honest.w.where(honest.flagged, 0.0).groupby(honest.epoch).sum()
                                                    / tot_w).mean()),
                click_farm_weeks_caught_pct=float(100 * f[f.author == rnd].flagged.mean()),
                community_buyer_weeks_caught_pct=float(100 * f[f.author == top].flagged.mean()),
            ))
    res = pd.DataFrame(rows)
    shares = stranger_flags(ae, 4, 1.1, 0)
    summary = {
        "click_farm_median_stranger_share": float(shares[shares.author == rnd].share.median()),
        "community_buyer_median_stranger_share": float(shares[shares.author == top].share.median()),
        "honest_median_stranger_share": float(shares[~shares.author.isin([rnd, top])].share.median()),
        "tradeoff": res.to_dict(orient="records"),
    }
    (d / "detect.json").write_text(json.dumps(summary, indent=1), newline="\n")
    print(res.round(2).to_string(index=False))
    print({k: round(v, 3) for k, v in summary.items() if k != "tradeoff"})
    return summary


def split_summary(tag: str, base: str = "v0.1_heuristic") -> dict:
    """Author-splitting runs: concentration counted per account (what the exit gate measures) and per
    real owner, and how much the split owners gained against the unsplit baseline run.

    `top1_share_*` keys count earning accounts only (kept so published numbers reproduce);
    `*_voted` keys use gate 1's population (SPEC §16.3): every author who received at least one
    vote in the window, earning or not. A pen-name counts as voted when its owner did (its posts
    are the owner's voted posts, redistributed)."""
    d = Path("results/hive") / tag
    s = pd.read_parquet(d / "per_account.parquet")
    bdf = pd.read_parquet(Path("results/hive") / base / "per_account.parquet").set_index("id")
    b = bdf.author_income
    acct = s.author_income[s.author_income > 0]
    own = s.groupby("owner").author_income.sum()
    owners = np.unique(s.owner[s.id >= len(b)].to_numpy())
    so, bo = own.reindex(owners).fillna(0.0), b.reindex(owners).fillna(0.0)
    ok = bo > 0
    voted = set(pd.read_parquet("results/hive/voted_authors.parquet").author)
    voted_ids = bdf.index[bdf.name.isin(voted).to_numpy()]
    s_voted = s.owner.isin(voted_ids).to_numpy()
    res = {
        "accounts_split_owners": int(len(owners)), "extra_accounts": int((s.id >= len(b)).sum()),
        "top1_share_per_account": top_share(acct, 0.01), "top1_share_per_owner": top_share(own[own > 0], 0.01),
        "top1_share_base": top_share(b[b > 0], 0.01),
        "voted_authors": int(len(voted_ids)),
        "top1_share_per_account_voted": top_share(s.author_income[s_voted], 0.01),
        "top1_share_per_owner_voted": top_share(own.reindex(voted_ids).fillna(0.0), 0.01),
        "top1_share_base_voted": top_share(b.reindex(voted_ids).fillna(0.0), 0.01),
        "owners_pool_share_base": float(bo.sum() / b.sum()), "owners_pool_share_split": float(so.sum() / s.author_income.sum()),
        "owners_income_change_pct": float(100 * (so.sum() / bo.sum() - 1)) if bo.sum() > 0 else None,
        "owners_median_change_pct": float(100 * np.median(so[ok] / bo[ok] - 1)) if ok.any() else None,
        "owners_gaining_over_10pct_share": float(100 * ((so[ok] / bo[ok] - 1) > 0.10).mean()) if ok.any() else None,
    }
    (d / "split_summary.json").write_text(json.dumps(res, indent=1), newline="\n")
    print(json.dumps(res, indent=1))
    return res


def _ring_window(last_epoch: int, personhood: str = "heuristic"):
    """The 30-day like window ending with `last_epoch` as the engine's ring detection sees it:
    (params, likes L with authors, undirected edge counts u >= ring_min_edge_likes, nodes, recent posts)."""
    cfg = load_config("configs/default.toml")
    p = Params.from_dict({**cfg["engine"], "variant": "v0.1"})
    acc = pd.read_parquet(PREP / "accounts.parquet").sort_values("id").reset_index(drop=True)
    posts = pd.read_parquet(PREP / "posts.parquet", columns=["post", "author", "created"])
    e1 = (last_epoch + 1) * p.epoch_days
    e0 = e1 - p.ring_window_days
    eps = range(max(0, int(e0 // p.epoch_days)), last_epoch + 1)
    L = pd.concat([pd.read_parquet(PREP / "likes" / f"epoch={e}")[["voter", "post", "t"]] for e in eps])
    L = L[(L.t >= e0) & (L.t < e1)].merge(posts, on="post")
    tiers = assign_tiers(acc, personhood, last_epoch * p.epoch_days)
    L = L[(tiers[L.voter.to_numpy()] > 0) & (L.voter != L.author)].drop_duplicates(["voter", "post"])
    d = L.groupby(["voter", "author"]).size()
    a0, a1 = d.index.get_level_values(0), d.index.get_level_values(1)
    u = d.copy()
    u.index = pd.MultiIndex.from_arrays([np.minimum(a0, a1), np.maximum(a0, a1)])
    u = u.groupby(level=[0, 1]).sum()
    u = u[u >= p.ring_min_edge_likes]
    nodes = np.unique(np.concatenate([u.index.get_level_values(0), u.index.get_level_values(1)]))
    recent = posts[(posts.created >= e0) & (posts.created < e1)]
    return p, L, u, nodes, recent, list(eps)


def _cluster_stats(m: set, L: pd.DataFrame, recent: pd.DataFrame):
    """(insularity, coverage, R, I_in, P, N) of member set m, as in SPEC §5b."""
    n = len(m)
    recv = L[L.author.isin(m)]
    R = len(recv)
    I_in = int(recv.voter.isin(m).sum())
    mp = recent[recent.author.isin(m)]
    P = len(mp)
    if R == 0 or P == 0 or n < 2:
        return 0.0, 0.0, R, I_in, P, 0
    N = int(recv[recv.voter.isin(m) & recv.post.isin(mp.post)].shape[0])
    return I_in / R, N / (P * (n - 1)), R, I_in, P, N


def griefable(last_epoch: int = 12, personhood: str = "heuristic", base_tag: str = "v0.1_heuristic") -> dict:
    """Griefing ring detection on the real like graph (REDTEAM_1.md). Rebuilds the clusters the
    engine sees in the 30-day window ending with `last_epoch` and computes, for each cluster of
    size >= ring_min_size, how many Tier 1 griefers who like every member post in the window
    would push it over both thresholds (SPEC §5b), assuming they land in the cluster:
        coverage   (N + gP) / (P (n - 1 + g)) > c*      ->  g > ((n - 1) c* P - N) / ((1 - c*) P)
        insularity (I_in + gP) / (R + gP) > i*          ->  g > (i* R - I_in) / ((1 - i*) P)
    N distinct internal likes on member posts, P member posts, R likes received, I_in from members."""
    import random

    import igraph as ig

    p, L, u, nodes, recent, eps = _ring_window(last_epoch, personhood)
    g = ig.Graph(n=len(nodes), edges=list(zip(np.searchsorted(nodes, u.index.get_level_values(0)).tolist(),
                                               np.searchsorted(nodes, u.index.get_level_values(1)).tolist())))
    ig.set_random_number_generator(random.Random(p.seed))
    part = g.community_multilevel(weights=u.to_numpy(float).tolist())
    inc = pd.read_parquet(Path("results/hive") / base_tag / "per_account.parquet").set_index("id").author_income
    rows = []
    for c in part:
        if len(c) < p.ring_min_size:
            continue
        m = set(nodes[c].tolist())
        n = len(m)
        I, cov, R, I_in, P, N = _cluster_stats(m, L, recent)
        if R == 0 or P == 0:
            continue
        cs, ins = p.ring_coverage, p.ring_insularity
        g_cov = max(0.0, ((n - 1) * cs * P - N) / ((1 - cs) * P))
        g_ins = max(0.0, (ins * R - I_in) / ((1 - ins) * P))
        g_min = int(np.floor(max(g_cov, g_ins))) + 1
        rows.append(dict(size=n, insularity=I, coverage=cov, flagged=bool(I > ins and cov > cs), g_min=g_min,
                         pool_share=float(inc.reindex(list(m)).fillna(0).sum() / inc.sum())))
    df = pd.DataFrame(rows)
    open_ = df[~df.flagged]
    res = {"window_epochs": [int(eps[0]), last_epoch], "clusters": int(len(df)), "already_flagged": int(df.flagged.sum())}
    for k in (5, 10, 25, 50):
        s = open_[open_.g_min <= k]
        res[f"griefable_with_{k}"] = {"clusters": int(len(s)), "members": int(s["size"].sum()),
                                      "pool_share": float(s.pool_share.sum()),
                                      "sizes_median": float(s["size"].median()) if len(s) else None}
    res["g_min_over_size_median"] = float((open_.g_min / open_["size"]).median()) if len(open_) else None
    out = Path("results/hive") / "griefable.json"
    out.write_text(json.dumps(res, indent=1), newline="\n")
    print(json.dumps(res, indent=1))
    return res


def louvain_stability(last_epoch: int = 12, runs: int = 10, personhood: str = "heuristic") -> dict:
    """REDTEAM_2 (L4): how much the flagged set on the real like graph depends on the community
    algorithm's random seed and node order. Runs Louvain (igraph multilevel, the engine's choice) and
    Leiden (modularity) `runs` times with a different seed and a shuffled node order, applies the
    SPEC §5b test to every community (full membership, and the v0.3 'split' core), and compares the
    flagged member sets (Jaccard against run 0; members flagged in every run vs in any run)."""
    import random

    import igraph as ig

    p, L, u, nodes, recent, eps = _ring_window(last_epoch, personhood)
    s0 = np.searchsorted(nodes, u.index.get_level_values(0))
    s1 = np.searchsorted(nodes, u.index.get_level_values(1))
    wts = u.to_numpy(float)
    res = {"window_epochs": [int(eps[0]), last_epoch], "nodes": int(len(nodes)), "edges": int(len(u)), "runs": runs}
    for algo in ("louvain", "leiden"):
        sets = {"full": [], "core": []}
        for r in range(runs):
            perm = np.random.default_rng([r, 4242]).permutation(len(nodes))  # node i gets graph id perm[i]
            g = ig.Graph(n=len(nodes), edges=list(zip(perm[s0].tolist(), perm[s1].tolist())))
            ig.set_random_number_generator(random.Random(r))
            if algo == "louvain":
                part = g.community_multilevel(weights=wts.tolist())
            else:
                part = g.community_leiden(objective_function="modularity", weights=wts.tolist(), n_iterations=-1)
            inv = np.argsort(perm)  # graph id -> node index
            flagged = {"full": set(), "core": set()}
            for c in part:
                if len(c) < p.ring_min_size:
                    continue
                m = set(nodes[inv[np.asarray(c)]].tolist())
                inside = L[L.author.isin(m) & L.voter.isin(m)]
                for mode, mm in (("full", m), ("core", m & set(inside.author.tolist()))):
                    if len(mm) < p.ring_min_size:
                        continue
                    I, cov, *_ = _cluster_stats(mm, L, recent)
                    if I > p.ring_insularity and cov > p.ring_coverage:
                        flagged[mode] |= mm
            for mode in sets:
                sets[mode].append(flagged[mode])
        for mode, ss in sets.items():
            base = ss[0]
            jac = [len(s & base) / len(s | base) if (s | base) else 1.0 for s in ss]
            every, anyr = set.intersection(*ss), set.union(*ss)
            res[f"{algo}_{mode}"] = {"flagged_members_per_run": [len(s) for s in ss],
                                     "jaccard_vs_run0_min": float(min(jac)), "jaccard_vs_run0_mean": float(np.mean(jac)),
                                     "flagged_in_every_run": len(every), "flagged_in_any_run": len(anyr)}
    out = Path("results/hive") / f"louvain_stability_e{last_epoch}.json"
    out.write_text(json.dumps(res, indent=1), newline="\n")
    print(json.dumps(res, indent=1))
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    sub.add_parser("baseline")
    r = sub.add_parser("run")
    r.add_argument("--rule", default="v0.1", choices=["v0.1", "v0.2", "v0.3", "v0.4", "whitepaper"])
    r.add_argument("--inject", action="store_true", help="add two like-buying accounts (see inject_buyers)")
    r.add_argument("--personhood", default="heuristic", choices=["heuristic", "all_human"])
    r.add_argument("--set", nargs="*", default=[], help="engine overrides, key=value")
    r.add_argument("--tag")
    r.add_argument("--epochs", type=int)
    r.add_argument("--split", help="author splitting (REDTEAM_1.md): top1:K, self:K or selfpaid:K")
    s = sub.add_parser("summary")
    s.add_argument("tags", nargs="*")
    ss = sub.add_parser("splitsum")
    ss.add_argument("tag")
    ss.add_argument("--base", default="v0.1_heuristic")
    gf = sub.add_parser("griefable")
    gf.add_argument("--last-epoch", type=int, default=12)
    ls = sub.add_parser("louvain")
    ls.add_argument("--last-epoch", type=int, default=12)
    ls.add_argument("--runs", type=int, default=10)
    f = sub.add_parser("flagged")
    f.add_argument("--on", default="v0.1_heuristic")
    f.add_argument("--off", default="v0.1_heuristic_noring")
    f.add_argument("--out", default="flagged_impact.json")
    dt = sub.add_parser("detect")
    dt.add_argument("tag", nargs="?", default="buy_flag")
    args = ap.parse_args(argv)
    if args.cmd == "splitsum":
        split_summary(args.tag, args.base)
        return
    if args.cmd == "griefable":
        griefable(args.last_epoch)
        return
    if args.cmd == "louvain":
        louvain_stability(args.last_epoch, args.runs)
        return
    if args.cmd == "detect":
        detect(args.tag)
        return
    if args.cmd == "flagged":
        flagged_impact(args.on, args.off, out_name=args.out)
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
        run(args.rule, args.personhood, ov, tag, args.epochs, args.inject, args.split)
    elif args.cmd == "summary":
        print(summarize(args.tags).to_string(index=False))


if __name__ == "__main__":
    main()
