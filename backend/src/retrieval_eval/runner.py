from __future__ import annotations

import math

from .benchmark import Benchmark
from .metrics import evaluate_query, mean_metrics
from .provenance import make_run_record


def _describe_retriever(retriever) -> dict:
    describe = getattr(retriever, "describe", None)
    if callable(describe):
        return describe()
    return {"name": type(retriever).__name__}


def _run_score(hit: dict) -> float:
    """Return a score where larger values always rank better.

    BM25 exposes `score`; PassageSearchService exposes `distance` (smaller is
    better). Prefer a real score when present, otherwise negate distance.
    """
    score = hit.get("score")
    if score is not None:
        value = float(score)
    elif hit.get("distance") is not None:
        value = -float(hit["distance"])
    else:
        # Rank-only retrievers remain representable without inventing a
        # similarity scale. The descending score preserves their order.
        value = -float(hit.get("rank", 0))
    if not math.isfinite(value):
        raise ValueError(f"retriever returned a non-finite score for {hit.get('passage_id')}")
    return value


def evaluate_retriever(retriever, queries: dict, qrels: dict, *, scale: str,
                       start_year: int = 0, end_year: int = 9999,
                       limit: int = 100, ks=(5, 10, 20),
                       benchmark_name: str = "unnamed",
                       benchmark_version: str = "1",
                       benchmark_metadata: dict | None = None,
                       retriever_config: dict | None = None,
                       corpus_fingerprint: str | None = None,
                       extra_provenance: dict | None = None) -> dict:
    benchmark = Benchmark(
        name=benchmark_name, version=benchmark_version,
        queries=queries, qrels=qrels, metadata=benchmark_metadata or {},
    )
    if limit < 1:
        raise ValueError("limit must be >= 1")
    if start_year > end_year:
        raise ValueError("start_year must be <= end_year")
    if not ks or any(not isinstance(k, int) or isinstance(k, bool) or k < 1 for k in ks):
        raise ValueError("all metric cutoffs must be positive integers")

    per_query, rankings, run = {}, {}, {}
    for qid, row in queries.items():
        hits = retriever.search(row["query"], limit=limit,
                                start_year=start_year, end_year=end_year,
                                scale=scale)
        unique_hits = []
        seen = set()
        for hit in hits:
            pid = str(hit["passage_id"])
            if pid in seen:
                continue
            seen.add(pid)
            unique_hits.append({**hit, "passage_id": pid, "run_score": _run_score(hit)})
        run[qid] = unique_hits
        ranking = [hit["passage_id"] for hit in unique_hits]
        rankings[qid] = ranking
        per_query[qid] = evaluate_query(ranking, qrels.get(qid, {}), ks)

    scope = {"scale": scale, "start_year": start_year, "end_year": end_year}
    retriever_description = _describe_retriever(retriever)
    if retriever_config:
        retriever_description = {**retriever_description, "overrides": retriever_config}
    run_record = make_run_record(
        benchmark=benchmark.snapshot(), retriever=retriever_description,
        scope=scope, limit=limit, cutoffs=tuple(ks),
        corpus_fingerprint=corpus_fingerprint or retriever_description.get("corpus_fingerprint"),
        extra=extra_provenance,
    )
    return {
        "scale": scale, "start_year": start_year, "end_year": end_year,
        "limit": limit, "per_query": per_query,
        "mean": mean_metrics(per_query), "rankings": rankings, "run": run,
        "queries_without_relevant_qrels": [
            q for q in queries if not any(v > 0 for v in qrels.get(q, {}).values())
        ],
        "provenance": run_record,
    }


def evaluate_benchmark(retriever, benchmark: Benchmark, **kwargs) -> dict:
    """Convenience wrapper when benchmark definitions are held as one object."""
    return evaluate_retriever(
        retriever, dict(benchmark.queries), dict(benchmark.qrels),
        benchmark_name=benchmark.name, benchmark_version=benchmark.version,
        benchmark_metadata=dict(benchmark.metadata), **kwargs,
    )
