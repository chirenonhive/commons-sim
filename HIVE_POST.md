<!--
Title: I replayed 12 months of Hive votes under a different reward system. Here's what broke.
Suggested community: Hive Devs (hive-139531)
Suggested tags: hive-139531 dev tokenomics governance blockchain
Thumbnail: https://raw.githubusercontent.com/chirenonhive/commons-sim/main/results/figures/lorenz_hive.png
-->

# I replayed 12 months of Hive votes under a different reward system. Here's what broke.

A few weeks ago I wrote down a design for **Commons**, a social chain that keeps what works on Hive (free transactions, readable accounts, a treasury, open frontends) but rebuilds the reward layer around one idea: **likes are free, stake earns yield and security, and stake does not decide who gets paid.**

Before writing a single line of chain code, I wanted to know whether that design survives contact with real data and with people trying to game it. So Phase 0 was a simulator, and this post is its results, the good parts and the parts that failed.

Everything is open source: **https://github.com/chirenonhive/commons-sim**

## What I did

1. **Wrote the mechanism down as an exact spec** ([SPEC.md](https://github.com/chirenonhive/commons-sim/blob/main/SPEC.md)): like weights, a fixed weekly budget per voter, decay when the same voter keeps liking the same author, ring detection, and reputation.
2. **Pulled 12 months of Hive activity** (Dec 2025 – Dec 2026) from the public HafSQL database: 73 million votes, 1.38 million posts and comments, every payout. Thanks @mahdiyari for keeping that database public.
3. **Checked the data against reality.** A post's rshares and its actual payout correlate at 0.95 per post and 0.9999 per author, so the replay reproduces what Hive really paid.
4. **Replayed the same 71 million upvotes under Commons rules** and compared who gets paid.
5. **Attacked the design** in a synthetic world of 2,000 simulated users: self-voters, voting rings, sybil farms, like buyers and a bot that likes every new post first.

## Result 1: rewards are far less concentrated

Same likes, same people, different rules:

| Rules | Top 1% of authors get | Largest single author gets |
| --- | --- | --- |
| Hive, actual payouts | **34.5%** | 3.1% |
| Commons v0.1 | **19.1%** | 0.29% |

![Who gets the rewards](https://raw.githubusercontent.com/chirenonhive/commons-sim/main/results/figures/lorenz_hive.png)

One caveat that surprised me: **85 accounts whose payouts go 100% to beneficiaries took 32.8% of all Hive post value**, most of it funding the HBD stabilizer. Those are protocol money flows, not creators, so I excluded them on both sides. Counting them, Hive's top 1% is at 55.6%.

Under Commons, **stake barely matters any more**: changing how much stake can count (from 2× to 8× a stakeless human) moves the top-1% share by 0.1 point. What remains is authors with thousands of distinct likers who post hundreds of times a year. That is popularity, not whales.

My target was under 15%, and **v0.1 misses it** at 19.1%. I don't want a hard cap on what any author can earn, so the remaining lever is how fast repeated likes from the same person lose weight. A stronger decay gets to 16.9%.

## Result 2: most Hive-style farming stops paying

Gain over what the same accounts earn behaving honestly:

| Attack | Hive rules | Commons v0.1 |
| --- | --- | --- |
| Self-voting | +28% (+274% for a big account) | +1% |
| Ring of 5 real creators trading likes | +15% (+92%) | +6% (+9%) |
| Ring posting junk only the ring likes | +113% | flagged every week, 88% of the gain removed |
| 20 sock-puppet accounts liking one main account | −14% | loses money unless a verified account costs under ~7 COM/year |
| Bot that likes every new post first | +223% | −28% |
| **Buying likes from real people** | +149% | **+302%** |

![Attack gains](https://raw.githubusercontent.com/chirenonhive/commons-sim/main/results/figures/attack_gain.png)

## What broke (this is the useful part)

- **My original reward formula had a hole.** Normalizing each voter's weekly budget to 100% meant an alt account that only likes one author sent its whole budget there, whatever the decay. Fixed by making each like spend a fixed slice and never redistributing unspent budget.
- **"Discovery rewards" for early likers don't work.** I tried three payout rules. A bot that likes everything within seconds beat honest curators under all three, earning up to 47× its honest income. Bots will always win on speed, so **the feature is gone**.
- **Ring detection hits real communities.** On real data it heavily discounts one large community whose members like about 90% of each other's posts, almost certainly through an auto-vote trail. I decided that's intended: a declared trail looks exactly like an undeclared script, so there's no fair exemption.
- **Buying likes from real people is the big open problem.** A like costs its giver nothing, so selling one is free money. Commons makes an ordinary person's like worth more than on Hive, which makes bought likes worth more too.
  - **Rules on the like data couldn't fix it.** I tried counting "stranger" likes for less: in-community buying got *more* profitable. Flagging authors whose likes mostly come from strangers caught a click farm every week, but missed buyers who pay real community members.
  - **The direction I'm taking is private ballots.** Likes stay public but move no money. Each person splits their weekly pool share in an encrypted ballot they can quietly change, like MACI voting. The ballot fills itself from your likes, so you only open it if you want to, and a 6-of-9 committee counts the ballots so no single party can read them. A seller can take the money and back someone else, and the buyer can never check.
  - **Simulated effect:** a bought like's value falls in proportion to how many sellers quietly back someone else instead. At 25% delivery it's no better than buying votes on Hive, and every other attack stays where it was. How many paid sellers would actually do that can't be simulated; a testnet contest has to measure it. Details: [PRIVATE_ALLOCATION.md](https://github.com/chirenonhive/commons-sim/blob/main/PRIVATE_ALLOCATION.md).

## Ask: break it

The point of publishing now is to find what I missed before anything is built.

- Try an attack. The strategies live in `src/commons_sim/synthetic.py`; add yours and run `uv run python -m commons_sim.experiments`.
- Attack the private-ballot design: find a way for a buyer to check delivery, or a reason sellers wouldn't quietly back someone else. If you've run MACI rounds, I'd like to know whether a tally of ~220,000 voter→author entries a week is realistic.
- Check my numbers. Everything reproduces from the README, with fixed seeds, and the data download needs no account.

Full write-up: [RESULTS.md](https://github.com/chirenonhive/commons-sim/blob/main/RESULTS.md) · Threat model: [THREAT_MODEL.md](https://github.com/chirenonhive/commons-sim/blob/main/THREAT_MODEL.md) · Original design: [whitepaper](https://github.com/chirenonhive/commons-sim/blob/main/Commons%20A%20Social%20Blockchain%20Built%20on%20Hive%27s%20Lessons.md)

A flagged cluster in this data is a statistical pattern, not proof that anyone did something wrong, and I've deliberately not named any community or account beyond the protocol funding flows.
