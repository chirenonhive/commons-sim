# Commons v0.2 proposal: private, receipt-free allocation

Dec 2026. Status: **chosen direction** (Yan, after LIKE_BUYING.md). This document specifies
the design, what the simulator can and cannot measure about it, and what Phase 1 has to
prove. It extends SPEC.md v0.1; every v0.1 rule stays.

**Decided (Yan, Dec 2026):** a threshold tally committee rather than a single coordinator;
default ballots filled automatically from likes; ballot size K = 50.

**Amended after red team 1 (Yan, Dec 2026, [REDTEAM_1.md](REDTEAM_1.md)); these are rule `v0.3`:**
1. **Envelope.** A private ballot may lower or drop an author, never raise one: b(v, a) ≤ the
   author's v0.1 default weight d(v, a). As first written, rules 1–3 let a voter put the 25% cap on
   any liked author every week with no pair decay: sybil farms +240% instead of +8%, bought
   allocations 5× a bought like, top-1% 33% on real data if everyone edits (REDTEAM_1 C1, H2).
2. **Persons, not accounts, earn.** Pool income goes only to author accounts bound to a verified
   person (Tier ≥ 1); pair decay, the per-author cap and the self-like rule are keyed to the person.
   Pen-names otherwise turn per-author totals into receipts (C2), double top authors' income (H1)
   and reopen self-voting (H3).
3. **Fallback = hold and settle later**, not public ballots (see Tally committee below; H4).
4. **v0.2 stays** even though receipts can't be closed completely: with the amendments a buyer
   who wants per-seller receipts has to pay a personhood per pen-name, and like-buying through
   receipts is capped at v0.1's per-like value.

## Why

Any like that a buyer can see counted can be bought. Graph rules can't tell a paid like from
a sincere one (LIKE_BUYING.md). The known general defense against vote buying is to make
votes unprovable, as MACI (Minimal Anti-Collusion Infrastructure) does for private on-chain
voting: if a seller can always secretly change what their vote does, a buyer can never
check delivery, and paying for votes stops being a reliable investment.

## Design

### Two layers

| | Public layer (as today) | Private layer (new) |
| --- | --- | --- |
| What | Likes, follows, comments | One weekly ballot per Tier ≥ 1 human |
| Who sees it | Everyone | Encrypted; no single party can decrypt (threshold committee) |
| Moves money? | **No**, not on its own | Yes: the Creator Pool is split by ballot totals |
| Used for | Feeds, notifications, the like graph that v0.1's rules read | Each voter's actual split of their weekly budget |

This is what the whitepaper's opening sentence already says: likes "carry no payout weight
on their own".

### The ballot

For epoch e, voter v's ballot assigns weights `b(v, a)` to authors.

1. **Support:** `b(v, a) > 0` only for authors v publicly liked during e. The liked set is
   public, so the circuit checks this.
2. **Total:** `Σ_a b(v, a) ≤ D_v`, where `D_v` is the total weight v's likes would give
   under v0.1 (budget, ceiling normalization, pair decay, post-age decay). `D_v` is computed
   from public data.
3. **Per author:** `b(v, a) ≤ min(per_author_cap · B_v, d(v, a))`, where d(v, a) is the weight v0.1
   would give a from v's likes (the envelope, amendment 1). Without the d(v, a) term this rule
   doesn't carry pair decay over.
4. **Size:** at most `K` = 50 authors per ballot (`ballot_max_authors`, see Sizing).
5. **Default (automatic):** a voter who sends no ballot message gets v0.1's weights for their
   likes (top K). The tally computes these defaults from public likes, stakes and tiers (SPEC
   §14.4); the client sends a message only when the voter edits the ballot, never once per like.
   No weekly confirmation is needed; an honest voter who never opens the ballot gets exactly
   v0.1's outcome. A weekly confirmation would push more paid sellers to defect, but it would
   also cut honest participation, and the design shouldn't depend on chores.
6. **Changes:** the voter can lower or drop any liked author at any time until the epoch closes.
   The last valid message counts. (Amended: originally "move weight between liked authors".)

Rules 1–3 make every v0.1 bound an upper bound on the private ballot, so nothing a voter
can do privately pays more than v0.1 already allows. (This sentence was false for the first
draft of rule 3; with the envelope it holds.) A paid seller can like the buyer publicly (that's
what the buyer sees and pays for), then drop that author privately. The buyer cannot tell, unless
he controls the author's whole supporter set (REDTEAM_1 C2, closed only as far as amendment 2
makes such authors cost a personhood each).

### Receipt-freeness (from MACI)

- Ballot messages are encrypted to the committee's joint public key and published on chain.
- **Key change:** a voter can rotate their ballot key in a message the briber can't tell
  apart from a normal one. Messages signed with the old key after a secret rotation are
  ignored, so even a seller who hands over their key, or votes in front of the buyer,
  can't prove anything.
