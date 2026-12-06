"""Download a window of Hive activity from the public HafSQL database.

Writes one Parquet file per UTC day and table under ``data/raw/<table>/``.
Resumable: days whose files already exist are skipped.

Data source: the public HAF/HafSQL PostgreSQL instance run by @mahdiyari
(https://mahdiyari.gitlab.io/hafsql/). Credentials are public but can be
overridden with the HAFSQL_* environment variables.

Usage:
    uv run python -m commons_sim.hive_fetch --start 2025-12-01 --end 2026-12-01
    uv run python -m commons_sim.hive_fetch --accounts      # after the days are done
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import psycopg

DATA = Path(os.environ.get("COMMONS_DATA", "data")) / "raw"
BLOCKS_PER_DAY = 28_800  # 3-second blocks
OP_EFFECTIVE_VOTE = 72


def connect() -> psycopg.Connection:
    return psycopg.connect(
        host=os.environ.get("HAFSQL_HOST", "hafsql-sql.mahdiyari.info"),
        port=int(os.environ.get("HAFSQL_PORT", "5432")),
        dbname=os.environ.get("HAFSQL_DB", "haf_block_log"),
        user=os.environ.get("HAFSQL_USER", "hafsql_public"),
        password=os.environ.get("HAFSQL_PASSWORD", "hafsql_public"),
        connect_timeout=30,
    )


def block_at(cur, ts: dt.datetime) -> int:
    """First block whose timestamp is >= ts (binary search on hafd.blocks)."""
    cur.execute("select max(num) from hafd.blocks")
    hi = cur.fetchone()[0]
    lo = 1
    while lo < hi:
        mid = (lo + hi) // 2
        cur.execute("select created_at from hafd.blocks where num = %s", (mid,))
        created = cur.fetchone()[0]
        if created < ts.replace(tzinfo=None):
            lo = mid + 1
        else:
            hi = mid
    return lo


def _q(cur, sql: str, args: tuple, retries: int = 4):
    for attempt in range(retries):
        try:
            cur.execute(sql, args)
            return cur.fetchall()
        except (psycopg.errors.QueryCanceled, psycopg.OperationalError) as e:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
            try:
                cur.connection.rollback()
            except Exception:
                pass
    return []


def fetch_day(day: dt.date, b0: int, b1: int) -> str:
    """Fetch votes, comment rewards, curation rewards for blocks [b0, b1)."""
    out = {
        "votes": DATA / "votes" / f"{day}.parquet",
        "comment_rewards": DATA / "comment_rewards" / f"{day}.parquet",
        "curation_rewards": DATA / "curation_rewards" / f"{day}.parquet",
    }
    if all(p.exists() for p in out.values()):
        return f"{day} cached"
    for p in out.values():
        p.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("set statement_timeout = '300s'")
        # Votes: split into 6 slices so no single query runs long.
        rows = []
        step = (b1 - b0 + 5) // 6
        for s in range(b0, b1, step):
            e = min(s + step, b1)
            rows += _q(
                cur,
                """select hafd.operation_id_to_block_num(o.id),
                          o.body_value->>'voter', o.body_value->>'author',
                          o.body_value->>'permlink',
                          (o.body_value->>'rshares')::bigint
                   from hafd.operations o
                   where o.op_type_id = %s and o.id >= %s and o.id < %s""",
                (OP_EFFECTIVE_VOTE, s << 32, e << 32),
            )
        votes = pd.DataFrame(rows, columns=["block", "voter", "author", "permlink", "rshares"])
        rows = _q(
            cur,
            """select hafd.operation_id_to_block_num(id), author, permlink, payout,
                      author_rewards, total_payout_value, curator_payout_value,
                      beneficiary_payout_value
               from hafsql.operation_comment_reward_table where id >= %s and id < %s""",
            (b0 << 32, b1 << 32),
        )
        crew = pd.DataFrame(
            rows,
            columns=["block", "author", "permlink", "payout", "author_rewards",
                     "total_payout_value", "curator_payout_value", "beneficiary_payout_value"],
        )
        rows = _q(
            cur,
            """select hafd.operation_id_to_block_num(id), curator, reward, author, permlink
               from hafsql.operation_curation_reward_table where id >= %s and id < %s""",
            (b0 << 32, b1 << 32),
        )
        cur_rew = pd.DataFrame(rows, columns=["block", "curator", "reward_vests", "author", "permlink"])
    for c in ["payout", "author_rewards", "total_payout_value", "curator_payout_value", "beneficiary_payout_value"]:
        crew[c] = crew[c].astype(float)
    cur_rew["reward_vests"] = cur_rew["reward_vests"].astype(float)
    votes.to_parquet(out["votes"], index=False)
    crew.to_parquet(out["comment_rewards"], index=False)
    cur_rew.to_parquet(out["curation_rewards"], index=False)
    return f"{day} votes={len(votes)} rewards={len(crew)} curation={len(cur_rew)} {time.time() - t0:.0f}s"


def fetch_posts() -> None:
    """Look up creation time / root-ness of every post that received a vote."""
    out = DATA / "posts.parquet"
    seen = set()
    parts = []
    if out.exists():
        old = pd.read_parquet(out)
        parts.append(old)
        seen = set(zip(old.author, old.permlink))
    keys = set()
    for f in sorted((DATA / "votes").glob("*.parquet")):
        v = pd.read_parquet(f, columns=["author", "permlink"]).drop_duplicates()
        keys.update(zip(v.author, v.permlink))
    todo = sorted(keys - seen)
    print(f"posts: {len(todo)} to look up ({len(seen)} cached)", flush=True)
    sql = """select c.author, c.permlink, c.created, c.parent_author = '' as is_root, c.category
             from hafsql.comments_table c
             join unnest(%s::text[], %s::text[]) u(a, p) on c.author = u.a and c.permlink = u.p"""

    def lookup(chunk, depth=0):
        """Fresh connection per attempt; split the batch if the server keeps failing on it."""
        try:
            with connect() as conn, conn.cursor() as cur:
                cur.execute("set statement_timeout = '300s'")
                cur.execute(sql, ([a for a, _ in chunk], [p for _, p in chunk]))
                return cur.fetchall()
        except psycopg.Error as e:
            if len(chunk) == 1:
                print(f"  skip post {chunk[0]!r}: {type(e).__name__}", flush=True)
                return []
            if depth == 0:
                time.sleep(5)
            mid = len(chunk) // 2
            return lookup(chunk[:mid], depth + 1) + lookup(chunk[mid:], depth + 1)

    batch = 20_000
    for i in range(0, len(todo), batch):
        chunk = todo[i : i + batch]
        rows = lookup(chunk)
        df = pd.DataFrame(rows, columns=["author", "permlink", "created", "is_root", "category"])
        df["created"] = pd.to_datetime(df["created"], utc=True)
        parts.append(df)
        if (i // batch) % 10 == 0:
            print(f"  posts {i + len(chunk)}/{len(todo)}", flush=True)
            pd.concat(parts, ignore_index=True).to_parquet(out, index=False)
    pd.concat(parts, ignore_index=True).drop_duplicates(["author", "permlink"]).to_parquet(out, index=False)


def fetch_accounts() -> None:
    """Creation date, post count and monthly own VESTS balance of every account seen."""
    names = set()
    for sub in ["votes"]:
        for f in sorted((DATA / sub).glob("*.parquet")):
            v = pd.read_parquet(f, columns=["voter", "author"])
            names.update(v.voter.unique())
            names.update(v.author.unique())
    for f in sorted((DATA / "curation_rewards").glob("*.parquet")):
        names.update(pd.read_parquet(f, columns=["curator"]).curator.unique())
    names = sorted(names)
    print(f"accounts: {len(names)}", flush=True)
    acc_rows, bal_rows = [], []
    batch = 5_000
    with connect() as conn, conn.cursor() as cur:
        cur.execute("set statement_timeout = '300s'")
        for i in range(0, len(names), batch):
            chunk = names[i : i + batch]
            acc_rows += _q(
                cur,
                """select a.name, a.id, at.created_at
                   from hafd.accounts a join hafsql.accounts_table at on at.account = a.id
                   join unnest(%s::text[]) u(n) on a.name = u.n""",
                (chunk,),
            )
            # Own VESTS (nai 37) monthly snapshots (rows exist only for months with a change);
            # balance is in 1e-6 VESTS. Current balance is the fallback for accounts that
            # did not change since the start of 2024.
            bal_rows += _q(
                cur,
                """select a.name, b.updated_at, b.balance
                   from hafd.accounts a join unnest(%s::text[]) u(n) on a.name = u.n
                   join hafbe_bal.balance_history_by_month b on b.account = a.id and b.nai = 37
                   where b.updated_at >= '2024-01-01'""",
                (chunk,),
            )
            bal_rows += _q(
                cur,
                """select a.name, null::timestamp, c.balance
                   from hafd.accounts a join unnest(%s::text[]) u(n) on a.name = u.n
                   join hafbe_bal.current_account_balances c on c.account = a.id and c.nai = 37""",
                (chunk,),
            )
            print(f"  accounts {i + len(chunk)}/{len(names)}", flush=True)
    acc = pd.DataFrame(acc_rows, columns=["name", "account_id", "created_at"])
    acc["created_at"] = pd.to_datetime(acc["created_at"], utc=True)
    acc.to_parquet(DATA / "accounts.parquet", index=False)
    bal = pd.DataFrame(bal_rows, columns=["name", "month", "vests_raw"])
    bal["vests"] = bal["vests_raw"].astype(float) / 1e6
    bal.drop(columns="vests_raw").to_parquet(DATA / "vests_by_month.parquet", index=False)


def fetch_follows() -> None:
    """Follow edges among the accounts seen (data/prepared/accounts.parquet), with the block each follow
    was created. hafsql.follows holds the current follow state, so follows removed since are missing
    and follows still in place count from their creation block (SPEC_v0.4 §6.11 needs the state at
    each epoch start; this is the closest public approximation)."""
    acc = pd.read_parquet(Path(os.environ.get("COMMONS_DATA", "data")) / os.environ.get("COMMONS_PREP", "prepared") / "accounts.parquet")
    raw = pd.read_parquet(DATA / "accounts.parquet")[["name", "account_id"]]
    ids = raw[raw.name.isin(set(acc.name))].drop_duplicates("name")
    id2name = dict(zip(ids.account_id.astype(int), ids.name))
    all_ids = sorted(id2name)
    sql = """select f.follower_id, f.following_id, f.block_num from hafsql.follows f
             where f.follower_id = any(%s::int[]) and f.following_id = any(%s::int[])"""

    def batch_rows(chunk, depth=0):
        """Fresh connection per batch; split it if the server keeps failing (long arrays can desync)."""
        try:
            with connect() as conn, conn.cursor() as cur:
                cur.execute("set statement_timeout = '300s'")
                cur.execute(sql, (chunk, all_ids))
                return cur.fetchall()
        except psycopg.Error as e:
            if len(chunk) == 1:
                print(f"  skip follower {chunk[0]}: {type(e).__name__}", flush=True)
                return []
            time.sleep(3)
            mid = len(chunk) // 2
            return batch_rows(chunk[:mid], depth + 1) + batch_rows(chunk[mid:], depth + 1)

    rows = []
    batch = 500
    for i in range(0, len(all_ids), batch):
        rows += batch_rows(all_ids[i : i + batch])
        if (i // batch) % 10 == 0:
            print(f"  follows {i + batch}/{len(all_ids)}: {len(rows)} edges", flush=True)
    df = pd.DataFrame(rows, columns=["follower", "following", "block"])
    df["follower"] = df.follower.map(id2name)
    df["following"] = df.following.map(id2name)
    df = df.drop_duplicates(["follower", "following"])
    df.to_parquet(DATA / "follows.parquet", index=False)
    print(f"follows: {len(df)} edges among {len(all_ids)} accounts ({len(acc) - len(all_ids)} without an id)", flush=True)


def fetch_block_times(step: int = 1000) -> None:
    """Timestamps of every `step`-th block of the window (data/raw/block_times.parquet). Hive misses some
    block slots, so block height x 3 s falls behind real time (about 27 h over the 12-month window);
    hive_replay prepare interpolates like and follow times between these anchors."""
    _, _, b0, b1 = (DATA / "window.txt").read_text().split()
    b0, b1 = int(b0), int(b1)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("set statement_timeout = 600000")
        rows = _q(cur, "select b.num, b.created_at from generate_series(%s, %s, %s) g(n) "
                       "join hafd.blocks b on b.num = g.n order by b.num", (b0, b1, step))
        last = _q(cur, "select num, created_at from hafd.blocks where num = %s", (b1,))
    df = pd.DataFrame(rows + [r for r in last if r[0] != rows[-1][0]], columns=["num", "created_at"])
    df.to_parquet(DATA / "block_times.parquet", index=False)
    span = (df.created_at.iloc[-1] - df.created_at.iloc[0]).total_seconds()
    print(f"block_times: {len(df)} anchors, blocks {df.num.iloc[0]}..{df.num.iloc[-1]}, "
          f"real {span / 86400:.3f} days vs {(df.num.iloc[-1] - df.num.iloc[0]) * 3 / 86400:.3f} at 3 s/block")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2025-12-01")
    ap.add_argument("--end", default="2026-12-01", help="exclusive")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--posts", action="store_true", help="only look up posts")
    ap.add_argument("--accounts", action="store_true", help="only fetch account data")
    ap.add_argument("--follows", action="store_true", help="only fetch follow edges (after hive_replay prepare)")
    ap.add_argument("--block-times", action="store_true", help="only fetch block timestamps (every 1,000th block)")
    args = ap.parse_args(argv)
    if args.block_times:
        fetch_block_times()
        return
    if args.posts:
        fetch_posts()
        return
    if args.accounts:
        fetch_accounts()
        return
    if args.follows:
        fetch_follows()
        return
    start = dt.datetime.fromisoformat(args.start).replace(tzinfo=dt.timezone.utc)
    end = dt.datetime.fromisoformat(args.end).replace(tzinfo=dt.timezone.utc)
    with connect() as conn, conn.cursor() as cur:
        b_start = block_at(cur, start)
        b_end = block_at(cur, end)
    days = []
    d = start
    while d < end:
        days.append(d)
        d += dt.timedelta(days=1)
    # Day boundaries in blocks, interpolated (3 s blocks; drift is < 1 min per day).
    bounds = [b_start + round((b_end - b_start) * i / len(days)) for i in range(len(days) + 1)]
    meta = DATA / "window.txt"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(f"{args.start} {args.end} {b_start} {b_end}\n")
    print(f"blocks {b_start}..{b_end} ({len(days)} days)", flush=True)
    with ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(fetch_day, days[i].date(), bounds[i], bounds[i + 1]) for i in range(len(days))]
        for f in as_completed(futs):
            try:
                print(f.result(), flush=True)
            except Exception as e:  # keep going; rerun picks up missing days
                print(f"ERROR {e!r}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
