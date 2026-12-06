"""Payout test vectors (SPEC_v0.4 §11): the integer reference reproduces every vector file, and the
float Phase 0 engine (rule v0.4) agrees with the reference on every vector it can run."""

import json
from decimal import Decimal, getcontext
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from commons_sim.experiments import load_config, make_engine
from commons_sim.payout_vectors import SCENARIOS, VECTOR_DIR
from commons_sim.reference import AGE_TABLE, FP, Ledger, RefParams, expected_json, rep_drift_constant, run_scenario

VECTORS = sorted(VECTOR_DIR.glob("*.json"))
DAY = 86_400


def load(path):
    return json.loads(Path(path).read_text())


def test_every_scenario_has_a_vector_file():
    assert {p.stem for p in VECTORS} == {f.__name__ for f in SCENARIOS}


@pytest.mark.parametrize("path", VECTORS, ids=lambda p: p.stem)
def test_reference_reproduces_the_vector(path):
    sc = load(path)
    assert expected_json(run_scenario(sc)) == sc["expected"]


def test_published_constants():
    getcontext().prec = 60
    tab = load("vectors/age_table.json")["values"]
    assert [int(x) for x in tab] == AGE_TABLE and len(tab) == 720
    assert AGE_TABLE[0] == FP and AGE_TABLE[360] == int(Decimal(2).sqrt() / 2 * FP)
    assert RefParams().rep_drift == rep_drift_constant()


def test_rounding_of_negative_reputation_is_toward_zero():
    led = Ledger(RefParams(), {})
    from commons_sim.reference import Account
    led.accounts = {0: Account(0, 2, 0, FP - 1)}
    led.run_epoch(0)
    assert led.accounts[0].rep == FP  # (R - 1) * drift = -0.97... rounds toward zero, to 0


def test_inputs_out_of_order_are_rejected():
    from commons_sim.reference import Account
    led = Ledger(RefParams(), {0: Account(0, 2, 0), 1: Account(1, 2, 0)})
    with pytest.raises(ValueError):
        led.run_epoch(10, posts=[{"id": 1, "author": 1, "created": 0}],
                      likes=[{"voter": 0, "post": 1, "t": 100}, {"voter": 0, "post": 1, "t": 50}])


# --- the float engine against the reference -----------------------------------------------------
def run_engine(sc):
    """Drive CommonsEngine (rule v0.4, the scenario's parameters) through the scenario, feeding it the
    reference's pool (pool + carry) each epoch. Returns per-epoch payouts in COM and the final rep."""
    p = RefParams.from_json(sc["params"])
    cfg = load_config("configs/default.toml")["engine"]
    ovr = {}
    if p.delta != RefParams().delta:
        ovr["delta"] = p.delta / FP
    acc = pd.DataFrame([{"tier": a["tier"], "stake": int(a["stake"]) / FP, "rep": int(a["rep"]) / FP,
                         "person": a["person"]} for a in sc["accounts"]])
    eng = make_engine("v0.4", acc, {**cfg, "_ovr": ovr})
    tier, stake = acc.tier.to_numpy().copy(), acc.stake.to_numpy().copy()
    # follow events -> engine follow intervals [t_on, t_off)
    open_, ivals = {}, []
    for ep in sc["epochs"]:
        for f in ep.get("follows", []):
            k = (f["follower"], f["following"])
            if f["op"] == "follow" and k not in open_:
                open_[k] = f["t"] / DAY
            elif f["op"] == "unfollow" and k in open_:
                ivals.append((*k, open_.pop(k), f["t"] / DAY))
    ivals += [(*k, t, np.inf) for k, t in open_.items()]
    eng.set_follows(pd.DataFrame(ivals, columns=["follower", "following", "t_on", "t_off"]))
    all_posts = []
    out = []
    for ep, exp in zip(sc["epochs"], sc["expected"]):
        for u in ep.get("updates", []):
            if "tier" in u:
                tier[u["id"]] = u["tier"]
            if "stake" in u:
                stake[u["id"]] = int(u["stake"]) / FP
        eng.set_tier(tier)
        eng.set_stake(stake)
        all_posts += [(q["id"], q["author"], q["created"] / DAY) for q in ep.get("posts", [])]
        posts = pd.DataFrame(all_posts, columns=["post", "author", "created"])
        likes = pd.DataFrame([(lk["voter"], lk["post"], lk["t"] / DAY) for lk in ep.get("likes", [])],
                             columns=["voter", "post", "t"]).astype({"voter": "int64", "post": "int64"})
        rows = [(b["voter"], e["author"], int(e["q"]) / FP, b.get("keep_rest", False))
                for b in ep.get("ballots", []) for e in b["entries"]]
        bal = pd.DataFrame(rows, columns=["voter", "author", "target", "keep_rest"]) if rows else None
        res = eng.run_epoch(likes, posts, int(exp["pool_in"]) / FP, ballots=bal)
        out.append(res)
    return eng, out


