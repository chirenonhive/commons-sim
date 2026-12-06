# Commons reward mechanism — specification v0.1

> **The normative rule is now [SPEC_v0.4.md](SPEC_v0.4.md)** (consolidated v0.4, fixed point, with
> payout and clustering test vectors). This file is the design record: v0.1 and every amendment,
> with the reasons and measurements behind each rule.

Status: Phase 0 draft, Dec 2026. Scope: the Creator Pool (like weights, pair decay,
budget normalization, ring detection, discovery rewards, post-age decay, reputation).
Tips, subscriptions, juries, governance and storage are out of scope here except where
they feed the pool math.

This spec is implemented by `src/commons_sim/engine.py`. Every rule below has a parameter
name in `code font`; defaults live in `configs/default.toml`. Where v0.1 deliberately
departs from the whitepaper (`Commons A Social Blockchain Built on Hive's Lessons.md`),
the change is marked **[changed]** with the reason. The simulator can run both rule sets
(`variant = "whitepaper"` and `variant = "v0.1"`) so every change is measured, not asserted.

## 1. Notation

| Symbol | Meaning |
| --- | --- |
| e | Epoch index. One epoch = 7 days (`epoch_days`). The pool is split once per epoch. |
| v, a, p | Voter (liker) account, author account, post. `author(p)` is the post's author. |
| T_v | Personhood multiplier from tier: Tier 0 → 0, Tier 1 → 0.5, Tier 2 → 1, Tier 3 → 1 (`tier_mult`). |
| R_v | Reputation, in [0.5, 1.5], starts at 1.0. |
| S_v | COM staked by v (own stake only; delegated stake carries no like weight). |
| P_e | Creator Pool for epoch e, in COM. |
| G_e | Interaction graph used in epoch e (§6). |

A **like** is a tuple (v, p, t). Only the first like by v on p counts; re-likes and
un-like/re-like cycles are ignored.

## 2. Voter budget

Each voter has a weekly budget

```
B_v = T_v · R_v · σ(S_v)
σ(S) = min(1 + sqrt(S / stake_unit), stake_cap)          [changed]
```

Defaults: `stake_unit` = 1,000 COM, `stake_cap` = 4.