- **Joining is not anonymous** (SPEC §14.5, normative, §16.4). A voter's first ballot key is
  registered by a message signed with the account key, so the circuit knows which public likes
  and default weights belong to the key. Receipt-freeness comes from secret key changes, not
  from hiding who joined. A committee in which 6 of 9 members collude can link ballots to
  accounts. (An earlier draft proposed MACI v2's anonymous poll joining; it is not used, because
  the envelope and support checks need the link between a key and its public likes.)

### Tally committee

MACI's single coordinator can read every ballot; a briber who bribes the coordinator learns
who delivered. Commons replaces it with a **threshold committee**:

- **Members:** n = 9, each bonded, elected jointly by both governance chambers, at most one
  per operator, rotated every quarter with staggered terms.
- **Key:** a joint decryption key from distributed key generation; any t = 6 members can
  decrypt, no 5 can.
- **Privacy** fails only if 6 of 9 members collude (and even then only for the epochs they
  share). **Liveness** fails if 4 or more are offline; pay is then held, never tallied publicly (amendment 3).
- **Proof:** the tally proof must be produced without any member reconstructing the full
  key, i.e. collaboratively (MPC) across members. This is the hardest engineering item in
  the design; collaborative zk-SNARK proving is research-grade. If the Phase 1 spike shows it
  can't run at weekly scale, the fallback is a committee that decrypts jointly only after
  the epoch closes (ballots readable by t members after the fact, never live) — weaker,
  stated openly, and still better than one coordinator.

### Tally

- The committee decrypts messages, keeps each voter's last valid ballot, and applies:
  - the public cluster multipliers. Ring detection (§5) runs on the **public** like graph;
    the partition and multipliers are public inputs anyone can recompute, and the circuit
    applies them to ballot entries.
  - the reciprocity discount (§5a), also from public likes.
- It publishes per-author totals with a zk-SNARK proof that they follow from the published
  messages and rules. The chain verifies the proof before paying.
- **What the committee can't do:** change, add or drop ballots (the proof would fail), or
  read ballots with fewer than 6 colluding members.
- **What it can do:** stall. **Amended (H4, decided Dec 2026):** if no valid proof arrives by the
  deadline, the epoch's pool is **held**, never tallied from public default ballots. The first
  draft's public fallback let anyone who could keep 4 of 9 members offline (bribe or DoS) turn an
  epoch back into v0.1, where bought public likes count and can be verified. Waiting alone can't
  fix a permanent stall: the ballots are encrypted to the committee's joint key, and if 4 members
  are gone for good nobody can ever decrypt them. So a held epoch goes through a fixed schedule
  (E = the held epoch, one step per epoch):
  1. **E+1, retry.** The same committee may still post the proof. Covers outages and DoS.
  2. **E+2, emergency rotation and re-cast.** Absent members are replaced, the new committee runs
     a fresh key generation, and E is re-cast under the new key. The re-cast is a normal private
     round for E: the same support sets and envelopes (computed from E's public likes and stakes,
     which are on chain), key changes allowed, the last valid message counts. Clients re-send the
     ballot they stored for E; voters who send nothing get their default weights d(v, a) for E,
     exactly as in a normal epoch (SPEC §14.4). Receipt-freeness is the same as in any other round.
  3. **E+4, hard limit.** If E still has no valid proof, its pool is spread evenly over the next
     4 epochs (+25% each). Spreading it out, rather than adding it all to one epoch, limits what an
     attacker who can predict the date gains by shifting like-buying or ring activity into the
     boosted window: each shifted like earns +25% instead of +100%. E's authors
     lose that week's pool income; with steps 1–2 this should need a failed rotation on top of a
     permanent stall.

  Members are slashed only on evidence of fault, not for being offline alone (a DoS victim looks
  the same). A member who withholds a share for E after a rotation has been triggered is
  removed. Honest cost: pay delayed by 1–2 epochs in rare cases, and lost only past the hard
  limit. A held epoch is not counted for pair decay or ring detection differently from any other:
  those use public likes, which don't depend on the tally. (Analytical; not simulated.)

### Why it still needs v0.1's defenses

MACI stops buying other people's votes. It does nothing against one person controlling many
accounts, because the briber is then the voter. Personhood tiers, pair decay, per-author
caps and ring detection all still apply, and stay computable because they read public likes
(rules 1–3). A ring operator who allocates privately must still like publicly, so the ring
shows up in the public graph.

## Sizing (real Hive data, 12 months)

| Per week | Value |
| --- | --- |
| Tier ≥ 1 voters (heuristic) | ~4,400 |
| Authors receiving likes from them | 2,500–3,300 |
| Voter → author pairs | ~310,000 |
| Authors per voter: median / 99th percentile / max | 33 / ~500 / ~1,400 |

