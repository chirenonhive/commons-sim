"""Reference implementation of the Commons Creator Pool rule v0.4 (SPEC_v0.4.md), in exact integer
fixed point. It shares no code with engine.py (only the §7 partition, clustering.py, which has its
own vectors): it is the source of the payout test vectors in vectors/payout/, and
tests/test_reference.py checks it against the float simulator.

Everything is an integer. Amounts, weights, multipliers and reputation are fixed point with 18
decimals (FP = 10**18); times are seconds; stakes and pools are COM in 18-decimal base units.
Rounding is toward zero (all intermediate values are non-negative except R - 1, see _mul_tz).
The only non-integer input to the rule, the post-age factor 2^(-h/720), comes from a published
table of 720 constants (AGE_TABLE, vectors/age_table.json).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, getcontext

from commons_sim.clustering import louvain_det

FP = 10**18
DAY = 86_400
HOUR = 3_600
BPS = 10_000  # beneficiary shares are in basis points (§10)
MAX_BENEFICIARIES = 8


def _age_table() -> list[int]:
    getcontext().prec = 60
    two = Decimal(2)
    return [int((two ** (Decimal(-f) / Decimal(720))) * FP) for f in range(720)]  # int() truncates: floor


AGE_TABLE = _age_table()


def _fp(x: str) -> int:
    """Decimal string -> fixed point, exact (raises if more than 18 decimals)."""
    d = Decimal(x) * FP
    if d != d.to_integral_value():
        raise ValueError(f"{x} has more than 18 decimals")
    return int(d)


def _mul_tz(x: int, y: int) -> int:
    """x * y / FP rounded toward zero (Go's integer division; Python's // floors)."""
    q = abs(x * y) // FP
    return q if (x >= 0) == (y >= 0) else -q


@dataclass(frozen=True)
class RefParams:
    epoch_s: int = 7 * DAY
    tier_mult: tuple = (0, FP // 2, FP, FP)
    stake_unit: int = 1000 * FP  # COM, base units
    stake_cap: int = 4 * FP
    delta: int = _fp("0.6")
    decay_window_s: int = 30 * DAY
    age_half_life_h: int = 720
    full_likes: int = 20  # K in §4, an integer
    per_author_cap: int = _fp("0.25")
    pair_discount: int = _fp("0.5")
    ring_window_s: int = 30 * DAY
    ring_min_edge_likes: int = 2
    ring_min_size: int = 3
    ring_insularity: int = _fp("0.7")
    ring_coverage: int = _fp("0.5")
    ring_floor: int = _fp("0.2")
    ballot_max_authors: int = 50
    author_min_tier: int = 1
    min_degree: int = 5
    hub_degree: int = 1000
    rep_gain: int = _fp("0.002")
    rep_min: int = _fp("0.5")
    rep_max: int = _fp("1.5")
    # (1 - 0.10)^(7/30), floored to 18 decimals: drift of R - 1 toward 0 per epoch (published constant)
    rep_drift: int = 975_715_607_956_791_434

    def to_json(self) -> dict:
        return {k: (list(map(str, v)) if isinstance(v, tuple) else str(v)) for k, v in self.__dict__.items()}

    @classmethod
    def from_json(cls, d: dict) -> "RefParams":
        return cls(**{k: (tuple(int(x) for x in v) if isinstance(v, list) else int(v)) for k, v in d.items()})


def rep_drift_constant() -> int:
    getcontext().prec = 60
    return int((Decimal("0.9") ** (Decimal(7) / Decimal(30))) * FP)


@dataclass
class Account:
    person: int
    tier: int
    stake: int
    rep: int = FP


@dataclass
class _Like:
    voter: int
    post: int
    author: int
    t: int
    valid: bool


@dataclass
class Ledger:
    """Chain state the rule reads and writes between epochs."""
    p: RefParams
    accounts: dict[int, Account]
    posts: dict[int, tuple[int, int]] = field(default_factory=dict)  # post -> (author, created)
    beneficiaries: dict = field(default_factory=dict)  # post -> [(account, bps)], set at creation (§10)
    follows: set = field(default_factory=set)  # (follower, following) in effect now (§6.11)
    seen: set = field(default_factory=set)  # every (voter, post) ever liked: first like only, forever
    likes: list = field(default_factory=list)  # valid and invalid likes, kept for the windows
    epoch: int = 0
    carry: int = 0

    def primary(self, acc: int) -> int:
        person = self.accounts[acc].person
        return min(a for a, x in self.accounts.items() if x.person == person)

    def _primaries(self) -> dict[int, int]:
        """person -> its primary account (the lowest account id bound to it, §4)."""
        out: dict[int, int] = {}
        for a in sorted(self.accounts):
            out.setdefault(self.accounts[a].person, a)
        return out

    def _add_post(self, q: dict, e1: int) -> None:
        if q["id"] in self.posts or not (q["created"] < e1):
            raise ValueError(f"bad post {q}")
        ben = [(int(b["account"]), int(b["bps"])) for b in q.get("beneficiaries", [])]
        accs = [x for x, _ in ben]
        if (len(ben) > MAX_BENEFICIARIES or len(set(accs)) != len(accs) or q["author"] in accs
                or any(bps <= 0 for _, bps in ben) or sum(bps for _, bps in ben) > BPS
                or any(x not in self.accounts for x in accs)):
            raise ValueError(f"bad beneficiaries {q}")
        self.posts[q["id"]] = (q["author"], q["created"])
        if ben:
            self.beneficiaries[q["id"]] = ben

    # ------------------------------------------------------------------------------------------
    def run_epoch(self, pool: int, posts=(), likes=(), ballots=(), updates=(), follows=()) -> dict:
        p = self.p
        e0 = self.epoch * p.epoch_s
        e1 = e0 + p.epoch_s
        before = self._primaries()
        for u in updates:  # effective tier / stake / person for this epoch (SPEC_v0.4 §5, §9)
            a = self.accounts[u["id"]]
            a.tier = u.get("tier", a.tier)
            a.stake = u.get("stake", a.stake)
            a.person = u.get("person", a.person)
        # §9: a merge or binding that demotes a primary hands its likes to the person's new primary:
        # posts it liked count as seen by the new primary (and its window likes count in the new
        # primary's pair decay, which is keyed by person, §6.2)
        after = self._primaries()
        for o in sorted(before.values()):
            new = after[self.accounts[o].person]
            if new != o:
                self.seen |= {(new, post) for (v, post) in self.seen if v == o}
        for q in posts:
            self._add_post(q, e1)
        acc = self.accounts
        person = {i: a.person for i, a in acc.items()}

        # 1. valid likes, in chain order
        cur: list[_Like] = []
        last_t = e0
        for lk in likes:
            v, post, t = lk["voter"], lk["post"], lk["t"]
            if not (e0 <= t < e1) or t < last_t or post not in self.posts or self.posts[post][1] > t:
                raise ValueError(f"bad like {lk}")
            last_t = t
            if (v, post) in self.seen:
                continue
            self.seen.add((v, post))
            a = self.posts[post][0]
            ben_persons = {person[x] for x, _ in self.beneficiaries.get(post, ())}
            valid = (p.tier_mult[acc[v].tier] > 0 and person[v] != person[a] and person[v] not in ben_persons
                     and self.primary(v) == v)
            cur.append(_Like(v, post, a, t, valid))
        valid_cur = [x for x in cur if x.valid]

        # 2. raw weight: pair decay per (voter person, author person) and post age
        n_prev: dict = {}
        for x in self.likes:
            if x.valid and e0 - p.decay_window_s <= x.t < e0:
                k = (person[x.voter], person[x.author])
                n_prev[k] = n_prev.get(k, 0) + 1
        n_seen: dict = {}
        raw = []
        for x in valid_cur:
            k = (person[x.voter], person[x.author])
            n = n_prev.get(k, 0) + n_seen.get(k, 0)
            n_seen[k] = n_seen.get(k, 0) + 1
            h = (x.t - self.posts[x.post][1]) // HOUR
            age = AGE_TABLE[h % p.age_half_life_h] >> (h // p.age_half_life_h)
            raw.append(_mul_tz(self._delta_pow(n), age))

        # 3. budget, normalization, per-author cap -> default weights d(v, a)
        def sigma(s: int) -> int:
            return min(FP + _isqrt(s * FP // p.stake_unit * FP), p.stake_cap)

        B = {i: _mul_tz(_mul_tz(p.tier_mult[a.tier], a.rep), sigma(a.stake)) for i, a in acc.items()}
        u = [r // p.full_likes for r in raw]
        U: dict = {}
        for x, ux in zip(valid_cur, u):
            U[x.voter] = U.get(x.voter, 0) + ux
        w = [B[x.voter] * ux // max(FP, U[x.voter]) for x, ux in zip(valid_cur, u)]
        per_person: dict = {}
        for x, wx in zip(valid_cur, w):
            k = (x.voter, person[x.author])
            per_person[k] = per_person.get(k, 0) + wx
        for i, x in enumerate(valid_cur):
            k = (x.voter, person[x.author])
            limit = _mul_tz(p.per_author_cap, B[x.voter])
            if per_person[k] > limit:
                w[i] = w[i] * limit // per_person[k]
        d: dict = {}
        for x, wx in zip(valid_cur, w):
            d[(x.voter, x.author)] = d.get((x.voter, x.author), 0) + wx

        # 4. private ballots (b <= d), 5. K cut
        b = dict(d)
        for bal in ballots:
            v = bal["voter"]
            mine = {a: dv for (vv, a), dv in d.items() if vv == v}
            if not mine:
                continue
            set_: dict = {}
            for ent in bal["entries"]:
                a = ent["author"]
                if a in set_ or mine.get(a, 0) <= 0:
                    continue
                set_[a] = min(_mul_tz(ent["q"], B[v]), mine[a])
            for a in mine:
                b[(v, a)] = set_.get(a, mine[a] if bal.get("keep_rest", False) else 0)
        by_voter: dict = {}
        for (v, a), x in b.items():
            by_voter.setdefault(v, []).append((-x, a))
        for v, lst in by_voter.items():
            lst.sort()
            for _, a in lst[p.ballot_max_authors:]:
                b[(v, a)] = 0

        # 6. ring detection over the window [e1 - 30 days, e1)
        win = [x for x in self.likes + cur if x.valid and e1 - p.ring_window_s <= x.t < e1]
        c: dict = {}
        for x in win:
            c[(x.voter, x.author)] = c.get((x.voter, x.author), 0) + 1
        recent = {q: au for q, (au, cr) in self.posts.items() if e1 - p.ring_window_s <= cr < e1}
        m_pair = {}
        for (v, a) in b:
            cva, cav = c.get((v, a), 0), c.get((a, v), 0)
            recip = min(cva, cav) * FP // cva if cva else 0
            m_pair[(v, a)] = FP - _mul_tz(p.pair_discount, recip)
        und: dict = {}
        for (v, a), n in c.items():
            if v != a:
                k = (min(v, a), max(v, a))
                und[k] = und.get(k, 0) + n
        main_edges = {k: n for k, n in und.items() if n >= p.ring_min_edge_likes}
        comm = _partition(main_edges)
        recv = {x.author for x in win if x.voter in comm and x.author in comm
                and comm[x.voter] == comm[x.author] and x.voter != x.author}
        core = {node: ci for node, ci in comm.items() if node in recv}
        flag_full = self._flag(comm, win, recent, liked_only=False)
        flag_core = self._flag(core, win, recent, liked_only=False)
        mutual = {k: n for k, n in und.items()
                  if c.get(k, 0) > 0 and c.get((k[1], k[0]), 0) > 0 and n >= p.ring_min_edge_likes}
        mcomm = _partition(mutual)
        flag_mut = self._flag(mcomm, win, recent, liked_only=True)
        m_cluster = {}
        for (v, a) in b:
            if v in recv:
                m1 = flag_core["mult"].get(core[v], FP) if v in core and a in core and core[v] == core[a] else FP
            else:
                m1 = flag_full["mult"].get(comm[v], FP) if v in comm and a in comm and comm[v] == comm[a] else FP
            m2 = flag_mut["mult"].get(mcomm[v], FP) if v in mcomm and a in mcomm and mcomm[v] == mcomm[a] else FP
            m_cluster[(v, a)] = min(m1, m2)

        # 7. final pair weights, author eligibility, pool split
        W = {}
        for k, x in b.items():
            v, a = k
            wk = _mul_tz(_mul_tz(x, m_pair[k]), m_cluster[k])
            W[k] = wk if acc[a].tier >= p.author_min_tier else 0
        Wa: dict = {}
        for (v, a), x in W.items():
            Wa[a] = Wa.get(a, 0) + x
        total = sum(Wa.values())
        pool_in = pool + self.carry
        payouts = {a: pool_in * x // total for a, x in Wa.items() if x > 0} if total > 0 else {}
        self.carry = pool_in - sum(payouts.values())

        # 7b. beneficiaries (§10): each pair's weight is spread over the voter's likes on the author's
        # posts in proportion to their default weights; a post's share of its author's payout goes to its
        # beneficiaries by basis points; every remainder stays with the author
        Wp: dict = {}
        for x, wx in zip(valid_cur, w):
            if x.post in self.beneficiaries and W.get((x.voter, x.author), 0) > 0:
                Wp[x.post] = Wp.get(x.post, 0) + W[(x.voter, x.author)] * wx // d[(x.voter, x.author)]
        received = dict(payouts)
        for post in sorted(Wp):
            a = self.posts[post][0]
            pay_p = payouts.get(a, 0) * Wp[post] // Wa[a]
            for ben, bps in self.beneficiaries[post]:
                amt = pay_p * bps // BPS
                received[ben] = received.get(ben, 0) + amt
                received[a] -= amt

        # 8. reputation: distant confirmers over G (likes in the window before this epoch, and follows
        # in effect at e0 whose follower is Tier >= 1 this epoch), then drift and gain
        nbr: dict = {}
        for x in self.likes:
            if x.valid and e0 - p.ring_window_s <= x.t < e0:
                nbr.setdefault(x.voter, set()).add(x.author)
                nbr.setdefault(x.author, set()).add(x.voter)
        for f, g in self.follows:
            if p.tier_mult[acc[f].tier] > 0:
                nbr.setdefault(f, set()).add(g)
                nbr.setdefault(g, set()).add(f)
        conf: dict = {}
        for (v, a), x in W.items():
            if x <= 0:
                continue
            nv, na = nbr.get(v, set()), nbr.get(a, set())
            if len(nv) < p.min_degree or len(nv) > p.hub_degree or len(na) > p.hub_degree:
                continue
            if a in nv or nv & na:
                continue
            conf.setdefault(a, set()).add(v)
        rep_before = {i: x.rep for i, x in acc.items()}
        for i, x in acc.items():
            r = FP + _mul_tz(x.rep - FP, p.rep_drift) + p.rep_gain * len(conf.get(i, ()))
            x.rep = min(p.rep_max, max(p.rep_min, r))

        self.likes = [x for x in self.likes + cur if x.t >= e1 - max(p.decay_window_s, p.ring_window_s)]
        last_t = e0
        for ev in follows:  # follow state changes take effect from the next epoch's G (§6.11)
            f, g, t = ev["follower"], ev["following"], ev["t"]
            if not (e0 <= t < e1) or t < last_t or f == g or f not in acc or g not in acc:
                raise ValueError(f"bad follow {ev}")
            last_t = t
            if ev["op"] == "follow":
                self.follows.add((f, g))
            elif ev["op"] == "unfollow":
                self.follows.discard((f, g))
            else:
                raise ValueError(f"bad follow {ev}")
        self.epoch += 1
        return {
            "epoch": self.epoch - 1, "pool_in": pool_in, "carry_out": self.carry,
            "budget": {i: B[i] for i in sorted(B) if B[i]},
            "d": sorted([v, a, x] for (v, a), x in d.items()),
            "b": sorted([v, a, x] for (v, a), x in b.items() if x != d[(v, a)]),
            "m_pair": sorted([v, a, x] for (v, a), x in m_pair.items() if x != FP),
            "m_cluster": sorted([v, a, x] for (v, a), x in m_cluster.items() if x != FP),
            "flagged_core": flag_core["flagged"],
            "flagged_full": flag_full["flagged"],
            "flagged_mutual": flag_mut["flagged"],
            "author_weight": {a: x for a, x in sorted(Wa.items()) if x},
            "payouts": dict(sorted(payouts.items())),
            "received": {i: x for i, x in sorted(received.items()) if x},
            "confirmers": {a: len(s) for a, s in sorted(conf.items())},
            "rep": {i: acc[i].rep for i in sorted(acc) if acc[i].rep != FP or rep_before[i] != FP},
        }

    def _delta_pow(self, n: int) -> int:
        """delta^n by repeated multiplication, each step rounded toward zero (SPEC_v0.4 §6.2): fits 256-bit
        arithmetic, unlike an exact power."""
        x = FP
        for _ in range(n):
            x = _mul_tz(x, self.p.delta)
            if x == 0:
                break
        return x

    def _flag(self, comm: dict, win: list, recent: dict, liked_only: bool) -> dict:
        """§5b test on the communities of `comm` (node -> community) with at least ring_min_size members."""
        p = self.p
        members: dict = {}
        for node, ci in comm.items():
            members.setdefault(ci, []).append(node)
        big = {ci: m for ci, m in members.items() if len(m) >= p.ring_min_size}
        mult, flagged = {}, []
        for ci, mem in sorted(big.items(), key=lambda kv: min(kv[1])):
            ms = set(mem)
            recv_all = [x for x in win if x.author in ms]
            internal = [x for x in recv_all if x.voter in ms]
            if not recv_all:
                continue
            rp = {q for q, au in recent.items() if au in ms}
            internal_recent = {(x.voter, x.post) for x in internal if x.post in rp}
            if liked_only:
                rp = {q for _, q in internal_recent}
            denom = len(rp) * (len(ms) - 1)
            ins_ok = len(internal) * FP > p.ring_insularity * len(recv_all)
            cov_ok = denom > 0 and len(internal_recent) * FP > p.ring_coverage * denom
            if ins_ok and cov_ok:
                I = len(internal) * FP // len(recv_all)
                m = max(p.ring_floor, FP - (I - p.ring_insularity) * FP // (FP - p.ring_insularity))
                mult[ci] = m
                flagged.append([min(mem), len(mem), I, m])
        return {"mult": mult, "flagged": flagged}


def _isqrt(x: int) -> int:
    import math
    return math.isqrt(x)


def _partition(edges: dict) -> dict:
    """SPEC §5c: nodes in ascending account id, deterministic Louvain; returns node -> community."""
    if not edges:
        return {}
    nodes = sorted({n for k in edges for n in k})
    idx = {n: i for i, n in enumerate(nodes)}
    keys = sorted(edges)
    lab = louvain_det(len(nodes), [idx[a] for a, _ in keys], [idx[b] for _, b in keys], [edges[k] for k in keys])
    return {n: int(lab[i]) for i, n in enumerate(nodes)}


# ----------------------------------------------------------------------------------------------
def run_scenario(sc: dict) -> list[dict]:
    """Run a vector scenario (vectors/payout/*.json minus "expected") and return per-epoch outputs."""
    p = RefParams.from_json(sc["params"]) if "params" in sc else RefParams()
    led = Ledger(p, {int(a["id"]): Account(int(a["person"]), int(a["tier"]), int(a["stake"]), int(a.get("rep", FP)))
                     for a in sc["accounts"]})
    out = []
    for ep in sc["epochs"]:
        posts = [{"id": int(q["id"]), "author": int(q["author"]), "created": int(q["created"]),
                  "beneficiaries": [{"account": int(b["account"]), "bps": int(b["bps"])}
                                    for b in q.get("beneficiaries", [])]} for q in ep.get("posts", [])]
        likes = [{k: int(v) for k, v in lk.items()} for lk in ep.get("likes", [])]
        ballots = [{"voter": int(bl["voter"]), "keep_rest": bool(bl.get("keep_rest", False)),
                    "entries": [{"author": int(e["author"]), "q": int(e["q"])} for e in bl["entries"]]}
                   for bl in ep.get("ballots", [])]
        updates = [{k: int(v) for k, v in u.items()} for u in ep.get("updates", [])]
        follows = [{"follower": int(f["follower"]), "following": int(f["following"]), "t": int(f["t"]),
                    "op": f["op"]} for f in ep.get("follows", [])]
        out.append(led.run_epoch(int(ep["pool"]), posts, likes, ballots, updates, follows))
    return out


AMOUNT_KEYS = {"stake", "rep", "pool", "q"}


def scenario_json(sc: dict) -> dict:
    """Inputs as JSON: ids, tiers, times and counts are numbers; amounts (stake, rep, pool, q) are decimal
    strings, because JSON numbers lose precision above 2^53."""
    def conv(x, key=None):
        if isinstance(x, dict):
            return {k: conv(v, k) for k, v in x.items()}
        if isinstance(x, list):
            return [conv(v, key) for v in x]
        if isinstance(x, int) and not isinstance(x, bool) and key in AMOUNT_KEYS:
            return str(x)
        return x
    return conv({k: v for k, v in sc.items() if k != "expected"})


def expected_json(out: list[dict]) -> list[dict]:
    """Outputs as JSON: every amount, weight and multiplier is a decimal string; account ids are numbers
    (object keys are strings, as JSON requires). Pair lists are [voter, author, value]; flagged
    clusters are [smallest member, size, insularity, multiplier]."""
    def amt(x):
        return str(x)
    res = []
    for o in out:
        r = {"epoch": o["epoch"], "pool_in": amt(o["pool_in"]), "carry_out": amt(o["carry_out"])}
        for k in ("budget", "author_weight", "payouts", "received", "rep"):
            r[k] = {str(a): amt(x) for a, x in o[k].items()}
        for k in ("d", "b", "m_pair", "m_cluster"):
            r[k] = [[v, a, amt(x)] for v, a, x in o[k]]
        for k in ("flagged_core", "flagged_full", "flagged_mutual"):
            r[k] = [[m, n, amt(i), amt(x)] for m, n, i, x in o[k]]
        r["confirmers"] = {str(a): n for a, n in o["confirmers"].items()}
        res.append(r)
    return res
