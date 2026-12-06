# Commons Creator Pool — rule v0.4, consolidated specification

Status: **normative**, Dec 2026, the input to Phase 1 (`x/rewards`). This document is the complete
rule. [SPEC.md](SPEC.md) stays as the design record: why each rule exists, what was tried and
rejected, and the measurements (§15 lists where each rule comes from).

**Conformance.** An implementation conforms if it reproduces every test vector exactly:
`vectors/payout/` (24 scenarios: likes in, payouts out), `vectors/clustering/` (10 graphs: graph
in, partition out) and `vectors/age_table.json` (720 constants). The reference implementation is
`src/commons_sim/reference.py`, written from this text in integer arithmetic. Where the text and
the reference disagree, that's a bug in one of them; report it rather than pick one.

## 1. Scope

In scope: how one epoch's Creator Pool is split among authors, from public likes, the decrypted
private ballots, personhood tiers, stakes and reputation, plus the reputation update.

Out of scope, with the place they're specified: the size of the pool (whitepaper, emission and
fees); the ballot cryptography, tally committee and proofs ([PRIVATE_ALLOCATION.md](PRIVATE_ALLOCATION.md),
summarised in §8); how personhood tiers are attested (x/personhood, §9 gives the interface);
juries, which are the only way R goes down (§6.11); tips and subscriptions.

## 2. Arithmetic and units

- **Integers only.** Every quantity is an integer. There is no floating point anywhere in the rule.
- **Fixed point.** Fractions, multipliers, weights, budgets and reputation are fixed point with 18
  decimals: the integer x stands for x / 10¹⁸. FP = 10¹⁸.
- **Amounts.** COM amounts (stake, pool, payouts) are in base units, 1 COM = 10¹⁸.
- **Rounding.** Every division rounds toward zero. `mul(x, y) = x·y / FP` rounded toward zero.
  All values are non-negative except R − FP in §6.11. (Cosmos `LegacyDec.MulTruncate` and
  `QuoTruncate` round this way.)
- **Comparisons** of a ratio against a threshold are done by cross-multiplication, exactly, as
  written in each rule; never on a rounded ratio.
- **Width.** Intermediate products stay below 2²⁵⁵ for a pool up to 10⁹ COM and up to 10⁷ voters;
  `isqrt` (§6.3) is the floor of the square root of a non-negative integer.
- **Time.** Times are block times in whole seconds. Epoch e is the half-open interval
  [e·604,800, (e+1)·604,800) seconds; e0 and e1 are its start and end. Every window is half-open
  and named by its bounds below. A day is 86,400 s.

## 3. Parameters (rule v0.4)

| Name | Value | Fixed point / unit | Rule |
| --- | --- | --- | --- |
| `epoch` | 7 days | 604,800 s | §2 |
| `tier_mult` | Tier 0, 1, 2, 3 → 0, 0.5, 1, 1 | 0, 5·10¹⁷, FP, FP | §6.3 |
| `stake_unit` | 1,000 COM | 10²¹ base units | §6.3 |
| `stake_cap` | 4 | 4·FP | §6.3 |
| `delta` (δ) | 0.6 | 6·10¹⁷ | §6.2 |
| `decay_window` | 30 days | 2,592,000 s | §6.2 |
| `age_half_life` | 30 days | 720 hours; fixed, not a governance parameter (the published age table is defined for it) | §6.2 |
| `full_likes` (K_f) | 20 | integer | §6.4 |
| `per_author_cap` | 0.25 | 2.5·10¹⁷ | §6.4 |
| `ballot_max_authors` (K) | 50 | integer | §6.6 |
| `pair_discount` | 0.5 | 5·10¹⁷ | §6.7 |
| `ring_window` | 30 days | 2,592,000 s | §6.7 |
| `ring_min_edge_likes` | 2 | integer | §6.8 |
| `ring_min_size` | 3 | integer | §6.8 |
| `ring_insularity` | 0.7 | 7·10¹⁷ | §6.8 |
| `ring_coverage` | 0.5 | 5·10¹⁷ | §6.8 |
| `ring_floor` | 0.2 | 2·10¹⁷ | §6.8 |
| `author_min_tier` | 1 | integer | §6.9 |
| `min_degree` | 5 | integer | §6.11 |
| `hub_degree` | 1,000 | integer | §6.11 |
| `rep_gain` | 0.002 | 2·10¹⁵ | §6.11 |
| `rep_min`, `rep_max` | 0.5, 1.5 | 5·10¹⁷, 1.5·10¹⁸ | §6.11 |
| `rep_drift` | (1 − 0.10)^(7/30) per epoch | 975,715,607,956,791,434 (published constant) | §6.11 |

