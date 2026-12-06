# Commons: A Social Blockchain Built on Hive's Lessons (v2)

Dec 3, 2026 · @Yan Morand · Version 2, after Phase 0

**What changed from v1.** v1 (Dec 1, 2026) was the starting design. Phase 0 replayed 12 months of
real Hive votes under it, attacked it with simulated adversaries and two red-team rounds, and
changed the reward layer in eight places: the stake curve, how a voter's budget is spent, pair
decay (δ 0.8 → 0.6, counted per person), ring detection, discovery rewards (removed), private
receipt-free ballots (new), who earns (persons, not accounts) and the Tier 1 vouching rules. The
Phase 0 gates were restated after measurement. Everything else (identity, moderation, governance,
storage, architecture) is unchanged except where the reward changes touch it. Details:
[SPEC.md](SPEC.md) (rule v0.4), [RESULTS.md](RESULTS.md), [PHASE0_REVIEW.md](PHASE0_REVIEW.md).

## The concept in brief

Commons is a social blockchain that separates money from speech: likes and flags cost nothing and
carry no payout weight on their own, while creator income comes from fans who pay directly plus a
protocol pool that verified humans split through a private weekly ballot, weighted by personhood,
not by stake.

Hive's core problems trace back to one design choice inherited from Steem: stake buys both
influence over rewards and influence over visibility. That single lever produces vote selling,
self-voting rings, whale downvote wars, a trending page that reflects money rather than interest,
and governance that a few dozen accounts control. Commons keeps what works on Hive (free
transactions, fast blocks, human-readable accounts, a community treasury, open frontends) and
rebuilds the reward and governance layers so stake earns yield and security, but not editorial
power.

Four principles drive every design decision below:

1. **One human, bounded weight.** Influence over rewards scales with personhood and reputation.
   Stake can raise a human's weight to at most 4× that of a human with no stake.
2. **Disagreement is not punishment.** Users can mute, filter and rate, but only an accountable
   moderation process can remove anyone's income.
3. **Real revenue before inflation.** Creators are paid mostly by readers and by protocol fees;
   emission is small, falling, and not the main reward source.
4. **Measure before freezing.** Every reward rule is replayed on real data and attacked before it
   is written into chain code, and every rule change re-runs the attack battery.

No design fixes every flaw. The Risks section names the trade-offs this one makes, the attacks
that still pay, and the places where it is betting on unproven mechanisms.

## Hive's flaws and the Commons fix

