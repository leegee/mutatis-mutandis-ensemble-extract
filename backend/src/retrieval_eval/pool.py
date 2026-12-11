"""Build a pooled set of candidate passages for manual relevance judgements.

Run from the backend directory:
    python -m retrieval_eval.pool

After judging every row in evaluation/visible_difference/pool.tsv:
    python -m retrieval_eval.pool --make-qrels
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import OrderedDict
from pathlib import Path

from mutatis_mutandis.fast_api.service import PassageSearchService
from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR

from retrieval_eval import BM25Index, load_queries
from retrieval_eval.adapters import BM25Retriever, MacBERThRetriever
from retrieval_eval.lance_corpus import iter_canonical_passages


START_YEAR = 1200
END_YEAR = 1500
SCALES = ("local", "medium", "broad")
REPRESENTATION = "l8"
POOL_DEPTH = 20
BATCH_SIZE = 256
K1 = 1.5
B = 0.75
TOKENIZER_ID = "unicode-casefold-no-stemming-v1"

BACKEND_DIR = Path(__file__).resolve().parents[2]
EVALUATION_DIR = BACKEND_DIR / "evaluation" / "visible_difference"
QUERIES_PATH = EVALUATION_DIR / "queries.tsv"
POOL_PATH = EVALUATION_DIR / "pool.tsv"
QRELS_PATH = EVALUATION_DIR / "qrels.tsv"

POOL_FIELDS = (
    "query_id",
    "query_text",
    "category",
    "passage_id",
    "pub_year",
    "corpus",
    "doc_id",
    "scale",
    "text",
    "sources",
    "source_ranks",
    "source_scores",
    "relevance",
    "judgement_note",
)


def _string(value):
    return "" if value is None else str(value)


def _candidate_record(hit: dict) -> dict:
    """Copy only stable, useful fields from a retriever hit."""
    return {
        "passage_id": _string(hit.get("passage_id")),
        "pub_year": _string(hit.get("pub_year")),
        "corpus": _string(hit.get("corpus")),
        "doc_id": _string(hit.get("doc_id")),
        "scale": _string(hit.get("scale")),
        "text": _string(hit.get("text")),
    }


def _add_hits(pool: OrderedDict, *, query_id: str, query_text: str,
              category: str, source: str, hits: list[dict], depth: int) -> None:
    for rank, hit in enumerate(hits[:depth], start=1):
        pid = _string(hit.get("passage_id"))
        if not pid:
            raise ValueError(f"{source} returned a hit without passage_id")

        record = pool.setdefault(pid, {
            "query_id": query_id,
            "query_text": query_text,
            "category": category,
            **_candidate_record(hit),
            "sources": [],
            "source_ranks": {},
            "source_scores": {},
            "relevance": "",
            "judgement_note": "",
        })

        # Keep the first non-empty metadata/text, but fill gaps from later hits.
        for field, value in _candidate_record(hit).items():
            if not record.get(field) and value:
                record[field] = value

        if source not in record["sources"]:
            record["sources"].append(source)
        record["source_ranks"][source] = rank

        score = hit.get("score")
        if score is None and hit.get("distance") is not None:
            score = -float(hit["distance"])
        if score is not None:
            record["source_scores"][source] = float(score)


def build_pool(*, overwrite: bool = False, depth: int = POOL_DEPTH) -> Path:
    if depth < 1:
        raise ValueError("pool depth must be at least 1")
    if not QUERIES_PATH.exists():
        raise FileNotFoundError(f"Queries file not found: {QUERIES_PATH}")
    if POOL_PATH.exists() and not overwrite:
        raise FileExistsError(
            f"{POOL_PATH} already exists. Move it aside or rerun with --overwrite."
        )

    queries = load_queries(QUERIES_PATH)
    if not queries:
        raise ValueError(f"No queries found in {QUERIES_PATH}")

    service = PassageSearchService(
        LANCE_INDEXES_DIR,
        application_name="retrieval-eval-pooling",
    )
    macberth = MacBERThRetriever(service, representation=REPRESENTATION)

    # One ordered pool per query; duplicates across systems are merged.
    pools = {qid: OrderedDict() for qid in queries}

    for scale in SCALES:
        print(f"\nBuilding BM25 {scale} index...")
        documents = list(iter_canonical_passages(
            service,
            representation=REPRESENTATION,
            scale=scale,
            start_year=START_YEAR,
            end_year=END_YEAR,
            batch_size=BATCH_SIZE,
        ))
        index = BM25Index(
            documents,
            k1=K1,
            b=B,
            tokenizer_id=TOKENIZER_ID,
        )
        bm25 = BM25Retriever(index)
        print(f"  Indexed {index.n:,} passages")

        for qid, query_row in queries.items():
            query_text = query_row["query"]
            category = _string(query_row.get("category"))

            bm25_hits = bm25.search(
                query_text,
                limit=depth,
                start_year=START_YEAR,
                end_year=END_YEAR,
                scale=scale,
            )
            _add_hits(
                pools[qid], query_id=qid, query_text=query_text,
                category=category, source=f"bm25_{scale}",
                hits=bm25_hits, depth=depth,
            )

            macberth_hits = macberth.search(
                query_text,
                limit=depth,
                start_year=START_YEAR,
                end_year=END_YEAR,
                scale=scale,
            )
            _add_hits(
                pools[qid], query_id=qid, query_text=query_text,
                category=category, source=f"macberth_{scale}",
                hits=macberth_hits, depth=depth,
            )

            print(
                f"  {qid} [{scale}]: BM25={len(bm25_hits)}, "
                f"MacBERTh={len(macberth_hits)}, "
                f"unique pooled={len(pools[qid])}"
            )

    POOL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with POOL_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=POOL_FIELDS, delimiter="\t",
            lineterminator="\n", extrasaction="ignore",
        )
        writer.writeheader()
        for qid in queries:
            for record in pools[qid].values():
                row = dict(record)
                row["sources"] = ";".join(row["sources"])
                row["source_ranks"] = json.dumps(
                    row["source_ranks"], sort_keys=True,
                )
                row["source_scores"] = json.dumps(
                    row["source_scores"], sort_keys=True,
                )
                writer.writerow(row)

    total = sum(len(pool) for pool in pools.values())
    print(f"\nWrote {total:,} unique query-passage candidates to {POOL_PATH}")
    print("Fill in relevance (0-3) and judgement_note for every row.")
    return POOL_PATH


def make_qrels(*, overwrite: bool = False) -> Path:
    """Convert a fully judged pool.tsv into the qrels.tsv scoring file."""
    if not POOL_PATH.exists():
        raise FileNotFoundError(f"Pool file not found: {POOL_PATH}")
    if QRELS_PATH.exists() and not overwrite:
        raise FileExistsError(
            f"{QRELS_PATH} already exists. Use --overwrite to replace it."
        )

    judged = []
    unjudged = []
    seen = set()
    with POOL_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        required = {"query_id", "passage_id", "relevance"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"pool.tsv is missing columns: {sorted(missing)}")

        for line_no, row in enumerate(reader, start=2):
            qid = (row.get("query_id") or "").strip()
            pid = (row.get("passage_id") or "").strip()
            raw_grade = (row.get("relevance") or "").strip()
            if not qid or not pid:
                raise ValueError(f"pool.tsv:{line_no}: query_id/passage_id is blank")
            if not raw_grade:
                unjudged.append(line_no)
                continue
            if not raw_grade.isdigit() or not 0 <= int(raw_grade) <= 3:
                raise ValueError(
                    f"pool.tsv:{line_no}: relevance must be an integer from 0 to 3"
                )
            key = (qid, pid)
            if key in seen:
                raise ValueError(f"duplicate query/passage pair in pool: {qid}/{pid}")
            seen.add(key)
            judged.append({
                "query_id": qid,
                "iteration": "0",
                "passage_id": pid,
                "relevance": int(raw_grade),
                "judgement_note": (row.get("judgement_note") or "").strip(),
            })

    if unjudged:
        preview = ", ".join(map(str, unjudged[:10]))
        suffix = "..." if len(unjudged) > 10 else ""
        raise ValueError(
            f"{len(unjudged)} pool rows are still unjudged (TSV lines {preview}{suffix}). "
            "Judge every pooled passage before creating qrels."
        )

    QRELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with QRELS_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=("query_id", "iteration", "passage_id", "relevance", "judgement_note"),
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(judged)

    print(f"Wrote {len(judged):,} judgements to {QRELS_PATH}")
    return QRELS_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--depth", type=int, default=POOL_DEPTH,
        help=f"number of candidates per system/query (default: {POOL_DEPTH})",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="allow replacing the existing pool.tsv or qrels.tsv",
    )
    parser.add_argument(
        "--make-qrels", action="store_true",
        help="convert a fully judged pool.tsv into qrels.tsv; do not run retrieval",
    )
    args = parser.parse_args()

    if args.make_qrels:
        make_qrels(overwrite=args.overwrite)
    else:
        build_pool(overwrite=args.overwrite, depth=args.depth)


if __name__ == "__main__":
    main()
