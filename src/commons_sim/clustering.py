"""Deterministic Louvain clustering (SPEC §5c): the exact algorithm every implementation must
reproduce, including the chain's (x/rewards). No randomness, no floating point.

Input: an undirected graph on nodes 0..n-1, where node i is the account with the i-th smallest
account id, given as unique edges (u, v), u != v, with positive integer weights. Output: one
community label per node, labels 0..K-1 numbered by their smallest node.

Algorithm (multilevel modularity, Blondel et al. 2008, with every choice fixed):

    k_i   = sum of the weights of i's edges, a self-loop counted twice
    2m    = sum of k_i over all nodes (constant across levels)
    tot_C = sum of k_i over the nodes in community C

    level:
      every node starts in its own community, whose id is the node's index
      repeat passes until a pass moves no node:
        for i = 0, 1, ..., n-1:
          D = community of i; remove i from D (tot_D -= k_i)
          for every community C holding a neighbour of i (self-loop excluded), and for D:
            k_iC = sum of the weights of i's edges into C
            score(C) = 2m * k_iC - k_i * tot_C            (exact integer)
          if score(D) is the maximum, i stays in D;
          otherwise i joins the maximising community with the smallest id
          (tot_C += k_i for the community i ends in)
      if the level moved no node, stop
      aggregate: communities become nodes, numbered 0..K-1 by their smallest node index;
      the weight between two new nodes is the sum of the weights between their members;
      a new node's self-loop weight is its old self-loops plus the weights inside it

score(C) is 2m^2 times the modularity gain of putting i into C, so every move strictly raises
modularity and the algorithm terminates. Integers stay below (2m)^2; 64-bit signed arithmetic
suffices while 2m < 3.03e9.
"""

from __future__ import annotations

import numpy as np


def louvain_det(n: int, src, dst, w, return_levels: bool = False):
    """Community label per node (0..K-1, numbered by smallest node). See the module docstring.
    With return_levels, also the label of every node after each level (for debugging other
    implementations against the test vectors)."""
    src = np.asarray(src, dtype=np.int64)
    dst = np.asarray(dst, dtype=np.int64)
    w = np.asarray(w, dtype=np.int64)
    if len(src) != len(dst) or len(src) != len(w):
        raise ValueError("src, dst and w must have the same length")
    if len(w) and (w.min() <= 0 or (src == dst).any() or min(src.min(), dst.min()) < 0
                   or max(src.max(), dst.max()) >= n):
        raise ValueError("edges need distinct endpoints in 0..n-1 and positive integer weights")
    lo, hi = np.minimum(src, dst), np.maximum(src, dst)
    if len(np.unique(lo * n + hi)) != len(lo):
        raise ValueError("duplicate edge")
    label = np.arange(n, dtype=np.int64)  # original node -> node of the current level
    levels = []
    self_w = [0] * n
    while True:
        ptr, nbr, wts = _csr(n, lo, hi, w)
        k = [int(wts[ptr[i]:ptr[i + 1]].sum()) + 2 * self_w[i] for i in range(n)]
        comm, moved = _local_moving(n, ptr.tolist(), nbr.tolist(), wts.tolist(), k)
        if not moved:
            break
        # renumber communities by smallest member: members are visited in ascending order
        new_id, comm_new = {}, [0] * n
        for i in range(n):
            comm_new[i] = new_id.setdefault(comm[i], len(new_id))
        cn = np.asarray(comm_new, dtype=np.int64)
        K = len(new_id)
        a, b = cn[lo], cn[hi]
        inside = a == b
        sw = np.zeros(K, dtype=np.int64)
        np.add.at(sw, a[inside], w[inside])
        np.add.at(sw, cn, np.asarray(self_w, dtype=np.int64))
        a, b, ww = a[~inside], b[~inside], w[~inside]
        x, y = np.minimum(a, b), np.maximum(a, b)
        key = x * K + y
        uk, inv = np.unique(key, return_inverse=True)
        agg = np.zeros(len(uk), dtype=np.int64)
        np.add.at(agg, inv, ww)
        lo, hi, w = uk // K, uk % K, agg
        self_w = sw.tolist()
        label = cn[label]
        levels.append(label.copy())
        n = K
    return (label, levels) if return_levels else label


def _csr(n: int, lo: np.ndarray, hi: np.ndarray, w: np.ndarray):
    """Adjacency in CSR form, each undirected edge stored in both directions."""
    a = np.concatenate([lo, hi])
    b = np.concatenate([hi, lo])
    ww = np.concatenate([w, w])
    order = np.lexsort((b, a))
    a, b, ww = a[order], b[order], ww[order]
    ptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(np.bincount(a, minlength=n), out=ptr[1:])
    return ptr, b, ww


def _local_moving(n: int, ptr: list, nbr: list, wts: list, k: list):
    two_m = sum(k)
    comm = list(range(n))
    tot = list(k)
    moved_any = False
    while True:
        moved = 0
        for i in range(n):
            ki = k[i]
            d = comm[i]
            tot[d] -= ki
            acc = {}
            for idx in range(ptr[i], ptr[i + 1]):
                c = comm[nbr[idx]]
                acc[c] = acc.get(c, 0) + wts[idx]
            stay = two_m * acc.get(d, 0) - ki * tot[d]
            best, best_s = d, stay
            for c, kc in acc.items():
                if c == d:
                    continue
                s = two_m * kc - ki * tot[c]
                if s > best_s or (s == best_s and best != d and c < best):
                    best, best_s = c, s
            tot[best] += ki
            if best != d:
                comm[i] = best
                moved += 1
        if not moved:
            return comm, moved_any
        moved_any = True


