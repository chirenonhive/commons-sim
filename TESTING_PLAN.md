# What the simulator can't answer, and how to test it

The Phase 0 simulator replays likes; it can't predict how people respond to the rules. This file
lists every open question from [REDTEAM_1.md](REDTEAM_1.md) and [REDTEAM_2.md](REDTEAM_2.md) that
needs people, markets or real infrastructure. For each one it gives the protocol, the metric, and
the decision the result feeds. Numbers quoted as thresholds come from the simulator; the
experiments measure the behavioral inputs the simulator had to assume.

Phases refer to the whitepaper roadmap (1 devnet, 2 incentivized testnet, 3 mainnet beta).

| # | Question | Blocks | Phase | Section |
| --- | --- | --- | --- | --- |
| 1 | How many paid sellers drop the buyer from their private ballot? | Like-buying (+292%), the case for v0.2 | 2 | [1](#1-seller-defection-under-private-ballots) |
| 2 | What does a Tier 1 / Tier 2 account cost an attacker? | Every priced attack (paid alts, pen-names, sybils) | 1–2 | [2](#2-personhood-prices) |
| 3 | Do creators with loyal audiences stay under δ = 0.6? | δ, gate 1 | 2 | [3](#3-loyal-fans-and-δ) |
| 4 | How many voters edit their ballots, and how? | REDTEAM_1 H2, gate 1 | 2 | [4](#4-ballot-editing-behavior) |
| 5 | Can users drop an author and change keys without help? | Receipt-freeness in practice | 1–2 | [5](#5-client-usability) |
| 6 | Do juries tell farms from tight honest communities? | Gate 14.1.3, ring false positives | 2 | [6](#6-juries) |
| 7 | Can the committee tally, prove and recover within an epoch? | Private ballots at all; the stall schedule | 1 | [7](#7-tally-committee-and-cryptography) |
| 8 | Do coercers exploit the re-cast round? | H4 fix | 2 | [8](#8-re-cast-round-under-coercion) |

General rules for every human experiment: informed consent, testnet tokens with a stated real
value paid by the project (not by participants), no real Hive accounts or names, an ethics review
before recruiting, pre-registered metrics and decision rules (this file), and publication of the
aggregate results whatever they show.

## 1. Seller defection under private ballots

**Question.** Under v0.3, a seller paid to like an author can drop that author from their private
ballot with one tap, and nobody can see it. Like-buying from random humans gains +292% over the
honest twin if every seller delivers (synthetic, v0.3). The defense only works if many sellers
defect: break-even per paid like scales with the delivered share c (PRIVATE_ALLOCATION.md), and at
c ≤ 25% buying real humans on Commons pays no better than buying votes on Hive.

**Why it can't be simulated.** Defection is a choice. It depends on conscience, laziness, how the
client presents the ballot and whether the buyer seems able to check.

**Protocol (Phase 2 testnet, 6 weeks).**
1. Recruit at least 400 participants as ordinary users (post, like, use the client normally).
   Pay a flat participation fee.
2. A separate red team acts as buyers. They post offers on an open "likes for COM" board inside
   the testnet: a fixed price per like on their accounts, paid up front. They use every
   verification trick they can think of (pen-names that are paid-for persons, demands for
   exclusive likes, aggregate bonuses "if my total rises", screenshots of the client).
3. Randomize participants into three client arms:
   - A: the ballot is invisible (likes = support, no ballot screen);
   - B: a weekly "your support this week" screen with one-tap drop;
   - C: B plus one neutral line: "Support is private. Nobody, including people who paid you,
     can see what you keep."
4. The tally publishes per-author totals only, as in production.

**Metrics.** The delivered share c per arm, estimated without seeing any ballot: compare the
buyers' actual income with what full delivery would give (the same likes run through the
default ballots). Also: whether the red team can identify defectors from public data (run their
claimed receipts against the ground truth the testnet operators hold in escrow until the end).

**Sample size.** About 400 seller-weeks per arm estimate c within ±5 points (95%).

**Decision.**
- c ≤ 25% in arm B or C: keep v0.2/v0.3; ship the arm with the lowest c.
- 25% < c ≤ 50%: keep it, but add a second like-buying defense (jury flags on bought
  engagement) before mainnet.
- c > 50%: private ballots don't pay for their complexity; revisit LIKE_BUYING.md options.
- Any red-team receipt that beats chance: a new finding; fix before Phase 3.

## 2. Personhood prices

**Question.** v0.3 holds against paid alts, pen-names and sybil farms only if one Tier 1 account
costs an attacker more than the break-even of the worst priced attack. Red team 1 put that at
~22 COM a year (paid alts); REDTEAM_2 H1 raised it to **~84 COM a year** (paid alts that spend their
whole budget liking each other, never flagged). Sybil voters break even at 1.1–1.5 COM. What do
Tier 1 and Tier 2 actually cost?

**Finding that shapes the test (REDTEAM_2 H3).** The whitepaper's Tier 1 rule (3 vouches
from Tier 2+, who "lose reputation") has no limit on vouches per voucher, and reputation costs
a farm account nothing. As written, three attacker-owned Tier 2 accounts can vouch for any number
of sybils, so the marginal Tier 1 price is about zero. The cost model
(`python -m commons_sim.personhood`) gives the bond per vouch needed to reach 84 COM a year:

| Tier 2 cost / year | Vouches per voucher | Detection 5%/yr | 10%/yr | 25%/yr | 50%/yr |
| --- | --- | --- | --- | --- | --- |
| any | unlimited | 560 | 280 | 112 | 56 |
| 20 COM | 10 | 520 | 260 | 104 | 52 |
| 20 COM | 3 | 427 | 213 | 85 | 43 |
| 50 COM | 3 | 227 | 113 | 45 | 23 |
| 150 COM | 3 | 0 | 0 | 0 | 0 |

**Protocol.**
1. *Market survey (Phase 1, desk research).* Prices of the external stamps Tier 2 accepts
   (Passport-style scores, domains, meetup check-ins) and of aged accounts on existing markets.
   Output: a range for Tier 2 cost per year.
2. *Paid red team (Phase 1 devnet → Phase 2).* A team with a fixed budget tries to produce as
   many Tier 1 and Tier 2 accounts as possible in 90 days, with no limits on tactics short of
   real-world crime. Measure cost per account and how many the juries and heuristics catch
   (the detection rate).
3. *Honest vouching (Phase 2).* How many vouches do honest users give, and how long does a new
   user wait for three? A per-voucher limit k must keep the whitepaper KPI "median time to
   first reward for a new Tier 1 user under 14 days".

**Decision.** Choose the vouch limit k and the vouch bond from the table with the measured Tier 2
cost and detection rate, so a Tier 1 sybil costs more than 84 COM a year and the 14-day onboarding
KPI holds. On a live network the bar is stated pool-relative (SPEC §16.3): 16% of the mean yearly
Creator Pool per active account; rescale the table's COM figures by the network's actual pool per
account. If no (k, bond) satisfies both, lowering Tier 1's reward multiplier is a weak fallback:
0.5 → 0.25 only brings the bar to ~58 COM and makes 2.6% of honest accounts lose more than 10%
(`--stage rt2 --part tiermult`).

## 3. Loyal fans and δ

**Question.** δ = 0.6 moves pay from authors with loyal repeat likers to everyone else. On real
data, 8.8% of authors lose more than 10% against δ = 0.8, and the top 1% of earners lose 11.6% (median).
Do those creators leave, or post less?

**Protocol (Phase 2).** Run the testnet with δ = 0.6 for all; show every creator, privately,
what they would have earned at δ = 0.8. Survey creators at weeks 2 and 8; track posting rate and
retention against the whitepaper KPI (90-day retention of new verified users over 25%).

**Decision.** If retention of the most affected decile is more than 10 points below the rest,
consider δ = 0.7. It keeps most of the cut: in v0.1's δ sweep (REDTEAM_1, decision 6), steady rings,
flooding rings and camouflaged sybil farms fall 42–62% at δ = 0.7 against 51–74% at 0.6, and the
5-week burst 25% against 39%.

## 4. Ballot editing behavior

**Question.** If nobody edits, real-data top-1% is 16.8% (v0.3; 16.85% under v0.4); if everyone
edits like a fan, it is 20.5% (REDTEAM_1 H2). Where between those do real users land?

**Protocol.** Instrument the Phase 2 client (aggregate only): share of voters who open the
ballot, share who change it, and the shape of the change (drop one author, concentrate on
favorites). Feed the measured mix into `hive_replay run --rule v0.3 --set ballot_fans=true` on a
matching share of voters (needs a small extension: a per-voter edit probability).

**Decision.** If the projected per-person top-1% is above 17% (gate 1, SPEC §14.1; population
§16.2), choose between δ (§3) and the per-author cap (REDTEAM_2 step 4) using the real-data sweep.

## 5. Client usability

**Question.** Receipt-freeness depends on two client actions: dropping an author from the ballot,
and changing the ballot key secretly (MACI key change) when someone demands to watch you vote.

**Protocol (Phase 1, moderated usability test, 30 participants).** Tasks: (1) drop one author from
this week's support; (2) a "friend" asks to watch you vote; change your key so that what they
watch doesn't count, without them noticing. Measure task success without help and time.

**Decision.** Ship only when task 1 succeeds for at least 95% and task 2 for at least 80%. Below
that, redesign the flow; receipt-freeness that users can't operate protects nobody.

## 6. Juries

**Question.** Ring detection on real data flags a 259-account auto-vote community (−78% under
v0.1; under v0.3's split membership only its pure likers are discounted). Gate 14.1.3 needs labels:
which flagged clusters are farms?

**Protocol (Phase 2).** Build a case set: known farms from the attack battery injected into the
testnet, real honest tight communities, and borderline cases. Draw juries by the whitepaper's
rules (7 Tier 3 jurors, 2-hop exclusion). Measure false positives, false negatives, time to
ruling. Add a red team that tries to bribe jurors in a sample of cases.

**Decision.** Gate 14.1.3 becomes: flagged clusters a jury clears hold under 1% of the pool. A jury
false-positive rate above 10% means the cluster rule needs a stricter threshold before Phase 3.

## 7. Tally committee and cryptography

Not a human experiment, but outside this repository: Phase 1 engineering benchmarks.

1. **Tally circuit:** ~220,000 ballot entries a week (K = 50) plus the default-weight table
   (SPEC §14.4). Target: proof done within 24 hours of epoch close on commodity hardware.
2. **Collaborative proving** across the 9 members without reconstructing the key. If it can't
   meet the target, fall back to post-epoch joint decryption (PRIVATE_ALLOCATION.md).
3. **Stall recovery** (SPEC §13.7): with 4 members cut off, run the E+1 retry and the E+2
   emergency rotation (new key generation plus re-cast of the held epoch) over a WAN with
   realistic latency. Target: both inside one epoch each. Inject failures: a member that
   withholds shares after rotation must be identified.
4. **Audit** of the circuit and the key-change logic before Phase 3.

## 8. Re-cast round under coercion

**Question.** The E+2 re-cast is a new private round for a past epoch. Its receipt-freeness is
the same as a normal round's on paper; does a coercer gain anything from knowing a re-cast is
coming (for example, watching voters re-cast)?

**Protocol.** In the Phase 2 experiment of §1, trigger one deliberate stall (announced to the
operators only) and run the re-cast. The red team is told a re-cast is happening and tries to
obtain receipts during it.

**Decision.** Any receipt that beats chance is a finding to fix before Phase 3.
