# Commons threat model — reward layer, Phase 0

Scope: attacks on the Creator Pool as specified in [SPEC.md](SPEC.md) v0.1. Consensus,
bridges, storage and key management are out of scope for Phase 0 and are listed at the
end only as pointers.

Numbers come from the synthetic experiments in [RESULTS.md](RESULTS.md) (capital 10,000 COM
unless stated, mean of 3 seeds; "gain" means income above what the same accounts earn
behaving honestly). An attack **succeeds** if its gain exceeds its costs.

## Assets and assumptions

- **Asset:** the weekly Creator Pool, which should follow what distinct real readers like.
- **Assumption A1 (personhood):** a Tier 1+ account costs an attacker something per year
  (three vouchers who lose reputation, or a bonded deposit at Tier 3). Phase 0 cannot
  measure this cost; it reports the break-even cost instead.
- **Assumption A2 (juries):** flagged clusters can be escalated to a jury that holds and
  can cancel rewards. Not simulated; where a defense depends on it, the table says so.
- **Assumption A3:** likes are free and earn the liker nothing. This is the core design
  choice and the root of the remaining attacks: any like weight an attacker can redirect
  to themselves is pure gain, because the honest alternative pays the liker nothing.

## Attacks on the reward layer

| # | Attack | Main defenses (SPEC §) | Measured (v0.1) | Status |
| --- | --- | --- | --- | --- |
| 1 | **Self-voting** (whale likes own posts/comments) | Self-likes weigh 0 (§3) | +1% (free-rider effect of not liking others); Hive +28% at 10k, +274% at 200k | **Closed** |
| 2 | **Stake-weighted capture** (whales decide payouts) | σ(S) capped at 4× a stakeless human (§2) | Hive replay: top 1% of authors 19.1% (Hive 34.5%), largest author 0.29% (Hive 3.1%); stake cap 2× vs 8× changes the top 1% by 0.1 point | **Closed** |
| 3 | **Voting ring of real creators** (5 members who also get organic likes, like all of each other's posts) | Ceiling normalization (§4), pair decay, reciprocity discount (§5a) | +6% / +9% (Hive +15% / +92%, whitepaper +49% / +198%) | **Reduced, not closed.** Organic likes keep the ring's insularity under 0.7, so the cluster rule (§5b) does not fire; pair decay is the binding defense (δ = 0.6 → +2.5%) |
| 3b | **Content-free farming ring** (members post junk only the ring likes) | Cluster insularity + coverage (§5b), floor 0.2 | Flagged every epoch (insularity 0.97, coverage 1.0); ring detection removes 88% of the gain: +0.5 COM/week for the whole ring vs +4.3 without detection | **Closed in practice** (residual ≈ 0.1 COM per member per week); juries (A2) can cancel the rest |
| 4 | **Camouflaged ring** (likes 40% of member posts, adds outside likes) | Pair decay, reciprocity (§5a) | +10% / +15% (Hive +10% / +60%) | **Open (small).** A stronger reciprocity discount (0.75) cuts it to +7% but raises the honest niche community's loss from 11% to 17% |
| 5 | **Sybil farm** (20 Tier 1 accounts like one main account) | T = 0.5 at Tier 1, ceiling normalization, pair decay, cluster rule | +8% / +16% before sybil costs; break-even ≈ 3–7 COM per sybil per year | **Closed if** a Tier 1 account costs more than ~7 COM/year (≈1% of an average user's yearly pool income). Whitepaper break-even: 89–395 COM |
| 6 | **Camouflaged sybil farm** (sybils also like popular posts) | Same as 5 | +8% / +15% before costs; break-even ≈ 3–6 COM | Same as 5 |
| 7 | **Stake splitting** (one holder spreads stake over k accounts) | Personhood: each account needs Tier ≥ 1 | Covered by 5 (sybil stake = capital / 20) | Same as 5 |
| 8 | **Discovery spraying** (bot likes every new post first) | v0.1 removes monetary discovery (§7) | −28% (no discovery income). With 5% discovery: +1,355% (proportional), +1,488% (excess), +4,597% (whitepaper) | **Closed by removal.** Any "liked first" reward pays bots |
| 9 | **Like buying from real humans** (50 likes/week from random honest sellers) | Pair decay and per-author cap force many distinct sellers | +302%; income per bought like 0.94 COM (Hive: 0.29) | **Open in v0.1.** v0.2 proposal: private receipt-free ballots make delivery unverifiable (PRIVATE_ALLOCATION.md); graph-based fixes were tried and rejected (LIKE_BUYING.md) |
| 10 | **Reputation pumping** (sybils confirm a main account to raise R) | Confirmers need degree ≥ 5 and distance ≥ 3; each confirmer becomes adjacent after one like; R capped at 1.5 and drifts back | Not separately measured; R only scales the voter's own budget | Low impact |
| 11 | **Long-con history** (build a quiet 30+ day history, then attack) | 30-day windows forget | Not measured | **Open.** Windows are a parameter; juries are the backstop |
| 12 | **Hub abuse** (curation trails / mass likers make everyone "near") | Hub rule (§6) | Affects only discovery and reputation | Closed for v0.1 (no discovery payouts) |

## Attacks on the defenses themselves

| # | Attack | Defense | Status |
| --- | --- | --- | --- |
| 13 | **False positives**: honest tight communities penalized as rings | Coverage condition, floor 0.2, appeal to jury | Synthetic: no honest cluster was ever flagged; the reciprocity discount alone costs honest accounts 0.7% of income on average and the honest niche community 9–11% (gate: < 5% and < 20%). **Real Hive data:** a 259-account skateboarding community that auto-likes nearly every member post loses 78% of its income; a cluster of 126–212 accounts is flagged in all 52 weeks. **Accepted by design**: a declared-trail exemption was rejected because undeclared scripts behave identically |
| 14 | **Griefing by flags** (mass-flag a creator to freeze rewards) | Flag bond, lost if rejected; rewards are held, not removed | Design only; not simulated |
| 15 | **Jury capture** (coordinated jurors rule for friends) | Random Tier 3 draw excluding 2-hop neighbors, appeal panel, outlier tracking | Design only. Ring detection (§5) can also be run on juror votes |
| 16 | **Vouch rings** (Tier 2 accounts vouch for each other's sybils) | Vouchers lose reputation when a vouchee is proven sybil; cap on weight per vouch cluster | Design only. The break-even cost in #5 says how expensive a vouch must be |
| 17 | **Parameter capture** (governance raises `stake_cap` or `delta`) | Both chambers must approve reward-parameter changes | Sweep: `delta` = 1.0 (no pair decay) raises the camouflaged sybil farm to +130% and the ring to +60%; `delta` = 0.6 lowers them to +2%. δ is the parameter to guard |

## Red team 1 and v0.3

[REDTEAM_1.md](REDTEAM_1.md) attacked v0.1 and the v0.2 private ballots; the adopted fixes are
rule `v0.3` (SPEC.md §13, δ = 0.6). Status changes against the tables above, synthetic capital
10,000:

| # | Attack | v0.3 status |
| --- | --- | --- |
| 1 | Self-voting through Tier 0 alt accounts (+130% under v0.1/v0.2) | **Closed** (+2.0%): only persons earn, self-likes are keyed to the person. Alts that are paid-for persons: +114%, break-even 21.5 COM per alt per year, so this is #5 with a price |
| 3, 3b, 4 | Rings | **Reduced** by δ = 0.6: real creators +2.8% (was +6%), camouflaged +4.0% (+10%), content-free +3.5% (+38%) |
| 5–7 | Sybil farms | **Closed if** Tier 1 costs more than 1.1–1.5 COM per sybil per year at either capital (+2.4% gain at 10k, was +8%; v0.1: 3–7 COM) |
| 9 | Like-buying from real humans | **Open**, unchanged in kind: +292% against a click farm, +159% from community members; v0.2's answer is seller defection, which can't be simulated |
| 9 | Like-buying, verified through Tier 0 pen-names | **Closed** for unbound pen-names (receipt decoding a coin flip). Pen-names that are paid-for persons give 97–99% decoding and break even at 8.2 COM a year |
| 9 | Private-ballot abuse (cap every liked author, buy allocations) | **Closed** by the envelope: sybil ballots +2.4% (v0.2 draft: +240%) |
| 11 | Long-con / timed bursts against the 30-day window | **Reduced.** Burst every 5 weeks +10.8% (+19% at δ = 0.8). Exponential decay was tried and rejected |
| 13 | False positives: outsiders' likes push an honest community over the thresholds (griefing) | **Closed** by split membership: niche −41% → +11%, sybil farms still flagged, no honest cost |
| — | Committee stall forcing a public v0.1 tally | **Closed by design**: pay is held, never tallied from public ballots; retry, then emergency rotation and private re-cast, then the pool is spread over 4 epochs at E+4. Residual: a permanent stall plus a failed rotation costs one epoch's authors their pay (griefing, no gain) |

New assumption **A4 (persons):** v0.3's defenses against pen-names, alts, sybils and receipts all
reduce to the price of Tier 1. Decided bar (v0.4, SPEC §15.3): more than ~84 COM per account per
year, set by paid alts that like each other (red team 2; it was ~22 after red team 1 and ~7 for
sybil farms under v0.1). The whitepaper's Tier 1 (no vouch limit) costs about nothing at the
margin, so Phase 1 needs a vouch limit and bond. See below.

Honest cost of v0.3 (δ = 0.6): Tier 0 authors earn no pool income (15% of honest synthetic
accounts); niche community −4.5% against v0.1; on real data top-1% 16.8% (gate 17% since v0.4), and 8.8% of
authors lose more than 10% against δ = 0.8, mostly top earners with loyal repeat likers.

## Red team 2 (attacks on v0.3) and v0.4

Details: [REDTEAM_2.md](REDTEAM_2.md). Synthetic gain over the honest twin at 10,000 COM unless noted.

| Attack | v0.3 status |
| --- | --- |
| Sparse ring of paid persons (each alt likes a few other alts, no reciprocal pairs) | **Open, priced**: never flagged; break-even 84 COM per alt per year. Detection fixes tried (insularity-only, supporter ratio) fail or hit honest communities |
| Ring hidden inside a real community (one-way likes into it) | **Reduced** by the reciprocal ring pass adopted in **v0.4**: 13.0 → 2.9 COM/week, honest community untouched |
| Tier 1 with unlimited vouches per voucher | **Open (analytical)**: marginal price about zero; Phase 1 needs a vouch limit and bond (TESTING_PLAN.md §2) |
| Pen-names each voting with the person's budget | **Closed** in v0.4 (one voting budget per person, §14 item 3) |
| Seed-dependent flagging of small clusters | **Closed**: deterministic algorithm specified (SPEC §5c), implemented and shipped with test vectors; rule v0.4 runs on it (§16.6) |
| Stake hopped between accounts within an epoch | **Closed in spec** (§14 item 2, minimum stake over the epoch) |
| Sybils that post and are liked by the main account | **Priced**: +3.1%, 11.9–12.2 COM per sybil per year |
| Concentration gate | **Restated** in v0.4 as under 17% and under half of Hive's (15% wasn't reachable; δ = 0.5 gives 16.3%, the per-author cap doesn't bind). v0.4: 16.85% per account |

## Phase 0 close-out (SPEC §16)

Phase 0 closed with gate 2 accepted under named exceptions (Yan, after
[PHASE0_REVIEW.md](PHASE0_REVIEW.md)). Gain over the honest twin, synthetic:

| Attack | 10,000 COM (v0.4) | 200,000 COM (v0.4) | Status |
| --- | --- | --- | --- |
| Like-buying from real humans | +124% to +292% | same | **Open, carried**: seller defection is tested in Phase 2 (TESTING_PLAN.md §1) |
| Burst ring (every 5 / 8 / 12 weeks) | +10.8% / +8.6% / +7.6% | +16.3% / +12.8% / +11.0% | **Open, carried**: attack battery on every release, Phase 2 contest |
| Camouflaged ring | +4.0% | +5.7% | **Open at 200k, carried** (5.2 COM a week for five accounts) |
| Ballot ring (one-way tournament) | +3.7% | +6.5% | **Open at 200k, carried** (11.4 COM a week for nine accounts) |

Gate 1 is measured over every author who received a vote, earning or not (SPEC §16.2); the
pen-name split test on that population puts owners at 17.05% (+0.20 points), so the margin
under 17% is thin. The Tier 1 bar is carried into Phase 1 as 16% of the mean yearly pool per
account (SPEC §16.3).

## What would change the verdict

Current as of v0.4 (the v0.1-era version of this list is in git history).

- **Tier 1 cheaper than the bar.** If a Tier 1 account costs an attacker less than ~84 COM a
  year in the synthetic world's units (16% of the mean yearly pool per account, SPEC §16.3),
  paid alts that like each other (REDTEAM_2 H1) become profitable, and below 8–22 COM so do
  paid pen-names and paid alts liked by their owner. Phase 1 must ship a vouch limit and a bond
  per vouch (TESTING_PLAN.md §2).
- **Sellers who deliver.** Like-buying from real humans (+292%) is answered only by sellers
  defecting in their private ballots. If more than half deliver (TESTING_PLAN.md §1), private
  ballots don't pay for their complexity and the like-buying options in LIKE_BUYING.md come back.
- **The tally can't be proven at weekly scale.** If collaborative proving fails the Phase 1 spike,
  the fallback is post-epoch joint decryption: any 6 committee members can read the ballots
  after the epoch closes, so receipt-freeness then also depends on the committee not selling them.
- **Clustering that differs between implementations.** The deterministic algorithm (SPEC §5c)
  and its test vectors exist; the risk is now an implementation that doesn't run them. Phase 1's
  x/rewards must pass `vectors/clustering/` exactly.
- **Per-person concentration above 17%.** The per-account figure has a 0.15-point margin; if real
  persons hold more than one author account more often than the replay assumes, δ = 0.5 is the
  measured fallback.
- Discovery rewards stay dropped for good: bots will always beat human curators on speed.

## Out of scope for Phase 0 (pointers)

- Consensus and validator collusion: CometBFT assumptions, per-operator caps (whitepaper,
  Governance).
- Key theft and recovery abuse: passkeys, session keys, 72-hour guardian delay (whitepaper,
  Identity).
- Storage takedown abuse and censorship by storage nodes (whitepaper, Content storage).
- Bridge and IBC risk (Phase 4).