ENGINE_CASES = [p for p in VECTORS if "engine_divergent" not in load(p)]


@pytest.mark.parametrize("path", ENGINE_CASES, ids=lambda p: p.stem)
def test_engine_agrees_with_reference(path):
    sc = load(path)
    eng, out = run_engine(sc)
    for e, (res, exp) in enumerate(zip(out, sc["expected"])):
        pool = int(exp["pool_in"]) / FP
        ref = np.zeros(len(sc["accounts"]))
        for a, x in exp["payouts"].items():
            ref[int(a)] = int(x) / FP
        got = res.author_income.to_numpy()
        assert np.allclose(got, ref, rtol=1e-9, atol=1e-12 * max(pool, 1e-18)), (e, np.flatnonzero(~np.isclose(got, ref)))
        n_ref = len(exp["flagged_core"]) + len([f for f in exp["flagged_full"]]) + len(exp["flagged_mutual"])
        assert (len(res.diagnostics["flagged_clusters"]) > 0) == (n_ref > 0), e
    rep_ref = np.ones(len(sc["accounts"]))
    for a, x in sc["expected"][-1]["rep"].items():
        rep_ref[int(a)] = int(x) / FP
    assert np.allclose(eng.rep, rep_ref, rtol=0, atol=1e-15)


@pytest.mark.parametrize("path", [p for p in VECTORS if "engine_divergent" in load(p)], ids=lambda p: p.stem)
def test_engine_divergent_vectors_do_diverge(path):
    """These vectors exist because the Phase 0 engine doesn't follow the spec there (SPEC_v0.4 §12)."""
    sc = load(path)
    eng, out = run_engine(sc)
    diff = False
    for res, exp in zip(out, sc["expected"]):
        ref = np.zeros(len(sc["accounts"]))
        for a, x in exp["payouts"].items():
            ref[int(a)] = int(x) / FP
        diff |= not np.allclose(res.author_income.to_numpy(), ref, rtol=1e-9, atol=0)
    assert diff


def test_received_conserves_payouts():
    """Beneficiary splits only move an author's payout; nothing is created or lost (SPEC_v0.4 §10)."""
    for path in VECTORS:
        for e in load(path)["expected"]:
            assert sum(int(x) for x in e["received"].values()) == sum(int(x) for x in e["payouts"].values())


@pytest.mark.parametrize("ben", [
    [{"account": 1, "bps": 6000}, {"account": 2, "bps": 5000}],  # over 100%
    [{"account": 1, "bps": 100}, {"account": 1, "bps": 100}],  # duplicate
    [{"account": 0, "bps": 100}],  # the author
    [{"account": 1, "bps": 0}],  # zero share
    [{"account": 9, "bps": 100}],  # unknown account
    [{"account": 1, "bps": 1}] * 9,  # more than 8
])
def test_invalid_beneficiary_lists_are_rejected(ben):
    from commons_sim.reference import Account
    led = Ledger(RefParams(), {i: Account(i, 2, 0) for i in range(3)})
    with pytest.raises(ValueError):
        led.run_epoch(10, posts=[{"id": 1, "author": 0, "created": 0, "beneficiaries": ben}])


def test_follow_events_must_be_inside_the_epoch():
    from commons_sim.reference import Account
    led = Ledger(RefParams(), {i: Account(i, 2, 0) for i in range(2)})
    with pytest.raises(ValueError):
        led.run_epoch(10, follows=[{"follower": 0, "following": 1, "t": 7 * DAY, "op": "follow"}])
