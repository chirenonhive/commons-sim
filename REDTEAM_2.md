# Red team 2: attacks on v0.3, and the open items from red team 1

Dec 2026, branch `redteam-2`. Red team 1 ([REDTEAM_1.md](REDTEAM_1.md)) attacked v0.1 and the v0.2
private ballots; Yan's decisions made rule `v0.3`. This round works through what was still open,
in this order: (1) spec gaps and exit gates, (2) the price of Tier 1, (3) like-buying from real
humans, (4) concentration, (5) small residual attacks, (6) attacks aimed at v0.3's own mechanisms,
(7) Phase 1 engineering. Anything that needs people or real infrastructure is written up as a test
protocol in [TESTING_PLAN.md](TESTING_PLAN.md).

**Method** (same as red team 1). Synthetic: the Phase 0 world, 12 epochs with 4 warm-up, seeds 0–2,
capitals 10,000 and 200,000 COM; every attack against its honest twin. Real data: the 12-month Hive
replay (heuristic personhood). *Measured* means produced by code on this branch; *analytical* means
an argument without a simulation. All candidate fixes are new parameters or rule names, off by
default; v0.1, v0.2 and v0.3 reproduce unchanged (a v0.3 replay re-run is identical to the committed
one to the last digit).

## Summary

| # | Severity | Finding | Headline number | Status |
| --- | --- | --- | --- | --- |
| H1 | High | Sparse rings of paid persons evade ring detection | Paid alts liking each other: break-even **84 COM per alt per year**, never flagged | Open: needs Tier 1 to cost ≥ ~84 COM a year (H3); detection fixes tried fail |
| H2 | High | A ring hidden inside a real community is never tested on its own | 15 Tier 1 junk accounts: +13.0 COM/week at 10k, +28.5 at 200k, never flagged | Fixed: reciprocal ring pass (−77%, zero measured honest cost) |
| H3 | High | Tier 1 has no vouch limit, so its marginal price is about zero (analytical) | 3 attacker-owned Tier 2 accounts can vouch for any number of sybils | Phase 1 requirement (vouch limit + bond) |
| M1 | Medium | Pen-names that inherit their person's tier each vote with a full budget (spec gap, analytical) | A sybil farm with no personhood cost | Fixed in spec (§14 item 3); engine flag |
| M2 | Medium | Small flagged clusters on real data depend on the Louvain seed | A 6-member core is flagged in 8 of 10 runs, nobody in the other 2 | Fixed in spec (§14 item 8): exact algorithm + test vectors |
| M3 | Medium | Paid alts on real data | 3 per Hive self-voter: owners' pool share 64.4% → 73.9%; each alt earns 0.98× a median author | Priced by Tier 1 (H3) |
| M4 | Medium | The concentration gate can't be reached with the levers tested | Real data: δ = 0.5 gives 16.3%; the per-author cap is inert at δ ≤ 0.8 | Decision needed |
| L1 | Low | Stake sampled per like can be hopped between accounts | v0.1 sybil farm +8.0% → +15.9%; v0.3 +2.4% → +2.7% | Fixed in spec (§14 item 2): minimum over the epoch |
| L2 | Low | Sybils that post and get liked by the main account join the cluster core | +3.1% (v0.3), break-even 11.9–12.2 COM per sybil per year, never flagged | Priced by Tier 1 |
| L3 | Low | Reputation is farmable; the honest real-data tail is real | Real data: 3.2% of earning authors have R > 1.15 | Decision (keep, or cap at 1.3) |
| L4 | Low | Residual ring gains under v0.3 | Bursts every 5/8/12 weeks +10.8/+8.6/+7.6%; rings of 2/3 +2.4/+3.2% | Accepted |
| I1 | Info | Supporter-ratio rule to lower the Tier 1 bar | Beaten by alts that like each other; raises paid pen-names; 4.5–5.9% of honest accounts lose > 10% | Rejected |
| I2 | Info | Coverage over liked posts in the main ring pass (REDTEAM_1 M3 fix) | Catches H2's hidden ring only by flagging the honest community it hides in (−51%) | Rejected (used in the reciprocal pass instead) |
| I3 | Info | The per-author cap never binds at δ ≤ 0.8 | One voter's weight on one author ≤ B/(20(1−δ)) = 12.5% of B at δ = 0.6 | Spec note |
| I4 | Info | Correction: under the envelope a dropped author's weight is unallocated, not moved | PRIVATE_ALLOCATION.md said "the rest of the ballot simply weighs more" | Corrected |