Thirteen recurring problems, grouped by root cause. Most stem from stake-weighted curation and
from paying creators out of inflation. Hive users still raise the downvote and whale complaints in
2026 ([example thread](https://stemgeeks.net/@fullcoverbetting/hive-in-2026-a-small)).

| Flaw on Hive | Root cause | Commons fix |
| --- | --- | --- |
| Whales decide what earns | Payout weight is linear in Hive Power | Weight = personhood × reputation × a stake factor between 1 and 4 |
| Vote selling, bid bots, delegation-for-votes | Curation rewards pay voters a share of what they upvote | No curation or discovery rewards. Payout weight comes from a private weekly ballot that a buyer can't verify |
| Self-voting and voting rings | Pairs of accounts can upvote each other forever at full weight | Self-likes weigh zero, per person; weight decays per voter–author pair; reciprocity discount; ring detection in the payout math |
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

**What Phase 0 measured.** On the same 71 million real Hive likes, Hive's actual payouts gave the
top 1% of authors 34.5% of post rewards (55.6% counting accounts that route their payouts to
protocol funds). Commons rules give them 16.84%, and the largest single author gets 0.25% instead
of 3.06%. In a simulated world with adversaries, the attacks that dominate Hive stop paying: at
10,000 COM of capital, self-voting gains +1.3% over behaving honestly (Hive rules: +28%), a ring of
five real creators +2.8% (Hive: +15%), a camouflaged ring +4.0% (Hive: +10%), and a bot that likes
everything first loses 27% (Hive: +223%). Like-buying from real humans is the exception (Risks).

## Identity and onboarding

A new user should be posting within 60 seconds with no wallet, no seed phrase and no purchase.
Sybil resistance comes later, as an upgrade the user chooses because it lets them earn from the
pool and raises their voting weight.

**Accounts**

- Human-readable names (3–16 chars), registered on chain. Short names (under 6 chars) cost a fee
  that is burned, which stops squatting.
- Account creation is sponsored by the app the user signs up through. Apps prepay a pool of account
  slots; abuse costs the app, not the network.
- Hive users can claim their same name by signing a message with their Hive posting key during a
  12-month reservation window.

**Keys and recovery**

- Login with a passkey (WebAuthn) bound to the device; no master password.
- Each app receives a scoped session key (for example: post and like only, 30-day expiry, no
  transfers). Revocable from any client.
- Social recovery: the user picks 3–5 guardians (friends, a hardware key, or a recovery service);
  any 3 can rotate the owner key after a 72-hour delay the owner can cancel.

**Personhood tiers**

Earning and voting weight depend on how strongly an account is tied to one human. Tiers are
pluggable attestations, and none of them requires government ID.

| Tier | How it is reached | Voting weight multiplier | Earns from the pool |
| --- | --- | --- | --- |
| 0 – Unverified | Sponsored signup only | 0 (can post, like and receive tips) | No |
| 1 – Vouched | 3 vouches from Tier 2+ accounts. Each voucher has a limited number of vouches and posts a bond per vouch, slashed if the account is proven a sybil | 0.5 | Yes |
| 2 – Established | 90 days of activity plus one external stamp (e.g. a Gitcoin Passport-style score, a verified domain, or an in-person meetup check-in) | 1.0 | Yes |
| 3 – Anchored | Tier 2 plus a bonded deposit that is slashed if a jury finds the account is a duplicate | 1.0, plus eligibility for moderation juries and the human chamber | Yes |

**Persons, not accounts.** The reward rules count persons. A person may run several accounts
(pen-names, a project account), but each is bound to that person permanently. Only the person's
primary account votes with weight, and pair decay, the per-author cap and the self-like rule all
apply to the person behind an account. Without this, pen-names doubled top authors' income on
real data, and free Tier 0 accounts reopened self-voting.

**The price of a person.** Every defense against sybils, paid alt accounts and verifiable
like-buying ends up depending on what one Tier 1 account costs an attacker. Phase 0 measured the
worst case (paid Tier 1 accounts that spend their whole budget liking each other sparsely, which no
detection rule tested catches without hitting honest communities): it pays unless one Tier 1
account costs the attacker at least **16% of the mean yearly Creator Pool per account**. v1's
vouching rule, with no limit per voucher, made the marginal Tier 1 account almost free. The vouch
limit and the bond are sized in Phase 1 from measured Tier 2 prices and detection rates.

**Fees and free actions**

- Every Tier 1+ account gets a daily allowance of free actions (posts, comments, likes), sized by
  the network's spare capacity.
- Beyond that, apps can sponsor fees for their users, or users pay a tiny fee in COM. No
  resource-credit math is shown to anyone.

## Rewards and token economics

Creators earn from two sources, in this intended order of size: direct reader payments and a
fee-funded Creator Pool with a shrinking emission top-up. The token (working name COM) secures the
chain and pays fees; it does not buy editorial weight.

**1. Direct income (target: over 50% of creator earnings by year 3)**

- One-tap tips in COM or a bridged stablecoin (USDC over IBC), with no protocol cut.
- Recurring subscriptions with subscriber-only posts (the Substrat.io model, built in at the
  protocol level).
- Paid unlocks for single posts. Revenue splits between co-authors are set at publish time as the
  post's beneficiaries: up to 8 accounts with fixed shares of what the post earns. A beneficiary's
  own like on the post doesn't count.

**2. Creator Pool (distributed weekly)**

Funded by: 100% of promoted-post fees, 50% of name-registration fees, 2% of subscription volume
(opt-in, in exchange for pool eligibility), and the emission share below.

*Each voter's weekly budget.* A voter v with personhood multiplier T, reputation R (0.5–1.5) and
bonded stake S has a weekly budget

```latex
B_v = T_v \cdot R_v \cdot \sigma(S_v), \qquad \sigma(S) = \min\left(1 + \sqrt{S / 1000},\ 4\right)
```

Every verified human counts at least 1, and the richest counts at most 4. (v1 used
min(√S, C), which gave a verified human with no stake a weight of zero.) Stake is the minimum
bonded stake held during the week, so it can't be passed between accounts mid-week.

*Each like spends a slice of that budget.* A like by v on a post p by author a is worth

```latex
\mathrm{raw}(v, p) = \delta^{\,n_{v,a}} \cdot 0.5^{\,\mathrm{age}(p)/30}, \qquad
w(v, p) = B_v \cdot \frac{\mathrm{raw}(v, p) / 20}{\max\left(1,\ \sum_{q} \mathrm{raw}(v, q) / 20\right)}
```

n is the number of times this person has already liked this author's person in the last 30 days,
and δ = 0.6. Twenty full-weight likes spend the whole budget; fewer likes spend less, and the
unspent part is not redistributed. (v1 scaled every voter's likes up to the full budget, which
made pair decay useless against single-purpose voters such as alts and paid likers: their budget
was scaled back up to 100%.) A voter gives one author at most 25% of their budget in a week. Only
the first like by a voter on a post ever counts, and self-likes weigh zero.

*The private ballot.* The weights above are each voter's **default ballot**: d(v, a), summed per
author. They are computed from public likes, stakes and tiers, so anyone can recompute them. The
money then moves through a private, receipt-free ballot (MACI-style):

- each voter's ballot can lower or drop any author they liked that week, never raise one
  (b(v, a) ≤ d(v, a)), and holds at most 50 authors;
- a voter who never opens it gets exactly the default, so honest users have no chores;
- ballots are encrypted to a 6-of-9 tally committee elected by both governance chambers; a voter
  can change their ballot key secretly, so a seller can take a buyer's money, like publicly, and
  drop the buyer privately, and the buyer can never verify delivery;
- the committee publishes per-author totals with a zero-knowledge proof that they follow from the
  ballots and the rules; the chain checks the proof before paying;
- if the committee stalls, the week's pool is held, never tallied from public likes: retry the
  next week, rotate the committee and re-cast privately the week after, and if that fails too
  spread the pool over the next four weeks.

Joining the ballot is not anonymous (the key is registered by the account), because the circuit
must know which public likes a ballot may draw on. Privacy holds unless 6 of the 9 committee
members collude.

*Ring discounts.* Before the pool is split, two rules computed from the public like graph reduce
weight, never to zero:

- **reciprocity:** the part of a like that is returned like-for-like counts half;
- **clusters:** the like graph of the last 30 days is partitioned by a deterministic,
  exactly specified community-detection algorithm (so every validator computes the same
  partition). A cluster that is both insular (over 70% of its members' likes come from inside)
  and complete (members like over half of each other's posts) has its internal likes cut, down to
  a floor of 20%. A second pass runs on reciprocated likes only, which finds rings hidden inside
  larger honest communities. Accounts that only like into a community can't pull it over the
  thresholds, so outsiders can't grief an honest community into a penalty.

Every reduction is explainable from public data and can be appealed to a jury.

*Who is paid.* The pool is split in proportion to each author's total, among authors whose person
is Tier 1 or above. Tier 0 accounts can post and receive tips but earn nothing from the pool.

**No discovery or curation rewards.** v1 paid 5% of the pool to early likers of posts later liked
by distant accounts. Phase 0 tested it under three payout rules, and a bot that likes every new
post within seconds beat honest readers under all three, gaining +1,355% to +4,597% over its
honest income. Being first is cheap to automate, so any reward for liking early pays bots. Discovery rewards are
dropped for good; distant confirmations only raise the author's reputation, which is capped.

**Long-tail payouts**

Every post stays eligible forever. Weight per like decays with post age on a 30-day half-life, so
tutorials and reference posts keep earning a little each week.

**Supply and emission**

| Year | Annual emission | Split |
| --- | --- | --- |
| 1 | 3.0% | 40% validators and stakers, 40% Creator Pool, 20% treasury |
| 2 | 2.5% | same |
| 3 | 2.0% | same |
| 4+ | 1.0% floor | governance may lower, never raise above 2% |

Promoted-post fees and short-name fees are burned or pooled, so net supply can fall once usage is
high. There is no algorithmic stablecoin: HBD-style designs add depeg risk that a social network
does not need. (Phase 0 studied how the pool is split, not how big it is; the emission schedule
is unchanged from v1 and still a proposal.)

## Moderation and reputation

Only a jury ruling can cut someone's rewards or reputation; individual users can hide content for
themselves and for anyone who subscribes to their filter lists.

**Three layers**

1. **Personal:** mute, block, and keyword filters. Instant, private, no effect on the author's
   earnings.
2. **Shared filter lists:** anyone can publish a list ("known spam", "NSFW", "crypto shills").
   Clients and communities subscribe to lists they trust. Lists affect visibility only.
3. **Protocol flags:** four categories that can affect payouts: spam/farming, plagiarism, illegal
   content, and sybil/duplicate account. Filing a flag requires a small bond, returned if the flag
   is upheld.

**How a flag is judged**

1. A flagged post's pending rewards are held, not removed.
2. Seven Tier 3 jurors are drawn at random, weighted by reputation, excluding anyone within 2 hops
   of either party in the follow graph.
3. Jurors see the evidence and vote within 72 hours. Majority wins; jurors who vote with the
   majority earn a fee, and persistent outliers lose juror eligibility.
4. Either side can appeal once to a 15-juror panel by doubling the bond.
5. Upheld: rewards go back to the pool, reputation drops, the flagger's bond is returned.
   Rejected: rewards are released and the flagger loses the bond.

Juries also judge sybil cases (which slash vouch bonds) and appeals against ring discounts. Their
rulings are the labels that tell farming rings from tight honest communities, which graph rules
alone can't do.

**Communities**

Communities keep their own moderators, rules and pinned posts, as on Hive today. Community mods
can remove posts from the community feed but cannot touch author payouts; they escalate to
protocol flags for that.

**Reputation**

- Starts at 1.0. Rises slowly with likes from distinct, unrelated verified accounts (at least 3
  hops away in the interaction graph of likes and follows, with an established history). Capped
  at 1.5. Falls only through upheld jury rulings.
- Drifts back toward 1.0 by 10% per month, so a past mistake does not follow someone forever.
- Shown as a band (New, Regular, Trusted) rather than a precise score, to avoid score-chasing.

## Governance

Two chambers must both approve protocol upgrades and large treasury grants: a stake chamber that
protects the money, and a human chamber that protects the users.

| Decision | Stake chamber (COM-weighted) | Human chamber (Tier 3, one vote each) |
| --- | --- | --- |
| Protocol upgrade (hard fork) | 2/3 of voting stake, 20% quorum | Simple majority, 10% quorum |
| Treasury grant under 50,000 COM | Simple majority | Not required, but can veto with 2/3 within 7 days |
| Treasury grant of 50,000 COM or more | Simple majority | Simple majority |
| Change to reward parameters (stake cap, δ, ring thresholds, emission split) | Simple majority | Simple majority |
| Election of the 9-member tally committee | Simple majority | Simple majority |
| Emergency security patch | Validator 2/3 signoff, ratified by both chambers within 30 days | Ratification only |

δ is the parameter to guard: with no pair decay (δ = 1), a camouflaged sybil farm gains +130% in
simulation; at δ = 0.6 it gains +2%. Every reward-parameter proposal must ship the attack
battery's results for the new value.

**Validators**

- Nominated proof of stake on CometBFT, starting with 50 active validators and growing to 100.
- No operator may run more than 2 validators, and no single validator may hold more than 5% of
  bonded stake; delegations above the cap are refused, which pushes stake toward smaller
  operators.
- Each staker splits delegation across up to 16 validators, and voting power is the sum of
  delegations with no per-vote multiplier, so one large account cannot fill a whole slate as on
  Hive's 30-vote system.
- Downtime and double-signing are slashed (0.1% and 5%).

**Treasury**

- Receives 20% of emission plus 50% of name fees. Funds grants, audits, core development and the
  bug bounty.
- Grants pay out in monthly milestones, and either chamber can stop a grant that misses two
  milestones.

## Content storage, deletion and privacy

The chain stores who said what and when (a content hash, author, timestamp, metadata); the words
and media live in a separate storage layer, so posts can be deleted or taken down without breaking
the ledger.

**Storage**

- Post bodies and media are content-addressed (IPFS-compatible CIDs) and pinned by a network of
  storage nodes paid from storage fees. Text is pinned for free; media above a monthly allowance
  costs a small fee.
- Frontends verify every body against its on-chain hash, so no node can alter a post undetected.
- Edits create a new version linked to the previous hash; the history is visible. An edit keeps
  the post's id and creation time.

**Deletion and takedown**

- An author can tombstone a post: the hash stays, storage nodes drop the body, and compliant
  clients show "deleted by author".
- Storage nodes in each jurisdiction can refuse to serve content that is illegal there, and they
  publish a transparency log of what they dropped and why.
- Anyone can still keep a copy they already have; the design limits distribution, not memory.
  This is a deliberate trade-off against Hive's full immutability.

**Privacy**

- Direct and group messages use the MLS protocol (end-to-end encrypted, forward secrecy). Only
  encrypted blobs touch storage; the chain sees nothing.
- Subscriber-only posts are encrypted with a rotating key shared with active subscribers.
- Reward ballots are private (above); likes stay public.
- Shielded transfers (amounts and parties hidden) are a Phase 4 research item, not a launch
  promise, because they raise compliance questions for exchanges.

## Architecture

Clients sign transactions straight to the chain and upload bodies to storage; everything users
read is served from an indexer that replays both, so no frontend depends on a single API node.

| Layer | Stack | Notes |
| --- | --- | --- |
| Chain | Go, Cosmos SDK, CometBFT | Six custom modules; staking, governance and IBC come from the SDK |
| Ballot tally | Threshold committee (6 of 9), zk-SNARK tally circuit | Custom circuit for ~220,000 ballot entries a week; proving stack chosen in the Phase 1 spike |
| Storage | IPFS-compatible nodes (Kubo or Helia), paid pinning | Text pinned free; media billed per GB-month above an allowance |
| Indexer | PostgreSQL, Go or TypeScript block replayer | Same idea as Hive's HAF: SQL views anyone can run |
| API | TypeScript (Node.js, Fastify), GraphQL | Open source so any frontend can self-host |
| Clients | Next.js web, Expo (React Native) mobile, published SDK | Reference client ships with DMs, filter lists, the weekly ballot screen and jury UI |
| Simulator | Python (pandas, igraph) on public Hive data (HafSQL) | Built in Phase 0; lives on as the test harness for every parameter change and the source of reference test vectors |

## Development plan

Five phases over about 30 months, each ending at a gate that must pass before the next phase
starts. The riskiest pieces (reward math and personhood) are simulated and attacked before any
chain code is frozen.

| Phase | Months | Goal | Key deliverables | Exit gate |
| --- | --- | --- | --- | --- |
| 0 – Spec and simulation | 0–3 | Prove the reward design resists farming on paper | **Done** (Dec 2026): reward spec (rule v0.4, spec freeze), simulator replaying 12 months of Hive votes, 20 attacker strategies, two red-team rounds, threat model, human test plan | Restated after measurement: top 1% of persons under 17% of the pool and under half of Hive's; attacks gain under 5% over honest behavior or are priced by Tier 1; honest accounts lose under 5% to ring rules. Passed (concentration 16.85%, measured per account), except named attacks (Risks) |
| 1 – Devnet | 3–9 | Working chain with all core modules | Cosmos SDK chain with x/names, x/social, x/rewards, x/personhood, x/moderation, x/treasury; passkey + session-key auth; Postgres indexer; TypeScript API; minimal web client. **Added:** private-ballot tally circuit and collaborative-proving benchmark; vouch limit and bond in x/personhood; Tier 2 price survey and paid personhood red team; ballot usability test | 4-validator devnet runs 30 days without halts; 1,000 TPS of social ops in load tests; internal audit of x/rewards; x/rewards reproduces the reference test vectors exactly; tally proof within 24 h of week close, or the post-epoch fallback adopted openly |
| 2 – Incentivized testnet | 9–15 | Real users try to break it | Public testnet with bug bounty and "farm us" contest; storage nodes; mobile app (Expo); jury system live; Hive name-claim tool. **Added:** "buy likes from us" seller-defection experiment, loyal-fan retention under δ = 0.6, ballot-editing telemetry, jury accuracy on known farms | 2,000+ testers; no unresolved critical bugs; two external audits (chain + rewards math); jury median time under 72 h; seller-defection result in, with its decision rule applied (above 25% delivery, a second like-buying defense before mainnet); flagged clusters that juries clear hold under 1% of the pool |
| 3 – Mainnet beta | 15–21 | Launch with guardrails | Genesis and token distribution; 50 validators; Creator Pool live with a conservative stake cap; tips and subscriptions; DHF-style treasury | 90 days without consensus failure; the attack battery re-run on the release shows no new attack above its gate; 10,000 monthly active verified humans |
| 4 – Open network | 21–30 | Decentralize and grow | Human chamber goes live; IBC bridge and stablecoin tips; third-party frontend SDK; encrypted DMs; shielded-transfer research | Core team holds under 20% of governance weight; 3+ independent frontends with real traffic |

v1's Phase 3 gate "under 5% of pool flagged as farming" is dropped: a falling flagged share can
mean better evasion as easily as less farming.

**Phase 0 in numbers.** The replay used 72.96 million votes, 1.38 million posts and comments and
13,922 authors who received at least one vote (Dec 2025 – Dec 2026, public HafSQL data).
Concentration and ring false positives were measured on that data; attacks were measured in a
synthetic world of 2,000 honest users with the same attacker run twice per seed, once attacking
and once behaving honestly. The full record, including every result that went against the design,
is public: [RESULTS.md](RESULTS.md), [REDTEAM_1.md](REDTEAM_1.md), [REDTEAM_2.md](REDTEAM_2.md),
[PHASE0_REVIEW.md](PHASE0_REVIEW.md).

**Reward spec ready for Phase 1.** Ring detection uses an exactly specified, deterministic
community-detection algorithm with published test vectors (graph in, partition out), so every
validator computes the same partition; re-measuring v0.4 on it changed no simulated attack result
and moved 0.0014% of the replayed pool. The whole reward rule is written out once, in exact
integer arithmetic, with a reference implementation and payout test vectors (likes in, payouts
out) that the chain's x/rewards module must reproduce exactly.

**Token distribution (proposal)**

- 40% community: Creator Pool bootstrap and testnet rewards, released over 4 years.
- 20% treasury, governed on chain.
- 15% core team and early builders, 1-year cliff, 4-year vest.
- 15% fundraising (strategic and public sale), 1-year lock.
- 10% Hive community airdrop, capped at the same amount per verified account rather than
  proportional to Hive Power, so Hive's stake concentration does not carry over.

**Why build a new chain rather than fork Hive**

Forking hived (C++) keeps the codebase but also keeps the account model, the RC system and the
reward math, which are the parts being replaced. The Cosmos SDK gives mature consensus (CometBFT),
staking, governance and IBC out of the box, so the team writes only the social modules. Substrate
is a credible alternative; an Ethereum L2 would launch faster but brings sequencer centralization
and per-action fees, the two things Hive users value not having.

## Team, budget and funding

A full build needs about 14 people at peak and roughly US$5–6 million over 30 months. Phase 0, the
mechanism research, is done.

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

Budget assumptions: blended cost of US$150k per person-year, about 29 person-years in total
(US$4.4M), plus about US$600k for three external audits and US$300k for bug bounties and testnet
rewards, for US$5.3M before contingency. Figures are rough planning numbers, not quotes. The
private-ballot tally adds zero-knowledge circuit and multi-party proving work that v1 did not
plan for; one Phase 1 protocol engineer needs that specialty, and the estimate has not been
redone.

**Funding path**

1. Phase 0: done.
2. Publish the simulator results openly; they are the pitch. The design measurably halves Hive's
   reward concentration on Hive's own data, and the results include what it doesn't fix.
3. Strategic seed round of US$2–3M at the Phase 1 start, with the token allocation in the
   distribution table above.
4. Public sale only after the incentivized testnet passes its gate.

## Risks and what this design does not fix

The biggest risk is not technical: a new social chain needs readers, and Hive itself struggles to
attract new users. Every mechanism below can also fail in specific ways.

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| Cold start: no audience | Creators go where readers are; rewards alone do not create readers | Cross-post to and from Hive, Nostr and Bluesky; fund 3–5 niche communities (gaming, 3D printing, dev) deeply rather than many thinly |
| Like-buying from real humans | If every paid seller delivers, buying likes gains about +124% to +292% over honest behavior in simulation, and no graph rule can tell a paid like from a sincere one | Private ballots make delivery unverifiable. Whether sellers actually defect is tested with real people in Phase 2; above 25% delivery a second defense (jury flags on bought engagement) is added; above 50% the private ballot is reconsidered |
| Personhood can be gamed | Vouch rings and bought stamps can fake humans at scale; every priced attack depends on Tier 1's cost | Vouch limit and bond per vouch sized so a Tier 1 account costs at least 16% of the mean yearly pool per account; bonded Tier 3; sybil juries; Phase 1 price survey and paid red team |
| Private-ballot cryptography | Collaborative proving of the tally across 9 members is research-grade | Phase 1 spike before x/rewards is frozen; fallback: the committee decrypts jointly after the week closes, which is weaker (6 members can then read ballots) and stated openly |
| Juries get captured or are too slow | A coordinated group could rule for its friends | Random draw excluding graph neighbors, appeal panel, juror outlier tracking, public rulings |
| Ring detection misfires | Legitimate tight-knit communities could look like farming rings | Measured on real data: the rules move about 3% of the pool; one community whose members auto-like nearly every member post loses half its pool income. Detection reduces weight rather than zeroing it, outsiders can't push a community over the thresholds, and affected authors can appeal |
| Loyal fans pay for δ = 0.6 | Repeat likes from the same reader count less; on real data 8.8% of authors lose more than 10% against δ = 0.8 | Tips and subscriptions are the channel for loyalty; Phase 2 tracks the affected creators' retention and can move δ to 0.7 |
| Stake holders lose interest | If stake buys no editorial power, why buy COM? | Staking yield, fees, governance in the stake chamber, and demand from tips and subscriptions |
| Regulatory exposure | Tokens, fees and moderation draw legal attention, including in Canada | Legal review before any sale; no securities-style promises; storage nodes handle jurisdictional takedowns |
| Scope too large | Five novel systems at once, now plus a private-ballot tally, is how projects stall | Phase gates; ship the reward model first and cut DMs or shielded transfers if needed |

**Flaws this design keeps or only reduces**

- Engagement can still be bought off chain (paying real humans to like). Private ballots make it
  unverifiable, not impossible; how much that helps depends on how many sellers defect.
- Coordinated rings of real creators keep small gains: rings that like each other in bursts every
  5–12 weeks gain +8% to +16% over honest behavior in simulation, and camouflaged rings about +6%
  at high capital. They need real people with real audiences, and in the simulation the whole ring
  gains 4 to 15 COM a week, where the pool pays 10 COM per account per week.
- Concentration is roughly halved, not solved: the top 1% still take about 17% of the pool on
  Hive's data, mostly authors with thousands of distinct readers. There is deliberately no hard
  cap on what one author can earn.
- Reader-paid income favors creators who already have an audience; the Creator Pool softens this
  but does not remove it.
- Deletion is only as good as storage-node compliance and readers' local copies.
- Two chambers make governance slower. That is intentional, but it will frustrate people during
  urgent decisions.

## Success metrics

Commons succeeds if rewards are spread more evenly than on Hive and new users stay; token price is
deliberately not a target.

| Metric | Target by end of Phase 4 |
| --- | --- |
| Share of Creator Pool earned by the top 1% of persons who received a like | Under 15% |
| Share of creator income from direct reader payments | Over 50% |
| 90-day retention of new verified users | Over 25% |
| Median time to first reward for a new Tier 1 user | Under 14 days |
| Jury rulings overturned on appeal | Under 10% |
| Validators needed to halt the chain (Nakamoto coefficient) | 12 or more |

The Phase 0 gate (17%) is looser than this target on purpose. The replay holds Hive users'
behavior fixed, including curation trails and payout-routing posts that exist only because of
Hive's rules. The 15% target is measured per person on the live network, where those incentives
are gone.
