# Commons — a social blockchain built on Hive's lessons

## One-line idea

A social blockchain that **separates money from speech**: likes and flags are free and carry no payout power on their own, while creators earn from readers who pay directly plus a fee-funded pool weighted by verified humans, not by stake.

## Why

On Hive (and Steem before it), stake buys both influence over rewards and influence over visibility. That single lever causes:

- Whales deciding what earns (payout weight is linear in Hive Power)
- Vote selling, bid bots, delegation-for-votes (curation rewards pay voters)
- Self-voting and voting rings
- Downvote wars and "bully" flags with no accountability
- Negative reputation traps for new users
- Payouts only in the first 7 days
- Constant sell pressure (rewards are minted inflation)
- Hard onboarding: account creation costs, resource credits, four keys + master password
- 13-week power-down
- Top-20 witnesses elected by large stakeholders
- Permanent on-chain content, even illegal or regretted posts
- No private messaging

Commons keeps what works on Hive (free transactions, fast blocks, readable account names, a community treasury, open frontends) and rebuilds rewards, moderation and governance.

## Principles

1. **One human, bounded weight.** Reward influence scales with personhood and reputation; stake enters only through a square root with a cap.
2. **Disagreement is not punishment.** Users mute and filter; only an accountable jury process can remove someone's income.
3. **Real revenue before inflation.** Creators are paid mostly by readers and fees; emission is small and falling.

## Core mechanics

### Identity and onboarding
- Human-readable names (3–16 chars); names under 6 chars cost a burned fee.
- Apps sponsor account creation. Login with passkeys (WebAuthn). Each app gets a scoped, expiring session key.
- Social recovery: 3–5 guardians, any 3 can rotate the owner key after a 72-hour cancellable delay.
- Hive users can claim their Hive name by signing with their Hive posting key (12-month window).
- Personhood tiers (no government ID):

