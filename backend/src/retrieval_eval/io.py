"""JSONL input and JSON report helpers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_jsonl(path: str | Path):
    with Path(path).open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc


def load_queries(path):
    queries = {}
    for row in read_jsonl(path):
        qid, query = row.get("query_id"), row.get("query")
        if not isinstance(qid, str) or not qid.strip() or not isinstance(query, str) or not query.strip():
            raise ValueError("each query row needs non-empty string query_id and query")
        if qid in queries:
            raise ValueError(f"duplicate query_id: {qid}")
        queries[qid] = row
    return queries


def load_qrels(path):
    qrels = {}
    for row in read_jsonl(path):
        qid, pid, rel = row.get("query_id"), row.get("passage_id"), row.get("relevance")
        if not isinstance(qid, str) or not qid.strip() or not isinstance(pid, str) or not pid.strip():
            raise ValueError("qrels rows need non-empty string query_id and passage_id")
        if type(rel) is not int or not 0 <= rel <= 3:
            raise ValueError("relevance must be an integer on the 0-3 scale")
        if pid in qrels.setdefault(qid, {}):
            raise ValueError(f"duplicate qrel: {qid}/{pid}")
        qrels[qid][pid] = rel
    return qrels


def write_json(path: str | Path, value: Any) -> None:
    """Write a UTF-8, stable, human-readable JSON artifact."""
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