Candidate package: **`v0.3-rt2`** = v0.3 + reciprocal ring pass + one voting budget per person, **adopted as rule v0.4** (see the end). Against the whole v0.3 battery no attack gains more; H2 −77%; flooding rings now flagged; honest cost zero in the synthetic world and 3 authors (0.02%) losing more than 10% on real data.

## Reproduce everything

```bash
uv run pytest -q
uv run python -m commons_sim.experiments --stage rt2 --workers 6            # every synthetic table below (~2 h)
uv run python -m commons_sim.experiments --stage rt2 --part tierbar sparse  # one part at a time
uv run python -m commons_sim.personhood                                    # H3 cost model table
# real data (~25-30 min each, 3 in parallel is fine)
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set delta=0.5 --tag rt2_v03_d05
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set per_author_cap=0.05 --tag rt2_v03_cap005
#   likewise per_author_cap=0.2 / 0.15 / 0.1 -> rt2_v03_cap020 / cap015 / cap010
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set enable_clusters=false pair_discount=0.0 --tag rt2_v03_noring
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --split selfpaid:3 --tag rt2_v03_selfpaid3
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --tag rt2_v03_rep   # v0.3 re-run: determinism check, reputation (L3)
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set ring_mutual_pass=true person_single_budget=true --tag v0.4_heuristic_igraph   # v0.4's rules as measured here (seeded igraph)
uv run python -m commons_sim.hive_replay run --rule v0.4 --personhood heuristic --tag v0.4_heuristic   # v0.4 on the deterministic partition (SPEC §16.6)
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set ring_mutual_pass=true ring_insularity_alone=0.95 person_single_budget=true --tag rt2_v03_mutins95
uv run python -m commons_sim.hive_replay splitsum rt2_v03_selfpaid3 --base v0.3_heuristic
uv run python -m commons_sim.hive_replay flagged --on v0.3_heuristic --off rt2_v03_noring --out flagged_impact_v03.json
uv run python -m commons_sim.hive_replay flagged --on v0.4_heuristic --off rt2_v03_noring --out flagged_impact_v04.json
uv run python -m commons_sim.hive_replay louvain --last-epoch 51 --runs 10                       # also 12, 25, 38
uv run python -m commons_sim.insularity_scan
```

Results: `results/synthetic/{attacks,honest}_<part>_rt2.csv`, `results/hive/rt2_*`,
`results/hive/louvain_stability_e*.json`, `results/hive/insularity_scan.json`,
`results/hive/flagged_impact_v03*.json`.

---

## H1. High: sparse rings of paid persons evade ring detection

**Attack.** An owner buys 100 Tier 1 persons as alts (`self_alt`, `alt_tier=1`). The alts post junk;
the owner likes fresh alt posts, and every alt also likes k other alts' posts each week, in a
fixed stride so that no pair is ever reciprocal. Each paid person's own Tier 1 budget flows to the
other paid persons. Coverage stays at about k/99 (far below 0.5), so ring detection never fires; there
are no reciprocal pairs, so the reciprocal pass of H2 can't see it either.

**Breaks.** The coverage condition of SPEC §5b assumes rings like most of each other's posts.
A large sparse ring doesn't need to.

**Measured** (`--stage rt2 --part tierbar sparse`, capital 10k, seeds 0–2, v0.3): never flagged.

| Mutual likes per alt per week | Gain over twin | Break-even per alt per year |
| --- | --- | --- |
| 2 | +147.0% | 27.8 COM |
| 5 | +196.5% | 37.2 COM |
| 10 | +278.9% | 52.8 COM |
| 20 (full budget) | +442.8% | **84.0 COM** |

**Cost.** One paid Tier 1 person per alt; nothing else.