Stock MACI production circuits (trusted-setup parameters `14-5-9-3-2`) allow 125 vote options
per poll; a global vote option per author would need ~3,000. Because rule 1 limits each
ballot to the voter's own liked authors, a ballot only needs `K` slots indexed into their
public liked list. The tally then sums `voters × K` entries into per-author totals:
220,000 entries a week at K = 50, 88,000 at K = 20. That fits a custom tally circuit with
batching. The stock MACI tally, which keeps a full vote-option tree per ballot, does not
fit. **A Phase 1 spike must build and benchmark this circuit before x/rewards is frozen.**

### Cost of the ballot cap K

Real Hive replay, v0.1 rules, each voter's support limited to their top K authors per week:

| | Top 1% | Top 10% | Gini | Authors losing >10% vs v0.1 | >25% | Gaining >10% |
| --- | --- | --- | --- | --- | --- | --- |
| v0.1 (no cap) | 19.1% | 74.0% | 0.845 | — | — | — |
| K = 50 | 19.2% | 73.0% | 0.840 | 19% | 12% | 57% |
| K = 20 | 19.0% | 72.1% | 0.836 | 32% | 24% | 53% |

The cap doesn't change concentration; it moves money from authors who live off
mass-likers (voters backing hundreds of authors a week, mostly curation trails and bots)
toward authors backed by focused readers. **K = 50 (decided):** under the median voter's 33
it changes nothing; above it, it only trims mass-likers. K = 20 was rejected because it
hits a third of authors.

## Simulation (synthetic world)

Rule `v0.2` = v0.1 plus private ballots capped at K = 50 authors. Three seeds, 12 epochs.
Synthetic users rarely back more than 50 authors a week, so the cap itself changes almost
nothing here; the real-data table above shows what it does to mass-likers.

**Nothing else gets weaker.** Gain over honest behavior at capital 10,000, every attacker
fully compliant:

| Attack | v0.1 | v0.2 |
| --- | --- | --- |
| Self-voter | +1.3% | +1.3% |
| Ring of real creators | +6.1% | +6.1% |
| Camouflaged ring | +9.5% | +9.5% |
| Content-free ring | +37.7% | +37.7% |
| Sybil farm (before sybil cost) | +8.0% | +8.0% |
| Spray bot | −27.5% | −27.4% |

Sybil break-even stays at 3–7 COM per account per year. Honest cost: 0.06% of honest
accounts lose more than 10%, none lose more than 25%, the niche community +0.5%, top-1%
share 8.0% either way.

**Correction (red team 1).** This table only covered attackers that don't use the ballot.
Attackers that do use it broke the first draft of rule 3, and pen-names broke it from outside.
Gain over the honest twin, capital 10,000, 3 seeds (`--stage v03`, `results/synthetic/attacks_v03.csv`;
the δ = 0.8 column is `attacks_v03_d08.csv`):

| Attack (REDTEAM_1) | v0.1 | v0.2 as first drafted | v0.3 at δ = 0.8 | v0.3 |
| --- | --- | --- | --- | --- |
| Sybil farm putting the cap on its main (C1) | +7.8% | +240.1% | +8.7% | +2.4% |
| Ring putting the cap on each other (C1) | +9.9% | +131.5% | +10.8% | +3.7% |
| Like-buyer who buys allocations, 100% delivery (C1) | +302.0% | +1,589.6% | +303.8% | +291.5% |
| Like-buyer with 50 Tier 0 pen-names (C2, H1) | +56.9% | +776.3% | +2.2% | +2.1% |
| ... same, buyer pays a personhood per pen-name | +59.9% | +793.5% | +59.5% | +18.7% |
| 100 Tier 0 alts liked by the owner (H3) | +130.1% | +130.6% | +2.0% | +2.0% |
| ... same, alts are paid-for persons | +132.3% | +132.8% | +132.8% | +113.9% |
| Grief: niche community's income (M1) | −41.3% | −41.3% | +25.8% | +11.3% |

Under v0.3 (δ = 0.6) the attacks in the first table fall: self-voter +1.3%, ring +2.8%,
camouflaged ring +4.0%, content-free ring +3.5%, sybil farm +2.4%, spray −27.3%. Sybil
break-even drops to 1.3 COM per sybil per year. Honest cost against v0.1 (synthetic): the 15% of
honest accounts that are Tier 0 lose their pool income; δ = 0.6 adds 0.03 points of honest
accounts losing more than 10%; median +24.5%, niche −4.5%, top-1% 7.8%. On real data (the
replay's personhood heuristic gives every author Tier ≥ 1, so the persons rule can't bite there)
top-1% is 16.8%; against v0.3 at δ = 0.8, 8.8% of authors lose more than 10%, mostly top earners
with loyal repeat likers (top 1%: median −11.6%). Details: REDTEAM_1.md, "After the decisions".

