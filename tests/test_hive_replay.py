import numpy as np
import pandas as pd
import pytest

from commons_sim import hive_replay as hr

B0 = 1_000_000
DAY = 28_800


@pytest.fixture
def raw(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    (raw / "votes").mkdir(parents=True)
    (raw / "window.txt").write_text(f"2026-01-01 2026-01-15 {B0} {B0 + 14 * DAY}\n")
    votes = pd.DataFrame({
        "block": [B0 + 10, B0 + 20, B0 + 30, B0 + 8 * DAY],
        "voter": ["alice", "bob", "carol", "alice"],
        "author": ["bob", "alice", "bob", "carol"],
        "permlink": ["p1", "a1", "p1", "c1"],
        "rshares": [100, 50, -40, 10],  # carol's vote is a downvote
    })
    votes.to_parquet(raw / "votes" / "2026-01-01.parquet", index=False)
    pd.DataFrame({
        "author": ["bob", "alice"], "permlink": ["p1", "a1"],
        "created": pd.to_datetime(["2025-12-31", "2026-01-01"], utc=True),
        "is_root": [True, False], "category": ["x", "y"],
    }).to_parquet(raw / "posts.parquet", index=False)
    pd.DataFrame({
        "name": ["alice", "bob", "carol"], "account_id": [1, 2, 3],
        "created_at": pd.to_datetime(["2020-01-01", "2025-12-20", "2019-01-01"], utc=True),
    }).to_parquet(raw / "accounts.parquet", index=False)
    pd.DataFrame({
        "name": ["alice", "alice", "bob"],
        "month": [pd.Timestamp("2025-11-01"), None, pd.Timestamp("2026-01-01")],
        "vests": [hr.VESTS_PER_HP * 100, hr.VESTS_PER_HP * 999, hr.VESTS_PER_HP * 5],
    }).to_parquet(raw / "vests_by_month.parquet", index=False)
    monkeypatch.setattr(hr, "RAW", raw)
    monkeypatch.setattr(hr, "PREP", tmp_path / "prepared")
    hr.prepare()
    return tmp_path / "prepared"


def test_prepare_drops_downvotes_and_splits_epochs(raw):
    e0 = pd.read_parquet(raw / "likes" / "epoch=0")
    e1 = pd.read_parquet(raw / "likes" / "epoch=1")
    assert len(e0) == 2 and len(e1) == 1


def test_prepare_computes_post_creation_days(raw):
    posts = pd.read_parquet(raw / "posts.parquet")
    acc = pd.read_parquet(raw / "accounts.parquet").set_index("name")
    p1 = posts[posts.author == acc.loc["bob", "id"]].iloc[0]
    assert p1.created == pytest.approx(-1.0)
    # carol's post c1 is unknown to comments_table: falls back to the first vote time
    c1 = posts[posts.author == acc.loc["carol", "id"]].iloc[0]
    assert c1.created == pytest.approx(8.0, abs=0.01) and not c1.created_known


def test_prepare_carries_stake_forward_and_falls_back_to_current(raw):
    hp = pd.read_parquet(raw / "hp_by_month.parquet")
    acc = pd.read_parquet(raw / "accounts.parquet").set_index("name")
    assert hp.loc[acc.loc["alice", "id"], "2026-01"] == pytest.approx(100.0)
    assert hp.loc[acc.loc["bob", "id"], "2026-01"] == pytest.approx(5.0)
    assert hp.loc[acc.loc["carol", "id"], "2026-01"] == 0.0


def test_heuristic_tiers(raw):
    acc = pd.read_parquet(raw / "accounts.parquet").sort_values("id").set_index("name")
    tiers = pd.Series(hr.assign_tiers(acc.reset_index(), "heuristic", 0.0), index=acc.index)
    assert tiers["alice"] == 2  # old account, authored a1
    assert tiers["bob"] == 1  # 12 days old
    assert tiers["carol"] == 2  # old, authored c1 (received alice's like)
    assert (hr.assign_tiers(acc.reset_index(), "all_human", 0.0) == 2).all()
