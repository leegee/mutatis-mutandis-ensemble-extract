"""Standard ranked-retrieval metrics; no third-party dependencies."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import log2


Qrels = Mapping[str, int]


def _unique_ids(ranked_ids: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in ranked_ids:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def precision_at_k(ranked_ids: Sequence[str], qrels: Qrels, k: int) -> float:
    _check_k(k)
    ranked = _unique_ids(ranked_ids)[:k]
    return sum(qrels.get(pid, 0) > 0 for pid in ranked) / k


def recall_at_k(ranked_ids: Sequence[str], qrels: Qrels, k: int) -> float:
    _check_k(k)
    relevant = sum(rel > 0 for rel in qrels.values())
    if not relevant:
        return 0.0
    ranked = _unique_ids(ranked_ids)[:k]
    found = sum(qrels.get(pid, 0) > 0 for pid in ranked)
    return found / relevant


def f1_at_k(ranked_ids: Sequence[str], qrels: Qrels, k: int) -> float:
    p = precision_at_k(ranked_ids, qrels, k)
    r = recall_at_k(ranked_ids, qrels, k)
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def reciprocal_rank(ranked_ids: Sequence[str], qrels: Qrels) -> float:
    for rank, pid in enumerate(_unique_ids(ranked_ids), start=1):
        if qrels.get(pid, 0) > 0:
            return 1.0 / rank
    return 0.0


def average_precision(ranked_ids: Sequence[str], qrels: Qrels) -> float:
    """AP denominator is all known relevant items in qrels, not retrieved hits."""
    relevant_total = sum(rel > 0 for rel in qrels.values())
    if not relevant_total:
        return 0.0
    hits = 0
    precision_sum = 0.0
    for rank, pid in enumerate(_unique_ids(ranked_ids), start=1):
        if qrels.get(pid, 0) > 0:
            hits += 1
            precision_sum += hits / rank
    return precision_sum / relevant_total


def dcg_at_k(ranked_ids: Sequence[str], qrels: Qrels, k: int) -> float:
    _check_k(k)
    total = 0.0
    for rank, pid in enumerate(_unique_ids(ranked_ids)[:k], start=1):
        rel = max(0, int(qrels.get(pid, 0)))
        total += (2**rel - 1) / log2(rank + 1)
    return total


def ndcg_at_k(ranked_ids: Sequence[str], qrels: Qrels, k: int) -> float:
    _check_k(k)
    actual = dcg_at_k(ranked_ids, qrels, k)
    ideal_rels = sorted((max(0, int(r)) for r in qrels.values()), reverse=True)[:k]
    ideal = sum((2**rel - 1) / log2(rank + 1) for rank, rel in enumerate(ideal_rels, 1))
    return 0.0 if ideal == 0 else actual / ideal


def evaluate_query(ranked_ids: Sequence[str], qrels: Qrels, ks: Sequence[int] = (5, 10, 20)) -> dict[str, float]:
    result = {"mrr": reciprocal_rank(ranked_ids, qrels), "map": average_precision(ranked_ids, qrels)}
    for k in ks:
        result[f"precision@{k}"] = precision_at_k(ranked_ids, qrels, k)
        result[f"recall@{k}"] = recall_at_k(ranked_ids, qrels, k)
        result[f"f1@{k}"] = f1_at_k(ranked_ids, qrels, k)
        result[f"ndcg@{k}"] = ndcg_at_k(ranked_ids, qrels, k)
    return result


def mean_metrics(per_query: Mapping[str, Mapping[str, float]]) -> dict[str, float]:
    if not per_query:
        return {}
    keys = next(iter(per_query.values())).keys()
    return {key: sum(row[key] for row in per_query.values()) / len(per_query) for key in keys}


def _check_k(k: int) -> None:
    if not isinstance(k, int) or k < 1:
        raise ValueError("k must be a positive integer")
