# Phase 0 readiness review

Dec 3, 2026, branch `phase0-review`. Independent review of whether Phase 0 meets its own exit
criteria (whitepaper roadmap, SPEC §14.1 and §15) and what Phase 1 needs from it. Every number below
was re-derived from the committed result files or from a re-run made for this review; where that
wasn't possible it says "not verified". Rule under review: `v0.4` (measured as `v0.3-rt2`).

## Verdict: ready with conditions (Phase 0 is not done by its own gates)

> **Update (same day): Yan's decisions are in.** D1–D5 below were decided and recorded as SPEC §16.
> Items 1 and 4 of the list are done (decisions; stale documents fixed, whitepaper v2 written).
> Items 2 and 3 (deterministic clustering with test vectors, consolidated v0.4 spec) remain before
> Phase 1 starts. One new number from applying D3: on gate 1's population the pen-name split test
> puts owners at 17.05% (+0.20 points, under v0.3), so the margin under 17% is thinner than the
> per-account figure suggests (SPEC §16.2).
>
> **Update 2: item 2 is done** (SPEC §5c, §16.6). Deterministic Louvain in `clustering.py`, test
> vectors in `vectors/clustering/`, rule v0.4 switched to it and re-measured: all 153 synthetic
> attack rows identical to seeded igraph (both capitals, so v0.4 is now measured at 200,000 COM
> too), real-data top-1% 16.85%, 0.0014% of the pool moves, pen-name split under v0.4 17.05%.
> Only item 3 (consolidated spec with payout test vectors) remains before Phase 1.
>
> **Update 3: item 3 is done; Phase 0's pre-Phase 1 list is complete.** [SPEC_v0.4.md](SPEC_v0.4.md)
> is the consolidated normative rule in integer fixed point, with a reference implementation
> (`reference.py`) and 17 payout vectors; the float engine matches it within 10⁻⁹ on the 15
> vectors it can run, and the other 2 document its known differences. Verdict now: **ready for
> Phase 1**, with gate 2's named exceptions carried (SPEC §16.1) and the open items of SPEC_v0.4
> §14 (Tier 1 vouch limit and bond, follow edges in G, co-authored posts, tally circuit,
> reputation vs ballot privacy) handled during Phase 1. The team and seed round are outside this
> review.
>
> **Update 4: the three open design items are decided (SPEC §16.8–§16.10).** Follows count in the
> reputation graph (rule v0.4 now includes them; re-measured: real-data top-1% 16.84%, pen-name
> split 17.03%, attack gains within 1.3 points, H1 break-even 84.2 COM, gate 3 unchanged;
> distant confirmations −58%). Co-authors are paid through post beneficiaries (SPEC_v0.4 §10,
> 19 payout vectors). Reputation keeps counting confirmers from the ballots, with the small-author
> leak accepted. The no-follows runs are kept as `v0.4_nofollows` and `v0.4_nofollows_pen_top1`.
> Figures below this note are as of the review.