**Fixes tried.**
- *Flag clusters with insularity > 0.95 whatever their coverage* (`v0.3-ins95`): on real data it
  newly flags 0–1 communities per window, at most 0.012% of the pool (`insularity_scan`). But it
  only halves the full-budget ring (84 → 48 COM), misses the k = 5 ring (37.2 unchanged), and it
  flags the honest community a hidden ring sits in (H2's niche −36.1%): griefing again. On real
  data (with the reciprocal pass, `rt2_v03_mutins95`) 14 authors lose more than 10%. **Rejected.**
- *Supporter ratio* (I1): beaten by exactly this attack. **Rejected.**
- *Price:* the remaining defense is that a Tier 1 person costs more than its budget is worth when
  fully self-dealt, ~84 COM a year. Lowering Tier 1's voting multiplier from 0.5 to 0.25
  (`v0.3-rt2-t1q`, `--part tiermult`) brings the full-budget bar from 84.0 to 57.6 COM (k = 5: 37.2 → 32.0)
  but costs honest Tier 1 users: 2.6% of honest accounts lose more than 10%. Not recommended.

## H2. High: a ring hidden inside a real community is never tested on its own

**Attack** (`grief_core`). 15 Tier 1 accounts post one junk post a week each, like the posts of an
honest community (the synthetic niche), and like each other's newest posts. Louvain merges them
into the community at its finest level, so the §5b test only ever sees the merged group, which fails
it. Tested alone, the junk group has insularity 0.99 and coverage 0.35.

**Breaks.** §5b assumes the partition isolates a ring. One-way likes into a real community pull
the ring inside it. (This started as a griefing variant; it turned out to be a farming attack, and
the honest community even gains from it.)

**Measured** (`--part attack mutual`, seeds 0–2): gain over the honest twin, COM/week; never flagged
under v0.3.

| | v0.1 | v0.3 | v0.3 + coverage over liked posts | v0.3 + reciprocal pass |
| --- | --- | --- | --- | --- |
| Hidden ring, capital 10k | 21.04 | 13.02 | 2.74 | **2.94** |
| Hidden ring, capital 200k | 46.13 | 28.54 | 5.95 | **6.40** |
| Honest community's income, 10k | +128.8% | +55.8% | **−51.0%** | +55.6% |

Break-even under v0.3: 45 COM per account per year at 10k, 99 at 200k (the content-free ring that
gets flagged makes 0.06 COM/week).

**Fix: a second ring pass on reciprocated likes only** (`ring_mutual_pass`, coverage counted over the
posts the cluster actually likes). One-way likes can't merge a ring into a community there, and
can't pull an honest community over the thresholds either. Hidden-ring gain −77% (break-even ~10 COM per
account per year at 10k, ~22 at 200k, scaled from the v0.3 figures); honest community untouched; flooding rings
(REDTEAM_1 M3) now flagged in 6.3 of 8 epochs. Honest cost: synthetic 0.0 on every metric; real data,
3 authors out of 13,922 (0.02%) lose more than 10%, absolute changes summing to 0.001% of the pool
(0.0005% moves from losers to gainers), top-1% unchanged at
16.85%; flagged clusters per epoch 1.63 → 2.52 (members 175 → 184); the 259-account auto-vote
community still loses 51% (`v0.4_heuristic_igraph`; the deterministic-partition run `v0.4_heuristic`
gives the same top-1% and the same −51%, SPEC §16.6).

Coverage over liked posts in the *main* pass also cuts the hidden ring, but only by flagging the
honest community with it (−51%): that reopens griefing (I2).

## H3. High (analytical): Tier 1 has no vouch limit, so its marginal price is about zero

**Attack.** The whitepaper's Tier 1 is "3 vouches from Tier 2+ accounts, who lose reputation if the
account is later proven a sybil". Nothing limits how many accounts one voucher vouches for, and
reputation costs a farm account nothing (it earns nothing). Three attacker-owned Tier 2 accounts
(90 days of activity plus one stamp each) can vouch for any number of sybils.

**Breaks.** Every v0.3 defense that is "priced by Tier 1": paid pen-names (C2 of red team 1), paid
alts (H1, M3), sybil farms, sybil cores (L2). With a free Tier 1, all of them are free.

**Cost model** (`python -m commons_sim.personhood`; a formula, not a simulation). Cost of one
Tier 1 sybil per year = 3 × Tier 2 cost / vouches per voucher + detection rate × (3 × bond per vouch).
Bond per vouch needed to reach the H1 bar of 84 COM a year:

| Tier 2 cost / year | Vouches per voucher | Detection 5%/yr | 10%/yr | 25%/yr | 50%/yr |
| --- | --- | --- | --- | --- | --- |
| any | unlimited | 560 | 280 | 112 | 56 |
| 50 COM | 10 | 460 | 230 | 92 | 46 |
| 50 COM | 3 | 227 | 113 | 45 | 23 |
| 150 COM | 3 | 0 | 0 | 0 | 0 |

**Fixes.** A per-voucher vouch limit, a bonded vouch slashed per proven sybil, and (whitepaper risk
table) a cap on the total weight of any vouch cluster. The inputs (Tier 2 cost, detection rate)
can only be measured with people: TESTING_PLAN.md §2.