`rep_drift` and the age table (§6.2) are the only constants that aren't exact decimals; they are
published values, computed once with 60-digit precision and floored, and implementations use them
as given. Governance can change any parameter; a change must ship the attack battery's results
(SPEC.md §14.1 item 4).

## 4. State

The rule reads and writes this state between epochs:

- **Accounts**, identified by a non-negative integer id; account order is id order. For each
  account, for the epoch: the **person** it is bound to, its **effective tier**, its **effective
  stake** and its reputation **R** (FP; 1.0 for a new account). §9 defines how x/personhood and
  staking produce the effective values.
- **Persons.** Binding an account to a person is permanent. A person's **primary account** is the
  lowest account id bound to it. An account not bound to anyone is its own person. An account's
  person changes only through a binding or a merge (§9), given to the rule as an update.
- **Posts**: id, author account, creation time `created`, and a beneficiary list (§10). None of
  them ever changes.
- **Follows**: the set of (follower, followed) account pairs in effect (§6.11).
- **Likes**: every like ever made, as (voter account, post, block time), in chain order. The rule
  needs all (voter, post) pairs ever seen (§6.1) and, for the windows, the valid likes of the last
  30 days with their validity at the time.
- **Carry**: pool left unpaid by the previous epoch (§6.10).

## 5. Inputs for epoch e

- `P_e`, the epoch's Creator Pool, in base units.
- The effective tier and stake of every account for the epoch, and the person of any account
  whose person changed (a binding or a merge, §9), as updates applied before anything else.
- New posts (with their beneficiary lists, §10), and the likes made in the epoch, in **chain
  order** (block height, then transaction order inside the block). Every like refers to an
  existing post with `created ≤ t`.
- The follow and unfollow operations made in the epoch, in chain order (§6.11).
- The decrypted ballots (§8): for each voter who sent a valid ballot message this epoch, its last
  valid ballot.

## 6. Epoch computation

Steps run in this order. Notation: v is a voter account, a an author account, A = person(a).

### 6.1 Valid likes

Walk the epoch's likes in chain order. A like (v, p, t) is **dropped** if v liked p before (in any
epoch, valid or not); otherwise it's recorded as seen and is **valid** if all hold:

