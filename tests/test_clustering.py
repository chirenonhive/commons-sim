"""Deterministic Louvain (SPEC §5c): the reference implementation must reproduce the published test
vectors, and an independent naive implementation of the spec text must agree with it."""

import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from commons_sim.clustering import VECTOR_DIR, _vector_graphs, louvain_det
from commons_sim.engine import CommonsEngine, Params

VECTORS = sorted(Path(VECTOR_DIR).glob("*.json"))


def _edges(v):
    e = np.asarray(v["edges"], dtype=np.int64).reshape(-1, 3)
    return e[:, 0], e[:, 1], e[:, 2]


# --- an independent, deliberately naive implementation of the spec text -------------------------
def naive_louvain(n, edges):
    """Moves are chosen by recomputing the whole partition's modularity as an exact fraction for every
    candidate (no incremental scores), and aggregation rebuilds a weight dict, so it shares no code
    or shortcut with clustering.py."""
    W = {}  # (i, j), i <= j -> weight; (i, i) is a self-loop
    for u, v, w in edges:
        key = (min(u, v), max(u, v))
        W[key] = W.get(key, 0) + w
    members = [[i] for i in range(n)]  # level node -> original nodes

    def Q(comm, N):
        m2 = 2 * sum(W.values())
        if m2 == 0:
            return Fraction(0)
        inside = {}
        tot = {}
        for (i, j), w in W.items():
            if comm[i] == comm[j]:
                inside[comm[i]] = inside.get(comm[i], 0) + w
            tot[comm[i]] = tot.get(comm[i], 0) + w
            tot[comm[j]] = tot.get(comm[j], 0) + w
        return sum(Fraction(2 * inside.get(c, 0), m2) - Fraction(tot.get(c, 0) ** 2, m2 * m2) for c in set(comm))

    while True:
        N = len(members)
        comm = list(range(N))
        nb = {i: set() for i in range(N)}
        for i, j in W:
            if i != j:
                nb[i].add(j)
                nb[j].add(i)
        moved_level = False
        while True:
            moved = False
            for i in range(N):
                d = comm[i]
                cands = {d} | {comm[j] for j in nb[i]}
                score = {}
                for c in cands:
                    comm[i] = c
                    score[c] = Q(comm, N)
                best = max(score.values())
                choice = d if score[d] == best else min(c for c in cands if score[c] == best)
                comm[i] = choice
                if choice != d:
                    moved = moved_level = True
            if not moved:
                break
        if not moved_level:
            break
        order = sorted(set(comm), key=lambda c: min(i for i in range(N) if comm[i] == c))
        new = {c: k for k, c in enumerate(order)}
        W2 = {}
        for (i, j), w in W.items():
            key = (min(new[comm[i]], new[comm[j]]), max(new[comm[i]], new[comm[j]]))
            W2[key] = W2.get(key, 0) + w
        W = W2
        groups = [[] for _ in order]
        for i in range(N):
            groups[new[comm[i]]] += members[i]
        members = groups
    lab = [0] * n
    for k, mem in enumerate(members):
        for i in mem:
            lab[i] = k
    return lab


# --- vectors ---------------------------------------------------------------------------------
def test_vector_files_exist_for_every_vector_graph():
    assert {p.stem for p in VECTORS} == {v["name"] for v in _vector_graphs()}


@pytest.mark.parametrize("path", VECTORS, ids=lambda p: p.stem)
def test_reference_reproduces_the_vector(path):
    v = json.loads(path.read_text())
    labels, levels = louvain_det(v["n"], *_edges(v), return_levels=True)
    assert labels.tolist() == v["labels"]
    assert [lv.tolist() for lv in levels] == v["levels"]


@pytest.mark.parametrize("path", [p for p in VECTORS if json.loads(p.read_text())["n"] <= 60], ids=lambda p: p.stem)
def test_naive_implementation_of_the_spec_text_agrees_on_the_vectors(path):
    v = json.loads(path.read_text())
    assert naive_louvain(v["n"], v["edges"]) == v["labels"]