## M1. Medium (analytical): pen-names that inherit their person's tier each vote with a full budget

**Attack.** §13.1 says an account bound to a person "counts as that person". An implementer who
gives every bound account its person's tier gives every pen-name its own voting budget, and pair
decay is counted per *voter account*. A person with 100 pen-names votes 100 times; two people
exchange pen-name votes, each pen-name a fresh voter for the other's posts. No personhood cost at all.

**Breaks.** The persons rule (§13.1) on the voter side; nothing in the spec said one budget per person.

**Measured?** No: neither the synthetic world nor the replay has bound pen-names that vote. Its
size is a sybil farm with zero sybil cost (v0.3: +2.4% for 20 voters, scaling with their number).

**Fix.** SPEC §14 item 3: one voting budget per person; only the primary account votes with weight.
Engine flag `person_single_budget` (test `test_person_single_budget_only_the_primary_account_votes`);
honest cost 0.0 in the synthetic world. The replay can't measure it: its heuristic makes every account
its own person.

## M2. Medium: small flagged clusters on real data depend on the Louvain seed

**Measured** (`hive_replay louvain`, 4 windows of the real graph, ~5,200–5,600 nodes and ~350,000 edges
each, 10 runs with a different seed and node order). Members flagged, and the lowest Jaccard
similarity to run 0:

| Window ending epoch | Full membership (Louvain / Leiden) | v0.3 core (Louvain / Leiden) |
| --- | --- | --- |
| 12 | 145, 1.000 / 1.000 | 0 |
| 25 | 170, 1.000 / 0.994 | 0 |
| 38 | 191–192, 0.995 / 0.995 | 6–7, 0.857 / 0.857 |
| 51 | 211–218, 0.968 / 219–243, 0.898 | 0 or 6, **0.000** / 6, 1.000 |

In the last window Louvain flags a 6-member core in 8 runs out of 10 and nobody in the other 2;
Leiden's full membership jumps from 219 to 243 in one run. Two validators with different seeds pay
different people.

**Fix** (SPEC §14 item 8): an exact, deterministic algorithm (visiting order by account id, fixed tie
breaking, no randomness) with shipped test vectors. The simulator still uses seeded igraph and must
switch before its outputs are used as reference values (Phase 1 work, not done here).
*Done after this report:* SPEC §5c and §16.6, `clustering.py`, `vectors/clustering/`; rule v0.4 now
runs on it, with no synthetic result changed and 0.0014% of the real-data pool moved.

## M3. Medium: paid alts on real data

**Measured** (`--split selfpaid:3`, v0.3). Each of the 3,860 Hive accounts that ever liked its own
post gets 3 alts that are separate paid-for Tier 1 persons (11,580 alts); its self-liked posts move to
them. Owners' pool share 64.4% → 73.9% (+9.5 points); owners' income +14.8% (median −4.9%: the gain
goes to heavy self-voters); 37.5% of owners gain more than 10%. Each alt earns its owner 0.98× what a
median honest author earns, so the attack pays whenever Tier 1 costs less than a median author's
yearly income.

