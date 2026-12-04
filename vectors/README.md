# Test vectors

Reference inputs and outputs that every implementation of the Commons reward rule must
reproduce exactly (SPEC §14 item 8). Regenerate with the reference implementation, never by hand.

## `clustering/` — partition algorithm (SPEC §5c)

One JSON file per graph:

| Key | Meaning |
| --- | --- |
| `n` | Number of nodes. Node i is the account with the i-th smallest account id. |
| `edges` | `[u, v, w]` triples: undirected edge between nodes u ≠ v with integer weight w ≥ 1, each pair once |
| `levels` | Community label of every node after each level that moved at least one node (debugging aid) |
| `labels` | Final community label of every node, numbered 0..K−1 by smallest node |

An implementation passes when it returns `labels` exactly (and, if it exposes them, `levels`).
Edge order and direction in the input must not matter.

```bash
uv run python -m commons_sim.clustering vectors        # rewrite the files from clustering.py
uv run pytest -q tests/test_clustering.py              # reference + independent implementation agree
```

The tests also run a second, deliberately naive implementation of the SPEC §5c text (exact
fractions, full modularity recomputed for every candidate move) against every vector with up to
60 nodes and 40 random graphs.
