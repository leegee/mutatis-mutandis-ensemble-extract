from __future__ import annotations

from .benchmark import Benchmark
from .metrics import evaluate_query, mean_metrics
from .provenance import make_run_record


def _describe_retriever(retriever) -> dict:
    describe = getattr(retriever, "describe", None)
    if callable(describe):
        return describe()
    return {"name": type(retriever).__name__}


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
    if any(not isinstance(k, int) or k < 1 for k in ks):
        raise ValueError("all metric cutoffs must be positive integers")

    per_query, rankings = {}, {}
    for qid, row in queries.items():
        hits = retriever.search(row["query"], limit=limit,
                                start_year=start_year, end_year=end_year,
                                scale=scale)
        ranking = [hit["passage_id"] for hit in hits]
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
        "mean": mean_metrics(per_query), "rankings": rankings,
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
