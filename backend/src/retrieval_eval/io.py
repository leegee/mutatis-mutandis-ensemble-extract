"""Input/output helpers for retrieval benchmarks and TREC-compatible runs.

Queries and qrels may be supplied as UTF-8 JSONL or tab-separated files.
The TSV readers accept the header-based formats used by this project.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Mapping


def read_jsonl(path: str | Path):
    with Path(path).open(encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc


def _read_tsv(path: str | Path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not reader.fieldnames:
            raise ValueError(f"{path}: missing TSV header")
        for line_no, row in enumerate(reader, 2):
            if not row or not any((value or "").strip() for value in row.values()):
                continue
            yield line_no, row


def load_queries(path):
    """Return {query_id: row}; accepts JSONL or TSV.

    TSV accepts either `query_text` (preferred) or `query`. The returned
    mapping always contains the canonical `query` key expected by Benchmark.
    """
    path = Path(path)
    queries = {}
    if path.suffix.casefold() in {".tsv", ".tab"}:
        rows = ((line_no, row) for line_no, row in _read_tsv(path))
    else:
        rows = ((None, row) for row in read_jsonl(path))

    for line_no, row in rows:
        qid = row.get("query_id")
        query = row.get("query_text") or row.get("query")
        if not isinstance(qid, str) or not qid.strip() or not isinstance(query, str) or not query.strip():
            where = f"{path}:{line_no}" if line_no else str(path)
            raise ValueError(f"{where}: each query row needs non-empty query_id and query_text/query")
        qid = qid.strip()
        if qid in queries:
            raise ValueError(f"duplicate query_id: {qid}")
        normalised = dict(row)
        normalised["query_id"] = qid
        normalised["query"] = query.strip()
        normalised.pop("query_text", None)
        queries[qid] = normalised
    return queries


def load_qrels(path):
    """Return {query_id: {passage_id: relevance}} from JSONL or TSV.

    TSV columns: query_id, passage_id, relevance. Optional `iteration` and
    `judgement_note` columns are accepted; notes remain in the source file,
    while the scoring structure contains only grades.
    """
    path = Path(path)
    qrels = {}
    if path.suffix.casefold() in {".tsv", ".tab"}:
        rows = ((line_no, row) for line_no, row in _read_tsv(path))
    else:
        rows = ((None, row) for row in read_jsonl(path))

    for line_no, row in rows:
        qid, pid, rel = row.get("query_id"), row.get("passage_id"), row.get("relevance")
        where = f"{path}:{line_no}" if line_no else str(path)
        if not isinstance(qid, str) or not qid.strip() or not isinstance(pid, str) or not pid.strip():
            raise ValueError(f"{where}: qrels rows need non-empty string query_id and passage_id")
        try:
            grade = int(rel) if isinstance(rel, str) and rel.strip().isdigit() else rel
        except (TypeError, ValueError):
            grade = rel
        if type(grade) is not int or not 0 <= grade <= 3:
            raise ValueError(f"{where}: relevance must be an integer on the 0-3 scale")
        qid, pid = qid.strip(), pid.strip()
        if pid in qrels.setdefault(qid, {}):
            raise ValueError(f"duplicate qrel: {qid}/{pid}")
        qrels[qid][pid] = grade
    return qrels


def write_json(path: str | Path, value: Any) -> None:
    """Write a UTF-8, stable, human-readable JSON artifact."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def write_trec_run(report: Mapping[str, Any], path: str | Path, *, run_name: str) -> int:
    """Write a six-column TREC run from an evaluate_retriever report.

    `evaluate_retriever` stores the actual returned hit scores in report['run'].
    Scores are normalised so larger is better (MacBERTh distance becomes
    negative distance). Returns the number of result rows written.
    """
    if not run_name or not run_name.strip():
        raise ValueError("run_name must not be empty")
    run = report.get("run")
    if not isinstance(run, Mapping):
        raise ValueError("report has no 'run' data; use the updated evaluate_retriever")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        for qid, hits in run.items():
            seen = set()
            rank = 0
            for hit in hits:
                pid = str(hit["passage_id"])
                if pid in seen:
                    continue
                seen.add(pid)
                score = float(hit["run_score"])
                if not math.isfinite(score):
                    raise ValueError(f"non-finite run score for {qid}/{pid}")
                rank += 1
                writer.writerow([qid, "Q0", pid, rank, f"{score:.10f}", run_name])
                count += 1
    return count