**Fix.** Tier 1 price (H3); the spec already forbids the free version (alts bound to the owner earn
nothing for the owner's own likes).

## M4. Medium: the concentration gate can't be reached with the levers tested

**Measured** (real data, v0.3, top 1% of authors' share of the pool; gate 15%).

| Run | Top-1% | Authors losing > 10% vs v0.3 | Top 1% of earners (median) |
| --- | --- | --- | --- |
| v0.3 (δ = 0.6) | 16.85% | — | — |
| δ = 0.5 | 16.26% | 2.8% | −3.4% |
| per-author cap 0.20 / 0.15 | 16.85% (identical) | 0 | 0 |
| per-author cap 0.10 | 16.86% | 0.2% | +0.1% |
| per-author cap 0.05 | 16.95% | 5.2% | +0.9% |
| no ring rules | 16.72% | 0.7% | −2.6% |

The per-author cap doesn't bind (I3), and cutting it to 0.05 *raises* concentration: Hive's top
authors have many distinct likers, not a few loyal ones, so per-voter limits hit the long tail first.
δ has diminishing returns (0.8 → 0.6: −2.1 points; 0.6 → 0.5: −0.6). Nothing tested reaches 15%.

**Decision needed.** Accept ~16.9% per account (Hive: 34.5% without pool-routing accounts) and restate gate 1 as "under 17%, and
under half of Hive's", or keep 15% and look for a lever not tested here. Note that gate 1 is now
measured per person (SPEC §14.1), which the replay can't do.

## L1. Low: stake sampled per like can be hopped between accounts

**Measured** (`--part spec`). If stake were sampled at each like, one 10,000 COM stake moved between 20
sybils counts as 10,000 for each: v0.1 farm +8.0% → +15.9% (break-even 3.4 → 6.7 COM), v0.3 +2.4% →
+2.7% (1.3 → 1.5). At 200,000 COM it changes nothing: each sybil already sits at the 4× stake cap.
**Fix** (SPEC §14 item 2): S_v = minimum bonded stake over the epoch.

## L2. Low: sybils that post and get liked by the main account

`sybil_core`: the main account likes one post of each sybil per week, so sybils receive likes from
inside and count as core members. v0.3: +3.1% at 10k, +3.2% at 200k; break-even 11.9–12.2 COM per sybil
per year (the main's budget pays the sybils); never flagged, also not by the reciprocal pass.
Priced by Tier 1 (H3), well below H1's bar.

## L3. Low: reputation is farmable; the honest real-data tail is real

Real data (`rt2_v03_rep`, v0.3): among earning authors R has median 1.003, p90 1.053, p99 1.296, max 1.5;
3.2% are above 1.15, 1.0% above 1.3. A cap at 1.15 (REDTEAM_1 L1) would bind those 3.2%; the synthetic
world can't show its cost (its honest max is 1.13). REDTEAM_1 L1's farmer still reaches 1.5 with
~6 bought likes a week (+50% voting budget). Options: keep (Low impact), or
cap at 1.3 (binds 1.0% of earning authors).

## L4. Low: residual ring gains under v0.3

Synthetic, capital 10k / 200k, gain over twin: ring bursting every 5 weeks +10.8% / +16.3% (REDTEAM_1
M2), every 8 weeks +8.6% / +12.8%, every 12 weeks +7.6% / +11.0%; rings of 2 +2.4%, of 3 +3.2%;
flooding content-free ring +3.7% (0.82 COM/week). Accepted at this level.

## I1. Info: the supporter-ratio rule is rejected

Candidate: a person's support for an author over 30 days counts at most c × what everyone else gave
(`supporter_ratio`). It cuts naive paid alts (+114.0% → +43.3% at c = 1), but alts that like each other beat it
(+147.0% → +178.8% at c = 1, +229.5% at c = 3), it raises paid pen-names (+18.7% → +41.7% / +43.8%),
and it costs honest small creators: 5.9% (c = 1) / 4.5% (c = 3) of honest accounts lose more than 10%, the niche −6.1% / −4.1%.

## I2. Info: coverage over liked posts in the main ring pass is rejected

REDTEAM_1 M3's fix (`ring_cov_mode = "liked"`) flags flooding rings at zero honest cost and catches
H2's hidden ring, but only by flagging the honest community it hides in (−51.0% at 10k, −37.0% at 200k).
In the reciprocal pass (H2) the same coverage rule is safe and is used there.

## I3. Info: the per-author cap never binds at δ ≤ 0.8

One voter's weight on one author in an epoch is at most B × Σ δⁿ / 20 = B / (20(1 − δ)): 12.5% of B at
δ = 0.6, exactly 25% at δ = 0.8. The 25% cap is inert under v0.3 (real-data runs at 0.20 and 0.15 are
identical to v0.3). Not an attack; worth stating in the spec so nobody tunes a dead parameter.

## I4. Info: correction on defection under the envelope

PRIVATE_ALLOCATION.md said that when a seller drops the buyer "the rest of the ballot simply weighs
more". Under the envelope no author can exceed its default weight, so dropped weight is unallocated
(it raises every author's pool share by a tiny amount). REDTEAM_1 M4 already said so; the sentence is
corrected. It also means a "support window" fix for REDTEAM_1 M4 can't work: there is nothing to redirect to.

---

## Step by step: what was done for each open item

1. **Spec gaps and gates.** SPEC §14: order of operations (D_v, d), stake as minimum over the epoch
   (L1, measured), tier = lower of start and end of epoch, permanent person binding, one voting budget
   per person (M1), default ballots computed by the tally, non-anonymous poll registration, post
   identity and edits, time and rounding, exact clustering (M2). §14.1 replaces the exit gates; gate 2 now cites H1's bar.
2. **Price of Tier 1.** H3 (no vouch limit), the cost model, H1 (the bar is ~84 COM a year, not ~22),
   M3 (paid alts on real data), I1 (supporter ratio rejected), a lower Tier 1 multiplier (−31% on H1, 2.6% of honest accounts lose > 10%: not recommended).
3. **Like-buying from real humans.** Not simulable beyond what PRIVATE_ALLOCATION.md has; I4 and
   REDTEAM_1 M4 show defection is pure burning under the envelope. The seller-defection experiment is
   TESTING_PLAN.md §1.
4. **Concentration.** M4, I3; the ballot-editing share that decides REDTEAM_1 H2 is TESTING_PLAN.md §4.
5. **Residual attacks.** L3, L4, I2; Louvain determinism (M2); flooding rings now flagged by the
   reciprocal pass.
6. **Attacks on v0.3.** H2 (found and fixed), H1, M1, L1, L2; griefing re-tested on real data: the
   259-account auto-vote community loses 51% under v0.3 (78% under v0.1); ring rules move 3.2% of the
   pool (3.7%). Re-cast coercion and the 4-epoch spread are analytical (PRIVATE_ALLOCATION.md) and
   go into the TESTING_PLAN.md §8 experiment.
7. **Phase 1 engineering.** TESTING_PLAN.md §7 (tally circuit, collaborative proving, stall recovery,
   audit), plus the deterministic clustering of M2.

## Candidate package `v0.3-rt2` (adopted as v0.4)

`v0.3` + `ring_mutual_pass` + `person_single_budget` (FIX_RULES in `experiments.py`).

- Against the full v0.3 battery (`--part candidate`, 18 attacks, capital 10k, seeds 0–2): every gain
  identical to v0.3 to 0.1 point; flooding rings flagged 6.3 of 8 epochs (was 0), content-free rings
  flagged in both passes. Honest cost: 0.0 on every synthetic metric.
- Against H2: −77% (above). Against H1: no effect (it needs a price, H3).
- Real data: top-1% unchanged (16.85%), 3 of 13,922 authors lose more than 10%, absolute changes
  summing to 0.001% of the pool (`v0.4_heuristic_igraph`).

## Decisions taken (Yan, Dec 2026): rule v0.4

Yan took the recommendations; they are rule `v0.4` (SPEC §15, `[engine] v04`, `--rule v0.4`).

1. **Adopted:** `v0.3-rt2` as v0.4, reciprocal ring pass + one voting budget per person. Its
   results above are v0.4's results (same parameters). The real-data run quoted here is now
   `results/hive/v0.4_heuristic_igraph`; `v0.4_heuristic` is v0.4 on the deterministic partition
   added afterwards (SPEC §16.6), with the same top-1% (16.85%).
2. **Tier 1 price bar ~84 COM a year** (was ~22). Phase 1 requirement: vouch limit plus a bond per
   vouch, sized from the H3 table once Tier 2 cost and detection rate are measured
   (TESTING_PLAN.md §2). Tier 1's multiplier stays 0.5.
3. **Gate 1 restated:** top-1% of persons under 17% and under half of Hive's (34.5% without
   pool-routing accounts). v0.4 per account: 16.85%. If the per-person figure lands above 17%,
   δ = 0.5 (16.26%) is the measured fallback.
4. **Reputation cap stays at 1.5.**

What stays open: gate 2 fails for burst rings (+10.8%) and like-buying from real humans (+292%,
TESTING_PLAN.md §1); everything priced by Tier 1 holds only if Phase 1 reaches the bar. The Phase 0
review (PHASE0_REVIEW.md) adds the camouflaged ring (+5.7%) and the ballot ring (+6.5%) at
200,000 COM; Yan accepted all of them as named exceptions (SPEC §16.1).

## What I couldn't test

- Everything in TESTING_PLAN.md: seller defection, personhood prices, loyal-fan retention, ballot
  editing, client usability, juries, the tally committee, re-cast coercion.
- **The deterministic clustering algorithm** (M2) isn't implemented; the simulator still uses seeded
  igraph Louvain. *(Implemented after this report: SPEC §16.6.)*
- **M1** has no voting pen-names in either the synthetic world or the replay; its size is argued, not
  measured.
- **Gate 1 per person**: Hive has no personhood, so the replay can only measure per account and the
  pen-name split test.
- **Real-data honest cost of "persons earn"**: the replay's personhood heuristic makes every author
  Tier ≥ 1 (unchanged from red team 1).
