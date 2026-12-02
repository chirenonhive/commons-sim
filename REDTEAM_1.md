# Red team 1: attacks on the Commons reward design (v0.1 rules, v0.2 private ballots)

Dec 2026, branch `redteam-1`. Written as an adversary: the goal was to break the design, not
defend it. Everything marked *measured* was produced by code on this branch; *analytical* means
an argument without a simulation, and says so. Known results (like-buying +302% under v0.1,
content-free rings +38%, sybil break-even 3–7 COM, the −78% trail community, top-1% 19.1%) are
not repeated as findings.

**Setup.** Synthetic: the Phase 0 world (2,000 honest users, niche community of 15, 10 honest
reference accounts), 12 epochs with 4 warm-up, seeds 0–2, capitals 10,000 and 200,000 COM. Every
attack is compared with its honest twin (same seed, same accounts behaving honestly). "Gain" is
COM/week over the twin, summed over the attacker's accounts; an honest reference account earns
about 16.5 COM/week. Real data: the 12-month Hive replay (heuristic personhood).

**Rules compared.** `hive`, `v0.1`, `v0.2` (v0.1 + private ballots, K = 50). For v0.2,
attackers and paid sellers now *edit* their ballot within rules 1–4 of PRIVATE_ALLOCATION.md;
before this, the simulator only ever used the automatic default ballot. Candidate fixes are new
rule names, all off by default: `v0.2-envelope`, `v0.1-covliked`, `v0.1-twoway`,
`v0.1/v0.2-tier1authors`, `v0.2-minsup5` (see `FIX_RULES` in `experiments.py`).

## Summary

| # | Severity | Finding | Headline number |
| --- | --- | --- | --- |
| C1 | Critical | Private ballots don't enforce pair decay per author | Sybil farm +240% (v0.1 +7.8%); break-even 98 COM per sybil per year (v0.1: 3.3) |
| C2 | Critical | Pen-names turn per-author totals into receipts | Buyer reads each seller's private ballot with 100% accuracy; like-buying back to full compliance |
| H1 | High | Pen-names evade pair decay and game the concentration gate | Real data: top-1% owners +95% income; measured top-1% *falls* to 13.1% (passes the gate) |
| H2 | High | Spec-legal ballot edits erase pair decay for everyone | Real data: top-1% 19.2% → 33.4% (Hive: 34.5%) |
| H3 | High | Free Tier 0 alt authors reopen self-voting | +130% at both capitals, never flagged; real data: self-voters +8.2 pool points |
| H4 | High | Stalling the committee turns an epoch public (analytical) | Fallback epoch = v0.1: like-buying +302%, every public like a receipt |
| M1 | Medium | Griefing: likers push an honest community over the ring thresholds | Niche −41% with 15 Tier 1 accounts (gate: < 20%) |
| M2 | Medium | Pair-decay timing: burst every 5 weeks | Ring of 5 real creators +19% (same ring liking steadily: +6%) |
| M3 | Medium | Coverage dodged by flooding posts | Content-free ring never flagged; 5.3× the detected ring's gain |
| M4 | Medium | "Like only my posts" bribes (analytical) | Defection becomes pure burning; reduces receipt-freeness |
| M5 | Medium | Exit gates are measurable in gameable units | Per-account top-1%, synthetic-only false-positive gate, literal farming gate |
| M6 | Medium | Spec gaps where two implementers would disagree | 9 items, see list |
| L1 | Low | Reputation is farmable to the cap with ~6 bought likes/week | Honest max R = 1.13; farmer reaches 1.5 |
| L2 | Low | Engine forgets "first like only" after ~37 days | Re-likes count again (strict xfail test) |
| L3 | Low | Rings too small to be clusters | see L3 |
| L4 | Low | Ring detection must be specified bit-for-bit | igraph = networkx on the synthetic graph; real graph untested |
| I1 | Info | Tried and found nothing new | stake splitting, directed (triangle) rings under v0.1, burst + ballots, post-age abuse |

## After the decisions: v0.3

Yan's decisions (Dec 2026) are bundled as rule `v0.3` (v0.2 + `[engine] v03` in
`configs/default.toml`; SPEC.md §13, PRIVATE_ALLOCATION.md amendments): envelope, persons earn
(decay, caps and self-likes per person), split ring membership, 30-day window kept, δ = 0.6, and
held pay on a committee stall. Measured with `--stage v03` (`results/synthetic/*_v03.csv`, both
capitals, seeds 0–2) and three real-data replays (`v0.3_heuristic`, `rt_v03_fans`,
`rt_v03_pen_top1`). The same package at δ = 0.8 is kept as `*_v03_d08.csv` and `results/hive/*_d08`.

| # | Decision | Status under v0.3 | Measured (δ = 0.6; δ = 0.8 in brackets) |
| --- | --- | --- | --- |
| C1 | Envelope | **Closed** | Sybil ballots +2.4% [+8.7%] (v0.2 +240%); ring ballots +3.7% [+10.8%]; bought allocations = a bought like |
| C2 | Persons earn | **Priced, not closed** | Tier 0 pen-names: decoding a coin flip (48–52%), gain +2.1%. Pen-names that are paid-for persons: sole-liker decoding 97–99%, gain +18.7% [+59.5%], break-even 8.2 [24.0] COM per pen-name per year |
| H1 | Persons earn; gate per person | **Closed** on real data | Top-1% split into 5 pen-names: owners +1.1% [−2.5%] (v0.1: +95.1%) |
| H2 | Envelope | **Reduced, still open** | Real data, everyone edits: top-1% 20.5% [22.3%] (v0.2 33.4%, v0.1 19.1%) |
| H3 | Persons earn | **Closed for free alts; priced for paid ones** | Tier 0 alts +2.0% (was +130%); alts that are persons +113.9% [+132.8%], break-even 21.5 [23.1] COM per alt per year |
| H4 | Hold: retry E+1, rotation and private re-cast E+2, spread over 4 epochs at E+4 | **Closed by design** (analytical) | A stall only delays pay; it can't make an epoch public. Past E+4 it can cost one epoch's authors their pay (griefing, no gain) |
| M1 | Split ring membership (my call) | **Closed** | Niche −41.3% under v0.1 → +11.3% [+25.8%] at 10k; −10.3% → +25.0% [+57.1%] at 200k; sybil farms still flagged |
| M2 | Keep the 30-day window (my call), δ = 0.6 (Yan) | **Reduced** | Burst ring +10.8% [+19.0%]; steady ring +2.8% [+6.1%] |
| L2 | First like only, permanently (SPEC §13.5) | Specified; engine unchanged so Phase 0 reproduces | strict xfail stays |