**Receipts under v0.3** (`receipt_v03.csv`, 50% compliance). With Tier 0 pen-names, decoding is a
coin flip (48–52%), because unbound pen-names earn nothing. If the buyer pays a personhood for
each pen-name, sole-liker decoding is back at 97–99%, and the buyer breaks even at 8.2 COM
per pen-name per year (24 at δ = 0.8). Receipt-freeness therefore holds only as far as
personhood is priced above that. The binding Tier 1 price after red team 1 was set by alts that are
paid-for persons: 21.5 COM per alt per year. Red team 2 raised it to ~84 COM (paid alts that like
each other sparsely, REDTEAM_2 H1), carried into Phase 1 as 16% of the mean yearly pool per account
(SPEC §16.3).

**Like-buying falls in step with defection.** Break-even price per paid action (COM), by
the share of paid sellers who actually deliver in their private ballot:

| Delivered | Click farm | Community members | Pool + warm-up |
| --- | --- | --- | --- |
| 100% (= v0.1) | 0.94 | 0.67 | 0.09 |
| 50% | 0.50 | 0.39 | 0.06 |
| 25% | 0.27 | 0.22 | 0.03 |
| 10% | 0.10 | 0.09 | 0.01 |

For reference, buying likes from random accounts under Hive rules pays 0.29 per like. At
25% delivery, buying real humans on Commons is no better than buying on Hive. The ~10×
reduction that would make it clearly unprofitable needs about 90% of paid sellers to
defect. The private layer works for every kind of seller, including real community
members, which no graph rule could catch. (An earlier run at K = 20 gave the same picture;
its files are in `results/synthetic/k20/`.)

## What the simulator cannot tell us

How many paid sellers actually defect. That depends on behavior:

- **For defection:** the seller is paid up front either way, and dropping the buyer from
  the ballot costs one tap. Under the envelope the dropped weight can't be moved to anyone else:
  it goes unallocated, which raises every author's share of the pool by a tiny amount
  (REDTEAM_2 corrects an earlier version of this sentence). A buyer can't punish defection
  because he can't see it, unless he controls all of the author's supporters (REDTEAM_1 C2).
- **Against:** lazy sellers keep the default ballot, which includes the buyer.
  - Mitigation: the client shows the weekly ballot as "your support this week" with
    one-tap removal, and doesn't advertise the link between public likes and money.
- **Aggregate bribes:** "I'll pay all of you if my total rises" have a free-rider problem:
  each seller gains by defecting while the others comply.

The incentivized testnet (Phase 2) should measure this directly: run a "buy likes from
us" contest with real people and see how much buyers actually get.

## Decisions and Phase 1 work

| Question | Decision | Phase 1 must show |
| --- | --- | --- |
| Who tallies | Threshold committee, 6 of 9 | Collaborative proving at weekly scale, or accept the post-epoch fallback |
| Default ballot | Automatic from likes | Client UI that makes changing support one tap |
| Ballot size K | 50 | Tally circuit for ~220,000 entries a week within the epoch |
| Envelope (rule 3) | b(v, a) ≤ d(v, a) | Circuit checks each entry against the voter's public default weights |
| Who earns | Persons (Tier ≥ 1), decay and caps per person | A Tier 1 price above ~84 COM a year, i.e. 16% of the mean yearly pool per account (v0.4, SPEC §16.3; binding case: paid alts that like each other, REDTEAM_2 H1) |
| Committee stall | Hold the pool; retry at E+1, emergency rotation and private re-cast at E+2; at E+4 spread the pool over the next 4 epochs | Key generation and re-cast within one epoch; slashing that can tell fault from DoS |

## Reproduce

```bash
uv run pytest -q
uv run python -m commons_sim.experiments --stage private        # attacks, honest cost, compliance sweep
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set ballot_max_authors=50 --tag ballot_k50
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --set ballot_max_authors=20 --tag ballot_k20
uv run python -m commons_sim.hive_replay summary v0.1_heuristic ballot_k50 ballot_k20
# v0.3 (amendments after red team 1)
uv run python -m commons_sim.experiments --stage v03
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --tag v0.3_heuristic
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --set ballot_fans=true --tag rt_v03_fans
uv run python -m commons_sim.hive_replay run --rule v0.3 --personhood heuristic --split top1:5 --tag rt_v03_pen_top1
uv run python -m commons_sim.hive_replay splitsum rt_v03_pen_top1 --base v0.3_heuristic
```

Synthetic results: `results/synthetic/{attacks_private,honest_private,compliance}.csv`.