def modularity(n: int, src, dst, w, labels) -> float:
    """Weighted modularity of a partition (for tests and diagnostics; not used by the rule)."""
    src, dst, w, labels = (np.asarray(x, dtype=np.int64) for x in (src, dst, w, labels))
    two_m = 2 * int(w.sum())
    if two_m == 0:
        return 0.0
    k = np.bincount(src, weights=w, minlength=n) + np.bincount(dst, weights=w, minlength=n)
    inside = labels[src] == labels[dst]
    tot = np.bincount(labels, weights=k)
    return float(2 * w[inside].sum() / two_m - (tot ** 2).sum() / two_m ** 2)


# --- test vectors (SPEC §5c) -------------------------------------------------------------------
VECTOR_DIR = "vectors/clustering"


def _vector_graphs() -> list[dict]:
    """The graphs every implementation must partition exactly as louvain_det does. Random graphs
    are generated here once and stored explicitly in the vector files; implementations read the
    files, never this generator."""
    import networkx as nx

    def g(name, description, n, edges):
        return dict(name=name, description=description, n=n, edges=[[int(u), int(v), int(w)] for u, v, w in edges])

    out = [
        g("no_edges", "Three nodes, no edges: every node stays alone.", 3, []),
        g("two_triangles", "Two triangles joined by one edge.", 6,
          [(0, 1, 1), (1, 2, 1), (0, 2, 1), (3, 4, 1), (4, 5, 1), (3, 5, 1), (2, 3, 1)]),
        g("tie_square", "A 4-cycle of equal weights: every move is a tie, decided by the tie rule.", 4,
          [(0, 1, 1), (1, 2, 1), (2, 3, 1), (0, 3, 1)]),
        g("star", "One hub liked by five leaves.", 6, [(0, i, 1) for i in range(1, 6)]),
        g("isolated_nodes", "A weighted triangle plus two nodes without edges.", 5, [(0, 1, 3), (1, 2, 2), (0, 2, 5)]),
    ]
    k = nx.karate_club_graph()
    out.append(g("karate", "Zachary's karate club with its integer interaction weights.", k.number_of_nodes(),
                 [(u, v, d["weight"]) for u, v, d in sorted(k.edges(data=True))]))
    cliques = []  # ring of 8 cliques of 4: needs a second level
    for c in range(8):
        base = 4 * c
        cliques += [(base + i, base + j, 1) for i in range(4) for j in range(i + 1, 4)]
        cliques.append((base + 3, (base + 4) % 32, 1))
    out.append(g("ring_of_cliques", "8 cliques of 4 joined in a ring by single edges.", 32,
                 [(min(u, v), max(u, v), w) for u, v, w in cliques]))
    rng = np.random.default_rng(20261203)
    # a tight 4-member ring with heavy mutual weights inside a looser 16-member community, next to
    # a second community: the shape of a ring hidden in an honest community (REDTEAM_2 H2)
    edges = {}
    for i in range(20):
        for j in range(i + 1, 20):
            same = (i < 16) == (j < 16)
            if i < 4 and j < 4:
                edges[(i, j)] = int(rng.integers(20, 40))
            elif same and rng.random() < 0.35:
                edges[(i, j)] = int(rng.integers(2, 8))
            elif not same and rng.random() < 0.05:
                edges[(i, j)] = int(rng.integers(2, 4))
    out.append(g("hidden_ring", "A heavy 4-node ring (0-3) inside a 16-node community, plus a 4-node group.",
                 20, [(u, v, w) for (u, v), w in sorted(edges.items())]))
    for name, n, groups, p_in, p_out in (("planted_60", 60, 4, 0.3, 0.03), ("planted_200", 200, 5, 0.12, 0.01)):
        grp = rng.integers(0, groups, n)
        edges = []
        for i in range(n):
            for j in range(i + 1, n):
                if rng.random() < (p_in if grp[i] == grp[j] else p_out):
                    edges.append((i, j, int(rng.integers(2, 7))))
        out.append(g(name, f"Random planted partition: {n} nodes, {groups} groups, weights 2-6.", n, edges))
    return out


def write_vectors(directory: str = VECTOR_DIR) -> None:
    import json
    from pathlib import Path

    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    for v in _vector_graphs():
        e = np.asarray(v["edges"], dtype=np.int64).reshape(-1, 3)
        labels, levels = louvain_det(v["n"], e[:, 0], e[:, 1], e[:, 2], return_levels=True)
        v = {**v, "levels": [lv.tolist() for lv in levels], "labels": labels.tolist()}
        text = json.dumps(v, separators=(",", ":"))
        # one edge per line keeps diffs readable
        text = text.replace("],[", "],\n[")
        (d / f"{v['name']}.json").write_text(text + "\n", newline="\n")
        print(v["name"], "n", v["n"], "edges", len(v["edges"]), "levels", len(levels), "communities",
              int(labels.max()) + 1 if len(labels) else 0)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["vectors"]:
        write_vectors()
    else:
        sys.exit("usage: python -m commons_sim.clustering vectors")