**Every attack, gain over the honest twin, capital 10,000** (`attacks_v03.csv`, `attacks_v03_d08.csv`;
200,000 shows the same pattern):

| Attack | v0.1 | v0.2 | v0.3, δ = 0.8 | v0.3, δ = 0.6 |
| --- | --- | --- | --- | --- |
| Like-buying, click farm | +302.0% | +303.7% | +303.8% | +291.5% |
| Like-buying, community members | +216.1% | +217.0% | +217.0% | +159.3% |
| Like-buying, pool + warm-up | +200.0% | +200.9% | +200.9% | +123.9% |
| Bought allocations (C1) | +302.0% | +1,589.6% | +303.8% | +291.5% |
| Pen-names, Tier 0 (C2) | +56.9% | +776.3% | +2.2% | +2.1% |
| Pen-names, paid-for persons | +59.9% | +793.5% | +59.5% | +18.7% |
| Alts, Tier 0 (H3) | +130.1% | +130.6% | +2.0% | +2.0% |
| Alts, paid-for persons | +132.3% | +132.8% | +132.8% | +113.9% |
| Sybil farm | +8.0% | +8.0% | +8.0% | +2.4% |
| Sybil farm using ballots (C1) | +7.8% | +240.1% | +8.7% | +2.4% |
| Camouflaged sybil farm | +7.6% | +7.6% | +7.6% | +2.0% |
| Ring of real creators | +6.1% | +6.1% | +6.1% | +2.8% |
| Ring using ballots (C1) | +9.9% | +131.5% | +10.8% | +3.7% |
| Burst ring (M2) | +19.0% | +19.1% | +19.0% | +10.8% |
| Camouflaged ring | +9.5% | +9.5% | +9.5% | +4.0% |
| Content-free ring | +37.7% | +37.7% | +37.7% | +3.5% |
| Flooding content-free ring (M3) | +15.3% | +15.4% | +15.3% | +3.7% |
| Self-voter | +1.3% | +1.3% | +1.3% | +1.3% |
| Spray bot | −27.5% | −27.4% | −27.4% | −27.3% |

