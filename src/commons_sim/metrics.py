"""Concentration metrics."""

from __future__ import annotations

import math

import numpy as np


def gini(x) -> float:
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    if n == 0 or x.sum() == 0:
        return 0.0
    cum = np.cumsum(x)
    return float((n + 1 - 2 * (cum.sum() / cum[-1])) / n)


def top_share(x, frac: float) -> float:
    """Share of the total held by the top ceil(frac * n) entries."""
    x = np.sort(np.asarray(x, dtype=float))[::-1]
    if len(x) == 0 or x.sum() == 0:
        return 0.0
    k = max(1, math.ceil(frac * len(x)))
    return float(x[:k].sum() / x.sum())