**[changed]** The whitepaper used `min(sqrt(S), C)`. That gives a verified human with zero
stake a weight of exactly zero, which contradicts principle 1 ("one human, bounded
weight") and makes stake a precondition for having any voice. v0.1 gives every verified
human a floor of 1 and lets stake raise it at most to `stake_cap` (4×). The richest human
therefore counts at most 4× the poorest one.

Note on stake splitting: because σ is concave, splitting stake S across k accounts gives
roughly `k · (1 + sqrt(S/k))`, more than one account's `1 + sqrt(S)`. This is inherent to
any concave weight. It is only safe if creating a counted account (Tier ≥ 1) costs more
than the extra weight earns. §9 and the simulator report that break-even cost.

## 3. Per-like raw weight

For each like (v, p, t) in epoch e by a voter with T_v > 0:

```
raw(v, p) = δ^n(v,a) · 0.5^(age(p, t) / age_half_life)
```

- `a = author(p)`. Self-likes (v = a) and likes by co-authors of p have raw = 0.
- `n(v, a)` = number of likes by v on posts of a in the `decay_window_days` (30) before the
  current epoch starts, plus v's earlier likes on a in the current epoch. δ = `delta` (0.8).
- `age(p, t)` = days between post creation and the like. `age_half_life` = 30 days.
  Every post stays eligible forever; old posts simply earn less per like.

## 4. Budget normalization **[changed]**

Each like spends a slice of the voter's budget:

```
u(v, p) = raw(v, p) / K
U_v     = Σ_p u(v, p)              over v's likes in epoch e
w(v, p) = B_v · u(v, p) / max(1, U_v)
```

`K` = `full_likes_per_epoch` (20). A voter who gives K or more full-weight likes spends
their whole budget, split across them. A voter who gives fewer likes spends less; the
unspent part is **not** redistributed.

**Why:** the whitepaper normalized each voter's weights to their full budget
(`w = B_v · u / U_v`). Under that rule pair decay does nothing for a single-purpose
voter: an account that only ever likes one author sends 100% of its budget to that
author no matter how small δ^n gets, because normalization scales it back up. Alts,
paid likers and sybils are exactly single-purpose voters. With the ceiling rule, a voter
can push at most `Σ δ^n / K = 1 / ((1-δ)·K)` = 25% of one budget to one author per
30-day window.

**Per-author cap.** After normalization, the total weight a voter gives one author in an
epoch is capped at `per_author_cap · B_v` (0.25). Excess is dropped. With the defaults this
cap rarely binds; it is a backstop if δ or K is changed by governance.

## 5. Ring detection

Ring detection runs every epoch on the like counts of the trailing
`ring_window_days` (30) including the current epoch, using only likes from T > 0 voters,
excluding self-likes. It produces a multiplier m(v, p) in [`ring_floor`, 1] that scales w.
It reduces weight and never zeroes it (`ring_floor` = 0.2), and every reduction is
explainable from public data so it can be appealed to a jury.

**5a. Pair reciprocity.** With c(v→a) = likes from v to a in the window:

```
recip(v, a) = min(c(v→a), c(a→v)) / c(v→a)
m_pair      = 1 − pair_discount · recip(v, a)          pair_discount = 0.5
```

Like-for-like trading is discounted by up to half. Friends who like each other still
count; they count half as much on the reciprocated part.

**5b. Cluster insularity and coverage.** Build an undirected graph whose edges are pairs
with at least `ring_min_edge_likes` (2) likes in either direction, weighted by like count.
Partition it with the deterministic Louvain algorithm of §5c. For every community c with at
least `ring_min_size` (3) members:

```
I_c   = likes received by members of c from members of c
        / likes received by members of c from all T>0 voters
cov_c = distinct (member, member-post) likes inside c
        / Σ_{a in c} posts(a) · (|c| − 1)
```

`I_c` is incoming insularity: how much of the cluster's income comes from itself.
`cov_c` is coverage: how close members are to liking every post of every other member.
A farming ring is high on both. A real niche community can be insular (few outsiders read
it) but its members do not like every post of every other member.
**[changed]** The whitepaper said "clusters of accounts that mostly like each other",
which is insularity alone and would flag every small honest community.

If `I_c > ring_insularity` (0.7) **and** `cov_c > ring_coverage` (0.5):

```
m_cluster = max(ring_floor, 1 − (I_c − ring_insularity) / (1 − ring_insularity))
```

applied to likes where both voter and author are in c. Otherwise m_cluster = 1.

Final like weight: `w'(v, p) = w(v, p) · m_pair · m_cluster`.

**5c. Partition algorithm (normative; added with rule v0.4, §16.6).** Every implementation must
produce exactly the partition below; the reference is `src/commons_sim/clustering.py` and the test
vectors in `vectors/clustering/` (graph in, partition out, plus the partition after each level).

*Input graph.* Nodes are the accounts with at least one edge, numbered 0..n−1 in ascending account
id. For the main pass (§5b), c(v→a) is the number of distinct posts by a that v liked in the ring
window, counting only likes that can carry weight: the voter is T > 0 and the primary account of
its person (§14 item 3), the author is not the voter's person, and the like is the voter's first on
that post. The pair {v, a} is an edge with weight c(v→a) + c(a→v) if that
sum is at least `ring_min_edge_likes`. For the reciprocal pass (§15.1), the pair is an edge only if
both c(v→a) and c(a→v) are positive, with the same weight and threshold. Weights are integers.

*Quantities.* k_i is the sum of the weights of node i's edges, a self-loop counted twice;
2m is the sum of all k_i and does not change between levels; tot_C is the sum of k_i over the
nodes in community C. All arithmetic is exact integer arithmetic (64-bit signed suffices while
2m < 3.03·10⁹; above that use 128 bits). No floating point and no randomness anywhere.

*One level.*

1. Every node starts in its own community; the community's id is the node's index.
2. Passes: visit i = 0, 1, …, n−1 in that order. For each i, let D be its community; remove i from
   D (tot_D −= k_i). For D and for every community C that holds a neighbour of i (the self-loop
   is not a neighbour), compute k_iC, the sum of the weights of i's edges into C, and
   `score(C) = 2m · k_iC − k_i · tot_C`. If score(D) equals the maximum score, i stays in D;
   otherwise i joins the community with the maximum score, the one with the smallest id if
   several tie. Add i back (tot += k_i for the community it ends in).
3. Repeat passes until a whole pass moves no node.
4. If the level moved no node at all, the algorithm ends.
5. Otherwise aggregate: renumber the communities 0..K−1 in ascending order of their smallest
   node index; each becomes one node of the next level's graph. The weight between two new nodes
   is the sum of the weights of the edges between their members; a new node's self-loop weight is
   the sum of its members' self-loop weights plus the weights of the edges inside it. Run the
   next level on that graph.

*Output.* Each account's community is the one its node ends in after the last level; communities
are numbered by their smallest account id. score(C) is 2m² times the modularity gain of moving i
into C, so every move strictly raises modularity and the algorithm terminates.

This is Louvain (Blondel et al., 2008) with every free choice fixed. It replaces the seeded
igraph implementation used for every result before rule v0.4; on the real like graph its
modularity is within 1% of igraph's (0.361 vs 0.363 and 0.378 vs 0.375 on two 30-day windows),
and it runs in about 1.5 s per window.

## 6. Interaction graph and distance

G_e is the undirected graph of pairs (x, y) with at least one like between them
(either direction, T > 0 voters only) in the `ring_window_days` **before** epoch e starts.
The current epoch is excluded so a like cannot make its own author "near".
`dist(x, y) ≥ 3` means x and y are not adjacent and share no neighbor in G_e.

**[changed]** An account with fewer than `discovery_min_degree` (5) distinct partners in
G_e has unknown distance, which is treated as **near**, not far. The whitepaper's
"at least 3 hops away" made a brand-new sock puppet with no edges the most "unrelated"
account possible, so sybils were ideal confirmers.

**Hubs.** An account with more than `discovery_hub_degree` (1,000) partners in G_e is
treated as near everyone, whether it is the liker or the author. With that many partners
"unrelated" means nothing, and an already-popular author does not need discovering. (This
also bounds the cost of the distance check at Hive scale.)

(The production design also adds follow edges to G. Since §16.8 rule v0.4 does, in the synthetic
engine and in the Hive replay, with follows from `hive_fetch --follows`; earlier rules use like
edges only.)

## 7. Pool split and discovery rewards

```
author share:      (1 − discovery_share) · P_e · W_p / Σ_q W_q,     W_p = Σ_v w'(v, p)
```

**[changed after simulation] v0.1 sets `discovery_share` = 0: there is no monetary discovery
reward.** The whitepaper's 5% discovery reward for early likers was tried under three
payout rules, and a bot that likes every new post within seconds beat honest behavior
under all three (RESULTS.md). Being first is cheap to automate and honest readers cannot
compete on speed. Any rule that pays "liked before others" therefore pays bots. Distant
confirmations are still computed (below) and feed reputation (§8), which is bounded to
[0.5, 1.5] and only scales the voter's own budget. **Decision (post Phase 0): discovery
rewards are dropped for good**; bots will always beat human curators on speed.

The rules below are kept in the engine so the result can be reproduced and future
proposals compared against them.

**Distant confirmers.** A like (v, p) in epoch e is a distant confirmation if T_v > 0,
v ≠ author(p), v has degree ≥ `discovery_min_degree` in G_e, neither v nor the author is a
hub, and dist(v, author(p)) ≥ 3. Discovery covers **posts created during epoch e** (new
posts). A new post qualifies if it has at least `discovery_min_confirmers` (3) distant
confirmations in e. Its score is `s_p = Σ w'` over those confirmations; posts that do not
qualify have `s_p = 0`.

**Discoverers.** The first `discovery_max_likers` (20) likers of p (T > 0, not the author)
who liked before the first distant confirmation (all likers, if p did not qualify).

**Payout rules tested (all rejected).** With `discovery_share` = 0.05:

1. *Whitepaper (equal split):* each qualifying post's reward is split equally between its
   discoverers.
2. *Proportional (`discovery_scoring = "proportional"`):* discoverer i earns in proportion
   to `Σ_p w'(i, p) · s_p`.
3. *Excess (`discovery_scoring = "excess"`):* discoverer i earns in proportion to
   `max(0, Σ_p w'(i, p) · (s_p − s̄))`, where s̄ is the mean of s_p over all posts created
   in the epoch. A uniform sprayer scores exactly zero on paper.

Rule 1 rewards volume. Rule 2 still pays the bot, because it is always early and spends
its whole budget on early likes while honest readers rarely do. Rule 3 fails because, once
the like graph fills in, very few posts qualify per epoch; the bot is first on all of them
and its tiny positive score (from uneven like weights, mainly pair decay) is then
normalized against a handful of honest scores and takes most of the pool. Measured
multipliers are in RESULTS.md.

## 8. Reputation

At the end of each epoch:

```
R ← 1 + (R − 1) · (1 − rep_drift_per_month)^(epoch_days / 30)        drift toward 1.0
R ← min(rep_max, R + rep_gain · (distinct distant confirmers of v's posts in e))
```

`rep_drift_per_month` = 0.10, `rep_gain` = 0.002, `rep_max` = 1.5, `rep_min` = 0.5. R falls only
through upheld jury rulings (not simulated in Phase 0). Clients show bands (New / Regular /
Trusted), not the number.

## 9. Sybil economics (what the simulator must report)

Personhood cannot be proven by simulation. The simulator therefore treats the cost of one
Tier 1 account per year (`sybil_cost_per_year`) as an input and reports, for each attack:

- income per epoch of the attacker versus an honest account with the same capital;
- the break-even sybil cost: the yearly cost per sybil below which the attack beats
  honest behavior.

A design passes if every attack earns less than honest behavior at a sybil cost that the
personhood tiers can plausibly enforce (Tier 1 needs three Tier 2+ vouchers who lose
reputation if caught).

## 10. Phase 0 exit gate (as interpreted here)

For v0.3 these gates are replaced by §14.1 (REDTEAM_1 M5 showed all four can be gamed).

1. **Concentration.** Replaying 12 months of real Hive likes under v0.1, the top 1% of
   authors (by income, among authors who received at least one vote in the window) receive
   under 15% of the author pool. The same statistic is computed for Hive's actual payouts
   over the same window.
2. **Farming.** In the synthetic world, every adversary type earns less than an honest
   account with the same capital, at the default sybil cost. Reported two ways: the
   literal comparison (attacker accounts vs honest reference accounts) and the stricter
   one used in RESULTS.md (the same accounts attacking vs behaving honestly).
3. **False positives.** Honest accounts lose under 5% of their income to ring detection;
   the honest niche community loses under 20%.
4. **Reproducible.** One command per result; same config and seed give the same output.

## 11. Parameters

| Name | Default | Governs |
| --- | --- | --- |
| `epoch_days` | 7 | Pool period |
| `tier_mult` | [0, 0.5, 1, 1] | T_v per tier |
| `stake_unit` | 1000 | σ scale (COM) |
| `stake_cap` | 4 | Max stake multiplier |
| `delta` | 0.8 | Pair decay |
| `decay_window_days` | 30 | Window for n(v, a) |
| `age_half_life` | 30 | Post-age decay (days) |
| `full_likes_per_epoch` | 20 | K, likes to spend a full budget |
| `per_author_cap` | 0.25 | Max share of budget to one author per epoch |
| `pair_discount` | 0.5 | Reciprocity discount |
| `ring_window_days` | 30 | Ring graph window |
| `ring_min_edge_likes` | 2 | Edge threshold for clustering |
| `ring_min_size` | 3 | Smallest cluster considered |
| `ring_insularity` | 0.7 | I_c threshold |
| `ring_coverage` | 0.5 | cov_c threshold |
| `ring_floor` | 0.2 | Minimum multiplier |
| `discovery_share` | 0 | Share of pool for discovery (whitepaper: 0.05; removed in v0.1, §7) |
| `discovery_max_likers` | 20 | Eligible early likers per post |
| `discovery_min_confirmers` | 3 | Distant likes to qualify |
| `discovery_min_degree` | 5 | Degree for a known distance |
| `discovery_hub_degree` | 1000 | Degree above which an account is near everyone |
| `discovery_scoring` | excess | Discovery payout rule if `discovery_share` > 0 (§7) |
| `discovery_max_age_days` | 30 | Post age limit (whitepaper and proportional rules only) |
| `rep_gain` | 0.002 | Reputation per distant confirmer |
| `rep_drift_per_month` | 0.10 | Drift toward 1.0 |

## 12. Known gaps in v0.1

Measured values are in RESULTS.md and THREAT_MODEL.md.

- **Like buying from real people is not prevented.** A bought like is worth about as
  much as an honest one, and a like costs its giver nothing, so a seller has no reason to
  refuse. Pair decay and the per-author cap only force the buyer to use many sellers.
  This is the largest open problem and blocks Phase 1. Chosen direction: private,
  receipt-free weekly ballots (PRIVATE_ALLOCATION.md, v0.2 proposal).
  *Superseded by §16.1: the direction is decided; whether sellers defect is tested in Phase 2
  (TESTING_PLAN.md §1), and the tally circuit is a Phase 1 spike. It no longer blocks Phase 1.*
- **Rings of real creators keep a small gain** (+6–15% over honest behavior). Their
  organic audience keeps them below the insularity threshold, so only pair decay and the
  reciprocity discount apply.
- **Community curation trails look like rings.** On real Hive data the cluster rule cuts
  a genuine community whose members like nearly every member post by 78%. Decision: this
  is intended. Declared trails get no exemption, because an undeclared script behaves
  identically and could not be told apart.
- **No hard cap on author income** (decision). The top-1% target must be reached with
  soft per-like mechanisms; pair decay δ is the main lever.
- **Memory is 30 days.** An attacker who builds a long, quiet history first gets around
  the window. Juries are the backstop.
- **No discovery reward** (§7, final).
- **Hubs** put many pairs within 2 hops; the hub rule (§6) treats them as near everyone.

## 13. v0.3 amendments (after red team 1)

Decided by Yan, Dec 2026, from [REDTEAM_1.md](REDTEAM_1.md). Rule name `v0.3` in the simulator
(v0.2 plus `[engine] v03` in `configs/default.toml`). §1–§12 above stay as the v0.1 record.

1. **Persons earn, not accounts** (`author_min_tier = 1`, `person_keyed`). Pool income goes only to
   author accounts bound to a verified person (Tier ≥ 1). An account bound to a person counts as
   that person: n(v, a), the per-author cap (§4) and the self-like rule (§3) use the *person* behind
   a, not the account. Tier 0 accounts can post, like and receive tips, as the whitepaper's tier
   table says, but earn nothing from the pool. Closes pen-name decay evasion (+95% for top
   authors on real data), Tier 0 alts self-voting (+130%), and makes per-seller receipts cost a
   personhood each. Honest cost (synthetic): the 15% of honest accounts that are Tier 0 lose their
   pool income. Residual: pen-names or alts that *are* paid-for persons still work (break-even
   23–24 COM per account per year at δ = 0.8; 21.5 for paid alts and 8.2 for paid pen-names at
   δ = 0.6, REDTEAM_1 "After the decisions"). **Decided:** Phase 1 must price Tier 1 above
   ~22 COM per account per year. *Superseded by §15.3: ~84 COM (red team 2, H1).*
2. **Gate 1 is measured per person**, not per account (pen-names moved the per-account top-1%
   from 18.7% to 13.1% while owners' real share doubled).
3. **Private ballots: envelope** (PRIVATE_ALLOCATION.md rule 3, `ballot_envelope`).
4. **Ring detection membership** (`ring_member_mode = "split"`): a community's *core* is the
   members who receive likes from inside it; the insularity/coverage test (§5b) is applied to the
   core alone, and the core's internal likes get the core's multiplier. Members who only like
   (receive nothing from inside) get the multiplier of the full community, tested with them
   counted. Pure likers can therefore no longer push an honest community over the thresholds
   (griefing: niche −41% → +11% under v0.3, +26% at δ = 0.8), while star-shaped sybil farms stay
   caught. Measured honest cost: none.
5. **First like only, permanently.** "Only the first like by v on p counts" needs a permanent
   (voter, post) set; the Phase 0 engine forgets after 37 days (REDTEAM_1 L2; the engine is kept
   as is so Phase 0 numbers reproduce).
6. **Pair-decay counting stays a hard 30-day window.** Exponentially weighted counts were measured
   (`v0.1-decayexp`, half-life 20.8 or 30 days) and don't dominate: they cut the best burst attack
   (REDTEAM_1 M2) by ~24% after the attacker stretches its period, but raise nearly every steady
   attack (sybils +9 to +58%, flooding rings +12 to +74%); real data top-1% 19.1% → 19.5%. The lever that
   cuts bursts *and* steady attacks is δ itself: at δ = 0.6 the best burst falls 39% and steady
   rings, flooding rings and sybil farms fall 51–74% (`attacks_redteam3_delta.csv`), with the
   loyal-fan cost already noted in RESULTS.md. **Decided: δ = 0.6 in v0.3.** Measured under
   v0.3: burst ring +10.8% (was +19.0%), content-free ring +3.5% (+37.7%), sybil farm +2.4%
   (+8.0%); real-data top-1% 16.8% (18.9% at δ = 0.8). Cost: authors with loyal repeat likers;
   on real data 8.8% of authors lose more than 10%, top 1% of earners median −11.6%.
   v0.1 and v0.2 keep δ = 0.8 so their published results reproduce.
7. **Fallback:** held pay, never public ballots. Retry at E+1, emergency committee rotation and a
   private re-cast of the held epoch at E+2, and at E+4 the pool is spread over the next 4 epochs
   (PRIVATE_ALLOCATION.md, tally committee).

## 14. v0.3 spec freeze (red team 2)

Normative answers to the gaps in REDTEAM_1 M6 (items 4–9) and M5, so that two implementers
compute the same payout. Items 1–3 of M6 were settled by §13 (persons earn; the envelope makes
self-support zero, because a self-like's default weight is 0; the envelope is the per-author
bound). Where the simulator can check a rule, the check is named. Details and measurements:
[REDTEAM_2.md](REDTEAM_2.md).

1. **Order of operations for one epoch** (defines D_v and d(v, a); M6.4). For each voter v:
   1. valid likes this epoch: first like by v on each post ever (§13.5), voter Tier ≥ 1 at the
      epoch's tier (item 3), voter and author not the same person;
   2. raw weight per like: δ^n · age factor (§3), n counted per (voter, author *person*) over
      the last 30 days;
   3. budget normalization (§4), then the per-author cap per (voter, author person);
      **d(v, a)** is the result summed per author, and **D_v = Σ_a d(v, a)**;
   4. the private ballot: b(v, a) ≤ d(v, a) (envelope); voters who sent no ballot message keep
      b = d (item 4);
   5. the K = 50 cut: v's 50 authors with the largest b(v, a) (ties: lower account id first);
   6. reciprocity discount (§5a) and cluster multiplier (§5b, split membership, §13.4);
   7. author eligibility: authors whose person is below Tier 1 at the epoch's tier get 0.
   The pool is split in proportion to the resulting weights. The simulator follows exactly this
   order (`CommonsEngine.run_epoch`).
2. **Stake S_v (M6.5)** is the **minimum bonded stake the account held at any block of the
   epoch**. Stake that is unbonding counts as zero. Sampling stake at each like instead would let one
   stake be moved between accounts during the epoch and counted once per account.
   Measured (`--stage rt2 --part spec`, 20 sybils, seeds 0–2): with per-like sampling a 10,000 COM
   stake hopped between the sybils counts as 10,000 for each, which doubles the v0.1 farm's gain
   (+8.0% → +15.9%; break-even 3.4 → 6.7 COM) and moves the v0.3 farm from +2.4% to +2.7%
   (1.3 → 1.5 COM). At 200,000 COM it changes nothing, because each sybil already sits at the 4×
   stake cap. The 4× cap is what limits the hop; the minimum-over-epoch rule removes it.
3. **Tier and person binding (M6.6).** The tier used for an epoch, for voters and for authors,
   is the *lower* of the account's tier at the epoch's first and last block: an upgrade counts
   from the next epoch, a revocation (for example a sybil ruling) removes the whole epoch.
   Binding an account to a person is permanent; an account can't be moved to another person
   (that would reset pair decay and the per-author cap). If two persons are found to be one,
   they are merged and their pair-decay histories are merged from then on.
   **One voting budget per person:** only the person's primary account votes with weight; other
   accounts bound to the same person (pen-names) can post and like, but their likes weigh 0.
   Without this, each bound pen-name would inherit the person's tier and get its own budget.
4. **Default ballots (M6.7).** A voter's client sends a ballot message only when the voter
   edits the ballot, at most once per epoch plus key changes, never once per like. The tally
   takes the public default weights d(v, a) as input (they are computed from public likes,
   stakes and tiers, and committed on chain at epoch close) and uses them for every
   registered voter without a valid ballot message. The circuit's work is then one check per
   ballot entry, b ≤ d, plus one pass over the default table (~220,000 entries a week at K = 50).
5. **Poll registration (M6.8).** Joining is not anonymous: a voter's first ballot key is
   registered by a message signed with the account key, so the circuit knows which public
   likes and d(v, ·) belong to the key. Receipt-freeness comes from secret key changes (MACI),
   not from hiding who joined. The committee can link ballots to accounts if 6 of 9 collude; that
   is already stated in PRIVATE_ALLOCATION.md.
6. **Posts, edits and reposts (M6.9).** A post's identity is its on-chain id and its `created`
   time never changes; an edit keeps both. A repost is a new post with a new id and the current
   time; pair decay per (voter, author person) still applies, so reposting old content doesn't
   bypass decay (REDTEAM_1 I1: post-age abuse gained nothing). "First like only" is per post id,
   forever (§13.5).
7. **Time and rounding.** Like and ballot times are block times. The epoch is the half-open
   block-time interval [e·7 days, (e+1)·7 days). Ballot messages for an epoch are accepted until its
   last block. Weights and payouts are computed in fixed point with 18 decimals, rounding down;
   the remainder of the pool goes to the next epoch's pool.
8. **Clustering (REDTEAM_1 L4).** Community detection must be specified as an exact algorithm, not a name, because the
   chain's implementation (Go, in x/rewards) will not be igraph. Measured on the real like graph
   (`hive_replay louvain`, 4 windows, 10 runs each with a different seed and node order): the large
   flagged sets are stable (Jaccard ≥ 0.968 for Louvain, ≥ 0.898 for Leiden), but the small v0.3
   cores are not: in the last window Louvain flags a 6-member core in 8 runs out of 10 and nobody
   in the other 2 (Jaccard 0.0). Two validators with different seeds would pay differently. Rule:
   - Louvain (multilevel modularity) with a fixed visiting order (ascending account id), ties
     broken toward the lower community id, no randomness; levels repeat until modularity gains
     less than 1e-7;
   - the spec ships test vectors (graph in, partition out) that every implementation must
     reproduce exactly, including the Phase 0 simulator, which must switch from seeded igraph
     to this deterministic variant before its results are used as reference;
   - a cluster is flagged only if it passes the §5b test in the deterministic partition; there is
     no second run.
   - *Done for rule v0.4 (§5c, §16.6):* the algorithm is specified exactly in §5c (integer scores,
     so no floating-point tolerance is needed, which replaces the 1e-7 stopping threshold above),
     implemented in `clustering.py`, checked against an independent implementation in the tests,
     and published as test vectors in `vectors/clustering/`.

### 14.1 Exit gates (replaces §10 for v0.3; M5)

1. **Concentration, per person.** On the 12-month Hive replay the top 1% of *persons* receive
   under 17% of the author pool, and under half of Hive's own figure on the same data (34.5%
   without pool-routing accounts). *Was 15%; restated after red team 2 (§15.4): no lever tested
   reached 15% without a large honest cost.* Hive has no personhood, so the replay reports the per-account
   figure and the pen-name split test (`--split top1:5`): the owners' share must not rise by
   more than 1 percentage point when top authors split into pen-names (v0.3: +0.2).
   Population (§16.2): every person whose posts received at least one vote in the window,
   including those who earn nothing under the rule measured.
2. **Farming, as attacker gain against its honest twin.** Every attack in the battery
   (`--stage v03`, `--stage rt2`) has a break-even cost per extra account and year below the Tier 1
   price Phase 1 commits to (~84 COM a year, §15.3; 16% of the mean yearly pool per account,
   §16.3), and every attack that needs no extra accounts gains under 5% over its twin. Literal
   comparisons against reference accounts are no longer a gate (an attacker with weaker content
   looks like a loser and passes). *Phase 0 closed with named exceptions to this gate (§16.1).*
3. **False positives, synthetic and real.** Synthetic: honest accounts lose under 5% of their
   income to ring detection, the niche community under 20%. Real data: the replay reports the
   pool share moved by ring rules and every flagged cluster above 20 members. Phase 0 can't label
   real clusters, so this is a report, not a pass/fail; Phase 2 jury rulings provide the labels
   and turn it into a gate (flagged clusters a jury clears must hold under 1% of the pool).
4. **Flagged share is not a success metric.** The Phase 3 target "under 5% of the pool flagged
   as farming" is replaced by re-running the attack battery on each release. A falling flagged
   share can mean better evasion (REDTEAM_1 M3, C1).
5. **Reproducible.** One command per result; same config and seed give the same output.

## 15. v0.4 amendments (after red team 2)

Rule `v0.4` = v0.3 plus the decisions below (`configs/default.toml` `[engine] v04`; rule name
`v0.4` in the synthetic engine, `make_engine`, and `--rule v0.4` in the replay; the synthetic
stages have no `--rule` flag). Measurements: REDTEAM_2.md, where the package was measured as
`v0.3-rt2` on seeded igraph; v0.4 adds the deterministic partition of §5c (§16.6), which
changes no synthetic result and moves 0.0014% of the real-data pool, and follow edges in the
reputation graph (§16.8) (`test_v04_is_the_measured_candidate_package_on_the_spec_partition`).

1. **Reciprocal ring pass** (`ring_mutual_pass`; REDTEAM_2 H2). After §5b, ring detection runs a
   second time on a graph built from *reciprocated* likes only: an edge {v, a} exists when v liked a
   and a liked v in the window, weighted by the likes in both directions, kept if the weight is at
   least `ring_min_edge_likes`. It is partitioned with the same algorithm (§5c) and tested with
   the same thresholds, except that coverage counts only member posts that received a like from
   inside the cluster (posts nobody inside liked can't dilute it). Membership is split as in §13.4.
   Each like gets the lower of its two multipliers. One-way likes can neither merge a ring into a
   real community nor pull an honest community over the thresholds.
   Measured: a ring hidden inside a real community −77% (13.0 → 2.9 COM/week at 10,000 COM);
   flooding rings (REDTEAM_1 M3) flagged in 6.3 of 8 epochs; no attack in the battery gains more;
   honest cost 0 in the synthetic world; real data: 3 of 13,922 authors lose more than 10%, the
   absolute changes per author sum to 0.001% of the pool (0.0005% moves from losers to gainers),
   top-1% unchanged (16.85%).
2. **One voting budget per person** (`person_single_budget`; §14 item 3, REDTEAM_2 M1) is now part
   of the rule, not only of the spec text.
3. **Tier 1 price bar: ~84 COM per account per year** (replaces ~22, §13.1). Set by paid Tier 1 alts
   that spend their whole budget liking each other sparsely (REDTEAM_2 H1), which no detection rule
   tested catches without hitting honest communities. Phase 1 requirement: Tier 1 vouching has a
   per-voucher limit and a bond per vouch slashed on a proven sybil, sized with the cost model
   (`python -m commons_sim.personhood`) from the measured Tier 2 cost and detection rate
   (TESTING_PLAN.md §2). Tier 1's reward multiplier stays 0.5 (0.25 only lowers the bar to ~58 COM
   and costs 2.6% of honest accounts more than 10%). Phase 1 carries this bar in pool-relative
   units (§16.3).
4. **Gate 1 restated** (§14.1 item 1): under 17% and under half of Hive's. v0.4 per account:
   16.85%, a 0.15-point margin; δ = 0.5 (16.26%) is the measured fallback if the per-person
   figure comes out higher.
5. **Reputation cap stays at 1.5** (REDTEAM_2 L3: a cap at 1.15 would bind 3.2% of earning
   authors on real data, 1.3 would bind 1.0%, against a Low-impact attack).

Still open after v0.4 (REDTEAM_2): gate 2 is not met by burst rings (+10.8% every 5 weeks) and
like-buying from real humans (+292%, answered by seller defection, TESTING_PLAN.md §1); everything
"priced by Tier 1" depends on Phase 1 actually reaching item 3's price. The Phase 0 review found two
more gate 2 misses at 200,000 COM (camouflaged ring +5.7%, ballot ring +6.5%); §16.1 lists them all.

## 16. Phase 0 close-out (decisions after the Phase 0 review)

Decided by Yan, Dec 2026, from [PHASE0_REVIEW.md](PHASE0_REVIEW.md). Items 1–7 change no rule.
Items 8 and 9 amend v0.4 before Phase 1 (follows in the reputation graph, beneficiaries), and
item 10 keeps a measured rule. This section fixes how the gates are read and what carries into
Phase 1.

1. **Gate 2 is accepted with named exceptions.** Phase 0 closes with gate 2 (§14.1 item 2)
   failing for the attacks below. Each is carried as a known risk with the place where it is
   tested next. None can be fixed with a lever Phase 0 has left: δ is already 0.6, the reciprocal
   ring pass doesn't change them, and a hard income cap is ruled out.

   | Attack (gain over the honest twin, synthetic, mean of 3 seeds) | 10,000 COM | 200,000 COM | Tested next |
   | --- | --- | --- | --- |
   | Like-buying from real humans: click farm / community members / pool + warm-up | +291.2% / +159.2% / +123.9% | same | Seller defection, TESTING_PLAN.md §1 (Phase 2) |
   | Burst ring, every 5 weeks | +10.8% | +16.4% | Attack battery on every release (§14.1 item 4); Phase 2 "farm us" contest |
   | Burst ring, every 8 / 12 weeks | +8.7% / +7.6% | +12.8% / +11.0% | Same |
   | Camouflaged ring | +4.0% (passes) | +5.8% | Same |
   | Ballot ring (9 members, one-way tournament) | +3.7% (passes) | +6.6% | Same |

   All figures are rule v0.4 (deterministic partition, follows in G), both capitals (`--stage
   v04`, `attacks_v04.csv`, §16.8). Without follows they were within 0.1 points of these and equal
   to the v0.3 and v0.3-rt2 figures quoted before (§16.6). The content-free ring is just under the
   line at 200,000 (+4.97%). The priced half of the gate holds by construction: the bar (item 3) is
   set by the worst priced attack (H1, 84.2 COM a year), so it holds only if Phase 1 reaches that
   price.
2. **Gate 1 population.** "Top 1% of persons" is computed over every person (in the replay, every
   account) whose posts received at least one vote in the window, including those who earn nothing
   under the rule measured. This is the population of `hive_replay summary` (13,922 authors;
   v0.4: 16.84%, 16.85% before follows). `hive_replay splitsum` now also reports it (`*_voted`
   keys; its older keys count earning accounts only, 15.94% for v0.3, and are kept so published
   figures reproduce). Pen-name split test on this population (`rt_v03_pen_top1` under v0.3,
   `v0.4_pen_top1` under v0.4; `splitsum --base` the matching unsplit run): the owners' per-person
   top-1% goes from 16.84% to 17.03% under v0.4 (+0.19 points, limit +1; v0.3 and v0.4 without
   follows: 16.85% to 17.05%). The split test passes, but under this attack the per-person figure
   is 0.03 points above 17%. The margin is thin, and δ = 0.5 (16.26%, §15.4) stays the measured
   fallback.
3. **Tier 1 price bar in pool-relative units.** The ~84 COM bar (§15.3) is in the synthetic world's
   units, where the pool is 10 COM per account per week (521 COM per account per year). Attack
   income scales linearly with the pool, so Phase 1 carries the bar as: **one Tier 1 account must
   cost an attacker at least 16% of the mean yearly Creator Pool per account**, P_year / N, with N
   the accounts that liked or posted at least once in the year (every synthetic account does).
   Earlier bars convert the same way: ~22 COM ≈ 4%, ~7 COM ≈ 1.3%. The conversion assumes the live
   network's activity mix resembles the synthetic world's (the H1 alts' gain depends on their
   share of all spent voting budget); the Phase 2 testnet re-measures the H1 break-even on real
   activity.
4. **Poll registration.** §14 item 5 is normative: a voter joins the poll with a message signed by
   the account key, not anonymously. PRIVATE_ALLOCATION.md no longer says otherwise.
5. **New whitepaper.** [Whitepaper v2](<Commons A Social Blockchain Built on Hive's Lessons v2.md>)
   describes the design as it stands after Phase 0 and replaces v1 as the project's description.
   v1 stays unchanged as the document Phase 0 was measured against.
6. **Deterministic clustering: done** (§14 item 8). The partition algorithm is specified exactly
   in §5c, implemented in `src/commons_sim/clustering.py`, and published as test vectors in
   `vectors/clustering/` (10 graphs, graph in, partition out). The tests check them against a
   second, independent implementation of the §5c text. Rule v0.4 now runs on it
   (`ring_partition = "louvain_det"` in `[engine] v04`); every earlier rule keeps seeded igraph so
   published results reproduce, and the seeded-igraph v0.4 replay is kept as
   `results/hive/v0.4_heuristic_igraph`. Re-measured on the deterministic partition:
   - synthetic (`--stage v04`, 51 attack settings × 3 seeds, both capitals, against the same rules
     on igraph): all 153 result rows identical in every column, flagged-cluster counts included;
     honest world identical, gate 3 unchanged (honest accounts lose 0.71% to ring rules, the
     niche 9.5%);
   - real data (`v0.4_nofollows`, the v0.4 replay before follows were added, §16.8): top-1%
     16.85% (unchanged to four decimals); 2 of 13,922
     authors change by more than 1% (one gains 10.7%, the largest loss is 0.6%); 0.0014% of the
     pool moves; flagged clusters differ in 14 of 52 epochs: in 10 the largest flagged cluster
     differs by one member, in 4 a small cluster (4–8 members) is drawn differently. The 259-account
     cluster of `flagged` still loses 51.4%;
   - pen-name split (`v0.4_nofollows_pen_top1`): owners 17.05% (item 2).
7. **Consolidated spec: done.** [SPEC_v0.4.md](SPEC_v0.4.md) states rule v0.4 completely, in
   exact integer fixed point (truncating division, post age floored to whole hours with a published
   table, δⁿ by repeated truncating multiplication, a published `rep_drift` constant, remainder
   carried, first like forever). Reference implementation `src/commons_sim/reference.py`; 17 payout
   vectors in `vectors/payout/`. The float engine (rule v0.4) matches the reference within 10⁻⁹
   on the 15 vectors it can run; the other 2 cover its known differences (first like forgotten
   after ~37 days, no remainder carry). Writing it out exposed two interface points recorded in
   SPEC_v0.4 §8 and §14: the ring multipliers are per (voter, author) pair, so the tally circuit
   applies them; and the reputation rule's confirmer count depends on private ballots. (Since
   extended to 19 vectors, item 9.)
8. **Follows count for reputation** (Yan). The reputation graph G (§6; SPEC_v0.4 §6.11) also
   has an edge for every follow in effect at the epoch's start whose follower is Tier ≥ 1
   (`rep_follows = true` in `[engine] v04`). Follows only make accounts "nearer", so they can only
   remove distant confirmers: a follower is never a distant confirmer of the account it follows,
   and accounts that share a follow neighbour don't confirm each other. Data: `hive_fetch
   --follows` takes 1,701,871 follow edges among the replay's 26,833 accounts from HafSQL, each
   from the block it was made (90% before the window). Hive keeps only current follows, so every
   follow the replay uses existed at the time, but follows made and later undone are missing.
   Re-measured:
   - real data (`v0.4_heuristic`, against `v0.4_nofollows`): top-1% 16.84% (16.85% without);
     distant confirmations over the year fall from 332,142 to 139,008 (−58%); accounts with
     reputation above 1.0 at the end fall from 10,341 to 7,151, mean R from 1.0099 to 1.0034.
     Payouts move little: 0.065% of the pool changes hands, 598 of 12,931 earning authors change
     by more than 1% and 99 by more than 5% (largest gain +14.7%, largest loss −30.5%). Flagged
     clusters are identical in all 52 epochs; the 259-account cluster of `flagged` loses 51.5%
     (`flagged_impact_v04.json`);
   - pen-name split (`v0.4_pen_top1`): owners 17.03% (item 2);
   - synthetic (`--stage v04`; the synthetic follow graph is fixed at world creation): attack
     gains move by at most 1.3 points, the gate 2 exceptions by at most 0.1 (item 1). The H1
     break-even goes from 84.0 to 84.2 COM a year (16.2% of the yearly pool per account, so the
     16% bar of item 3 stands); the content-free ring at 200,000 is +4.97%. Gate 3: honest
     accounts lose 0.71% to ring rules, the niche 9.5% (unchanged to two digits).

   Follows are free, so a Tier 1 account can follow two accounts to stop one confirming the other.
   That was already possible with likes, which are also free; it only lowers reputation gain,
   never a payout directly.
9. **Co-authors are paid through beneficiaries** (Yan). A post may list up to 8 beneficiaries
   with basis-point shares, fixed at creation; they receive that share of what the post earns,
   and their own likes on it don't count (SPEC_v0.4 §6.1, §6.10, §10). The author still bears the
   post's pair decay, cap, ring tests and reputation, so a split can't be used to escape them, and
   it can't create weight: it only divides the author's payout. The tally adds W_p for posts with
   beneficiaries to its outputs (SPEC_v0.4 §8). Not measured on Hive data: the replay pays each
   post's whole payout to its author, as Phase 0 always did. Two vectors (`reputation_follows`,
   `beneficiaries`) cover items 8 and 9; the float engine matches the reference on 16 of 19.
10. **Reputation keeps reading the ballots** (Yan). A voter confirms an author only if their final
   weight W(v, a) > 0, which depends on the private ballot, rather than on the public default
   weight. The tally publishes per-author confirmer counts; for an author with very few likers the
   count can reveal whether one voter kept them in their ballot. That leak is accepted and
   documented (SPEC_v0.4 §8, §14).

## 17. Phase 1 decisions (Dec 6, 2026)

From the Phase 1 port of the rule to Go (CommonsChain repository, `SPEC_GAPS.md` there), decided by
Yan. The Go implementation reproduces every vector bit for bit; no disagreement with the reference
was found.

1. **Reputation while an epoch's tally is held** (SPEC_GAPS G2; rule change in stalled epochs
   only). A held epoch E gets a drift-only reputation update so E+1 can proceed; E's confirmer gain
   is added when its proof is accepted, or lost if E reaches the E+4 limit. Text: SPEC_v0.4 §8.
2. **Ballot validity** (G3). A message with any q outside [0, 1] or more than K entries is invalid
   as a whole and skipped; the previous valid message counts. Text: SPEC_v0.4 §8.
3. **Four new payout vectors** (V1): `post_age_seconds` (ages floored to whole hours; the float
   engine diverges, as expected), `ring_mutual_liked` (the reciprocal pass's coverage over liked
   posts), `reputation_hub_degree` (the 1,000-neighbour limit at both ends) and `reputation_cap`
   (R capped at 1.5). A mutation probe of the Go code showed no earlier vector constrained these
   four rules. The reference is unchanged; the 19 earlier vectors are byte-identical.
4. **Wording** (G16–G19, no behaviour change): `age_half_life` is fixed with the age table; the
   reputation graph's window is `ring_window`; "Tier ≥ 1" in §6.1 and §6.11 is stated as
   `tier_mult` above 0, which is what the reference tests; m_pair and m_cluster are defined for
   every pair with a valid like.
5. **Person merges carry history** (G12; rule change, merges and primary changes only). When a
   merge or binding demotes a primary, the person's new primary inherits the posts the old one
   liked (a re-like is not a first like), and pair decay counts every member's window likes (n is
   keyed by voter person, which equals the old per-account key whenever persons don't change).
   Person changes are a new rule input (updates). New vector `person_merge`; the 23 earlier
   vectors are byte-identical. Reputation, ring windows and G stay per account. Text: SPEC_v0.4
   §4, §5, §6.1, §6.2, §9.
