# Like-buying: what was tried, what it showed

Research note, Dec 2026. Status: **decided: option 1, private receipt-free allocation**, specified
in [PRIVATE_ALLOCATION.md](PRIVATE_ALLOCATION.md). Numbers marked *quick* come from one seed and 8 epochs (`--quick`); the
real-data numbers come from the full 12-month Hive replay.

## The problem

Under v0.1 a like costs its giver nothing and earns them nothing, so selling it is free
money. A bought like is worth about as much as a sincere one:

- Synthetic world: 0.96 COM per bought like, about 1/17 of an honest creator's weekly pool
  income (Hive rules: 0.34).
- Real Hive replay, with an injected account buying 50 likes a week from random active
  voters: each bought like is worth **7.2×** an average like. Random humans are mostly
  light likers, and v0.1 deliberately gives each of their likes more weight than the
  likes of curation bots that like hundreds of posts.

To matter, a defense has to cut a bought like's value by roughly 10×.

## Attempt 1: weight likes by context (rejected)

Rule (`like_context = "affinity"`, engine `_context`): a like counts fully if the voter
liked the author in the previous 30 days, or likes the post's category clearly more than
the average voter does (lift ≥ 3, at least 3 likes there). Otherwise it counts `ctx_new`.

Two attacker adaptations were added: **buyer_topic** (pays only people active in the
buyer's topic) and **buyer_pool** (a fixed pool of 100 hired sellers who are also paid for 3
warm-up likes a week in the topic). Break-even price per paid action, *quick*:

| Setting | Click farm (v0.1: 0.96) | Community buyer (v0.1: 0.70) | Pool + warm-up (v0.1: 0.09) | Honest accounts losing >10% vs v0.1 |
| --- | --- | --- | --- | --- |
| lift 3, stranger weight 0.1 | 0.43 | **1.15** | 0.15 | 28% |
| lift 3, stranger weight 0.25 | 0.56 | **1.03** | 0.13 | 21% |
| lift 3, stranger weight 0.5 | 0.72 | 0.88 | 0.11 | 12% |
| prior relationship only | 0.71 | **1.22** | 0.18 | 74% |

A first version with an absolute affinity threshold (10% of a voter's likes) was worse:
in a broad topic almost every voter qualifies.

**Why it fails:** discounting strangers moves money toward everyone who has context,
including paid community members, so in-community buying gets *more* profitable. Honest
creators who reach new readers pay for it. Click-farm buying only halves.

## Attempt 2: detect, don't discount (partial)

Same signal, used only as a jury trigger: no weight changes; an author whose like weight
over 4 weeks comes mostly from pure strangers gets pending rewards held for review
(`like_context = "flag"`, `stranger_flags`). Real Hive replay with two injected buyers
posting in the busiest community:

| Median 4-week stranger share | |
| --- | --- |
| Honest authors | 18% |
| Click-farm buyer (50 random voters/week) | 80% |
| Community buyer (50 active members/week) | 37% |

| Trigger (share, min likers/week) | Honest authors flagged per week | Honest pool weight held | Click farm caught | Community buyer caught |
| --- | --- | --- | --- | --- |
| 0.6, 40 | 50 | 1.7% | 100% of weeks | 0% |
| **0.7, 40** | **28** | **1.0%** | **100%** | **0%** |
| 0.7, 10 | 90 | 1.6% | 100% | 0% |
| 0.8, 40 | 15 | 0.5% | 51% | 0% |

For scale: about 2,840 authors receive likes in a typical week, 1,517 of them from 40 or
more likers.

**What it does:** catches crude click farms at the cost of about 30 jury reviews a week.
**What it doesn't:**
- Buying from real community members looks like normal readership (37% vs 18%, with
  plenty of honest authors above 37%).
- A buyer staying under the volume floor (fewer than 40 likers a week) is never checked.
  Lowering the floor triples the honest review load.
- A buyer who mixes in community likes to stay under 70% is not caught.

## Why graph rules can't close it

Every on-chain signal (who, when, topic, history) that an honest stranger produces, a paid
stranger can reproduce, and a paid community member produces it naturally. As long as a
like is public and its pool effect is verifiable, a buyer can pay per delivered like and
the market works.

## The structural option: receipt-free allocation

The known general defense against vote buying is to make votes **unprovable**
(MACI, "minimum anti-collusion infrastructure", used for quadratic-funding rounds):

- Likes stay public as a social signal, with no pool weight of their own. This is what the
  whitepaper's first sentence already says: likes "carry no payout weight on their own".
- Each verified human's weekly pool budget is allocated through an encrypted ballot
  (by default, client-side, from their own likes). It can be changed privately until the
  epoch closes, including by rotating the key, so a seller can take the money and allocate
  elsewhere, and the buyer can never verify delivery.
- A coordinator tallies the encrypted ballots and publishes per-author totals with a
  zero-knowledge proof that the tally follows the rules (pair decay, budgets, caps).

Costs and open questions:

- A coordinator can see individual ballots (privacy depends on it) but cannot change the
  result without the proof failing. Threshold or rotating coordinators reduce the trust.
  (Decided: 6-of-9 threshold committee, see PRIVATE_ALLOCATION.md.)
- Ring detection and the cluster rule need the voter→author graph. They would have to run
  inside the proven tally, or rely on public likes as a proxy, which a buyer can't exploit
  because public likes no longer move money.
- Proving cost at Hive scale (about 1.4M likes a week, but only one ballot per voter per
  week) has to be checked. MACI has been used for rounds of thousands of voters, not
  millions.
- It also makes ring and sybil *agreements* unenforceable (members can defect secretly),
  which helps against rings of real creators too.
- It cannot be measured in this simulator: its effect depends on how many paid sellers
  defect, which is a behavioral assumption.

## Decision (Yan): option 1

1. **Receipt-free allocation (MACI-style).** Addresses the cause; large change to the
   chain design (x/rewards becomes a private-ballot tally); Phase 1 scope grows.
2. **Detection + juries only.** Measured above; stops click farms, not paid community
   members; costs about 30 reviews a week at Hive scale.
3. **Accept and disclose.** Keep v0.1 and state like-buying as the known open problem.

Options 1 and 2 combine: the detector also works on public likes under option 1.

## Reproduce

```bash
uv run pytest -q tests/test_context.py
uv run python -m commons_sim.experiments --stage buying --quick      # synthetic, context weighting (rule "v0.1+context")
uv run python -m commons_sim.hive_replay run --rule v0.1 --personhood heuristic --inject \
    --set like_context='"flag"' --tag buy_flag
uv run python -m commons_sim.hive_replay detect buy_flag
```