- **Phase 0 is not done as written.** Of the five SPEC §14.1 gates, gate 1 passes per account by
  0.15 points (per person can't be measured), gate 3 passes on synthetic data (real data is a report
  by design), gate 5 passes. **Gate 2 fails.** Like-buying from real humans gains +124% to +292%,
  burst rings +7.6% to +16.3%, and two attacks the docs don't list as failures (camouflaged ring,
  ballot ring) are above 5% at 200,000 COM. SPEC §14 item 8 (deterministic clustering before the
  simulator's outputs count as reference values) isn't done, and there are no test vectors.
- **Most of what's open can't be closed in Phase 0.** Seller defection, the Tier 1 price and
  per-person concentration all need people or a live network (Phase 1–2). Phase 0 did produce
  everything it could produce on paper, and the numbers I checked match the files.
- **Phase 1 can start once four things are done** (about 2–3 weeks of code work plus one decision
  session). In order:

| # | Before Phase 1 starts | Owner | Effort |
| --- | --- | --- | --- |
| 1 | Decide how gate 2's failures are handled (accept as carried risks with named Phase 2 tests, or restate the gate), how gate 1's population is defined, and whether the whitepaper gets an errata (D1–D4 below) | Yan | ~1 h. **Done** (SPEC §16) |
| 2 | Write the exact clustering algorithm (SPEC §14 item 8 is a sketch), implement it in the simulator in place of seeded igraph, ship graph-in/partition-out test vectors, re-run the v0.4 replay and the `candidate`/`tiermult`/`mutual` parts, and confirm the gate numbers | code | ~1 week incl. ~2 h compute. **Done** (SPEC §16.6) |
| 3 | One consolidated normative spec for v0.4 (order of operations, every parameter with its v0.4 value, persons, ballots, fixed point, permanent first-like), with the contradictions below fixed, and engine-level test vectors (likes in, payouts out) from the reference engine | code | 3–5 days. **Done** (SPEC_v0.4.md) |
| 4 | Update stale documents: RESULTS.md verdict, THREAT_MODEL, PRIVATE_ALLOCATION, TESTING_PLAN §4, SPEC §12/§13.4/§15 wording, README | code | ~0.5 day. **Done**, plus whitepaper v2 |

Optional but cheap: run the v0.4 battery at 200,000 COM and measure M1 with voting pen-names (code,
~1 day). Early Phase 1 work that does not block the start: tally-circuit spike (TESTING_PLAN §7),
Tier 1 vouch limit and bond design with the market survey (§2), usability test (§5). Phase 1 also
needs the team and seed round from the whitepaper's plan; this review doesn't assess that.

## Gate table

### Whitepaper, Phase 0 (roadmap row and "First 30 days")

| Deliverable / criterion | Status | Evidence |
| --- | --- | --- |
| Protocol spec v0.1 | **Met** (v0.1 plus amendments to v0.4) | SPEC.md §1–§12, §13 (v0.3), §14 (freeze), §15 (v0.4). No single consolidated v0.4 text (see Phase 1 entry) |
| Simulator replaying 12 months of Hive votes under Commons rules | **Met** | `hive_replay run`, 52 weekly epochs, 13,922 voted authors (`summary`); data 2025-12-01 to 2026-12-01 in `data/` (1.4 GB, git-ignored). HafSQL instead of HiveSQL, parquet/DuckDB instead of Postgres: no effect on results |
| Threat model | **Met, partly stale** | THREAT_MODEL.md; stale numbers listed under Verification |
| Replay Hive rules first, then Commons | **Met** | `results/hive/baseline.json`: rshares vs payout correlation 0.953 per post, 0.9999 per author |
| Pull votes, payouts **and follows** | **Partially met** | Follows not pulled (RESULTS §3, SPEC §6); distance and clusters use like edges only |
| Adversarial agents with the same budget | **Met** | 20 attacker strategies in `synthetic.py`, honest-twin comparison |
| Publish results and simulator | **Met** (not re-checked) | Public repo; README links the Hive post. I didn't fetch the post |
| Gate: top-1% of accounts < 15% (vs Hive's actual share) | **Not met as written** | v0.4 per account 16.85% (`hive_replay summary v0.4_heuristic`); restated by Yan to < 17% (SPEC §15.4) |
| Gate: farming rings earn less than honest accounts with the same stake | **Met literally, failed in the stricter form** | v0.1 ring members 15.26 COM/week vs reference accounts 16.17 at 10k (`attacks.csv`); against the honest twin rings still gain (gate 2 below) |

### SPEC §14.1 (v0.3/v0.4 exit gates) and §14/§15 commitments

| Gate | Status | Evidence (re-derived) |
| --- | --- | --- |
| 1. Top 1% of persons < 17% and < half of Hive's (34.5%) | **Met per account; per person not measurable in Phase 0** | v0.4: 16.85% over the 13,922 voted authors (16.83% without pool-routing accounts); half of Hive = 17.25%. Pen-name split test owners +0.19 points (16.36% → 16.54%, `rt_v03_pen_top1/split_summary.json`, measured under v0.3, limit 1 point). Margin 0.15 points; fallback δ = 0.5 gives 16.26% (`rt2_v03_d05`) |
| 2. Every priced attack breaks even below ~84 COM per account per year; every attack with no extra accounts gains < 5% over its twin | **Not met** | Priced attacks: highest is H1 (paid alts, full budget) at 83.98 COM/yr under v0.3-rt2 (`attacks_tiermult_rt2.csv`); the bar is defined as that number, so this half holds by construction, conditional on Phase 1 reaching the price. No-extra-account attacks over 5%: see the table below |
| 3. False positives: honest < 5% lost to ring rules, niche < 20% (synthetic); real data reported | **Met (synthetic); real data reported** | Measured for this review for v0.4 (ring rules on vs off, seeds 0–2): honest accounts lose 0.71% of income, the niche 9.5%, 0 clusters flagged in the honest world. Real data: ring rules move 3.17% of the pool, the 259-account auto-vote cluster loses 51.4% (`flagged_impact_v04.json`); 62 flagged cluster-epochs above 20 members are in `v0.4_heuristic/epochs.csv` (`flagged_detail`), with no summary table |
| 4. Flagged share is not a success metric | **Met (spec text)** | SPEC §14.1.4; the whitepaper's Phase 3 gate still says "under 5% of pool flagged" (D2) |
| 5. Reproducible | **Met** | Re-ran `hive_replay run --rule v0.4 --epochs 8`: epochs 0–7 identical to the committed `v0.4_heuristic/epochs.csv` in every column. Re-ran two synthetic jobs (ring burst; paid alts with 20 mutual likes, also under rule name `v0.4`): identical to the CSV rows. `rt2_v03_rep` = `v0.3_heuristic` (max difference 0.0). 125 tests pass, 1 strict xfail (L2). One broken README command (Verification) |
| §14 item 8: simulator switches to deterministic clustering before its outputs are reference values | **Not met** | `engine.py:571-573, 590-593` still seeds igraph `community_multilevel`; no test vectors anywhere in the repo |
| §14 items 2, 3, 7, §13.5 (stake minimum, tier lower bound, fixed point, permanent first like) | **Specified, not in the reference engine** | Engine computes in floats, never carries the unallocated remainder (`unallocated` is only reported), forgets first likes after 37 days (`tests/test_redteam.py::test_a_relike_of_the_same_post_never_counts_again`, xfail); stake and tier are inputs the caller must prepare |
| §15.1–15.5 (v0.4 decisions) | **Met** | `[engine] v04` in `configs/default.toml`; `test_v04_is_the_measured_candidate_package`; the v0.4 replay's params match the v0.3-rt2 package (δ 0.6, K 50, envelope, persons, split, mutual pass, single budget) |

**Gate 2: attacks with no extra accounts that gain 5% or more over their twin** (synthetic, gain %,
mean of seeds 0–2). v0.4 was only run at 10,000 COM (`candidate` part), where every gain equals
v0.3's; the 200,000 column is v0.3 (`attacks_v03.csv`, `attacks_attack_rt2.csv`).

| Attack | 10,000 (v0.4) | 200,000 (v0.3) | Listed as a gate 2 failure in the docs? |
| --- | --- | --- | --- |
| Like-buying, click farm | +291.5% | +291.5% | Yes |
| Like-buying, community members | +159.3% | +159.3% | Yes (as like-buying) |
| Like-buying, pool + warm-up | +123.9% | +123.9% | Yes (as like-buying) |
| Burst ring, every 5 / 8 / 12 weeks | +10.8 / +8.6 / +7.6% (8 and 12 weeks: v0.3) | +16.3 / +12.8 / +11.0% | 5 weeks yes; 8 and 12 weeks "accepted" (REDTEAM_2 L4) |
| Camouflaged ring | +4.0% | **+5.7%** | **No**: THREAT_MODEL and REDTEAM_1 quote only the 10k figure |
| Ballot ring (one-way tournament, 9 members) | +3.7% | **+6.5%** | **No** |

Absolute sizes are small (camouflaged ring 5.2 COM/week for five accounts at 200k, ballot ring
11.4), but SPEC §15's "still open" list should name them.

## Verification notes

### Re-derived and matching

Real data (`hive_replay summary`, per-account parquet files):
- Hive actual top-1% 55.6% / 34.5% without the 85 pool-routing accounts (32.8% of post value).
- v0.1 heuristic 19.1%, all-human 18.7%, whitepaper 21.0% (20.5% without pool-routing, the figure
  RESULTS uses), v0.1 δ 0.6 16.9%, v0.3 16.85%, v0.3 at δ 0.8 18.9%, v0.4 16.85%, δ 0.5 16.26%,
  caps 0.20/0.10/0.05 16.85/16.86/16.95%, no ring rules 16.72%.
- v0.4 vs v0.3: 3 of 13,922 authors lose more than 10%, top-1% unchanged.
- δ 0.6 vs 0.8 (v0.3): 8.8% of earning authors lose more than 10%, 2.7% more than 25%, top 1% of
  earners median −11.6%.
- Flagged clusters per epoch 1.63 → 2.52, members 175 → 184 (v0.3 → v0.4).
- Reputation (`rt2_v03_rep`): median 1.003, p99 1.296, 3.2% above 1.15, 1.0% above 1.3.
- Louvain stability: last window, Louvain core 6 members in 8 of 10 runs and 0 in 2 (Jaccard 0.0);
  Leiden full membership 219–243.
- Paid alts on real data (`rt2_v03_selfpaid3`): owners 64.4% → 73.9%, +14.8%, median −4.9%, 37.5%
  gain more than 10%.
- Griefed real cluster: −78.0% (v0.1), −51.4% (v0.3 and v0.4).

Synthetic (`attacks_*.csv`, means of seeds 0–2):
- v0.3/v0.4 at 10k: like-buying +291.5/+159.3/+123.9%, sybil farm +2.4% (break-even 1.29),
  paid pen-names +18.7% (8.23), paid alts +113.9% (21.5).
- H1 break-evens 27.8 / 37.2 / 52.8 / 84.0 COM for 2/5/10/20 mutual likes.
- Hidden ring 13.02 → 2.94 COM/week at 10k, 28.54 → 6.40 at 200k; break-evens 45 → 10 and
  99 → 22 COM per account per year (15 accounts).
- Sybil core +3.1%, 11.9–12.2 COM; stake hop +8.0 → +15.9% (v0.1), +2.4 → +2.7% (v0.3).
- Tier 1 multiplier 0.25: 84.0 → 57.6 COM, 2.6% of honest accounts lose more than 10%.
- Supporter ratio: paid alts +114.0 → +43.3%, alts liking each other +147.0 → +178.8 / +229.5%,
  pen-names +18.7 → +41.7 / +43.8%.
- Candidate package: every v0.3 gain unchanged to 0.1 point; flooding rings flagged 6.3 of 8 epochs.
- Personhood cost table (`python -m commons_sim.personhood`): every bond in REDTEAM_2 H3 and
  TESTING_PLAN §2 matches. The two tables show different rows; both are correct.

Commands: every `uv run python -m commons_sim...` line in REDTEAM_2.md, REDTEAM_1.md, README.md,
PRIVATE_ALLOCATION.md and LIKE_BUYING.md was parsed by the current CLIs with the work functions
stubbed out. All parse (including `--part tierbar sparse`) except one in README (below).

### Mismatches and stale text

All rows were fixed in the follow-up commit on this branch, except LIKE_BUYING.md's uncommitted
quick outputs (a rejected option; left as is).

| Where | Problem | Fix |
| --- | --- | --- |
| RESULTS.md (README calls it "the exit-gate verdict") | Verdict table, "two things remain open", next steps are v0.1-era: gate 15%, Tier 1 bar "≈ 7 COM/year", δ "worth proposing for v0.2", like-buying +302% | Add a v0.4 verdict section or point to this review |
| THREAT_MODEL "What would change the verdict" | Tier 1 bar ~7 COM | ~84 COM (§15.3) |
| THREAT_MODEL, v0.3 honest-cost paragraph | "top-1% 16.8% (gate 15%)" | Gate is 17% |
| SPEC §12 | Like-buying "blocks Phase 1" | The direction is chosen; validation is Phase 2 (TESTING_PLAN §1) |
| SPEC §13.4 | Griefing "niche −41% → +26%" is the δ 0.8 figure | v0.3: +11.3% (`attacks_v03.csv`) |
| SPEC §15 intro | "`--rule v0.4` in both the synthetic harness and the replay" | The synthetic CLI has no `--rule`; `make_engine("v0.4")` exists but no stage uses it |
| SPEC §15.1, REDTEAM_2 H2 | "0.001% of the pool moves" | 0.0005% with the half-absolute-difference convention `flagged_impact` uses (0.001% if both sides are counted); state the convention |
| PRIVATE_ALLOCATION, Receipt-freeness | "Joining each epoch's poll uses a fresh key unlinked from the account (MACI v2 anonymous poll joining)" | **Contradicts SPEC §14.5** (joining is not anonymous; 6 of 9 can link). §14.5 even says PRIVATE_ALLOCATION already states this |
| PRIVATE_ALLOCATION, ballot rule 5 | Client "updates it as v likes" | SPEC §14.4: no message unless the voter edits; the tally computes defaults |
| PRIVATE_ALLOCATION, stall step 2 | "(still open, REDTEAM_1 M6.7)" | Settled by SPEC §14.4 |
| PRIVATE_ALLOCATION, "Receipts under v0.3" | "The binding Tier 1 price ... 21.5 COM" | ~84 COM (its own decisions table already says 84) |
| TESTING_PLAN §4 | Decision threshold "above 15%" | Gate is 17% |
| README line 62 | Literal `\n` inside the `--inject` command, so copy-paste fails | Real line break |
| README file table | `engine.py` "(v0.1 and whitepaper rules)"; `personhood.py`, `insularity_scan.py`, `redteam_*` not listed | Update |
| LIKE_BUYING.md | Its "quick" outputs (`*_v02.csv`, `sweep_context*.csv`) aren't committed | Rejected option, not a gate; note it or commit them |
| Gate 1 population | 16.85% is computed over all 13,922 voted authors, including 991 who earn nothing under v0.4; over earning accounts it is 15.94%, and `split_summary` uses that basis (its "top1_share_base") | Pick one definition in the spec (D3) |

Not verified: supporter-ratio honest costs (4.5–5.9%) and K = 50 real-data costs; the Hive post
itself; anything in TESTING_PLAN (by nature).

## Open risks

| Risk | Class | Why |
| --- | --- | --- |
| Deterministic clustering not implemented, no test vectors | **Blocks Phase 1 (entry condition)** | x/rewards in Go and its internal audit (Phase 1 exit gate) need reference values, and SPEC §14.8 says the simulator's outputs aren't reference values until it switches. It's Phase 0-owned Python, about a week. Risk to the headline numbers is small: removing ring rules altogether moves the real-data top-1% by 0.13 points (16.85 → 16.72), so a different partition can't plausibly push gate 1 past 17% |
| Reference engine diverges from the frozen spec (floats instead of 18-decimal fixed point with remainder carry, first like forgotten after 37 days) | **Blocks Phase 1 (with the item above)** | Bit-exact test vectors need either a fixed-point reference path or vectors that avoid these cases with stated tolerances. Same work package |
| Like-buying from real humans (+292%) | **Solved during Phase 1, validated in Phase 2** | The design answer (private receipt-free ballots) is chosen. Phase 1 must show the tally circuit and collaborative proving work at ~220,000 entries a week (TESTING_PLAN §7) before x/rewards is frozen. Whether sellers defect can only be measured with people (§1, Phase 2). Phase 0 can't do more |
| Tier 1 price (~84 COM/yr) | **Solved during Phase 1** | x/personhood needs a vouch limit and bond (H3); the inputs (Tier 2 cost, detection rate) come from the Phase 1 market survey and paid red team. Units caveat: 84 COM is in the synthetic world, where the pool is 10 COM per account per week (521 a year). Incomes scale linearly with pool size, so the portable bar is about **16% of the mean yearly pool per account**. Phase 1 should carry it in that form (D4) |
| Burst rings (+7.6 to +16.3%), camouflaged and ballot rings at 200k (+5.7%, +6.5%) | **Can wait (later phase), after a decision** | Small absolute gains, they need coordinated real creators, and δ is a governance parameter. The Phase 2 "farm us" contest and the release battery re-run (SPEC §14.1.4) are the right places. They need a formal disposition now because they fail a stated gate (D1) |
| Per-person concentration (gate 1 per person) | **Can wait (Phase 2–3)** | Needs real personhood; the replay makes every account its own person. Proxy: the split test (+0.19 points, under v0.3). The 0.15-point margin is thin, but δ = 0.5 (16.26%) is a measured fallback. Fix the population definition now (D3) |
| M1 pen-name budgets argued, not measured | **During Phase 1** | `person_single_budget` sets non-primary accounts' likes to weight 0 (unit test `test_person_single_budget_only_the_primary_account_votes`), so the simulated gain is zero by construction. The real risk is the x/personhood binding, which belongs in x/rewards test vectors. A synthetic voting-pen-name strategy is about half a day if wanted |
| v0.4 battery not run at 200,000 COM | **Can wait** (cheap to close) | v0.4 matched v0.3 at 10k on every attack, so v0.3's 200k figures are a fair proxy; ~1 h of compute removes the doubt |
| Follow graph not in G (SPEC §6) | **During Phase 1** | Only reputation and the jury 2-hop exclusion use distance now that discovery is gone; x/rewards must state whether G includes follows |
| Real-data honest cost of "persons earn" | **Can wait (Phase 2)** | The replay's personhood heuristic gives every author Tier ≥ 1; only the synthetic 15% Tier 0 cost is known |

## Phase 1 entry checklist

Phase 1 scope (whitepaper): Cosmos SDK chain with x/names, x/social, x/rewards, x/personhood,
x/moderation, x/treasury; passkey and session-key auth; Postgres indexer; TypeScript API; minimal web
client. Exit: 4-validator devnet runs 30 days without halts, 1,000 TPS, **internal audit of x/rewards**.
Phase 0 decisions added: the private-ballot tally (PRIVATE_ALLOCATION: "a Phase 1 spike must build and
benchmark this circuit before x/rewards is frozen") and Tier 1 vouch limit and bond.

| Phase 1 needs from Phase 0 | Exists? | Notes |
| --- | --- | --- |
| Frozen reward spec | **Done** (follow-up) | [SPEC_v0.4.md](SPEC_v0.4.md): one normative text with a v0.4 parameter table, fixed-point arithmetic and the tally interface |
| Exact clustering algorithm | **Done** (follow-up) | SPEC §5c; `clustering.py`; checked against an independent implementation in `tests/test_clustering.py` |
| Reference implementation | **Done** (follow-up) | `reference.py`: integer fixed point, first like forever, remainder carried; the float `engine.py` agrees within 10⁻⁹ on 15 of 17 vectors |
| Test vectors | **Done** (follow-up) | Clustering: `vectors/clustering/` (10 graphs). Payouts: `vectors/payout/` (17 scenarios) |
| Parameters | **Mostly** | δ 0.6, K 50, envelope, R cap 1.5, Tier 1 multiplier 0.5, stake unit/cap, windows all in `default.toml`; Tier 1 bar in pool-relative units now defined (SPEC §16.3). Missing: vouch limit k and bond per vouch (need TESTING_PLAN §2 inputs) |
| Attack battery as a regression harness | **Exists** | `--stage v03`, `--stage rt2`, replays; reproducible (checked above). The whitepaper's "simulator lives on as the test harness" is in place |
| TESTING_PLAN experiments due in Phase 1 | **Not started (expected)** | §2 market survey and paid red team start, §5 usability test (30 participants), §7 tally circuit, collaborative proving, stall recovery. §1, §3, §4, §6, §8 are Phase 2 |
| Updated whitepaper | **Done** (follow-up) | `Commons A Social Blockchain Built on Hive's Lessons v2.md`; v1 kept unchanged as the document Phase 0 was measured against |

## Decisions (Yan, Dec 3, 2026; recorded as SPEC §16)

- **D1 → accept** gate 2 with named exceptions (SPEC §16.1).
- **D2 → new whitepaper** (v2). The Phase 4 KPI was not part of the answer; v2 keeps "top 1% under
  15%" as the Phase 4 target, measured per person on the live network, and explains why it is
  stricter than the 17% Phase 0 gate. Change it if you disagree.
- **D3 → all authors who got a vote** (SPEC §16.2); `hive_replay splitsum` now reports that
  population too (`*_voted` keys; old keys unchanged, checked on all six split runs).
- **D4 → pool-relative bar**, 16% of the mean yearly pool per account (SPEC §16.3).
- **D5 → SPEC §14.5 is normative**; PRIVATE_ALLOCATION fixed (SPEC §16.4).

The original questions, for the record:

- **D1. Gate 2.** Gate 1 was already relaxed after a miss (15% → 17%). For gate 2, either
  (a) keep it as written and record Phase 0 as passing with named exceptions (like-buying → TESTING_PLAN §1;
  bursts and the camouflaged/ballot rings at 200k → re-run each release and the Phase 2 contest), or
  (b) restate it. I recommend (a): the failures stay visible, and none of them can be fixed with a lever
  Phase 0 has left.
- **D2. Whitepaper.** A short errata or a v2 that reflects the settled decisions (δ, no discovery
  rewards, σ(S) floor, persons earn, private ballots, vouch limit, gates). Also decide whether the
  Phase 4 KPI "top 1% under 15%" stays as a target above the 17% Phase 0 gate.
- **D3. Gate 1 population.** All voted authors, including those who earn nothing (16.85%, the
  figure in the docs), or earning authors only (15.94%). Same verdict either way; the spec should say which.
- **D4. Tier 1 bar units.** Carry it into Phase 1 as "≥ ~16% of the mean yearly pool per account"
  (84 COM in the synthetic world) rather than an absolute COM amount.
- **D5. Anonymous poll joining.** Confirm that SPEC §14.5 (non-anonymous registration) is normative
  and that the MACI v2 sentence in PRIVATE_ALLOCATION gets removed.

## How this was checked

```bash
uv run --no-sync python -m pytest -q                       # 125 passed, 1 xfailed
uv run --no-sync python -m commons_sim.hive_replay summary v0.1_heuristic v0.3_heuristic v0.4_heuristic rt2_v03_d05 rt2_v03_noring ...
uv run --no-sync python -m commons_sim.hive_replay run --rule v0.4 --personhood heuristic --epochs 8 --tag _review_v04_e8   # compared, then deleted
uv run --no-sync python -m commons_sim.personhood
```

Plus three scratch scripts (not committed): aggregation of every `attacks_*`/`honest_*` CSV and the
per-account parquet comparisons; a gate 3 measurement for v0.4 (honest world, ring rules on/off,
seeds 0–2) with two attack jobs re-run for reproducibility; and a parser check of every documented
command.