**What's left.**
- **Like-buying from real humans** is still +292% against a click farm (expected: v0.2's answer is
  seller defection, which the simulator can't measure; see PRIVATE_ALLOCATION.md).
- **Paid-for persons.** Every remaining pen-name, alt and sybil attack is priced by Tier 1. The
  highest break-even is now paid alts at 21.5 COM per alt per year (sybil voters 1.3, paid
  pen-names 8.2). Yan's decision: Phase 1 must price Tier 1 above that (~22 COM a year).
- **H2** (everyone edits their ballot) still moves real-data top-1% from 16.8% to 20.5%.
- **Gate 1** on real data: top-1% 16.8% under v0.3 (gate 15%, v0.1 19.1%, Hive 34.5%). Still a
  miss, by 1.8 points.

**Side effects.**
- *Persons earn.* 15% of honest synthetic accounts (the Tier 0 authors) lose their pool income, and
  the pool concentrates on fewer authors, so per-like values rise (bought like 0.94 → 1.13 COM
  per like, against the click farm). On real data the persons rule can't bite, because the
  replay's heuristic gives every author Tier ≥ 1 (`hive_replay.py` `assign_tiers`).
- *δ = 0.6.* Synthetic: honest median +24.5% against v0.1 (incl. the Tier 0 effect); 15.10% of honest
  accounts lose more than 10% and 15.07% more than 25% (the Tier 0 authors), so δ adds 0.03 points; the niche community −4.5% (gate: < 20%), top-1% 7.8%.
  Real data, v0.3 at δ = 0.6 against δ = 0.8: median author +22.6%, 8.8% of authors lose more than
  10% and 2.7% more than 25%. The losers are authors with loyal repeat likers, concentrated at
  the top: top 1% of earners median −11.6% (57% lose more than 10%), bottom half median +29.1%.

**Decision 5 (M1), how I chose.** Two-way membership (`v0.1-twoway`) stops griefing but lets
star-shaped sybil farms go unflagged. Split membership (`ring_member_mode = "split"`) tests the
core (members who receive likes from inside) on its own, and still gives pure likers the
multiplier of the full community tested with them counted. Synthetic (`attacks_redteam3.csv`,
capital 10k, δ = 0.8): griefed niche −41.3% under v0.1, +127.7% under two-way, +25.8% under split;
sybil farms flagged every epoch under split as in v0.1 (never under two-way); honest cost none for
both.

**Decision 6 (M2), how I chose.** Exponentially weighted pair-decay counts (half-life 20.8 or 30
days) cut the 5-week burst by 34–42%, and the attacker's best adaptation (8-week period) by ~24%,
but raise nearly every steady attack (sybil farms +9 to +58%, flooding rings +12 to +74%, rings of
real creators +5 to +36%; only the camouflaged ring at the 30-day half-life drops, −1%); on real
data top-1% goes 19.1% → 19.5%. They don't dominate the window, so the window stays. The lever that
cuts bursts *and* steady attacks is δ (`attacks_redteam3_delta.csv`, gain in COM/week, v0.1,
capital 10k), which Yan then set to 0.6:

| Attack | δ = 0.8 | δ = 0.7 | δ = 0.6 |
| --- | --- | --- | --- |
| Ring of real creators | 4.39 | 2.56 | 2.13 |
| Burst ring, every 5 weeks | 13.61 | 10.18 | 8.25 |
| Burst ring, every 8 weeks | 10.64 | 8.04 | 6.60 |
| Flooding content-free ring | 2.68 | 1.01 | 0.70 |
| Camouflaged sybil farm | 1.24 | 0.50 | 0.37 |

## Reproduce everything

```bash
uv run pytest -q                                                    # 100 passed + 1 strict xfail (L2)
uv run python -m commons_sim.experiments --stage redteam --workers 6   # ~50 min: attacks, honest cost, receipts, sweeps
uv run python -m commons_sim.experiments --stage redteam2 --workers 9  # ~15 min: two-way fix, rings of 2-3
uv run python -m commons_sim.experiments --stage redteam3 --workers 8  # ~40 min: decisions 5-6 (split, exp decay, delta)
uv run python -m commons_sim.experiments --stage v03 --workers 6       # ~50 min: v0.3 against every attack
uv run python -m commons_sim.redteam_tables                         # every synthetic table below
uv run python -m commons_sim.redteam_checks rep                     # L1
uv run python -m commons_sim.redteam_checks subsetsum               # C2 (groups of sellers)
# real data (~30-45 min each, 3 in parallel is fine)
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --split top1:5 --tag rt_pen_top1
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --split top1:2 --tag rt_pen_top1_k2
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --split self:3 --tag rt_self_alt3
uv run python -m commons_sim.hive_replay run --rule v0.2 --personhood heuristic --set ballot_fans=true --tag rt_v02_fans
uv run python -m commons_sim.hive_replay run --rule v0.2 --personhood heuristic --set ballot_fans=true ballot_envelope=true --tag rt_v02_fans_envelope
uv run python -m commons_sim.hive_replay splitsum rt_pen_top1       # likewise rt_pen_top1_k2, rt_self_alt3
uv run python -m commons_sim.hive_replay summary ballot_k50 rt_v02_fans rt_v02_fans_envelope
uv run python -m commons_sim.hive_replay griefable                  # M1 on the real graph
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set 'decay_mode="exp"' --tag rt_v01_decayexp
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --tag v0.3_heuristic
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set ballot_fans=true --tag rt_v03_fans
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --split top1:5 --tag rt_v03_pen_top1
uv run python -m commons_sim.hive_replay splitsum rt_v03_pen_top1 --base v0.3_heuristic
```

Results: `results/synthetic/{attacks,honest,receipt,sweep}_redteam.csv`, `*_redteam2.csv`,
`results/hive/rt_*`, `results/hive/griefable.json`. A single strategy, quickly:
`uv run python -m commons_sim.experiments --stage redteam --quick --strategies sybil_ballot --out results/tmp`.

---

## C1. Critical: private ballots don't enforce pair decay per author

**Attack.** Under v0.2 a voter can "move weight between liked authors" (rule 6) as long as the
total stays within D_v (rule 2) and no author gets more than 25% of B_v (rule 3). In v0.1, pair
decay is what limits how much one voter can give one author: a like on an author you liked n
times in the last 30 days counts δ^n. The ballot rules never carry that bound over. So an
attacker who controls the voter (a sybil, a ring member, a seller who complies):

1. likes the target author **once** this week (rule 1 only needs one public like),
2. makes ~20 fresh likes on popular posts by different authors, which fills D_v to the full budget,
3. puts 25% of B_v on the target and drops the rest (or keeps it, for a seller).

Every week, at full strength, with no decay. A ring member with 4 one-way partners
(`ring_ballot`: 9 members, each liking 4 others, so no pair is reciprocal) puts 100% of its
budget on the ring.

**Breaks.** PRIVATE_ALLOCATION.md: "Rules 1–3 make every v0.1 bound an upper bound on the
private ballot, so nothing a voter can do privately pays more than v0.1 already allows." False:
pair decay is a v0.1 bound and rules 1–3 don't include it. The "Nothing else gets weaker" table
in PRIVATE_ALLOCATION.md was produced with default ballots only, so it doesn't apply to an attacker
who edits.

**Measured** (gain over honest twin, mean of seeds 0–2; seed range in `redteam_tables`):

| Attack | Capital | v0.1 | **v0.2 (spec)** | v0.2-envelope (fix) |
| --- | --- | --- | --- | --- |
| `sybil_ballot` (20 Tier 1 sybils + main) | 10,000 | +7.8% (+1.28/wk) | **+240% (+37.7/wk)** | +8.7% (+1.42/wk) |
| | 200,000 | +15.4% (+2.51/wk) | **+558% (+87.7/wk)** | +17.6% (+2.86/wk) |
| `ring_ballot` (9 real creators, 4 one-way partners each) | 10,000 | +9.9% (+13.8/wk) | **+131% (+184/wk)** | +10.8% (+15.1/wk) |
| | 200,000 | +18.4% (+25.7/wk) | **+254% (+354/wk)** | +20.4% (+28.5/wk) |
| `buyer_alloc` (50 paid sellers/week, all comply) | either | +302% (0.94 COM per paid seller) | **+1,590% (4.94 per seller)** | +304% (0.94) |

Sybil break-even rises from 3.3 / 6.5 COM per sybil per year (v0.1) to **98 / 229** (v0.2):
Tier 1 personhood would have to cost ~30× more. Partial compliance doesn't save it: at 25% seller
compliance a bought allocation still pays 1.40 COM per paid seller, more than v0.1's 0.94 at full
compliance (sweep, capital 10,000):

| Seller compliance | v0.2 (spec), COM per paid seller | v0.2-envelope |
| --- | --- | --- |
| 100% | 4.94 | 0.94 |
| 50% | 2.60 | 0.49 |
| 25% | 1.40 | 0.27 |
| 10% | 0.51 | 0.10 |

No ring or sybil cluster in these runs is caught by the cluster rule more than under v0.1 (the
ring's public footprint is one like per partner per week).

**Cost / conditions.** None beyond what the base attack already needs (sybil personhood, a ring
agreement, paid sellers). It needs only one public like per target per week.

**Reproduce.** `--stage redteam`, rows `sybil_ballot`, `ring_ballot`, `buyer_alloc`; sweep rows
`buyer_alloc` × compliance. Engine: `CommonsEngine._apply_ballots`; tests in `tests/test_ballots.py`.

**Fix (measured): the envelope rule** (`ballot_envelope`): b(v, a) ≤ d(v, a), the author's v0.1
default weight. A private ballot can then only lower or drop authors, never raise one. All three
attacks fall back to v0.1 levels (table). **Honest cost: zero for default-ballot users** (the
honest world is identical to v0.2 by construction; `honest_redteam.csv`). What it gives up: a
seller who defects can no longer redirect the bought weight to creators they like; it is just
dropped. That weakens the "defect and support who you like" motive PRIVATE_ALLOCATION.md counts
on, but not the ability to defect.

## C2. Critical: pen-names turn per-author totals into receipts

**Attack** (`buyer_pen`). The tally publishes per-author totals, and pool income is visible on
chain anyway. The buyer creates one author account (pen-name) per hired seller. Tier 0 accounts
are app-sponsored (an attacker's own app pays only the slot fee), can post (with sponsored or tiny
fees, since the free-action allowance is Tier 1+), and nothing in SPEC.md stops them from receiving pool income.
Each pen-name posts junk nobody else likes. The seller likes "their" pen-name's post publicly and is told to
put the cap on it. Then the pen-name's income **is** the seller's ballot entry times public
multipliers. Income > 0 means the seller delivered, 0 means they defected. The buyer pays on
delivery, so compliance goes to 100% and the compliance discount that v0.2 relies on is gone.

**Breaks.** Receipt-freeness, completely, for any buyer willing to use pen-names. MACI's
receipt-freeness assumes the briber can't observe the vote's effect; here the effect is the payout
of an account the briber controls and nobody else supports.

**Measured** (synthetic, 50 sellers, compliance 50%, 8 measured weeks × 3 seeds):

| Rule | Seller-weeks where the seller is the pen's only public liker | Buyer's accuracy there | Naive accuracy over all |
| --- | --- | --- | --- |
| v0.2 | 66% | **100.0%** | 84.3% |
| v0.2-envelope | 66% | 97.8% | 82.9% |
| v0.2-minsup5 | 66% | 51.1% (all pens zeroed) | 49.6% |

The other 34% are weeks where an honest user also liked the pen-name; the buyer sees that like
publicly and can discard that week, or subtract the other liker's default contribution, which is
computable from public data. With pay-on-delivery, the gain at full compliance is +776% (+263
COM/week, 5.25 COM per seller-week) under v0.2, and +57% (0.38 per seller) under v0.2-envelope.
The envelope shrinks what a seller can deliver but doesn't stop the receipt.

**Group variant (measured, `redteam_checks subsetsum`).** A "minimum distinct supporters per
author" rule doesn't help either. Each seller's full-delivery entry min(0.25·B_v, D_v) is
computable from public data (stake, tier, likes). With s sellers on one pen-name, the total
decodes by subset-sum whenever the 2^s sums differ: 99.7% of random groups of 2, **95.5% of groups
of 5**, 89.5% of groups of 8. A buyer who picks sellers with distinct entries does better.

**Cost / conditions.** Pen-names have to earn pool income (SPEC is silent; see M6), and per-author
totals have to be public (they are, by design). One account per seller, reusable every week.

**Reproduce.** `--stage redteam` → `receipt_redteam.csv`; `tests/test_redteam.py::test_buyer_pen_records_truth_and_pen_income_is_a_receipt`;
`python -m commons_sim.redteam_checks subsetsum`.

**Candidate fixes (none clean):**
1. *Pool income only for Tier ≥ 1 authors* (`author_min_tier = 1`). The buyer then pays
   personhood per pen-name. Pen-names are reusable and decode several sellers each, so at the default 100
   COM/year a 5-seller pen-name carries ~5 × 0.94 × 52 ≈ 245 COM/year of v0.1-level deliveries
   (analytical). **Honest cost (measured, synthetic): 15% of honest accounts lose more than 25%
   of their income** (every Tier 0 author loses all pool income). The whitepaper's Tier 0 row
   ("can post, like, and receive tips") may already intend this.
2. *Minimum supporters* (`min_author_supporters = 5`): defeated by subset-sum (above). **Honest
   cost: 24% of honest accounts lose more than 25%, the niche community −45%.** Reject.
3. *Noise on per-author totals* (differential privacy): would have to hide one ballot entry
   (~5–25% of a voter's budget) on every author. Not measured; small authors would get mostly noise.
4. *Accept and state:* receipt-freeness protects only authors with an organic audience the buyer
   doesn't control. Like-buying through pen-names then costs whatever author personhood costs.

## H1. High: pen-names evade pair decay and game the concentration gate

**Attack.** One creator publishes under k accounts. Readers' repeat likes spread over k
authors, so each pair's decay counter n(v, a) grows k times slower. The per-author cap also applies
per account. No collusion, no buying, and the same readers liking the same posts.

**Breaks.** Pair decay (SPEC §3), "the lever" for concentration (RESULTS.md), and exit gate 1,
which counts concentration per *account*.

**Measured on real data** (`--split top1:K`: every post of the v0.1 top-1% authors goes to one of K pen-names,
same 71M likes; the owners' own likes on their pen-names are removed, so self-votes don't count):

| | Base (v0.1) | K = 2 | K = 5 |
| --- | --- | --- | --- |
| Owners (136 top-1% authors), income change | — | **+45%** (median +42%, 100% gain >10%) | **+95%** (median +80%, 99% gain >10%) |
| Owners' share of the pool | 18.7% | 27.2% | 36.5% |
| Top-1% share **per account** (what the gate measures) | 18.7% | 16.9% | **13.1% (passes < 15%)** |
| Top-1% share per real owner | 18.7% | 27.2% | 36.5% |

(Population: accounts with income > 0, so the base is 18.7% rather than the 19.1% in RESULTS.md,
which counts all voted authors.)

So splitting into 5 names nearly **doubles** a top author's income while making the published
statistic look better than the target. The 19.1% → 15% gap could be "closed" by top authors
splitting, while real concentration doubles.

**Cost / conditions.** Free if Tier 0 accounts earn (M6). Readers must keep liking the
pen-names' posts, which they do if clients show the pen-names together or the author cross-promotes.

**Reproduce.** `hive_replay run ... --split top1:5 --tag rt_pen_top1` then `hive_replay splitsum rt_pen_top1`.

**Candidate fixes.** (a) Key pair decay and the per-author cap to the *person* behind an
author account, not the account: pool income only to accounts bound to a personhood identity,
with one decay counter per (voter, person). This makes pen-names cost personhood, and they would
then be sybils by definition. It reproduces the base run by construction. Costs: Tier 0 authors earn
nothing from the pool (synthetic: 15% of honest accounts lose >25%), and the personhood layer
can link pen-names to one person. (b) Measure gate 1 per verified human, not per account. Not
measured beyond the per-owner column above.

## H2. High: spec-legal ballot edits erase pair decay for everyone

**Attack (honest behaviour, not an attack).** The same flaw as C1, used by ordinary fans: open
"your support this week" and push your favourite creators up. Rules 1–4 allow it. Model
(`ballot_fans`): every voter splits D_v over their K most-liked authors in proportion to how many
of their posts they liked, capped at 25% of B_v. That is the like-count split v0.1 would give
without decay.

**Breaks.** The concentration result and decision 1 ("concentration through soft per-like rules;
pair decay δ is the lever"). Under v0.2, δ binds only voters who never touch their ballot.

**Measured on real data** (12 months, v0.2, K = 50):

| | Top 1% | Top 10% | Gini | Largest author |
| --- | --- | --- | --- | --- |
| v0.2, default ballots (`ballot_k50`) | 19.2% | 73.0% | 0.840 | 0.34% |
| **v0.2, every voter edits like a fan** | **33.4%** | 86.5% | 0.905 | 0.63% |
| v0.2-envelope, every voter edits like a fan | 22.5% | 78.2% | 0.864 | 0.38% |
| Hive actual (for scale) | 34.5% | 87.6% | 0.913 | 3.06% |

100% adoption is an upper bound; real adoption would be partial. Synthetic world, same model:
top-1% 8% → 10%, 40% of honest accounts lose more than 10%, the niche community +34%.

With the envelope, fans can only cut. The weight they drop is spread pro rata, which still favours
popular authors (19.2% → 22.5%). Under the envelope a fan can't emphasise a favourite except by
dropping others.

**Reproduce.** `hive_replay run --rule v0.2 --set ballot_fans=true --tag rt_v02_fans`, then
`hive_replay summary ballot_k50 rt_v02_fans rt_v02_fans_envelope`.

**Fix.** Envelope (C1). Optionally: dropped weight is not redistributed to other authors but
stays unallocated (rolled to next epoch), which removes the pro-rata tilt. Not measured.

## H3. High: free Tier 0 alt authors reopen self-voting

**Attack** (`self_alt`). A staked Tier 2 account runs 100 Tier 0 "alt" author accounts
(app-sponsored; the simulation charges nothing for their slots or post fees) that post junk. Every week it likes 20 fresh alt posts, rotating so each alt is
liked once per ~5 weeks. Every like is fresh (n = 0), so its whole budget goes to itself. The
self-like rule (v = a → 0) only compares account ids.

**Breaks.** THREAT_MODEL #1 "Self-voting: Closed". It also bypasses ring detection: each
main→alt pair has 1 like per 30 days, under the 2-like edge threshold, so the alts never enter
the graph (and a star has coverage ≤ 1/(|c|−1) even if they did).

**Measured.** +130% (+37.6 COM/week) at both capitals (the main's budget is capped at σ = 4
either way), seeds 36.2–39.9 COM/week; never flagged. Alts are free today. If they had to be Tier 1,
each alt would earn 19.6 COM a year, so the attack pays only if Tier 1 costs less than that (the
Phase 0 default assumption is 100 COM/year). **Real data** (`--split self:3`: every self-voted post
moves to one of 3 alts of its author): the 3,860 self-voting authors' share of the pool rises from
65.8% to 74.1% (**+8.2 pool points**, +12.5% income; median author −7.7%, 32% gain >10%). This
includes the pen-name effect of H1 on those posts.

**Reproduce.** `--stage redteam` rows `self_alt`; `hive_replay run ... --split self:3 --tag rt_self_alt3`, `splitsum rt_self_alt3`.

**Fix.** Same as H1(a). `author_min_tier = 1` measured: `self_alt` +2.0%. Honest cost 15% of
honest accounts lose >25%.

## H4. High: stalling the committee turns an epoch public (analytical)

**Attack.** PRIVATE_ALLOCATION.md: if no valid tally proof arrives by the deadline, "the epoch is
tallied from the public default ballots". The default ballot is v0.1 on public likes, so in a
fallback epoch **public likes are money again and verifiable**. Liveness fails with 4 of 9 members
offline: bribe 4, or DoS 4 known, bonded, elected nodes for the proving window. The buyer then
contracts sellers "paid per like, settled only for epochs that fall back". In those epochs sellers
can't defect at all: their private ballots are ignored.

**Breaks.** Receipt-freeness, for every epoch the attacker can force into fallback. It also breaks
the claim that "stalling only helps a briber for that one epoch": the attacker can repeat it every
epoch while he can keep 4 members down. The slashing rule punishes DoS victims the same as
colluders.

**Gain.** The full v0.1 like-buying economics in every forced epoch: +302% at 0.94 COM per bought
like (synthetic), 7.2× an average like on real data (LIKE_BUYING.md). Cost: 4 bribes or a 4-node
DoS per epoch, plus slashing the bribed members accept.

**Fixes.** The fallback must not reveal or use public ballots: (a) hold the epoch's pool and pay it
when a later proof arrives, with a hard deadline after which it rolls into the next epoch; (b) make
the post-epoch joint decryption (already the Phase 1 fallback) the only fallback; (c) don't slash
for liveness alone without evidence of fault. Honest cost: delayed pay in rare epochs.

## M1. Medium: griefing, likers push an honest community over the ring thresholds

**Attack** (`grief`). n Tier 1 accounts that only like: every post of the niche community, every
week. They join the community's Louvain cluster, push insularity up (their likes count as
internal) and coverage up (they like every member post). Once both cross the thresholds, the cluster
multiplier (floor 0.2) applies to the members' likes of each other.

**Breaks.** SPEC §5b and gate 3 (niche community loses < 20%).

**Measured** (synthetic niche of 15, capital 10,000 split over the griefers):

| Griefers | Niche income vs twin | Cluster flags (8 epochs) |
| --- | --- | --- |
| 3 / 5 / 10 | +39% / +56% / +93% (their likes help, no flag) | 0 |
| **15** | **−41%** (−10% at capital 200,000: rich griefers' likes offset the penalty) | 8 |
| 25 | −28% | 8 |

There is a threshold: under it the "griefers" are just fans. At it (≈ community size, low-stake
accounts) the community loses 41%. **Real graph** (`hive_replay griefable`, 30-day window ending
week 12, closed-form thresholds, *assuming the griefers land in the cluster*, which I didn't test):
of 15 unflagged clusters, 5 (60 accounts, 0.44% of the pool) need ≤ 10 griefers and 7 (164 accounts,
1.07%) need ≤ 50; the median is ~0.95 griefers per member. Exposure on Hive's graph is small,
because Louvain makes few, large clusters there.

**Cost.** ~1 Tier 1 account per community member, held for a month; no income for the griefer.

**Fix (measured): two-way membership** (`ring_two_way`): an account counts as a cluster member
only if it also *receives* likes from inside the cluster, so pure likers are outsiders.

| Rule (capital 10,000) | 15 griefers: niche vs twin | Flags | Sybil farm gain (flags) | Content-free ring (flags) | Honest world |
| --- | --- | --- | --- | --- | --- |
| v0.1 | −41% | 8 | +1.29/wk, +8.0% (6) | +0.51/wk (8) | ring rules cost honest 0.71%, niche 9.1% |
| v0.1-twoway | **+128%** (griefers become fans) | 0 | +1.56/wk, +9.7% (0) | +0.51/wk (8) | identical |

The fix removes the griefing at no honest cost, but it also stops flagging the sybil farm (sybils
like the main account and receive nothing). Sybil gain rises 21%, so the break-even goes from 3.3 to
4.1 COM per sybil per year. Content-free rings are still caught. Reproduce: `--stage redteam2`.

## M2. Medium: pair-decay timing, burst every 5 weeks

**Attack** (`ring_burst`). Same 5 real creators as the known `ring`. Instead of liking every
partner post as it appears (n grows, each like decays), each member likes **every** partner post
of the last 30 days once every 5 weeks, in the first 5 days of an epoch, so those likes are outside
the decay window at the next burst (window = 30 days before epoch start, period 35 days). Each
burst pushes Σ δ^n toward 1/(1−δ), i.e. toward the 25% per-author cap (post-age decay on the older
posts keeps it a little below). Members are staggered so one bursts each week.

**Breaks.** The SPEC §4 intuition that a voter pushes "at most 25% of one budget to one author per
30-day window" is right, but the steady-state ring reaches only a fraction of it. Bursting reaches
the bound, and the window's hard edge decides when to burst.

**Measured.** +19.0% (+13.6 COM/week) at 10,000 and +29.9% (+21.4) at 200,000, versus +6.1% / +8.5%
for the same ring liking steadily: **3.1× / 3.5× the known gain**. Never flagged. Under Hive rules it
loses (−2% / −14%). Private ballots add nothing on top (+19.1%).

**Cost.** None: a schedule.

**Fix candidates (not measured).** Replace the hard 30-day count with an exponentially weighted
count, n(v, a) = Σ over past likes of 0.5^(age/30 days), so there's no edge to time and old
likes fade smoothly. Or apply the per-author cap over a rolling 30 days instead of per epoch.

## M3. Medium: coverage dodged by flooding posts

**Attack** (`ring_spam_flood`). The known content-free ring, but each member posts 30 junk posts
a week from the free action allowance, and partners like only 3 of each. Coverage = internal
likes / (posts × (|c|−1)) falls to ~0.1, under 0.5, so the cluster is never flagged however
insular it is.

**Measured.** +2.68 COM/week (+15.3%) at 10,000, +4.09 (+23.4%) at 200,000; **never flagged**.
The detected `ring_spam` gains +0.51 / +0.83 (flagged every epoch), so flooding pays **5.3× / 4.9×**.
The junk volume also attracts some organic likes, which lowers insularity.

**Fix tried (measured).** `v0.1-covliked`: coverage over member posts that got at least one internal
like. It flags the cluster in the unit test, but in the full world the 150 junk posts a week draw
enough outside likes that insularity sits just above 0.7, the multiplier stays near 1, and the
gain only drops from +2.68 to +2.58. No honest cost (honest world identical). **Not a fix**: the
two thresholds measure volume, and volume is free for the attacker. A rate limit on free posts
for accounts whose posts receive nothing outside their cluster would be the next thing to try.
`v0.1-twoway` (M1) doesn't change it either (+2.68).

**Reproduce.** `--stage redteam` rows `ring_spam_flood`; unit test
`tests/test_redteam.py::test_coverage_over_liked_posts_catches_a_flooding_ring`.

## M4. Medium: "like only my posts" bribes (analytical)

**Attack.** The buyer demands, publicly checkably, that the seller like **only** the buyer's posts
this week. Then by rule 1 the ballot's support set is {buyer}, D_v is the weight of those likes,
and the seller's only private options are "deliver" or "drop". Dropping doesn't send weight to
anyone the seller likes; it just disappears. With the envelope fix (C1) this is the only buying
mode left, and it makes defection pure burning.

**Breaks/reduces.** Reduces receipt-freeness: the buyer still can't see defection (unless C2), but the
"defect and support creators you like" motive is gone; only conscience remains. The seller gives up
their whole week of likes, which raises the price, and the buyer gets at most v0.1 weight per seller.

**Fix.** None in the ballot; this is the residual after C1 + C2 fixes. A client "your support
this week" screen that explicitly offers "drop" helps defection by inertia.

## M5. Medium: the exit gates are measurable in gameable units

1. **Gate 1 counts accounts.** H1: splitting top authors into 5 pen-names moves the measured top-1%
   from 18.7% to 13.1% while the owners' real share doubles. Measure per verified human, or at least
   report both.
2. **Gate 3 (false positives) is measured only in the synthetic world**, whose generator never
   produces auto-vote communities. The one real false positive (−78%) was then accepted by design.
   The gate as written can't fail on real data. Add a real-data false-positive gate, or state it
   doesn't exist.
3. **Gate 2's literal form** ("earns less than an honest account with the same capital") compares
   against reference accounts with median quality, so an attacker with weaker content looks like a
   loser and passes. The twin comparison in RESULTS.md is the right one; SPEC §10 should make it
   the gate.
4. **Phase 3 gate "under 5% of pool flagged as farming"** gets *better* as attackers learn M3
   (flooding) and C1 (one-like footprints). A falling flagged share can mean better evasion.

## M6. Medium: spec gaps where two implementers would disagree

1. **Can Tier 0 authors receive pool income?** SPEC defines T only for voters; the engine pays
   Tier 0 authors; the whitepaper's Tier 0 row says "(can post, like, and receive tips)". C2, H1, H3
   all depend on this one sentence.
2. **Self-support in a ballot.** Rule 1 allows support for any author "v publicly liked this
   week"; a self-like is a public like. Nothing forbids b(v, v) > 0. (The engine forbids it; a
   literal implementation wouldn't.) Same for co-authors.
3. **Per-author bound in the ballot** (C1): is pair decay part of rule 3 or not?
4. **D_v's definition:** before or after the per-author cap, the reciprocity discount, the
   cluster multiplier, the K cut? The engine uses after the cap, before ring multipliers, before K.
5. **When is S_v measured?** Epoch start, end, minimum, or time-weighted? With instant exit
   (burn penalty) and transfers, one stake could back several accounts within an epoch if it's sampled per like.
6. **Tier changes mid-epoch:** the tier at like time or at epoch end?
7. **How the default ballot is kept.** "Updates it as v likes": if each update is an on-chain
   encrypted message, that's ~1.4M messages a week, not the 220,000 ballot entries the sizing
   assumes (MACI's message-processing cost is per message). Message timing right after each public
   like would also link an anonymous poll key to an account. If the default is instead computed by
   the tally for voters who sent nothing, the circuit must know who sent nothing.
8. **Anonymous poll joining vs rule 1.** The circuit has to bind an unlinked poll key to an
   account's public like set and D_v without revealing which account. Not specified.
9. **Edits and age.** Does editing a post reset `created` (post-age decay)? Is a repost a new
   post? (Plagiarism flags cover copies of others, not self-reposts.)

## L1. Low: reputation is farmable to the cap

R rises by 0.002 per distinct distant confirmer per epoch and drifts back 2.4% a week, so the
steady state is R − 1 = 0.082 × (confirmers per week). **Measured** (`redteam_checks rep`): honest
accounts after 12 weeks have median R 1.000, p99 1.064, max 1.130; the median author gets 1
distant confirmer a week. A farmer needs **6.1 distinct distant confirmers a week** to sit at 1.5.
Buying 6–7 likes a week from random strangers does it, since click-farm sellers are far by construction.
Effect: +50% voting budget, and 1.5× weight in the reputation-weighted jury draw (whitepaper,
moderation), where honest accounts sit near 1.0. Bounded, and only matters combined with other
attacks. **Fix:** count confirmations by weight with pair decay across epochs, or cap reputation
growth per month; draw jurors uniformly from Tier 3.

## L2. Low: the engine forgets "first like only" after ~37 days

SPEC §1: only the first like by v on p counts. The engine checks against a history it prunes after
max(windows) + 7 = 37 days, so a re-like of a post older than that counts again (post-age decay
makes it worth 0.4 or less). Documented by a strict xfail test
(`tests/test_redteam.py::test_a_relike_of_the_same_post_never_counts_again`). Chain implementations
need a permanent (voter, post) set or a Bloom filter. Not exploited further: new posts are worth
more than old re-likes.

## L3. Low: rings too small to be clusters

`ring_min_size` = 3, so a content-free *pair* is never cluster-checked; only the reciprocity
discount applies. Measured (`--stage redteam2`, capital 10,000, content-free rings):

| Ring size | Gain/week (whole ring) | Per member | Flagged epochs (of 8) |
| --- | --- | --- | --- |
| 2 | +0.38 | **+0.19** | 0 |
| 3 | +0.28 | +0.09 | 8 |
| 5 (known) | +0.51 | +0.10 | 8 |

An operator with 10 junk accounts earns about twice as much as 5 pairs as in one or two rings. The
amounts are small, and M3 (flooding) pays more per member (+0.54). **Fix:** treat a reciprocal pair
whose posts receive (almost) nothing from outside like a cluster of size 2, or lower
`ring_min_size` to 2. Not measured.

## L4. Low: ring detection must be specified bit-for-bit (analytical, partly checked)

SPEC §5b says "Louvain (fixed seed)". Louvain's output can depend on node order, tie-breaking,
floating-point summation and library version, and a chain needs every validator to compute the
same multipliers. **Checked:** on a synthetic 30-day graph (1,939 nodes) igraph and networkx gave
identical partitions (NMI 1.000) and igraph reruns are identical, so I have **no evidence** of
disagreement. Not tested on the real Hive graph (networkx is too slow there). The fixed public
seed also means an attacker can compute the exact partition offline, but that is inherent in
"every reduction is explainable from public data". **Fix:** specify the algorithm exactly
(integer weights, node order, iteration limits) with a reference implementation and test vectors.

## I1. Tried, nothing new (Info)

- **Stake splitting.** σ is concave, so splitting helps, but only through extra Tier ≥ 1 accounts; that
  is the sybil farm (break-even already known). Under v0.2 spec ballots it is C1.
- **Reciprocity evasion with one-way (triangle) rings under v0.1.** A tournament of one-way edges
  gives each member half as many partners at full weight. That is the same total as a mutual ring at the 0.5
  discount. `ring_ballot` under v0.1: +9.9% for 9 members vs `ring` +6.1% for 5; nothing beyond size.
  It only matters under v0.2 spec ballots (C1).
- **Burst + private ballots.** `ring_burst` under v0.2: +19.1% vs +19.0%. No interaction.
- **Post-age decay abuse.** Liking old posts only loses weight; reposting is equivalent to new
  junk posts, which the attacks above already use. See M6.9 for edits.

## Private ballots: verdict by question

| Question asked | Verdict |
| --- | --- |
| Aggregate / outcome-based bribes | **Breaks** with pen-names (C2): groups of 1 are exact; groups of up to ~5 decode by subset-sum. Free-rider argument holds only for anonymous large groups. |
| Forcing the default ballot (pay sellers to never open the app) | **Reduces.** Not verifiable directly, but a "bribe client" that hides the ballot screen makes compliance-by-inertia cheap. With C2, unnecessary. |
| Buying accounts outright | **Out of scope** for receipt-freeness (the buyer becomes the voter; same as a sybil), but under spec ballots each bought account delivers 25% of B per pen-name (C1). |
| Committee collusion (6 of 9) | Reads ballots; with the post-epoch decryption fallback, receipts after the fact. Stated in the design. **Breaks** only if 6 collude. |
| Committee stalling (4 of 9) | **Breaks** for forced epochs (H4). |
| Key change / poll joining | Key change holds against key handover. Anonymous joining vs rule 1 is unspecified (M6.8). |
| Side channels: public likes, D_v, K, message timing | D_v and per-author totals are public; with pen-names they are an exact receipt (C2). Message timing leaks if the client posts a message per like (M6.7). K = 50 leaks nothing measurable. |
| "Support only authors liked this week" | It is the leak behind M4: the buyer controls the support set by demanding exclusive likes. Reduces. |

## Decisions needed

Decided by Yan in Dec 2026; outcomes and measurements are under "After the decisions: v0.3" at the top.
Items 1–4 were his calls (all four adopted as proposed), 5–6 were delegated (split membership;
keep the window; Yan then set δ = 0.6).

1. **Envelope rule (C1, H2):** private ballots may lower an author's weight but never raise it
   above the v0.1 default. Measured: closes C1 at zero honest cost; cuts the fan effect on real
   data from 33.4% to 22.5% top-1%. Cost: defection can only drop weight, not redirect it.
2. **Who earns from the pool (C2, H1, H3):** accounts, or persons? If Tier 0 accounts keep
   earning, pen-names give receipts, double top authors' income and reopen self-voting. If only
   personhood-bound authors earn, 15% of honest synthetic accounts lose >25% (all Tier 0
   authors), and pen-names become sybils with a price. Gate 1 should then be measured per person.
3. **Fallback (H4):** replace "public default ballots" with "hold and pay later" (or post-epoch
   decryption only).
4. **Whether v0.2 still makes sense if C2 can't be closed.** With pen-names, like-buying returns to v0.1
   economics at full compliance. Receipt-freeness then protects only authors with an organic
   audience the buyer doesn't control.
5. **Griefing vs sybil detection (M1):** two-way membership stops griefing at no honest cost but
   stops flagging star-shaped sybil farms (break-even 3.3 → 4.1 COM/year). Adopt, or look for a
   rule that keeps both.
6. **Decay counting (M2):** a hard 30-day window can be timed. Consider an exponentially weighted
   count, which needs a measurement run and an honest-loyalty check before adoption.

## What I couldn't test

- **Seller behaviour.** C2 and H4 make the compliance rate irrelevant (the buyer verifies), so I
  didn't model it further. M4 depends on behaviour and stays analytical.
- **The tally circuit, committee, MPC proving, key change and anonymous joining.** These are
  design-level only: H4, M6.7 and M6.8 are arguments, not simulations.
- **Personhood prices** (vouch rings, 90-day aging farms, stamp markets). There's no model of
  what Tier 1/2 cost. Every break-even above is reported per account per year so it can be
  compared with whatever Phase 1 finds. Tier 2 counts 2× Tier 1, so an aged account is worth twice a
  vouched one in every break-even.
- **Griefers landing in the target cluster on the real graph.** `griefable` assumes it and uses
  closed-form thresholds; an injected real-data replay would confirm it.
- **Fixes for M3 and L3.** The coverage-over-liked-posts fix failed (M3); L3 is not measured.
  M2's exponential-decay fix was measured and rejected (see v0.3 section).
- **The honest cost of "persons earn" on real data.** The replay's personhood heuristic makes
  every author Tier ≥ 1, so the rule can't bite there; only the synthetic 15% is measured.
- **Committee hold-and-settle (H4 fix).** Design-level only: the E+1/E+2/E+4 schedule and the
  4-epoch spread are arguments, not simulations.
- **Louvain disagreement on the real graph (L4).**
