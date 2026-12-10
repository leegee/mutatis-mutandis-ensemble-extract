"""Immutable, content-addressed evaluation benchmarks.

A benchmark is a named/versioned snapshot of query definitions, qrels and
scope metadata. Its content hash is independent of its display name/version,
so identical benchmark content has the same identity wherever it is stored.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from .provenance import content_hash


def _freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, set):
        return frozenset(_freeze(v) for v in value)
    return value


def _thaw(value):
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_thaw(v) for v in value)
    return value


@dataclass(frozen=True)
class Benchmark:
    name: str
    version: str
    queries: Mapping[str, Mapping[str, Any]]
    qrels: Mapping[str, Mapping[str, int]]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Freeze nested mappings/sequences so a benchmark cannot be silently
        # mutated after its content hash has been used in a run record.
        object.__setattr__(self, "queries", _freeze(self.queries))
        object.__setattr__(self, "qrels", _freeze(self.qrels))
        object.__setattr__(self, "metadata", _freeze(self.metadata))
        if not self.name.strip():
            raise ValueError("benchmark name must not be empty")
        if not self.version.strip():
            raise ValueError("benchmark version must not be empty")
        for query_id, row in self.queries.items():
            if not query_id or not isinstance(row.get("query"), str) or not row["query"].strip():
                raise ValueError(f"invalid query definition: {query_id!r}")
        unknown = set(self.qrels) - set(self.queries)
        if unknown:
            raise ValueError(f"qrels refer to unknown query IDs: {sorted(unknown)}")
        for query_id, judgments in self.qrels.items():
            for passage_id, grade in judgments.items():
                if not passage_id or type(grade) is not int or not 0 <= grade <= 3:
                    raise ValueError(
                        f"invalid qrel for {query_id!r}/{passage_id!r}: {grade!r}; expected integer 0..3"
                    )

    @property
    def content_hash(self) -> str:
        """SHA-256 of query content, qrels and benchmark scope/metadata."""
        payload = {
            "queries": {qid: _thaw(self.queries[qid]) for qid in sorted(self.queries)},
            "qrels": {
                qid: {pid: self.qrels[qid][pid] for pid in sorted(self.qrels[qid])}
                for qid in sorted(self.qrels)
            },
            "metadata": _thaw(self.metadata),
        }
        return content_hash(payload)

    def snapshot(self) -> dict[str, Any]:
        """Small record suitable for embedding in an evaluation report."""
        return {
            "name": self.name,
            "version": self.version,
            "content_hash": self.content_hash,
            "query_count": len(self.queries),
            "judged_query_count": sum(bool(v) for v in self.qrels.values()),
            "judgment_count": sum(len(v) for v in self.qrels.values()),
            "metadata": _thaw(self.metadata),
        }