@pytest.mark.parametrize("seed", range(40))
def test_naive_and_reference_agree_on_random_graphs(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(2, 25))
    p = rng.uniform(0.05, 0.5)
    edges = [(i, j, int(rng.integers(1, 5 if seed % 2 else 2))) for i in range(n) for j in range(i + 1, n)
             if rng.random() < p]
    e = np.asarray(edges, dtype=np.int64).reshape(-1, 3)
    assert louvain_det(n, e[:, 0], e[:, 1], e[:, 2]).tolist() == naive_louvain(n, edges)


# --- properties --------------------------------------------------------------------------------
def test_edge_order_and_direction_do_not_matter():
    v = json.loads((Path(VECTOR_DIR) / "planted_60.json").read_text())
    s, d, w = _edges(v)
    perm = np.random.default_rng(1).permutation(len(s))
    flip = np.random.default_rng(2).random(len(s)) < 0.5
    s2, d2 = np.where(flip, d, s)[perm], np.where(flip, s, d)[perm]
    assert louvain_det(v["n"], s2, d2, w[perm]).tolist() == v["labels"]


def test_scaling_every_weight_changes_nothing():
    v = json.loads((Path(VECTOR_DIR) / "karate.json").read_text())
    s, d, w = _edges(v)
    assert louvain_det(v["n"], s, d, 7 * w).tolist() == v["labels"]


def test_labels_are_numbered_by_smallest_member():
    v = json.loads((Path(VECTOR_DIR) / "planted_200.json").read_text())
    lab = np.asarray(v["labels"])
    firsts = [int(np.flatnonzero(lab == c)[0]) for c in range(lab.max() + 1)]
    assert firsts == sorted(firsts)


def test_invalid_input_is_rejected():
    with pytest.raises(ValueError):
        louvain_det(3, [0], [0], [1])  # self-loop
    with pytest.raises(ValueError):
        louvain_det(3, [0], [1], [0])  # weight 0
    with pytest.raises(ValueError):
        louvain_det(3, [0, 1], [1, 0], [1, 1])  # duplicate edge
    with pytest.raises(ValueError):
        louvain_det(2, [0], [2], [1])  # node out of range


# --- engine ------------------------------------------------------------------------------------
def _ring_world():
    """5 ring members liking every post of each other; 20 outsiders who mostly like each other, and
    5 of them like one ring post each (the ring stays insular: 80 of its 85 likes come from inside)."""
    acc = pd.DataFrame({"tier": [2] * 25, "stake": [1000.0] * 25})
    authors = [i // 4 for i in range(20)] + list(range(5, 25))
    posts = pd.DataFrame({"post": range(40), "author": authors, "created": [1.0] * 40})
    rows = [(v, p, 2.0) for v in range(5) for p in range(20) if authors[p] != v]
    rng = np.random.default_rng(0)
    for v in range(5, 25):
        others = [p for p in range(20, 40) if authors[p] != v]
        rows += [(v, int(p), 3.0) for p in rng.choice(others, 3, replace=False)]
    rows += [(v, 4 * (v - 5), 3.5) for v in range(5, 10)]
    likes = pd.DataFrame(rows, columns=["voter", "post", "t"])
    return acc, likes, posts


@pytest.mark.parametrize("partition", ["igraph", "louvain_det"])
def test_both_partitions_flag_a_complete_ring(partition):
    acc, likes, posts = _ring_world()
    res = CommonsEngine(Params(ring_partition=partition), acc).run_epoch(likes, posts, 100.0)
    inner = res.likes[(res.likes.voter < 5) & (res.likes.post < 20)]
    assert len(res.diagnostics["flagged_clusters"]) >= 1
    assert inner.m_cluster.max() == pytest.approx(0.2)
    assert (res.likes[res.likes.voter >= 5].m_cluster == 1.0).all()


def test_unknown_partition_is_an_error():
    acc, likes, posts = _ring_world()
    with pytest.raises(ValueError):
        CommonsEngine(Params(ring_partition="nope"), acc).run_epoch(likes, posts, 100.0)
