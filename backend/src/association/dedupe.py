"""
association/dedupe.py - near-duplicate detection for context spans. Pure, no DB.

Repeated quotation (the same Bible verse in hundreds of pamphlets) otherwise makes
one passage look like hundreds of independent uses. Windows around a quotation
start and end at different places in different texts, so exact matching fails.
Instead each context is reduced to its content words, then to word-pair shingles;
two contexts are duplicates if they share >= min_shared shingles AND those make up
>= min_overlap of the smaller context's shingles. Shingles that are very common
(> max_posting contexts) or unique to one context are ignored as evidence: the
former are generic phrases, the latter cannot link anything.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

_WORD = re.compile(r"^[^\W\d_]{2,}$")


@dataclass(frozen=True)
class DedupeOptions:
    shingle: int = 2
    min_shared: int = 3
    min_overlap: float = 0.5
    max_posting: int = 2000


def content_tokens(tokens, stop) -> list[str]:
    """Lower-case alphabetic non-stopword tokens, in order."""
    return [t for t in tokens if _WORD.match(t) and t not in stop]


def cluster_near_duplicates(token_lists: list[list[str]], *, shingle: int = 2,
                            min_shared: int = 3, min_overlap: float = 0.5,
                            max_posting: int = 2000, chunk: int = 2000) -> np.ndarray:
    """Return an int label per input; equal labels = near-duplicates (transitively)."""
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    n = len(token_lists)
    if n == 0:
        return np.zeros(0, dtype=int)

    sets = []
    for toks in token_lists:
        if len(toks) >= shingle:
            sets.append({hash(tuple(toks[i:i + shingle])) for i in range(len(toks) - shingle + 1)})
        else:
            sets.append({hash(tuple(toks))} if toks else set())
    sizes = np.array([len(s) for s in sets], dtype=np.int64)

    df = Counter()
    for s in sets:
        df.update(s)
    col = {h: j for j, h in enumerate(h for h, c in df.items() if 2 <= c <= max_posting)}
    if not col:
        return np.arange(n)

    rows, cols = [], []
    for i, s in enumerate(sets):
        for h in s:
            j = col.get(h)
            if j is not None:
                rows.append(i)
                cols.append(j)
    A = sparse.csr_matrix((np.ones(len(rows), dtype=np.int32), (rows, cols)), shape=(n, len(col)))
    At = A.T.tocsr()

    er, ec = [], []
    for start in range(0, n, chunk):
        C = (A[start:start + chunk] @ At).tocoo()
        r = C.row.astype(np.int64) + start
        c = C.col.astype(np.int64)
        shared = C.data
        m = (c > r) & (shared >= min_shared)
        r, c, shared = r[m], c[m], shared[m]
        ok = shared / np.minimum(sizes[r], sizes[c]) >= min_overlap
        er.append(r[ok])
        ec.append(c[ok])

    er, ec = np.concatenate(er), np.concatenate(ec)
    graph = sparse.csr_matrix((np.ones(len(er), dtype=np.int8), (er, ec)), shape=(n, n))
    _, labels = connected_components(graph, directed=False)
    return labels
