
"""Build BM25 indexes and evaluate BM25/MacBERTh retrieval."""

from datetime import datetime, timezone
from pathlib import Path

from mutatis_mutandis.fast_api.service import PassageSearchService
from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR

from retrieval_eval import (
    BM25Index,
    Benchmark,
    evaluate_benchmark,
    load_queries,
    load_qrels,
    write_json,
    write_trec_run,
)
from retrieval_eval.adapters import BM25Retriever, MacBERThRetriever
from retrieval_eval.lance_corpus import iter_canonical_passages


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

START_YEAR = 1200
END_YEAR = 1500

SCALES = ("local", "medium", "broad")
REPRESENTATION = "l8"

K1 = 1.5
B = 0.75
TOKENIZER_ID = "unicode-casefold-no-stemming-v1"

LIMIT = 100
CUTOFFS = (5, 10, 20)

BACKEND_DIR = Path(__file__).resolve().parents[2]
EVALUATION_DIR = BACKEND_DIR / "evaluation" / "visible_difference"

QUERIES_PATH = EVALUATION_DIR / "queries.tsv"
QRELS_PATH = EVALUATION_DIR / "qrels.tsv"


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def make_output_dir() -> Path:
    """Create a unique output directory for this execution."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = EVALUATION_DIR / "runs" / timestamp
    output_dir.mkdir(parents=True, exist_ok=False)
    return output_dir


def save_report(report: dict, output_dir: Path, run_name: str) -> None:
    """Save metrics/provenance separately from the TREC ranking file."""

    # Do not duplicate passage text in the JSON report.
    summary = {
        "scale": report["scale"],
        "start_year": report["start_year"],
        "end_year": report["end_year"],
        "limit": report["limit"],
        "mean": report["mean"],
        "per_query": report["per_query"],
        "rankings": report["rankings"],
        "queries_without_relevant_qrels": (
            report["queries_without_relevant_qrels"]
        ),
        "provenance": report["provenance"],
    }

    write_json(output_dir / f"{run_name}.json", summary)

    count = write_trec_run(
        report,
        output_dir / f"{run_name}.trec",
        run_name=run_name,
    )

    print(f"  Wrote {count:,} ranked results")


def evaluate_one(
    retriever,
    queries: dict,
    qrels: dict,
    *,
    scale: str,
    run_name: str,
    output_dir: Path,
    corpus_fingerprint: str | None = None,
) -> dict:
    report = evaluate_benchmark(
        retriever,
        Benchmark(
            name="visible-difference",
            version="1",
            queries=queries,
            qrels=qrels,
            metadata={
                "representation": REPRESENTATION,
                "start_year": START_YEAR,
                "end_year": END_YEAR,
                "scale": scale,
                "description": (
                    "Exploratory retrieval benchmark for historical "
                    "representations of extraordinary paleness."
                ),
            },
        ),
        scale=scale,
        start_year=START_YEAR,
        end_year=END_YEAR,
        limit=LIMIT,
        ks=CUTOFFS,
        corpus_fingerprint=corpus_fingerprint,
        extra_provenance={
            "run_name": run_name,
            "representation": REPRESENTATION,
        },
    )

    print(f"\n{run_name}")
    print("-" * len(run_name))

    for metric, value in report["mean"].items():
        print(f"  {metric:16s} {value:.4f}")

    if report["queries_without_relevant_qrels"]:
        print(
            "  WARNING: queries without positive judgements:",
            report["queries_without_relevant_qrels"],
        )

    save_report(report, output_dir, run_name)
    return report


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    if not QUERIES_PATH.exists():
        raise FileNotFoundError(QUERIES_PATH)

    if not QRELS_PATH.exists():
        raise FileNotFoundError(QRELS_PATH)

    queries = load_queries(QUERIES_PATH)
    qrels = load_qrels(QRELS_PATH)

    if not queries:
        raise ValueError(f"No evaluation queries found in {QUERIES_PATH}")

    if not qrels:
        raise ValueError(
            "No relevance judgements found. Populate qrels.tsv "
            "before calculating retrieval metrics."
        )

    print(f"Queries: {len(queries)}")
    print(f"Judged query-passage pairs: "
          f"{sum(len(rows) for rows in qrels.values())}")

    service = PassageSearchService(
        LANCE_INDEXES_DIR,
        application_name="retrieval-eval",
    )

    macberth = MacBERThRetriever(
        service,
        representation=REPRESENTATION,
    )

    output_dir = make_output_dir()
    print(f"\nOutput directory: {output_dir}")

    indexes = {}

    # Build one BM25 index per passage scale.
    for scale in SCALES:
        print(f"\nBuilding BM25 index: {scale}")

        documents = list(iter_canonical_passages(
            service,
            representation=REPRESENTATION,
            scale=scale,
            start_year=START_YEAR,
            end_year=END_YEAR,
            batch_size=256,
        ))

        index = BM25Index(
            documents,
            k1=K1,
            b=B,
            tokenizer_id=TOKENIZER_ID,
        )

        indexes[scale] = index

        description = index.describe()

        print(f"  Documents: {index.n:,}")
        print(f"  Average length: {index.avgdl:.2f}")
        print(f"  Vocabulary: {len(index.doc_freqs):,}")
        print(f"  Corpus fingerprint: {index.corpus_fingerprint}")

        write_json(
            output_dir / f"bm25_{scale}_index.json",
            description,
        )

    # Evaluate BM25 and MacBERTh at each scale.
    reports = {}

    for scale in SCALES:
        print(f"\n{'=' * 72}")
        print(f"EVALUATING SCALE: {scale.upper()}")
        print("=" * 72)

        bm25 = BM25Retriever(indexes[scale])

        name = f"bm25_{scale}"
        reports[name] = evaluate_one(
            bm25,
            queries,
            qrels,
            scale=scale,
            run_name=name,
            output_dir=output_dir,
            corpus_fingerprint=indexes[scale].corpus_fingerprint,
        )

        name = f"macberth_{scale}"
        reports[name] = evaluate_one(
            macberth,
            queries,
            qrels,
            scale=scale,
            run_name=name,
            output_dir=output_dir,
        )

    # Aggregate comparison table.
    print(f"\n{'=' * 72}")
    print("MEAN METRICS")
    print("=" * 72)

    metric_names = (
        "mrr",
        "map",
        "precision@10",
        "recall@10",
        "ndcg@10",
        "precision@20",
        "recall@20",
        "ndcg@20",
    )

    print(f"{'Run':20s}" + "".join(f"{m:>14s}" for m in metric_names))

    for name, report in reports.items():
        values = report["mean"]
        print(
            f"{name:20s}"
            + "".join(
                f"{values.get(metric, 0.0):14.4f}"
                for metric in metric_names
            )
        )

    print(f"\nResults saved in: {output_dir}")


if __name__ == "__main__":
    main()