1. `tier_mult` of v's effective tier is above 0 (under v0.4: tier at least 1);
2. person(v) ≠ person(author(p)) (no self-likes, including on one's own pen-names);
3. v is the primary account of its person (one voting budget per person; pen-names can like, but
   their likes weigh nothing);
4. person(v) is not the person of any beneficiary of p (§10): nobody likes a post they are paid
   from.

Invalid likes are kept as seen (so a re-like never counts), but carry no weight and don't count in
any window below. When an epoch's updates make an account stop being its person's primary (§9),
every post it ever liked counts as liked by the person's new primary from then on.

### 6.2 Raw weight

For each valid like (v, p, t) on author a, in chain order:

- **Pair decay count** n = the number of valid likes by any account of person(v) on posts of any
  account of person A with time in [e0 − 30 days, e0), plus the number of v's earlier valid likes
  on person A in this epoch. Persons are this epoch's, after its updates: a merge or binding
  carries a demoted primary's window likes over to its person (§9).
- **Decay factor** `δⁿ`: start from FP and apply `mul(·, δ)` n times (stop early at 0).
- **Age factor**: h = ⌊(t − created) / 3,600⌋, the post's age in whole hours.
  `age = AGE_TABLE[h mod 720] >> (h div 720)` (a right shift by h div 720 bits, i.e. a division
  by 2^(h div 720) rounded down), where `AGE_TABLE[f] = ⌊2^(−f/720) · FP⌋` for f = 0..719,
  published in `vectors/age_table.json`. Every post stays eligible forever.
- **raw** = mul(δⁿ, age).

### 6.3 Budget

```
σ(S) = min(FP + isqrt(⌊S · FP / stake_unit⌋ · FP), stake_cap)      S = effective stake, base units
B_v  = mul(mul(tier_mult[tier_v], R_v), σ(S_v))
```

R_v is the reputation at the start of the epoch. Every verified human has σ ≥ 1 and at most 4.

### 6.4 Normalization and per-author cap: default weights d(v, a)

```
u      = raw div full_likes                     (per like)
U_v    = Σ u over v's valid likes this epoch
w      = B_v · u div max(FP, U_v)               (per like)
```

A voter who gives fewer than 20 full-weight likes spends less than B_v; the rest is not
redistributed.

**Per-author cap**, per (v, person A): let S = Σ w over v's valid likes on accounts of A and
`limit = mul(per_author_cap, B_v)`. If S > limit, every one of those likes gets
`w := w · limit div S`. (At δ = 0.6 the cap can't bind: the most a voter can give one person in
one epoch is B_v · Σδⁿ / 20 < 0.125 · B_v. It's a backstop for governance changes to δ or K_f.)

**Default weight** d(v, a) = Σ w over v's valid likes on account a this epoch.

### 6.5 Ballots: b(v, a)

For a voter with no ballot this epoch, b(v, a) = d(v, a) for every author a it liked.

A ballot is an ordered list of entries (author, q), with q a fraction of B_v (0 ≤ q ≤ FP), and a
flag `keep_rest`. For each author a with d(v, a) > 0:

- if a appears in the ballot, its **first** entry counts: b(v, a) = min(mul(q, B_v), d(v, a))
  (the envelope: a ballot can lower or drop an author, never raise one);
- otherwise b(v, a) = d(v, a) if `keep_rest`, else 0.

Entries for authors v didn't validly like this epoch, and later duplicates, are ignored.

### 6.6 Ballot size

For each voter, order its authors by b(v, a) descending, then account id ascending; the first
K = 50 keep their b, every other author gets b(v, a) = 0.

### 6.7 Ring window and reciprocity

The **ring window** is the set of valid likes (from any epoch, including this one) with time in
[e1 − 30 days, e1). c(x→y) is the number of likes in it by account x on posts of account y.

For each pair (v, a) with a valid like by v on a this epoch (the multipliers only matter where
b(v, a) > 0, but they are defined, and published in the vectors, for every such pair):

```
recip(v, a)  = min(c(v→a), c(a→v)) · FP div c(v→a)
m_pair(v, a) = FP − mul(pair_discount, recip(v, a))
```

### 6.8 Ring clusters: m_cluster(v, a)

**Recent posts**: posts with `created` in [e1 − 30 days, e1).

**Main graph.** Nodes are accounts. For each unordered pair {x, y}, x ≠ y, its weight is
c(x→y) + c(y→x); the pair is an edge if the weight is at least `ring_min_edge_likes`. Nodes are the
accounts with at least one edge. Partition it with the algorithm of §7.

**Community test** (used for every community C below with |C| ≥ `ring_min_size`):

- `received` = the number of ring-window likes whose author is in C; `internal` = the number of
  those whose voter is also in C;
- `RP` = recent posts whose author is in C; in the *liked* variant (reciprocal pass), only those
  with at least one internal like;
- `cov_num` = the number of distinct (voter, post) internal likes on posts in RP;
  `denom` = |RP| · (|C| − 1);
- C is **flagged** if `internal · FP > ring_insularity · received` **and** `denom > 0` **and**
  `cov_num · FP > ring_coverage · denom`;
- a flagged community's multiplier:
  `I = internal · FP div received`, `m_C = max(ring_floor, FP − (I − ring_insularity) · FP div (FP − ring_insularity))`.

**Split membership.** `core` = the accounts that received at least one ring-window like from
another account in their own main-graph community. For each main community C, its core is C ∩ core;
the community test runs on every core (as its own community) and on every full community.

- If v is in `core`: m_main(v, a) = m_{core(C)} if v and a are in the same community's core and
  that core is flagged; otherwise FP.
- If v is not in `core` (a pure liker): m_main(v, a) = m_C if v and a are in the same community C
  and C (tested with its pure likers counted) is flagged; otherwise FP.

**Reciprocal pass.** A second graph has an edge {x, y} only if c(x→y) > 0 and c(y→x) > 0, with
weight c(x→y) + c(y→x), kept if at least `ring_min_edge_likes`. Partition it with §7 and run the
community test in its *liked* variant on each community, without split membership.
m_mutual(v, a) = m_C if v and a are in the same flagged community, otherwise FP.

`m_cluster(v, a) = min(m_main(v, a), m_mutual(v, a))`.

### 6.9 Final weight and author eligibility

```
W(v, a) = mul(mul(b(v, a), m_pair(v, a)), m_cluster(v, a))
W(v, a) = 0 if the effective tier of a is below author_min_tier (1)
W_a     = Σ_v W(v, a)
```

### 6.10 Pool split

```
P_in   = P_e + carry
T      = Σ_a W_a
pay_a  = P_in · W_a div T                       (if T > 0)
carry' = P_in − Σ_a pay_a                       (all of P_in if T = 0)
```

carry' is added to the next epoch's pool.

**Beneficiaries.** pay_a is author a's payout; the split below only moves it between accounts.
Each pair's final weight is spread over v's valid likes on a's posts this epoch in proportion to
their default weights (§6.4), and each post with beneficiaries gets its share:

```
W_p    = Σ over valid likes (v, p) with W(v, a) > 0 of  W(v, a) · w div d(v, a)
pay_p  = pay_a · W_p div W_a
to beneficiary x of p:  pay_p · bps_x div 10,000
```

Posts are processed in ascending id. The author receives pay_a minus everything paid to its
beneficiaries; every rounding remainder stays with the author. A beneficiary is paid whatever its
tier, because the split is a transfer of the author's earned payout, not new weight.

### 6.11 Reputation

After the split. **G** is the undirected graph with an edge {x, y} for

- every valid like between x and y (either direction) with time in [e0 − `ring_window`, e0): the
  previous 30 days, not this epoch; and
- every follow (x, y) in effect at e0 whose follower x has `tier_mult` above 0 for its effective
  tier this epoch (under v0.4: Tier ≥ 1).
  Follow and unfollow operations of epoch e take effect at the end of epoch e, so G for epoch e
  holds the follows in effect at its start. A follow from a Tier 0 account adds no edge.

N(x) is x's set of neighbours in G. A follow can only add an edge: it makes its two accounts
"near" each other, so they don't confirm each other, and it counts toward both degrees.

v is a **distant confirmer** of a if W(v, a) > 0, `min_degree ≤ |N(v)| ≤ hub_degree`,
`|N(a)| ≤ hub_degree`, a ∉ N(v), and N(v) ∩ N(a) = ∅. For every account:

```
R' = min(rep_max, max(rep_min, FP + mul(R − FP, rep_drift) + rep_gain · (number of distant confirmers of the account)))
```

R' is used from the next epoch. R falls below this only through upheld jury rulings, applied
between epochs (not part of this rule).

### 6.12 State kept

All (voter, post) pairs ever liked (§6.1), the valid likes of the last 30 days (§6.2, §6.7,
§6.11), the posts' beneficiary lists (§10) and the follows in effect (§6.11). Nothing else carries
over except R and the carry.

## 7. Partition algorithm (deterministic Louvain)

*Input.* An undirected graph whose nodes are accounts, numbered 0..n−1 in ascending account id,
with positive integer edge weights and no self-loops.

*Quantities.* k_i is the sum of the weights of node i's edges, a self-loop counted twice; 2m is
the sum of all k_i and doesn't change between levels; tot_C is the sum of k_i over the nodes in
community C. Exact integer arithmetic; 64-bit signed suffices while 2m < 3.03·10⁹.

*One level.*

1. Every node starts in its own community, whose id is the node's index.
2. Passes: visit i = 0, 1, …, n−1 in that order. Let D be i's community; remove i from it
   (tot_D −= k_i). For D and for every community C that holds a neighbour of i (a self-loop isn't a
   neighbour), compute k_iC, the sum of the weights of i's edges into C, and
   `score(C) = 2m · k_iC − k_i · tot_C`. If score(D) equals the maximum, i stays in D; otherwise i
   joins the maximising community with the smallest id. Add i back (tot += k_i).
3. Repeat passes until a whole pass moves no node.
4. If the level moved no node at all, stop.
5. Otherwise aggregate: number the communities 0..K−1 by their smallest node index; each becomes
   one node. The weight between two new nodes is the sum of the weights between their members; a
   new node's self-loop weight is its members' self-loop weights plus the weights inside it. Run
   the next level.

*Output.* Each account's community after the last level, numbered by smallest account id.
score(C) is 2m² times the modularity gain of putting i in C, so every move raises modularity and
the algorithm terminates. Reference: `src/commons_sim/clustering.py`; vectors:
`vectors/clustering/`.

## 8. Private ballots (interface to the tally)

The full design is [PRIVATE_ALLOCATION.md](PRIVATE_ALLOCATION.md). What x/rewards relies on:

- **Registration** is not anonymous: a voter's first ballot key is registered by a message signed
  with the account key. Receipt-freeness comes from secret key changes, not from hiding who joined.
- **Messages.** A voter's client sends a ballot message only when the voter edits the ballot,
  never once per like. Messages for epoch e are accepted until its last block; the last valid
  message counts. A ballot has at most K = 50 entries.
- **Validity** (decided Dec 2026, Phase 1). A ballot message is invalid as a whole if any entry has
  q outside [0, FP] or the ballot has more than K entries; an invalid message is skipped and the
  voter's previous valid message (or the default, if none) counts. Entries for authors the voter
  didn't validly like, and later duplicates, are ignored as in §6.5; they don't invalidate the
  message. x/rewards only ever receives valid ballots.
- **Defaults.** The tally takes d(v, a) (§6.4), computed from public data and committed on chain at
  epoch close, and uses it for every voter without a valid message (b = d, §6.5).
- **Tally output.** The ring multipliers m_pair(v, a) and m_cluster(v, a) and author eligibility
  (§6.7–§6.9) depend only on public likes, tiers and posts, so they are computed outside the circuit
  and committed with the defaults. They apply per (voter, author) pair, so the circuit applies
  them: the 6-of-9 committee publishes, per author, W_a (§6.9) and the number of distant
  confirmers (§6.11, whose condition W(v, a) > 0 depends on the ballot; the distance part is
  public and an input), and W_p for every post with beneficiaries (§6.10), with a zero-knowledge
  proof that every b(v, a) satisfies §6.5 and §6.6 and that the outputs follow. x/rewards checks
  the proof and runs §6.10 and the rest of §6.11.
- **Stall.** If epoch E has no valid proof: hold E's pool and retry at E+1; at E+2 rotate the
  committee (both chambers) and re-cast E privately with the same defaults; at E+4 spread E's pool
  evenly over the next 4 epochs. Never fall back to public ballots.
- **Reputation while E is held** (decided Dec 2026, Phase 1). §6.11 needs E's tally (confirmers
  come from W(v, a) > 0), and E+1's budgets need R after E. So when E closes without a valid proof,
  every account's R is updated with zero confirmers for E (drift only), and E+1 proceeds normally.
  When E's proof is accepted later (at E+1 or after the re-cast), the confirmer gain of E is added
  at the end of the epoch in which the proof is accepted, after that epoch's own update:
  R := min(`rep_max`, R + `rep_gain` · (distant confirmers of the account in E)). If E reaches the
  E+4 limit without a proof, its confirmations are lost. Payouts of a held epoch use E's own
  results (W_a, W_p) whenever its proof arrives; nothing about E is recomputed.

The payout vectors give ballots in decrypted form (entries and `keep_rest`), which is what the
tally proves against.

## 9. Personhood and stake (interface)

- **Effective tier** for epoch e: the lower of the account's tier at the epoch's first and last
  block. An upgrade counts from the next epoch; a revocation (for example a sybil ruling) removes
  the whole epoch. An account bound to a person has the person's tier.
- **Effective stake**: the minimum bonded stake the account held at any block of the epoch.
  Unbonding stake counts as zero. Only the account's own stake counts; delegated stake carries no
  like weight.
- **Merging and binding.** If two persons are found to be one, they're merged; binding an account
  to a person joins a one-account person to it. Either way the primary account becomes the lowest
  id among the members, and the change reaches the rule as person updates at the start of an
  epoch. The person's history carries over (Phase 1 decision, SPEC.md §17.5): a primary demoted by
  the change hands its seen posts (§6.1) to the new primary, and pair decay counts every member's
  window likes (§6.2). Reputation R, the ring windows and the reputation graph stay per account.
- **Tier 1 price (Phase 1 requirement).** Tier 1 vouching needs a per-voucher limit and a bond per
  vouch, slashed on a proven sybil, such that one Tier 1 account costs an attacker at least 16% of
  the mean yearly Creator Pool per active account (SPEC.md §16.3). The limit and the bond are
  Phase 1 parameters, sized with `python -m commons_sim.personhood` from measured inputs
  (TESTING_PLAN.md §2).

## 10. Posts, edits and reposts

A post's identity is its on-chain id; its author and `created` never change, and an edit keeps
both. A repost is a new post with a new id and the current time; pair decay is per person, so
reposting doesn't escape it. "First like only" is per post id, forever.

**Co-authors and revenue splits: beneficiaries.** Every post has one author account, which bears
the post's pair decay, per-author cap, ring tests and reputation. A post may list up to 8
**beneficiaries**, set when the post is created and never changed: distinct existing accounts
other than the author, each with a share in basis points (1–10,000), shares summing to at most
10,000. A post with an invalid list is rejected. Beneficiaries receive their share of the post's
part of the author's payout (§6.10) and cannot validly like the post (§6.1). A co-authored post is
a post whose co-authors are beneficiaries; nothing else about it is special.

## 11. Test vectors

`vectors/payout/<name>.json`, one scenario per file:

| Key | Content |
| --- | --- |
| `params` | All parameters of §3 as integers (fixed point as above; windows and epoch in seconds, `age_half_life_h` in hours) |
| `accounts` | `id`, `person`, `tier`, `stake` (string), `rep` (string) at the start |
| `epochs[]` | `pool` (string), `updates` (effective tier, stake or person changes from this epoch on), `posts` (`id`, `author`, `created`, optional `beneficiaries` of `account`, `bps`), `likes` (`voter`, `post`, `t`, in chain order), `ballots` (`voter`, `keep_rest`, `entries` of `author`, `q` (string)), `follows` (`follower`, `following`, `t`, `op` = `follow` or `unfollow`, in chain order) |
| `expected[]` | Per epoch: `pool_in`, `carry_out`, `budget` (B_v ≠ 0), `d`, `b` (only where b ≠ d), `m_pair` and `m_cluster` (only where ≠ FP), `flagged_core` / `flagged_full` / `flagged_mutual` ([smallest member, size, I, multiplier]), `author_weight` (W_a), `payouts` (pay_a), `received` (what each account is credited after beneficiary splits), `confirmers`, `rep` (accounts whose R isn't 1.0 before or after the update; value after) |

Amounts, weights and multipliers are decimal strings, because JSON numbers lose precision above
2⁵³. `received`, `carry_out` and `rep` are the conformance outputs; the rest are intermediate
values for debugging. The scenarios each isolate one rule (budgets, normalization, pair decay,
post age, post age at times that aren't whole hours, persons and pen-names, Tier 0 and carry,
ballots, the K cut, the per-author cap with δ = 0.9, reciprocity, a flagged ring, split membership,
a ring hidden from the main pass, the reciprocal pass's coverage over liked posts, reputation,
follows in G, the hub-degree limit, the reputation cap, beneficiaries, the permanent first-like
rule, remainder carry, person merges), and one six-epoch scenario mixes them. Post age at times
that aren't whole hours, the reciprocal pass's coverage, the hub-degree limit and the reputation
cap got their vectors in Phase 1, after a mutation probe of the Go implementation showed no
earlier vector constrained them; `person_merge` came with the Phase 1 merge decision.

```bash
uv run python -m commons_sim.payout_vectors      # rewrite vectors/payout/ from the reference
uv run python -m commons_sim.clustering vectors  # rewrite vectors/clustering/
uv run pytest -q tests/test_reference.py tests/test_clustering.py
```

## 12. The Phase 0 simulator and this spec (informative)

The published Phase 0 results come from `engine.py`, which computes the same rule in floating
point. `tests/test_reference.py` runs the engine (rule v0.4) through every payout vector it can
run and requires every payout to match the reference within a relative 10⁻⁹, every final R within
10⁻¹⁵, and the same flagged/unflagged outcome per epoch: 19 of 24 vectors. Differences:

| Engine (Phase 0 results) | This spec | Effect |
| --- | --- | --- |
| Floating point | Integer fixed point, truncation | Rounding only (within 10⁻⁹ on the vectors) |
| Post age in exact days | Age floored to whole hours (§6.2) | A like's weight changes by less than 0.1%; `post_age_seconds` vector; the engine diverges, as expected |
| Forgets (voter, post) pairs after ~37 days, so a later re-like counts (REDTEAM_1 L2) | First like only, forever | `first_like_forever` vector; the engine diverges, as expected |
| Unpaid pool (rounding, or no eligible weight) is dropped | Carried to the next epoch | `remainder_carry` vector; the engine diverges, as expected |
| Persons never change | Merges and bindings carry history over (§9) | `person_merge` vector; the engine diverges, as expected |
| Ballots and multipliers applied per like, then summed | Applied per (voter, author) pair | Rounding only |
| No beneficiaries: a beneficiary's like on the post counts, and payouts aren't split | §6.1 item 4, §6.10 | `beneficiaries` vector; the engine diverges, as expected. Hive data has beneficiaries, but the replay credits the author with the whole payout |
| Follows as intervals [made, removed) per day | Follow state at each epoch start | Same G; the replay only knows follows still in place (§16.8) |

## 13. Rules considered and not in v0.4 (informative)

Discovery rewards for early likers (removed for good, SPEC.md §7); weighting likes by context
(rejected, LIKE_BUYING.md); a per-person supporter ratio, flagging on insularity alone, coverage over
liked posts in the main pass, a lower Tier 1 multiplier, a lower reputation cap, exponentially
weighted pair decay (all measured and rejected, REDTEAM_1.md, REDTEAM_2.md); a hard cap on author
income (ruled out); exemptions for declared curation trails (ruled out).

## 14. Open items for Phase 1 (not rule changes)

- **Tier 1 vouch limit and bond** values (§9).
- **Tally circuit and collaborative proving** (TESTING_PLAN.md §7): whether §8 runs as specified at
  ~220,000 ballot entries a week.

Decided (SPEC.md §16.8–§16.10): follows are part of G (§6.11); co-authors are paid through
beneficiaries (§10); reputation keeps counting confirmers from the ballots, W(v, a) > 0, so the
per-author confirmer count remains a tally output and, for an author with very few likers, can
reveal whether one voter kept them (an accepted, documented leak).

## 15. Where each rule comes from (informative)

| Rule | Section here | Origin and measurements |
| --- | --- | --- |
| Budget, σ with floor 1 and cap 4 | §6.3 | SPEC.md §2 |
| Pair decay, δ = 0.6, 30-day window | §6.2 | SPEC.md §3, §13.6 |
| Normalization with ceiling, per-author cap | §6.4 | SPEC.md §4 |
| Persons earn; decay, cap and self-likes per person | §6.1, §6.2, §6.4, §6.9 | SPEC.md §13.1 |
| One voting budget per person | §6.1 | SPEC.md §14.3, §15.2 |
| Private ballots, envelope, K = 50, defaults | §6.5, §6.6, §8 | PRIVATE_ALLOCATION.md, SPEC.md §13.3, §14.4 |
| Reciprocity discount | §6.7 | SPEC.md §5a |
| Cluster test, split membership | §6.8 | SPEC.md §5b, §13.4 |
| Reciprocal ring pass | §6.8 | SPEC.md §15.1 |
| Deterministic Louvain | §7 | SPEC.md §5c, §16.6 |
| Reputation | §6.11 | SPEC.md §6, §8 |
| Follows in G | §6.11 | SPEC.md §6, §16.8 |
| Beneficiaries (co-author splits) | §6.1, §6.10, §10 | Whitepaper (revenue splits), SPEC.md §16.9 |
| Effective tier and stake, binding, merging | §9 | SPEC.md §14.2, §14.3 |
| Fixed point, remainder carry, time | §2, §6.10 | SPEC.md §14.7 |
| First like forever | §6.1 | SPEC.md §13.5 |
| Non-anonymous registration, stall handling | §8 | SPEC.md §14.5, §13.7, §16.4 |
| Tier 1 price bar | §9 | SPEC.md §15.3, §16.3 |
| Age floored to hours, age table, δⁿ by repeated truncation, rep_drift constant | §6.2, §3 | New in this document: the fixed-point definitions that §14.7 required |