| Tier | How | Reward weight |
| --- | --- | --- |
| 0 Unverified | Sponsored signup | 0 (can post, like, receive tips) |
| 1 Vouched | 3 vouches from Tier 2+ (vouchers lose reputation if it's a sybil) | 0.5 |
| 2 Established | 90 days activity + one external stamp | 1.0 |
| 3 Anchored | Tier 2 + slashable bonded deposit | 1.0 + jury and human-chamber eligibility |

- Daily free-action allowance per Tier 1+ account; beyond that, app-sponsored or tiny COM fee. No resource-credit math shown to users.

### Rewards
Creator income, in intended order of size:
1. **Direct:** tips (COM or bridged USDC), subscriptions with subscriber-only posts, paid unlocks, co-author splits.
2. **Creator Pool (weekly):** funded by promoted-post fees, 50% of name fees, opt-in 2% of subscription volume, and an emission share.
3. **Discovery rewards (replace curation rewards):** 5% of pool to the first 20 likers of posts later liked by accounts ≥3 hops away in the follow graph.

Like weight:

```
w(v→p) = T_v · R_v · min(√S_v, C) · δ^n(v,a)
```

- `T_v` personhood multiplier, `R_v` reputation (0.5–1.5), `S_v` staked COM, `C` governance cap
- `n(v,a)` = times voter v liked author a in the last 30 days, `δ ≈ 0.8`
- Self-likes weigh 0. Each voter's weekly weights are normalized (fixed budget, no recharging power bar).
- Ring detection reduces weight of clusters that mostly like each other (reduces, never zeroes; appealable).
- All posts stay eligible forever; per-like weight decays with post age, 30-day half-life.

Emission: 3.0% → 2.5% → 2.0% → 1.0% floor (years 1–4+). Split 40% validators/stakers, 40% Creator Pool, 20% treasury. No algorithmic stablecoin.

### Moderation and reputation
- Layers: personal mute/block/filters → shared filter lists (visibility only) → protocol flags (spam/farming, plagiarism, illegal, sybil) that can affect payouts.
- Flag needs a bond. Pending rewards are held, not removed. 7 random Tier 3 jurors (excluding anyone within 2 graph hops of either party) vote within 72 h. One appeal to a 15-juror panel at double bond.
- Community mods control their feed, not author payouts.
- Reputation starts at 1.0, rises with likes from distinct unrelated verified accounts, falls only via upheld rulings, drifts back toward 1.0 by 10%/month. Shown as bands (New / Regular / Trusted).

### Governance
- Two chambers: stake chamber (COM-weighted) and human chamber (Tier 3, one vote each). Both approve hard forks, reward-parameter changes and treasury grants ≥ 50,000 COM.
- Nominated PoS on CometBFT, 50 → 100 validators. Max 2 validators per operator, max 5% of bonded stake per validator, delegation split across up to 16 validators.
- Treasury grants pay in monthly milestones; either chamber can stop a grant that misses two.

### Content, deletion, privacy
- Chain stores hash + author + timestamp + metadata. Bodies and media are content-addressed (IPFS-compatible) on paid storage nodes; frontends verify against the chain hash. Edits are versioned.
- Authors can tombstone posts; storage nodes can refuse jurisdictionally illegal content and publish transparency logs.
- MLS end-to-end encrypted DMs; subscriber-only posts encrypted with rotating keys. Shielded transfers are research only.

## Architecture

```
Clients (Next.js web, Expo mobile, 3rd-party frontends)
   │ signed txs           │ reads            │ uploads
   ▼                      ▼                  ▼
Commons chain      API + feed service    Storage network
(Cosmos SDK,       (TypeScript,          (IPFS-compatible
 CometBFT)          GraphQL/REST)         pinning nodes)
   │ blocks               ▲ queries          │ manifests
   └──────────────► Indexer (PostgreSQL, HAF-style) ◄┘
```

| Layer | Stack |
| --- | --- |
| Chain | Go, Cosmos SDK, CometBFT; modules x/names, x/social, x/rewards, x/personhood, x/moderation, x/treasury; IBC |
| Storage | IPFS-compatible nodes (Kubo or Helia) |
| Indexer | PostgreSQL + block replayer |
| API | TypeScript (Node.js, Fastify), GraphQL |
| Clients | Next.js, Expo (React Native), published SDK |
| Simulator | Python (pandas, Mesa) on HiveSQL data |

Why not fork Hive: forking hived keeps the account model, RC system and reward math — the parts being replaced.

## Roadmap

| Phase | Months | Goal | Exit gate |
| --- | --- | --- | --- |
| 0 Spec + simulation | 0–3 | Prove the reward design resists farming | Top 1% of accounts get < 15% of the pool; farming rings earn less than honest accounts with equal stake |
| 1 Devnet | 3–9 | Chain with all core modules, indexer, API, minimal web client | 30 days without halts; 1,000 TPS social ops; internal audit of x/rewards |
| 2 Incentivized testnet | 9–15 | Real users try to break it | 2,000+ testers; no open critical bugs; two external audits |
| 3 Mainnet beta | 15–21 | Launch with guardrails | 90 days no consensus failure; < 5% of pool flagged as farming; 10,000 MAU verified humans |
| 4 Open network | 21–30 | Decentralize and grow | Core team < 20% governance weight; 3+ independent frontends |

---

## First task: Phase 0 simulator

**Goal:** an open-source Python simulator that replays 12 months of real Hive activity under Hive's reward rules and under Commons' rules, and compares how concentrated rewards are.

### Steps
1. Write `SPEC.md`: weight formula, pair decay, per-voter weekly normalization, discovery rewards, ring detection, post-age decay.
2. Pull 12 months of votes, posts, payouts, follows and account stake from HiveSQL into local PostgreSQL (or Parquet).
3. Implement Hive's payout rules as the baseline and check it against actual on-chain payouts (within a few percent).
4. Implement Commons' rules. Personhood tier is unknown for Hive accounts, so make it a pluggable assumption (e.g., account age + activity heuristic) and report results under several assumptions.
5. Add adversarial agents with equal budgets: self-voters, voting rings, vote buyers, sybil farms.
6. Produce a report: top-1% / top-10% pool share, Gini coefficient, earnings of each adversary type vs honest accounts, sensitivity to `C` and `δ`.

### Acceptance criteria
- Baseline reproduces actual Hive payouts closely enough to trust the comparison.
- Under Commons rules: top 1% of accounts capture < 15% of the pool.
- Every adversary type earns less than an honest account with the same stake.
- Results are reproducible from one command; parameters live in a config file.

### Constraints
- Python 3.11+, pandas, Mesa (or plain Python if simpler), PostgreSQL.
- Deterministic: same input and config → same output.
- No secrets in the repo; HiveSQL credentials via environment variables.

## Known risks / open questions
- Cold start: rewards don't create readers. Plan cross-posting (Hive, Nostr, Bluesky) and a few deep niche communities.
- Personhood can be gamed (vouch rings, bought stamps).
- Juries could be captured or too slow.
- Ring detection may misfire on legitimate tight-knit communities.
- If stake buys no editorial power, what drives demand for COM? (Yield, fees, stake-chamber governance, tips.)
- Regulatory exposure, including in Canada; legal review before any token sale.
- Engagement can still be bought off chain; the design makes it expensive, not impossible.
