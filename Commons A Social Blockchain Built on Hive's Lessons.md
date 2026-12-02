# Commons: A Social Blockchain Built on Hive's Lessons

Dec 1, 2026 · @Yan Morand

## The concept in brief

Commons is a social blockchain that separates money from speech: likes and flags cost nothing and carry no payout weight on their own, while creator income comes from fans who pay directly plus a protocol pool weighted by verified humans, not by stake.

Hive's core problems trace back to one design choice inherited from Steem: stake buys both influence over rewards and influence over visibility. That single lever produces vote selling, self-voting rings, whale downvote wars, a trending page that reflects money rather than interest, and governance that a few dozen accounts control. Commons keeps what works on Hive (free transactions, fast blocks, human-readable accounts, a community treasury, open frontends) and rebuilds the reward and governance layers so stake earns yield and security, but not editorial power.

Three principles drive every design decision below:

1. **One human, bounded weight.** Influence over rewards scales with personhood and reputation, and stake enters only through a square root with a hard cap.
2. **Disagreement is not punishment.** Users can mute, filter and rate, but only an accountable moderation process can remove anyone's income.
3. **Real revenue before inflation.** Creators are paid mostly by readers and by protocol fees; emission is small, falling, and not the main reward source.

No design fixes every flaw. The Risks section names the trade-offs this one makes, and the places where it is betting on unproven mechanisms.

## Hive's flaws and the Commons fix

