"""Stable hashing and provenance records for reproducible retrieval runs."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


def canonical_json(value: Any) -> str:
    """Canonical JSON representation; rejects NaN/Infinity and non-JSON data."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def make_run_record(*, benchmark: dict, retriever: dict, scope: dict,
                    limit: int, cutoffs: tuple[int, ...] | list[int],
                    corpus_fingerprint: str | None = None,
                    extra: dict | None = None) -> dict:
    """Create a timestamped run record and a deterministic configuration hash.

    `run_fingerprint` identifies the inputs/configuration, not the wall-clock
    execution. `run_id` identifies this particular execution.
    """
    identity = {
        "benchmark_hash": benchmark["content_hash"],
        "retriever": retriever,
        "scope": scope,
        "limit": limit,
        "cutoffs": list(cutoffs),
        "corpus_fingerprint": corpus_fingerprint,
        "extra": extra or {},
    }
    return {
        "run_id": f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "run_fingerprint": content_hash(identity),
        "benchmark": benchmark,
        "retriever": retriever,
        "scope": scope,
        "limit": limit,
        "cutoffs": list(cutoffs),
        "corpus_fingerprint": corpus_fingerprint,
        "extra": extra or {},
    }
