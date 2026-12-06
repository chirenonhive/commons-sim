# Test vectors

Reference inputs and outputs that every implementation of the Commons reward rule must
reproduce exactly ([SPEC_v0.4.md](../SPEC_v0.4.md), "Conformance"). Regenerate them with the
reference implementation, never by hand.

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

## `payout/` — the whole epoch rule ([SPEC_v0.4.md](../SPEC_v0.4.md))

19 scenarios, one per file: accounts, then epochs of posts (with beneficiaries), likes (chain
order), follows and decrypted ballots in; per-epoch payouts, amounts received after beneficiary
splits, carry, reputation and intermediate values (budgets, d, b, ring multipliers, flagged
clusters) out. The format is in SPEC_v0.4 §11. Amounts are decimal strings (18-decimal base
units); ids, tiers and times (seconds) are numbers. `engine_divergent` marks the three scenarios
where the Phase 0 simulator knowingly differs from the spec (SPEC_v0.4 §12).

`age_table.json` holds the 720 post-age constants of SPEC_v0.4 §6.2.

```bash
uv run python -m commons_sim.payout_vectors           # rewrite payout/ and age_table.json from reference.py
uv run pytest -q tests/test_reference.py              # reference reproduces them; the float engine agrees on 16 of 19
```
