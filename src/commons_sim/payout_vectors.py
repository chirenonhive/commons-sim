"""Payout test vectors (SPEC_v0.4 §11): scenarios in, expected per-epoch outputs from reference.py.

    uv run python -m commons_sim.payout_vectors      # rewrite vectors/payout/*.json and vectors/age_table.json

Each scenario is built here once and stored explicitly; implementations read the files, never this
generator. Times are seconds from the start of epoch 0, amounts are 18-decimal base units.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from commons_sim.reference import AGE_TABLE, FP, RefParams, _fp, expected_json, run_scenario, scenario_json

H, D = 3_600, 86_400
E = 7 * D
COM = FP
VECTOR_DIR = Path("vectors/payout")


class S:
    """Small builder: accounts, then epochs of posts / likes / ballots."""

    def __init__(self, name: str, description: str, params: RefParams | None = None, engine_divergent: str = ""):
        self.sc = {"name": name, "description": description, "params": (params or RefParams()).to_json(),
                   "accounts": [], "epochs": []}
        if engine_divergent:
            self.sc["engine_divergent"] = engine_divergent
        self._post = 1000

    def acc(self, n: int, tier: int = 2, stake: int = 0, rep: int = FP, person: int | None = None) -> list[int]:
        ids = []
        for _ in range(n):
            i = len(self.sc["accounts"])
            self.sc["accounts"].append({"id": i, "person": i if person is None else person, "tier": tier,
                                        "stake": stake, "rep": rep})
            ids.append(i)
        return ids

    def epoch(self, pool: int = 1000 * COM) -> dict:
        ep = {"pool": pool, "posts": [], "likes": [], "ballots": [], "updates": [], "follows": []}
        self.sc["epochs"].append(ep)
        return ep

    def post(self, ep: dict, author: int, created: int, beneficiaries=None) -> int:
        self._post += 1
        q = {"id": self._post, "author": author, "created": created}
        if beneficiaries:
            q["beneficiaries"] = [{"account": a, "bps": bps} for a, bps in beneficiaries]
        ep["posts"].append(q)
        return self._post

    @staticmethod
    def follow(ep: dict, follower: int, following: int, t: int, op: str = "follow") -> None:
        ep["follows"].append({"follower": follower, "following": following, "t": t, "op": op})

    @staticmethod
    def like(ep: dict, voter: int, post: int, t: int) -> None:
        # whole hours, so the float engine (exact ages) and the spec (ages floored to hours) see the
        # same age; equal times keep insertion (chain) order
        ep["likes"].append({"voter": voter, "post": post, "t": t - t % H})

    def done(self) -> dict:
        for ep in self.sc["epochs"]:
            ep["likes"].sort(key=lambda x: x["t"])  # chain order (stable for equal times)
            ep["follows"].sort(key=lambda x: x["t"])
        return self.sc


def _e0(ep_index: int) -> int:
    return ep_index * E


# --- hand-built scenarios -----------------------------------------------------------------------
def basic_budget():
    s = S("basic_budget", "One like each from voters of every tier and stake level on one post: "
          "B = T * R * sigma(S), sigma = min(1 + sqrt(S / 1000 COM), 4), one like spends raw / 20 of B.")
    v0 = s.acc(1, tier=2)[0]
    v1 = s.acc(1, tier=1)[0]
    v2 = s.acc(1, tier=2, stake=9000 * COM)[0]  # sigma = 4 (cap)
    v3 = s.acc(1, tier=3, stake=2250 * COM)[0]  # sigma = 2.5
    v4 = s.acc(1, tier=0)[0]  # weighs nothing
    v5 = s.acc(1, tier=2, stake=10 * COM)[0]  # sigma = 1.1
    a, a2 = s.acc(2, tier=2)
    ep = s.epoch()
    p, p2 = s.post(ep, a, 0), s.post(ep, a2, 0)
    for i, v in enumerate((v0, v1, v2, v3, v4, v5)):
        s.like(ep, v, p, H + i)
    s.like(ep, v0, p2, 2 * H)
    return s.done()


def normalization():
    s = S("normalization", "Voter 0 gives 30 full-weight likes (U > 1, budget split), voter 1 gives 5 "
          "(spends 5/20 of B, the rest is not redistributed).")
    v0, v1 = s.acc(2)
    authors = s.acc(30)
    ep = s.epoch()
    posts = [s.post(ep, a, 0) for a in authors]
    for i, q in enumerate(posts):
        s.like(ep, v0, q, 10 * H + i)
    for i, q in enumerate(posts[:5]):
        s.like(ep, v1, q, 11 * H + i)
    return s.done()


def pair_decay():
    s = S("pair_decay", "Pair decay over the 30-day window before the epoch plus earlier likes this "
          "epoch: voter 0 likes author 1 five times in epoch 0, twice in epoch 1 and twice in epoch 5, "
          "when the epoch-0 likes have left the window.")
    v, a, b = s.acc(3)
    for e in range(6):
        ep = s.epoch()
        posts = [s.post(ep, a, _e0(e) + k * H) for k in range(5)]
        pb = s.post(ep, b, _e0(e))
        n = {0: 5, 1: 2, 5: 2}.get(e, 0)
        for k in range(n):
            s.like(ep, v, posts[k], _e0(e) + D + k * H)
        s.like(ep, v, pb, _e0(e) + 2 * D)
    return s.done()


def post_age():
    s = S("post_age", "Likes on posts aged 0 h, 1 h, 719 h, 720 h, 721 h, 1,500 h and 9,999 h: the age "
          "factor is AGE_TABLE[h mod 720] shifted right by h div 720.")
    v = s.acc(1)[0]
    authors = s.acc(7)
    ep = s.epoch()
    t = 3 * D
    for a, h in zip(authors, (0, 1, 719, 720, 721, 1500, 9999)):
        q = s.post(ep, a, t - h * H)
        s.like(ep, v, q, t)
    return s.done()


def persons_and_pen_names():
    s = S("persons_and_pen_names", "Person A = accounts 0 (primary) and 1 (pen-name); person B = accounts "
          "2 (primary) and 3 (pen-name). Pen-name likes weigh 0, likes on the voter's own person are "
          "invalid, and pair decay counts per author person across pen-names.")
    a0 = s.acc(1, person=0)[0]
    a1 = s.acc(1, person=0)[0]
    b2 = s.acc(1, person=2)[0]
    b3 = s.acc(1, person=2)[0]
    v4, c5 = s.acc(2)
    ep = s.epoch()
    p2 = [s.post(ep, b2, 0) for _ in range(2)]
    p3 = [s.post(ep, b3, 0) for _ in range(2)]
    p1 = s.post(ep, a1, 0)
    p5 = s.post(ep, c5, 0)
    t = D
    for q in (p2[0], p3[0], p2[1], p3[1]):
        s.like(ep, v4, q, t)
        t += H
    s.like(ep, a1, p2[0], t)  # pen-name voting: weight 0
    s.like(ep, a0, p1, t + 1)  # own person: invalid
    s.like(ep, a0, p3[0], t + 2)
    s.like(ep, a0, p5, t + 3)
    return s.done()


def tier0_author_and_carry():
    s = S("tier0_author_and_carry", "Epoch 0: every like goes to a Tier 0 author, so no weight is "
          "eligible and the whole pool carries over. Epoch 1: a Tier 0 voter's likes weigh nothing; "
          "the Tier 1 author is paid pool + carry. Epoch 2: the Tier 0 author is upgraded (effective "
          "tier update) and earns.")
    v = s.acc(1)[0]
    v0 = s.acc(1, tier=0)[0]
    z = s.acc(1, tier=0)[0]
    a = s.acc(1, tier=1)[0]
    ep = s.epoch()
    s.like(ep, v, s.post(ep, z, 0), H)
    ep = s.epoch()
    s.like(ep, v0, s.post(ep, a, E), E + H)
    s.like(ep, v, s.post(ep, a, E), E + 2 * H)
    ep = s.epoch()
    ep["updates"].append({"id": z, "tier": 1})
    s.like(ep, v, s.post(ep, z, 2 * E), 2 * E + H)
    s.like(ep, v, s.post(ep, a, 2 * E), 2 * E + 2 * H)
    return s.done()


def ballots():
    s = S("ballots", "Private ballots after decryption. Voter 0 (keep_rest): drops author 1, asks author 2 "
          "for 100% of B (clipped to d), lowers author 3 (a later duplicate entry is ignored), names an "
          "author it didn't like (ignored); authors 4 and 5 keep d. Voter 6 (no keep_rest): only author 2 "
          "is kept, lowered. Voter 7 sends no ballot and keeps the default.")
    v0 = s.acc(1)[0]
    authors = s.acc(5)
    v6, v7 = s.acc(2)
    other = s.acc(1)[0]
    ep = s.epoch()
    posts = {a: s.post(ep, a, 0) for a in authors}
    t = H
    for v in (v0, v6, v7):
        for a in authors[: (5 if v == v0 else 3)]:
            s.like(ep, v, posts[a], t)
            t += 60
    ep["ballots"] = [
        {"voter": v0, "keep_rest": True, "entries": [
            {"author": authors[0], "q": 0}, {"author": authors[1], "q": FP}, {"author": authors[2], "q": _fp("0.01")},
            {"author": authors[2], "q": _fp("0.5")}, {"author": other, "q": _fp("0.1")}]},
        {"voter": v6, "keep_rest": False, "entries": [{"author": authors[1], "q": _fp("0.02")}]},
    ]
    return s.done()


def k_cut():
    s = S("k_cut", "Voter 0 likes one post by each of 55 authors with identical weights: only the 50 with the "
          "largest b survive, ties broken toward the lower account id (authors 52-56 are cut). Voter 1 "
          "likes author 56 so it still earns.")
    v0, v1 = s.acc(2)
    authors = s.acc(55)
    ep = s.epoch()
    for a in authors:
        s.like(ep, v0, s.post(ep, a, 0), D)
    s.like(ep, v1, s.post(ep, authors[-1], 0), D + H)
    return s.done()


def per_author_cap():
    p = RefParams(delta=_fp("0.9"))
    s = S("per_author_cap", "With delta = 0.9 (a governance change; the cap can't bind at 0.6), ten likes "
          "on one author sum to 0.33 of B before the cap, so the per-author cap scales them down to "
          "0.25 of B.", params=p)
    v, a, b = s.acc(3)
    ep = s.epoch()
    for k in range(10):
        s.like(ep, v, s.post(ep, a, 0), D + k * H)
    s.like(ep, v, s.post(ep, b, 0), 2 * D)
    return s.done()


def reciprocity():
    s = S("reciprocity", "Accounts 0 and 1 like each other: 0 likes 3 posts of 1, 1 likes 1 post of 0. "
          "recip(0,1) = 1/3 so m_pair = 5/6; recip(1,0) = 1 so m_pair = 1/2. Voter 2 is a control.")
    x, y, z = s.acc(3)
    ep = s.epoch()
    py = [s.post(ep, y, 0) for _ in range(3)]
    px = s.post(ep, x, 0)
    t = H
    for q in py:
        s.like(ep, x, q, t)
        t += H
    s.like(ep, y, px, t)
    s.like(ep, z, py[0], t + H)
    s.like(ep, z, px, t + 2 * H)
    return s.done()


def ring_flagged():
    s = S("ring_flagged", "A ring of 5 likes every post of each other (coverage 1); five outsiders like one "
          "ring post each, so insularity is 40/45 = 0.89 and the ring's internal likes get multiplier "
          "1 - (0.89 - 0.7) / 0.3 = 0.37, in the main pass (core and full community) and the reciprocal "
          "pass alike. Ten outsiders like each other in a chain.")
    ring = s.acc(5)
    out = s.acc(10)
    ep = s.epoch()
    rp = {r: [s.post(ep, r, 0), s.post(ep, r, H)] for r in ring}
    op = {o: s.post(ep, o, 0) for o in out}
    t = D
    for v in ring:
        for a in ring:
            if a != v:
                for q in rp[a]:
                    s.like(ep, v, q, t)
                    t += 1
    for i, o in enumerate(out):
        s.like(ep, o, op[out[(i + 1) % 10]], t)
        s.like(ep, o, op[out[(i + 3) % 10]], t + 1)
        t += 2
    for i, o in enumerate(out[:5]):
        s.like(ep, o, rp[ring[i]][0], t)
        t += 1
    return s.done()


def ring_split_membership():
    s = S("ring_split_membership", "Griefers (accounts 6-11) like every post of an honest 6-member community "
          "that likes itself often but not completely. Louvain puts griefers and community together; the "
          "core (members who receive likes from inside) is judged alone, so the community is not cut, "
          "while the griefers' own likes get the full community's multiplier if it is flagged.")
    com = s.acc(6)
    gri = s.acc(6)
    out = s.acc(6)
    rng = np.random.default_rng(7)
    eps = []
    for e in range(2):
        ep = s.epoch()
        eps.append(ep)
        cp = {c: [s.post(ep, c, _e0(e) + k * H) for k in range(3)] for c in com}
        op = {o: s.post(ep, o, _e0(e)) for o in out}
        t = _e0(e) + D
        for v in com:
            for a in com:
                if a != v:
                    for q in cp[a]:
                        if rng.random() < 0.3:
                            s.like(ep, v, q, t)
                            t += 1
        for g in gri:
            for a in com:
                for q in cp[a]:
                    s.like(ep, g, q, t)
                    t += 1
        for i, o in enumerate(out):
            s.like(ep, o, op[out[(i + 1) % 6]], t)
            s.like(ep, o, cp[com[i]][0], t + 1)
            t += 2
    return s.done()


def ring_hidden_mutual():
    s = S("ring_hidden_mutual", "A 4-member ring (accounts 0-3) likes every post of each other and also likes "
          "many posts of a 12-member host community one way, so the main pass merges ring and host into a "
          "community that is not complete. The reciprocal pass sees only the ring's mutual likes, finds "
          "it insular and complete over the posts liked from inside, and flags it.")
    ring = s.acc(4)
    host = s.acc(8)
    out = s.acc(6)
    rng = np.random.default_rng(11)
    for e in range(2):
        ep = s.epoch()
        rp = {r: [s.post(ep, r, _e0(e) + k * H) for k in range(2)] for r in ring}
        hp = {h: [s.post(ep, h, _e0(e) + k * H) for k in range(4)] for h in host}
        op = {o: s.post(ep, o, _e0(e)) for o in out}
        t = _e0(e) + D
        for v in ring:
            for a in ring + host:
                if a == v:
                    continue
                for q in (rp[a] if a in ring else hp[a]):
                    if a in ring or rng.random() < 0.5:
                        s.like(ep, v, q, t)
                        t += 60
        for v in host:
            for a in ring + host:
                if a == v:
                    continue
                for q in (rp[a] if a in ring else hp[a]):
                    if rng.random() < (0.03 if a in ring else 0.2):
                        s.like(ep, v, q, t)
                        t += 60
        for i, o in enumerate(out):
            s.like(ep, o, op[out[(i + 1) % 6]], t)
            s.like(ep, o, hp[host[i]][0], t + 1)
            t += 2
    return s.done()


def reputation():
    s = S("reputation", "Epochs 0-1 build the like graph: voters 0-5 each like 6 authors of group X. In epoch "
          "2 voters 0-5 like author 20, who is 3+ hops from them: 6 distinct distant confirmers, so author "
          "20's R rises by 6 * 0.002 after drifting. Account 21 starts at R = 1.2 and 22 at R = 0.8 (drift "
          "toward 1, rounding toward zero); account 23 is a hub-free control with degree below 5.")
    voters = s.acc(6)
    group = s.acc(14)
    far = s.acc(1)[0]
    hi = s.acc(1, rep=_fp("1.2"))[0]
    lo = s.acc(1, rep=_fp("0.8"))[0]
    low_deg = s.acc(1)[0]
    for e in range(3):
        ep = s.epoch()
        t = _e0(e) + D
        if e < 2:
            gp = {g: s.post(ep, g, _e0(e)) for g in group}
            for i, v in enumerate(voters):
                for k in range(6):
                    s.like(ep, v, gp[group[(i + k) % 14]], t)
                    t += 1
            s.like(ep, low_deg, gp[group[0]], t)
            s.like(ep, hi, gp[group[1]], t + 1)
            s.like(ep, lo, gp[group[2]], t + 2)
        else:
            fp_ = s.post(ep, far, _e0(e))
            for v in voters + [low_deg]:
                s.like(ep, v, fp_, t)
                t += 1
            s.like(ep, hi, s.post(ep, group[3], _e0(e)), t)
    return s.done()


def reputation_follows():
    s = S("reputation_follows", "Like `reputation`, but follows join the graph G (SPEC_v0.4 §6.11): in epoch 2 voters "
          "0-5 like the distant author 20. Voter 0 follows 20 (adjacent: not a confirmer); Tier 2 account 21 "
          "follows voter 1 and author 20 (common neighbour: voter 1 is not a confirmer); Tier 0 account 22 "
          "follows voter 2 and author 20 (ignored, Tier 0 follower); voter 3 followed 20 in epoch 0 and "
          "unfollowed in epoch 1 (no edge); voter 4 follows 20 during epoch 2 (takes effect from epoch 3). "
          "Confirmers of 20 in epoch 2: voters 2, 3, 4, 5.")
    voters = s.acc(6)
    group = s.acc(14)
    far = s.acc(1)[0]
    hub = s.acc(1)[0]
    t0hub = s.acc(1, tier=0)[0]
    for e in range(3):
        ep = s.epoch()
        t = _e0(e) + D
        if e < 2:
            gp = {g: s.post(ep, g, _e0(e)) for g in group}
            for i, v in enumerate(voters):
                for k in range(6):
                    s.like(ep, v, gp[group[(i + k) % 14]], t)
                    t += 1
        if e == 0:
            s.follow(ep, voters[0], far, _e0(e) + H)
            s.follow(ep, hub, voters[1], _e0(e) + 2 * H)
            s.follow(ep, hub, far, _e0(e) + 3 * H)
            s.follow(ep, t0hub, voters[2], _e0(e) + 4 * H)
            s.follow(ep, t0hub, far, _e0(e) + 5 * H)
            s.follow(ep, voters[3], far, _e0(e) + 6 * H)
        if e == 1:
            s.follow(ep, voters[3], far, _e0(e) + H, op="unfollow")
        if e == 2:
            fp_ = s.post(ep, far, _e0(e))
            for v in voters:
                s.like(ep, v, fp_, t)
                t += 1
            s.follow(ep, voters[4], far, _e0(e) + 2 * D)
    return s.done()


def beneficiaries():
    s = S("beneficiaries", "Author 4's post P1 lists beneficiaries 5 (25%) and 6 (10%, a Tier 0 account: it still "
          "receives, beneficiaries are a transfer); P2 has none. Account 7's post P3 lists author 4 for 50%. "
          "Beneficiary 5 likes P1 (invalid: a beneficiary can't like a post it is paid from) and P2 (valid); "
          "4 likes P3 (invalid). `payouts` is each author's pool income; `received` is what every account "
          "is credited after the splits.",
          engine_divergent="the Phase 0 engine has no beneficiaries, so it counts the beneficiaries' own likes")
    voters = s.acc(4)
    a, b5 = s.acc(2)
    b6 = s.acc(1, tier=0)[0]
    a7 = s.acc(1)[0]
    ep = s.epoch()
    p1 = s.post(ep, a, 0, beneficiaries=[(b5, 2500), (b6, 1000)])
    p2 = s.post(ep, a, 0)
    p3 = s.post(ep, a7, 0, beneficiaries=[(a, 5000)])
    t = H
    for v in voters[:2]:
        for q in (p1, p2):
            s.like(ep, v, q, t)
            t += H
    s.like(ep, voters[2], p1, t)
    s.like(ep, b5, p1, t + H)
    s.like(ep, b5, p2, t + 2 * H)
    s.like(ep, voters[3], p3, t + 3 * H)
    s.like(ep, a, p3, t + 4 * H)
    return s.done()


def first_like_forever():
    s = S("first_like_forever", "Voter 0 likes post P in epoch 0 and again in epoch 6 (43 days later): only "
          "the first like by a voter on a post ever counts, so the re-like is ignored.",
          engine_divergent="the Phase 0 engine forgets likes after ~37 days (REDTEAM_1 L2) and counts the re-like")
    v, a, b = s.acc(3)
    ep = s.epoch()
    pp = s.post(ep, a, 0)
    s.like(ep, v, pp, H)
    s.like(ep, v, s.post(ep, b, 0), 2 * H)
    for e in range(1, 7):
        ep = s.epoch()
        pb = s.post(ep, b, _e0(e))
        if e == 6:
            s.like(ep, v, pp, _e0(e) + D)
        s.like(ep, v, pb, _e0(e) + D + H)
    return s.done()


def remainder_carry():
    s = S("remainder_carry", "A pool of 10 base units split between three authors with equal weight pays 3 "
          "each; the remaining unit is added to the next epoch's pool.",
          engine_divergent="the Phase 0 engine computes in floating point and does not carry the remainder")
    v, a, b, c = s.acc(4)
    for e in range(2):
        ep = s.epoch(pool=10)
        for x in (a, b, c):
            s.like(ep, v, s.post(ep, x, _e0(e)), _e0(e) + H)
    return s.done()


def random_mixed(seed: int = 2026):
    """Several epochs of mixed behaviour: random readers, a small reciprocal ring, stake and tier updates,
    persons with pen-names, ballots."""
    rng = np.random.default_rng(seed)
    s = S("random_mixed", "Six epochs, 40 accounts: random readers with skewed author popularity, a 4-member "
          "reciprocal ring, two persons with pen-names, mid-run stake and tier updates, and ballots. Generated "
          "once from a seeded RNG and stored explicitly.")
    for i in range(40):
        tier = int(rng.choice([0, 1, 2, 3], p=[0.1, 0.25, 0.5, 0.15]))
        stake = int(rng.choice([0, 500, 3000, 20000])) * COM
        s.acc(1, tier=tier, stake=stake)
    s.sc["accounts"][31]["person"] = 30
    s.sc["accounts"][33]["person"] = 32
    for k in (30, 31, 32, 33):
        s.sc["accounts"][k]["tier"] = 2
    ring = [36, 37, 38, 39]
    for r in ring:
        s.sc["accounts"][r]["tier"] = 1
    pop = rng.pareto(1.2, 40) + 0.1
    for e in range(6):
        ep = s.epoch(pool=int(rng.integers(500, 1500)) * COM)
        if e == 3:
            ep["updates"] = [{"id": 5, "tier": 0}, {"id": 6, "stake": 50_000 * COM}, {"id": 7, "tier": 3}]
        posts = []
        for a in range(40):
            for _ in range(int(rng.poisson(1.2))):
                posts.append((s.post(ep, a, _e0(e) + int(rng.integers(0, 5 * 24)) * H), a))
        if e > 0:
            posts += [(q, a) for q, a in s._old if rng.random() < 0.2]
        s._old = getattr(s, "_old", []) + posts
        likes = []
        for v in range(36):
            n = int(rng.integers(0, 12))
            if not posts or n == 0:
                continue
            w = np.array([pop[a] for _, a in posts])
            pick = rng.choice(len(posts), size=min(n, len(posts)), replace=False, p=w / w.sum())
            for j in pick:
                likes.append((v, posts[j][0]))
        for v in ring:
            for q, a in posts:
                if a in ring and a != v:
                    likes.append((v, q))
        times = {}
        for v, q in likes:
            created = next(c["created"] for epx in s.sc["epochs"] for c in epx["posts"] if c["id"] == q)
            lo = max(created, _e0(e))
            t = lo + int(rng.integers(0, max(1, (_e0(e + 1) - lo) // H))) * H
            t = min(t, _e0(e + 1) - 1)
            times[(v, q)] = t
        for (v, q), t in sorted(times.items(), key=lambda kv: (kv[1], kv[0])):
            s.like(ep, v, q, t)
        if e in (2, 4):
            liked = sorted({(lk["voter"], next(c["author"] for epx in s.sc["epochs"] for c in epx["posts"]
                                               if c["id"] == lk["post"])) for lk in ep["likes"]})
            for v in (1, 2, 3):
                mine = [a for vv, a in liked if vv == v]
                if mine:
                    ep["ballots"].append({"voter": v, "keep_rest": bool(v % 2), "entries": [
                        {"author": int(a), "q": int(rng.integers(0, 3)) * _fp("0.01")} for a in mine[:2]]})
    del s._old
    return s.done()


def post_age_seconds():
    s = S("post_age_seconds", "Likes at times that are not whole hours (SPEC_v0.4 §6.2 floors the post age to whole "
          "hours). Voter 0 likes one post each of authors 1-6, at ages 3,599 s (h = 0), 3,600 s (h = 1), "
          "7,199 s (h = 1), 719 h 59 min 59 s (h = 719), 720 h (h = 720: AGE_TABLE[0] >> 1) and "
          "1,440 h 59 min (h = 1,440: AGE_TABLE[0] >> 2).",
          engine_divergent="the Phase 0 engine uses exact fractional post ages; the spec floors them to whole hours")
    v = s.acc(1)[0]
    authors = s.acc(6)
    ep = s.epoch()
    ages = [3_599, 3_600, 7_199, 720 * H - 1, 720 * H, 1_440 * H + 59 * 60]
    for i, (a, age) in enumerate(zip(authors, ages)):
        t = D + 17 * i + 5  # not on an hour boundary
        q = s.post(ep, a, t - age)
        ep["likes"].append({"voter": v, "post": q, "t": t})  # exact time: bypass S.like's rounding
    return s.done()


def ring_mutual_liked():
    s = S("ring_mutual_liked", "Accounts 0-3 like only each other's one 'ring' post (12 reciprocal likes) and "
          "none of their 5 other recent posts each; outsiders 4 and 5 like 4 of those other posts. The main "
          "pass sees an insular community (12 of 16 likes internal) but coverage over all 24 recent posts "
          "is 12/72, so it isn't flagged. The reciprocal pass counts coverage only over posts with an "
          "internal like (SPEC_v0.4 §6.8, liked variant): 12/12, flagged at I = 0.75, m = 0.8333. "
          "Outsiders 4-6 also like authors 7 and 8.")
    ring = s.acc(4)
    out = s.acc(3)
    others = s.acc(2)
    ep = s.epoch()
    ring_post = {a: s.post(ep, a, H) for a in ring}
    other_posts = {a: [s.post(ep, a, (2 + k) * H) for k in range(5)] for a in ring}
    t = D
    for v in ring:
        for a in ring:
            if a != v:
                s.like(ep, v, ring_post[a], t)
                t += H
    for v, a, k in ((out[0], ring[0], 0), (out[0], ring[1], 1), (out[1], ring[2], 0), (out[1], ring[3], 2)):
        s.like(ep, v, other_posts[a][k], t)
        t += H
    for v in out:
        for a in others:
            s.like(ep, v, s.post(ep, a, H), t)
            t += H
    return s.done()


def reputation_hub_degree():
    s = S("reputation_hub_degree", "hub_degree = 1,000 at both ends (SPEC_v0.4 §6.11), built with follows in "
          "epoch 0 (they count in G from epoch 1). Author 0 has 1,001 followers, author 1 has 1,000. Voter 2 "
          "(5 neighbours) likes both in epoch 1: it confirms 1 but not 0 (above the hub limit). Voter 3 "
          "follows 1,001 accounts and voter 4 follows 1,000; each likes a fresh author (5 and 6): 4 "
          "confirms 6, 3 doesn't confirm 5. Confirmers in epoch 1: author 1 and author 6, one each.")
    h, h2, v, v_hub, v_edge, x, y = s.acc(7)
    friends = s.acc(5)
    followers = s.acc(1001)
    ep = s.epoch()
    t = H
    for f in followers:
        s.follow(ep, f, h, t)
    for f in followers[:1000]:
        s.follow(ep, f, h2, t)
    for f in friends:
        s.follow(ep, v, f, t)
    for f in followers:
        s.follow(ep, v_hub, f, t)
    for f in followers[:1000]:
        s.follow(ep, v_edge, f, t)
    ep = s.epoch()
    t = _e0(1) + D
    posts = {a: s.post(ep, a, _e0(1)) for a in (h, h2, x, y)}
    for voter, a in ((v, h), (v, h2), (v_hub, x), (v_edge, y)):
        s.like(ep, voter, posts[a], t)
        t += H
    return s.done()


def reputation_cap():
    s = S("reputation_cap", "rep_max = 1.5 binds (SPEC_v0.4 §6.11). Authors 0 and 1 start at R = 1.5 and drift "
          "in epoch 0. Voters 2-15 follow the same 5 accounts in epoch 0 (degree 5, nowhere near the "
          "authors). In epoch 1 all 14 like author 0 and 11 of them like author 1: author 0's R would "
          "exceed 1.5 and is capped, author 1's stays just below it.")
    a0 = s.acc(1, rep=_fp("1.5"))[0]
    a1 = s.acc(1, rep=_fp("1.5"))[0]
    voters = s.acc(14)
    friends = s.acc(5)
    ep = s.epoch()
    t = H
    for v in voters:
        for f in friends:
            s.follow(ep, v, f, t)
    ep = s.epoch()
    t = _e0(1) + D
    p0, p1 = s.post(ep, a0, _e0(1)), s.post(ep, a1, _e0(1))
    for i, v in enumerate(voters):
        s.like(ep, v, p0, t)
        if i < 11:
            s.like(ep, v, p1, t + 1)
        t += H
    return s.done()


def person_merge():
    s = S("person_merge", "A merge or binding hands the demoted primary's history to its person's new primary "
          "(SPEC_v0.4 §9, Phase 1 decision G12). Epoch 0: account 1 (its own person) likes author 3 three times "
          "and post X of author 4; account 5 likes author 3 twice; account 6 likes author 4 twice; account 2 "
          "likes X. Epoch 1: account 1 joins person 0, so the fresh lower account 0 becomes the primary, and "
          "account 6 joins person 5 (5 stays primary). Account 0's likes on author 3 decay from n = 3, its like "
          "on X is not a first like, account 1's likes now weigh nothing, and account 5's likes on author 4 "
          "decay from n = 2.",
          engine_divergent="the Phase 0 engine has no person changes")
    v1, v2, r3, a4, a5, v6, v7 = s.acc(7)
    ep = s.epoch()
    p4 = [s.post(ep, a4, k * H) for k in range(6)]
    x = s.post(ep, a5, 0)
    p5 = [s.post(ep, a5, k * H) for k in range(2)]
    t = D
    for q in p4[:3]:
        s.like(ep, v2, q, t)
        t += H
    s.like(ep, v2, x, t)
    t += H
    for q in p4[3:5]:
        s.like(ep, v6, q, t)
        t += H
    for q in p5:
        s.like(ep, v7, q, t)
        t += H
    s.like(ep, r3, x, t)
    ep = s.epoch()
    ep["updates"] = [{"id": v2, "person": v1}, {"id": v7, "person": v6}]
    e0 = _e0(1)
    q4 = [s.post(ep, a4, e0 + k * H) for k in range(3)]
    q5 = [s.post(ep, a5, e0 + k * H) for k in range(3)]
    t = e0 + D
    for q in q4[:2]:
        s.like(ep, v1, q, t)
        t += H
    s.like(ep, v1, x, t)  # liked by account 1 in epoch 0: not a first like for person 0's new primary
    t += H
    s.like(ep, v2, q4[2], t)  # account 1 is no longer a primary: no weight
    t += H
    for q in q5[:2]:
        s.like(ep, v6, q, t)  # decays from n = 2 (account 6's likes)
        t += H
    s.like(ep, v6, q4[2], t)  # account 5's own history on author 3: n = 2
    t += H
    s.like(ep, r3, q5[2], t)
    return s.done()


SCENARIOS = [basic_budget, normalization, pair_decay, post_age, persons_and_pen_names, tier0_author_and_carry,
             ballots, k_cut, per_author_cap, reciprocity, ring_flagged, ring_split_membership, ring_hidden_mutual,
             reputation, reputation_follows, beneficiaries, first_like_forever, remainder_carry, random_mixed,
             post_age_seconds, ring_mutual_liked, reputation_hub_degree, reputation_cap, person_merge]


def build_all() -> list[dict]:
    out = []
    for f in SCENARIOS:
        sc = scenario_json(f())
        sc["expected"] = expected_json(run_scenario(sc))
        out.append(sc)
    return out


def write_vectors() -> None:
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    age = {"description": "AGE_TABLE[f] = floor(2^(-f/720) * 10^18), f = 0..719 (SPEC_v0.4 §6.2)",
           "values": [str(x) for x in AGE_TABLE]}
    Path("vectors/age_table.json").write_text(json.dumps(age, indent=0) + "\n", newline="\n")
    for sc in build_all():
        (VECTOR_DIR / f"{sc['name']}.json").write_text(json.dumps(sc, indent=1) + "\n", newline="\n")
        last = sc["expected"][-1]
        print(f"{sc['name']:24s} epochs {len(sc['epochs'])} likes {sum(len(e['likes']) for e in sc['epochs']):4d} "
              f"paid {len(last['payouts'])} flagged {len(last['flagged_core']) + len(last['flagged_full'])}"
              f"/{len(last['flagged_mutual'])} carry {last['carry_out']}")


if __name__ == "__main__":
    write_vectors()
