"""Build BM25's canonical text collection from the existing Lance + Postgres stores.

This is deliberately an explicit corpus-building operation: it scans passage
metadata once, fetches text in batches, then builds an in-memory BM25 index.
"""
from __future__ import annotations

from collections.abc import Iterator

from .bm25 import PassageDocument


def iter_canonical_passages(service, *, representation: str = "l8", scale: str,
                            start_year: int = 0, end_year: int = 9999,
                            batch_size: int = 256) -> Iterator[PassageDocument]:
    """Yield fixed Lance passages and their canonical IDs, with Postgres text.

    Uses existing internal project primitives (`candidate_tables` and
    `fetch_passage_texts`); no changes to PassageSearchService are required.
    The Lance table's metadata is scale-independent, so one representation is
    sufficient as the catalogue source.
    """
    from mutatis_mutandis.core import candidate_tables
    from mutatis_mutandis.lib.corpus_db import get_connection
    from mutatis_mutandis.texts import fetch_passage_texts

    db = service._db
    columns = ["passage_id", "corpus", "doc_id", "pub_year", "scale",
               "char_start", "char_end", "word_start", "word_end",
               "token_start", "token_end"]
    pending: list[dict] = []

    def materialise(records: list[dict]):
        with get_connection(application_name="retrieval-eval-bm25-build") as conn:
            metas = fetch_passage_texts(conn, records)
        for record, meta in zip(records, metas):
            text = (meta or {}).get("passage_text")
            if text:
                yield PassageDocument(
                    passage_id=record["passage_id"], text=text,
                    corpus=record["corpus"], doc_id=record["doc_id"],
                    pub_year=record["pub_year"], scale=record["scale"],
                    metadata={"title": (meta or {}).get("title"),
                              "author": (meta or {}).get("author"),
                              "filepath": (meta or {}).get("filepath")},
                )

    for table_name in candidate_tables(db, representation, start_year, end_year):
        table = db.open_table(table_name)
        # Lance scalar predicate limits the table scan to the selected scale.
        escaped_scale = scale.replace("'", "''")
        rows = (table.search().where(
            f"scale = '{escaped_scale}' AND pub_year >= {int(start_year)} AND pub_year <= {int(end_year)}"
        ).select(columns).limit(table.count_rows()).to_list())
        for row in rows:
            pending.append(row)
            if len(pending) >= batch_size:
                yield from materialise(pending)
                pending = []
    if pending:
        yield from materialise(pending)
