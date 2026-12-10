"""
association/stats.py - association statistics. Pure Python/numpy, no DB.

Contingency table for one word w in one time bin:

                      w        not w
    in contexts       a        b          n1 = a + b   (eligible tokens in context spans)
    outside           c        d          N - n1       (rest of the bin)

    K = a + c = frequency of w in the bin;  N = eligible tokens in the bin.

Context spans are merged per document before counting, so every token position
is counted at most once however many concept members surround it.
"""

from __future__ import annotations

import math

import numpy as np


class InconsistentCounts(ValueError):
    """Context counts exceed the baseline (baseline built from different data)."""


def _term(o: float, e: float) -> float:
    return o * math.log(o / e) if o > 0 else 0.0


def association_stats(a: int, n1: int, K: int, N: int) -> dict | None:
    """
    Return the statistics for one word, or None if the table is degenerate
    (empty margin, so nothing can be tested).
    """
    if a > K or n1 > N or (N - n1) < (K - a) or a > n1:
        raise InconsistentCounts(f"a={a} n1={n1} K={K} N={N}")
    if n1 == 0 or K == 0 or n1 == N or K == N:
        return None

    b = n1 - a
    c = K - a
    d = (N - n1) - c

    ea = n1 * K / N
    eb = n1 * (N - K) / N
    ec = (N - n1) * K / N
    ed = (N - n1) * (N - K) / N

    g2 = 2.0 * (_term(a, ea) + _term(b, eb) + _term(c, ec) + _term(d, ed))
    g2 = max(g2, 0.0)
    # chi-square survival function, 1 d.o.f.
    p = math.erfc(math.sqrt(g2 / 2.0))

    pmi = math.log2(a * N / (n1 * K)) if a > 0 else float("-inf")

    return {
        "expected": ea,
        "pmi": pmi,
        "ppmi": max(pmi, 0.0),
        "g2": g2,
        "p_value": p,
        "direction": 1 if a > ea else -1,
    }


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    """BH-adjusted q-values, in the input order."""
    p = np.asarray(p, dtype=float)
    m = len(p)
    if m == 0:
        return p
    order = np.argsort(p, kind="stable")
    scaled = p[order] * m / np.arange(1, m + 1)
    q_sorted = np.minimum.accumulate(scaled[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.clip(q_sorted, 0.0, 1.0)
    return out
