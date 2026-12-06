# Commons — Phase 0: mechanism spec and simulator

Phase 0 of [Commons](<Commons A Social Blockchain Built on Hive's Lessons v2.md>): check, before
writing any chain code, that the reward design spreads rewards more evenly than Hive and
that farming does not pay. Phase 0 was measured against [whitepaper v1](<Commons A Social Blockchain Built on Hive's Lessons.md>);
[v2](<Commons A Social Blockchain Built on Hive's Lessons v2.md>) describes the design after it.

Results announced on Hive: [I replayed 12 months of Hive votes under a different reward
system. Here's what broke.](https://peakd.com/hive-139531/@chiren/i-replayed-12-months-of-hive-votes-under-a-different-reward-system-heres-what-broke)
Attacks and critiques are welcome there or as GitHub issues.

| File | What it is |
| --- | --- |
| [SPEC_v0.4.md](SPEC_v0.4.md) | **The normative rule v0.4**: consolidated, integer fixed point, with test vectors (input to Phase 1) |
| [SPEC.md](SPEC.md) | Design record: spec v0.1 (weights, budget, pair decay, rings, discovery, reputation); §13: v0.3 amendments; §14: spec freeze; §15: v0.4 amendments; §16: Phase 0 close-out |
| [THREAT_MODEL.md](THREAT_MODEL.md) | Attacks, what defends against each, measured results, open risks |
| [RESULTS.md](RESULTS.md) | Phase 0 results: final status for v0.4, and the original v0.1 verdict |
| [PHASE0_REVIEW.md](PHASE0_REVIEW.md) | Independent readiness review: gates re-derived, open risks, Phase 1 entry checklist |
| [LIKE_BUYING.md](LIKE_BUYING.md) | Like-buying defenses tried (context weighting, detection) and why they fall short |
| [PRIVATE_ALLOCATION.md](PRIVATE_ALLOCATION.md) | v0.2 private receipt-free ballots, sizing, simulation; amended for v0.3 |
| [REDTEAM_1.md](REDTEAM_1.md) | Red team 1: attacks on v0.1/v0.2, ranked findings, and the v0.3 fixes measured |
| [REDTEAM_2.md](REDTEAM_2.md) | Red team 2: attacks on v0.3, spec freeze (SPEC §14), the v0.4 fixes measured |
| [TESTING_PLAN.md](TESTING_PLAN.md) | What the simulator can't answer, and the human experiments that can |
| `configs/default.toml` | Every parameter used for the published results (`[engine] v03` / `v04` tables = rules v0.3 / v0.4) |
| `src/commons_sim/engine.py` | Commons Creator Pool engine (whitepaper rules, v0.1 and its amendments up to v0.4) |
| `src/commons_sim/hive_rules.py` | Simplified Hive rules for the synthetic baseline |
| `src/commons_sim/synthetic.py` | Synthetic world: honest users, niche community, adversaries |
| `src/commons_sim/experiments.py` | Adversary and honest-population experiments (stages `phase0`, `buying`, `private`, `redteam*`, `v03`, `rt2`, `v04`) |
| `src/commons_sim/hive_fetch.py` | Downloads 12 months of Hive votes and payouts from public HafSQL |
| `src/commons_sim/hive_replay.py` | Replays the real Hive likes under Commons rules; summaries, split runs, ring checks |
| `src/commons_sim/clustering.py` | Deterministic Louvain for ring detection (SPEC §5c) and its test-vector generator |
| `src/commons_sim/reference.py` | Reference implementation of SPEC_v0.4 in integer fixed point |
| `src/commons_sim/payout_vectors.py` | Payout test-vector scenarios (written to `vectors/payout/` by the reference) |
| [`vectors/`](vectors/README.md) | Test vectors every implementation must reproduce (payouts, clustering, age table) |
| `src/commons_sim/personhood.py` | Tier 1 cost model: vouch bond needed for a given price bar |
| `src/commons_sim/insularity_scan.py` | Real-data false-positive scan for ring-rule variants without a full replay |
| `src/commons_sim/redteam_tables.py`, `redteam_checks.py` | Red team 1 tables and analytical checks |
| `src/commons_sim/report.py` | Builds `results/report.md` tables and `results/figures/` charts from `results/` |

## Reproduce

Requires [uv](https://docs.astral.sh/uv/). Python 3.13 is fetched automatically.

```bash
uv sync
uv run pytest -q                                   # engine, rules, world, replay-prep tests

# Synthetic adversary experiments + sweeps (~45 min on 10 cores)
uv run python -m commons_sim.experiments

# Real Hive data: 12 months from the public HafSQL database (no account needed, ~2.5 h)
uv run python -m commons_sim.hive_fetch --start 2025-12-01 --end 2026-12-01
uv run python -m commons_sim.hive_fetch --posts
uv run python -m commons_sim.hive_fetch --accounts
uv run python -m commons_sim.hive_replay prepare
uv run python -m commons_sim.hive_fetch --follows        # follow edges among the prepared accounts (rule v0.4)
uv run python -m commons_sim.hive_replay baseline

# Replays (~30 min each; run them in parallel)
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood all_human
uv run python -m commons_sim.hive_replay run --rule whitepaper --personhood all_human
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set delta=0.6
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set delta=1.0
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set stake_cap=2.0
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set stake_cap=8.0
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic \
    --set pair_discount=0.0 enable_clusters=false --tag v0.1_heuristic_noring
uv run python -m commons_sim.hive_replay flagged   # largest flagged cluster, income with/without ring rules

# Like-buying work (LIKE_BUYING.md, PRIVATE_ALLOCATION.md)
uv run python -m commons_sim.experiments --stage private          # private ballots, compliance sweep
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --inject \
    --set like_context='"flag"' --tag buy_flag && uv run python -m commons_sim.hive_replay detect buy_flag
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set ballot_max_authors=50 --tag ballot_k50
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set ballot_max_authors=20 --tag ballot_k20

# Current rule v0.4 and the red-team batteries (full lists: REDTEAM_1.md, REDTEAM_2.md)
uv run python -m commons_sim.hive_replay run --rule v0.4 --personhood heuristic --tag v0.4_heuristic
uv run python -m commons_sim.experiments --stage v03               # v0.1 / v0.2 / v0.3 battery, both capitals
uv run python -m commons_sim.experiments --stage rt2               # red team 2 parts, incl. the v0.4 package
uv run python -m commons_sim.experiments --stage v04               # v0.4 on the deterministic partition vs seeded igraph (~1 h, 6 workers)
uv run python -m commons_sim.personhood                            # Tier 1 vouch-bond table
uv run python -m commons_sim.clustering vectors                    # rewrite vectors/clustering/ from the reference
uv run python -m commons_sim.payout_vectors                        # rewrite vectors/payout/ from reference.py

uv run python -m commons_sim.report                # results/report.md + results/figures/*.png
```

HafSQL connection settings are public (`hafsql_public`) and can be overridden with the
`HAFSQL_HOST`, `HAFSQL_PORT`, `HAFSQL_DB`, `HAFSQL_USER` and `HAFSQL_PASSWORD` environment
variables. Downloaded data goes to `data/` (git-ignored); `COMMONS_DATA` moves it.

Everything is deterministic: the same config and seeds give the same numbers.