Thirteen recurring problems, grouped by root cause. Most stem from stake-weighted curation and from paying creators out of inflation. Hive users still raise the downvote and whale complaints in 2026 ([example thread](https://stemgeeks.net/@fullcoverbetting/hive-in-2026-a-small)).

| Flaw on Hive | Root cause | Commons fix |
| --- | --- | --- |
| Whales decide what earns | Payout weight is linear in Hive Power | Weight = personhood × reputation × √stake, capped per account |
| Vote selling, bid bots, delegation-for-votes | Curation rewards pay voters a share of what they upvote | No curation rewards; small discovery rewards only for early picks later liked by unrelated accounts |
| Self-voting and voting rings | Pairs of accounts can upvote each other forever at full weight | Self-likes weigh zero; weight decays per author–voter pair; ring detection in payout math |
| Downvote wars, "bully" flags | Downvotes remove rewards and need no justification | No reward-removing downvotes; categorized flags go to staked moderation juries with appeal |
| Negative reputation traps new users | Reputation falls with stake-weighted downvotes and never recovers | Reputation only falls through upheld jury rulings and decays back toward neutral |
| Only the first 7 days pay | Payout window closes after 7 days | Weekly epochs pay on engagement across all content age, with a recency curve |
| Constant sell pressure | Rewards are minted inflation; authors sell to cash out | Emission starts at 3% and falls to 1%; most creator income is reader-paid |
| Account creation costs and confusing RC | Accounts need claim tokens or HIVE; actions need resource credits | Apps sponsor free accounts; fees abstracted to the app; daily free-action allowance per verified human |
| Four keys and a master password | Key hierarchy built for 2016 wallets | Passkeys, session keys per app, social recovery via guardians |
| 13-week power-down | Long unbonding protects curation, not consensus | 14-day unbonding for validators' delegators; instant exit with a burn penalty |
| Top-20 witnesses elected by large stakeholders | One stake-weighted chamber with 30 votes per account | Validator cap per operator plus a second governance chamber of verified humans |
| Illegal or regretted content is permanent | Full post bodies stored on chain | Chain stores hashes; bodies live in a storage layer that supports author deletion and legal takedown |
| No private messaging, all wallets public | No encryption layer at the protocol level | MLS-encrypted DMs and subscriber-only posts by default in the reference client |

## Identity and onboarding

A new user should be posting within 60 seconds with no wallet, no seed phrase and no purchase. Sybil resistance comes later, as an upgrade the user chooses because it raises their earning weight.

**Accounts**

- Human-readable names (3–16 chars), registered on chain. Short names (under 6 chars) cost a fee that is burned, which stops squatting.
- Account creation is sponsored by the app the user signs up through. Apps prepay a pool of account slots; abuse costs the app, not the network.
- Hive users can claim their same name by signing a message with their Hive posting key during a 12-month reservation window.

**Keys and recovery**

- Login with a passkey (WebAuthn) bound to the device; no master password.
- Each app receives a scoped session key (for example: post and like only, 30-day expiry, no transfers). Revocable from any client.
- Social recovery: the user picks 3–5 guardians (friends, a hardware key, or a recovery service); any 3 can rotate the owner key after a 72-hour delay the owner can cancel.

**Personhood tiers**

Earning weight depends on how strongly an account is tied to one human. Tiers are pluggable attestations, and none of them requires government ID.

| Tier | How it is reached | Reward weight multiplier |
| --- | --- | --- |
| 0 – Unverified | Sponsored signup only | 0 (can post, like, and receive tips) |
| 1 – Vouched | 3 vouches from Tier 2+ accounts, who lose reputation if the account is later proven a sybil | 0.5 |
| 2 – Established | 90 days of activity plus one external stamp (e.g. a Gitcoin Passport-style score, a verified domain, or an in-person meetup check-in) | 1.0 |
| 3 – Anchored | Tier 2 plus a bonded deposit that is slashed if a jury finds the account is a duplicate | 1.0, plus eligibility for moderation juries and the human chamber |

**Fees and free actions**

- Every Tier 1+ account gets a daily allowance of free actions (posts, comments, likes), sized by the network's spare capacity.
- Beyond that, apps can sponsor fees for their users, or users pay a tiny fee in COM. No resource-credit math is shown to anyone.

## Rewards and token economics

Creators earn from three sources, in this intended order of size: direct reader payments, a fee-funded Creator Pool, and a shrinking emission top-up. The token (working name COM) secures the chain and pays fees; it does not buy editorial weight.

**1. Direct income (target: over 50% of creator earnings by year 3)**

- One-tap tips in COM or a bridged stablecoin (USDC over IBC), with no protocol cut.
- Recurring subscriptions with subscriber-only posts (the Substrat.io model, built in at the protocol level).
- Paid unlocks for single posts, and revenue splits between co-authors set at publish time.

**2. Creator Pool (distributed weekly)**

Funded by: 100% of promoted-post fees, 50% of name-registration fees, 2% of subscription volume (opt-in, in exchange for pool eligibility), and the emission share below. Each like carries a weight:

```latex
w_{v \to p} = T_v \cdot R_v \cdot \min\left(\sqrt{S_v},\ C\right) \cdot \delta^{\,n_{v,a}}
```

T is the voter's personhood multiplier, R their reputation (0.5–1.5), S their staked COM, C a cap set by governance, and n the number of times this voter has already liked author a in the last 30 days (δ ≈ 0.8). Each voter's weekly weights are normalized, so a voter splits a fixed budget rather than spending a recharging power bar. A post's share of the pool is the sum of its weights after ring detection removes clusters of accounts that mostly like each other.

**3. Discovery rewards (replaces curation rewards)**

5% of the pool goes to the first 20 likers of posts that later receive likes from accounts at least 3 hops away in the follow graph. Liking your friends pays nothing extra; spotting good work early does.

**Long-tail payouts**

Every post stays eligible forever. Weight per like decays with post age on a 30-day half-life, so tutorials and reference posts keep earning a little each week.

**Supply and emission**

| Year | Annual emission | Split |
| --- | --- | --- |
| 1 | 3.0% | 40% validators and stakers, 40% Creator Pool, 20% treasury |
| 2 | 2.5% | same |
| 3 | 2.0% | same |
| 4+ | 1.0% floor | governance may lower, never raise above 2% |

Promoted-post fees and short-name fees are burned or pooled, so net supply can fall once usage is high. There is no algorithmic stablecoin: HBD-style designs add depeg risk that a social network does not need.

## Moderation and reputation

Only a jury ruling can cut someone's rewards or reputation; individual users can hide content for themselves and for anyone who subscribes to their filter lists.

**Three layers**

1. **Personal:** mute, block, and keyword filters. Instant, private, no effect on the author's earnings.
2. **Shared filter lists:** anyone can publish a list ("known spam", "NSFW", "crypto shills"). Clients and communities subscribe to lists they trust. Lists affect visibility only.
3. **Protocol flags:** four categories that can affect payouts: spam/farming, plagiarism, illegal content, and sybil/duplicate account. Filing a flag requires a small bond, returned if the flag is upheld.

**How a flag is judged**

1. A flagged post's pending rewards are held, not removed.
2. Seven Tier 3 jurors are drawn at random, weighted by reputation, excluding anyone within 2 hops of either party in the follow graph.
3. Jurors see the evidence and vote within 72 hours. Majority wins; jurors who vote with the majority earn a fee, and persistent outliers lose juror eligibility.
4. Either side can appeal once to a 15-juror panel by doubling the bond.
5. Upheld: rewards go back to the pool, reputation drops, the flagger's bond is returned. Rejected: rewards are released and the flagger loses the bond.

**Communities**

Communities keep their own moderators, rules and pinned posts, as on Hive today. Community mods can remove posts from the community feed but cannot touch author payouts; they escalate to protocol flags for that.

**Reputation**

- Starts at 1.0. Rises slowly with likes from distinct, unrelated verified accounts. Falls only through upheld jury rulings.
- Drifts back toward 1.0 by 10% per month, so a past mistake does not follow someone forever.
- Shown as a band (New, Regular, Trusted) rather than a precise score, to avoid score-chasing.

## Governance

Two chambers must both approve protocol upgrades and large treasury grants: a stake chamber that protects the money, and a human chamber that protects the users.

| Decision | Stake chamber (COM-weighted) | Human chamber (Tier 3, one vote each) |
| --- | --- | --- |
| Protocol upgrade (hard fork) | 2/3 of voting stake, 20% quorum | Simple majority, 10% quorum |
| Treasury grant under 50,000 COM | Simple majority | Not required, but can veto with 2/3 within 7 days |
| Treasury grant of 50,000 COM or more | Simple majority | Simple majority |
| Change to reward parameters (C, δ, emission split) | Simple majority | Simple majority |
| Emergency security patch | Validator 2/3 signoff, ratified by both chambers within 30 days | Ratification only |

**Validators**

- Nominated proof of stake on CometBFT, starting with 50 active validators and growing to 100.
- No operator may run more than 2 validators, and no single validator may hold more than 5% of bonded stake; delegations above the cap are refused, which pushes stake toward smaller operators.
- Each staker splits delegation across up to 16 validators, and voting power is the sum of delegations with no per-vote multiplier, so one large account cannot fill a whole slate as on Hive's 30-vote system.
- Downtime and double-signing are slashed (0.1% and 5%).

**Treasury**

- Receives 20% of emission plus 50% of name fees. Funds grants, audits, core development and the bug bounty.
- Grants pay out in monthly milestones, and either chamber can stop a grant that misses two milestones.

## Content storage, deletion and privacy

The chain stores who said what and when (a content hash, author, timestamp, metadata); the words and media live in a separate storage layer, so posts can be deleted or taken down without breaking the ledger.

**Storage**

- Post bodies and media are content-addressed (IPFS-compatible CIDs) and pinned by a network of storage nodes paid from storage fees. Text is pinned for free; media above a monthly allowance costs a small fee.
- Frontends verify every body against its on-chain hash, so no node can alter a post undetected.
- Edits create a new version linked to the previous hash; the history is visible.

**Deletion and takedown**

- An author can tombstone a post: the hash stays, storage nodes drop the body, and compliant clients show "deleted by author".
- Storage nodes in each jurisdiction can refuse to serve content that is illegal there, and they publish a transparency log of what they dropped and why.
- Anyone can still keep a copy they already have; the design limits distribution, not memory. This is a deliberate trade-off against Hive's full immutability.

**Privacy**

- Direct and group messages use the MLS protocol (end-to-end encrypted, forward secrecy). Only encrypted blobs touch storage; the chain sees nothing.
- Subscriber-only posts are encrypted with a rotating key shared with active subscribers.
- Shielded transfers (amounts and parties hidden) are a Phase 4 research item, not a launch promise, because they raise compliance questions for exchanges.

## Architecture

&#91;embedded content: Commons architecture · 5 layers\]

Clients sign transactions straight to the chain and upload bodies to storage; everything users read is served from an indexer that replays both, so no frontend depends on a single API node.

| Layer | Stack | Notes |
| --- | --- | --- |
| Chain | Go, Cosmos SDK, CometBFT | Six custom modules; staking, governance and IBC come from the SDK |
| Storage | IPFS-compatible nodes (Kubo or Helia), paid pinning | Text pinned free; media billed per GB-month above an allowance |
| Indexer | PostgreSQL, Go or TypeScript block replayer | Same idea as Hive's HAF: SQL views anyone can run |
| API | TypeScript (Node.js, Fastify), GraphQL | Open source so any frontend can self-host |
| Clients | Next.js web, Expo (React Native) mobile, published SDK | Reference client ships with DMs, filter lists and jury UI |
| Simulator | Python (pandas, Mesa) on HiveSQL data | Lives on as the test harness for every parameter change |

## Development plan

Five phases over about 30 months, each ending at a gate that must pass before the next phase starts. The riskiest pieces (reward math and personhood) are simulated and attacked before any chain code is frozen.

| Phase | Months | Goal | Key deliverables | Exit gate |
| --- | --- | --- | --- | --- |
| 0 – Spec and simulation | 0–3 | Prove the reward design resists farming on paper | Protocol spec v0.1; Python agent-based simulator replaying 12 months of Hive vote data (via HiveSQL) under Commons rules; threat model | Simulated top-1% accounts capture under 15% of the pool (vs Hive's actual share); farming rings earn less than honest accounts with the same stake |
| 1 – Devnet | 3–9 | Working chain with all core modules | Cosmos SDK chain with x/names, x/social, x/rewards, x/personhood, x/moderation, x/treasury; passkey + session-key auth; Postgres indexer; TypeScript API; minimal web client | 4-validator devnet runs 30 days without halts; 1,000 TPS of social ops in load tests; internal audit of x/rewards |
| 2 – Incentivized testnet | 9–15 | Real users try to break it | Public testnet with bug bounty and "farm us" contest; storage nodes; mobile app (Expo); jury system live; Hive name-claim tool | 2,000+ testers; no unresolved critical bugs; two external audits (chain + rewards math); jury median time under 72 h |
| 3 – Mainnet beta | 15–21 | Launch with guardrails | Genesis and token distribution; 50 validators; Creator Pool live with conservative cap C; tips and subscriptions; DHF-style treasury | 90 days without consensus failure; under 5% of pool flagged as farming; 10,000 monthly active verified humans |
| 4 – Open network | 21–30 | Decentralize and grow | Human chamber goes live; IBC bridge and stablecoin tips; third-party frontend SDK; encrypted DMs; shielded-transfer research | Core team holds under 20% of governance weight; 3+ independent frontends with real traffic |

**Token distribution (proposal)**

- 40% community: Creator Pool bootstrap and testnet rewards, released over 4 years.
- 20% treasury, governed on chain.
- 15% core team and early builders, 1-year cliff, 4-year vest.
- 15% fundraising (strategic and public sale), 1-year lock.
- 10% Hive community airdrop, capped at the same amount per verified account rather than proportional to Hive Power, so Hive's stake concentration does not carry over.

**Why build a new chain rather than fork Hive**

Forking hived (C++) keeps the codebase but also keeps the account model, the RC system and the reward math, which are the parts being replaced. The Cosmos SDK gives mature consensus (CometBFT), staking, governance and IBC out of the box, so the team writes only the social modules. Substrate is a credible alternative; an Ethereum L2 would launch faster but brings sequencer centralization and per-action fees, the two things Hive users value not having.

## Team, budget and funding

A full build needs about 14 people at peak and roughly US$5–6 million over 30 months; a lean path can reach the Phase 0 gate with 1–2 people and almost no money.

| Role | Phase 0 | Phase 1–2 | Phase 3–4 |
| --- | --- | --- | --- |
| Protocol / Go engineers (Cosmos SDK) | 1 | 3 | 4 |
| Mechanism designer / economist | 1 | 1 | 1 |
| Indexer and API (TypeScript, Postgres) | – | 2 | 2 |
| Web and mobile clients | – | 2 | 3 |
| Security engineer | – | 1 | 1 |
| DevOps / validator relations | – | 1 | 1 |
| Community and trust-and-safety lead | – | 1 | 2 |
| **Total** | **2** | **11** | **14** |

Budget assumptions: blended cost of US$150k per person-year, about 29 person-years in total (US$4.4M), plus about US$600k for three external audits and US$300k for bug bounties and testnet rewards, for US$5.3M before contingency. Figures are rough planning numbers, not quotes.

**Funding path**

1. Phase 0 self-funded or via a small ecosystem grant (Cosmos and public-goods grant programs fund exactly this kind of mechanism research).
2. Publish the simulator results openly; they are the pitch. A design that measurably beats Hive on reward concentration is fundable.
3. Strategic seed round of US$2–3M at the Phase 1 start, with the token allocation in the distribution table above.
4. Public sale only after the incentivized testnet passes its gate.

**Lean path for a solo developer**

Phase 0 needs Python, HiveSQL access and the mechanism spec, not a team. A single developer with Hive and Node.js experience can build the simulator, publish results, and use them to recruit a Go engineer and a mechanism designer before committing to the chain.

## Risks and what this design does not fix

The biggest risk is not technical: a new social chain needs readers, and Hive itself struggles to attract new users. Every mechanism below can also fail in specific ways.

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| Cold start: no audience | Creators go where readers are; rewards alone do not create readers | Cross-post to and from Hive, Nostr and Bluesky; fund 3–5 niche communities (gaming, 3D printing, dev) deeply rather than many thinly |
| Personhood can be gamed | Vouch rings and bought stamps can fake humans at scale | Bonded Tier 3, slashing vouchers, sybil juries, and capping total weight of any vouch cluster |
| Juries get captured or are too slow | A coordinated group could rule for its friends | Random draw excluding graph neighbors, appeal panel, juror outlier tracking, public rulings |
| Ring detection misfires | Legitimate tight-knit communities could look like farming rings | Detection reduces weight rather than zeroing it; affected authors can appeal to a jury |
| Stake holders lose interest | If stake buys no editorial power, why buy COM? | Staking yield, fees, governance in the stake chamber, and demand from tips and subscriptions |
| Regulatory exposure | Tokens, fees and moderation draw legal attention, including in Canada | Legal review before any sale; no securities-style promises; storage nodes handle jurisdictional takedowns |
| Scope too large | Five novel systems at once is how projects stall | Phase gates; ship the reward model first and cut DMs or shielded transfers if needed |

**Flaws this design keeps or only reduces**

- Engagement can still be bought off chain (paying real humans to like). The pair-decay and graph-distance rules make it expensive, not impossible.
- Reader-paid income favors creators who already have an audience; the Creator Pool softens this but does not remove it.
- Deletion is only as good as storage-node compliance and readers' local copies.
- Two chambers make governance slower. That is intentional, but it will frustrate people during urgent decisions.

## Success metrics and first 30 days

Commons succeeds if rewards are spread more evenly than on Hive and new users stay; token price is deliberately not a target.

| Metric | Target by end of Phase 4 |
| --- | --- |
| Share of Creator Pool earned by top 1% of authors | Under 15% |
| Share of creator income from direct reader payments | Over 50% |
| 90-day retention of new verified users | Over 25% |
| Median time to first reward for a new Tier 1 user | Under 14 days |
| Jury rulings overturned on appeal | Under 10% |
| Validators needed to halt the chain (Nakamoto coefficient) | 12 or more |

**First 30 days**

- [ ] Write a 10-page mechanism spec covering the weight formula, pair decay, discovery rewards and ring detection.
- [ ] Pull 12 months of Hive votes, payouts and follows from HiveSQL into Postgres.
- [ ] Build the simulator in Python: replay Hive activity under Hive rules first, then Commons rules, and compare concentration.
- [ ] Add adversarial agents: self-voters, rings, vote buyers and sybil farms, each with the same budget.
- [ ] Publish results and the open-source simulator as a Hive post and a repo, and ask the community to attack the design.
