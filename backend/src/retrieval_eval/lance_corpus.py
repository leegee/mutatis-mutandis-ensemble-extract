"""Build BM25's canonical text collection from LanceDB + PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator

from .bm25 import PassageDocument


def iter_canonical_passages(
    service,
    *,
    representation: str = "l8",
    scale: str,
    start_year: int = 0,
    end_year: int = 9999,
    batch_size: int = 256,
) -> Iterator[PassageDocument]:

    if not scale:
        raise ValueError("scale must be specified")
    if start_year > end_year:
        raise ValueError("start_year must be <= end_year")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")

    from mutatis_mutandis.fast_api.core import candidate_tables
    from mutatis_mutandis.fast_api.texts import fetch_passage_texts
    from mutatis_mutandis.lib.corpus_config import PASSAGE_SCALES
    from mutatis_mutandis.lib.corpus_db import get_connection

    if scale not in PASSAGE_SCALES:
        raise ValueError(f"scale must be one of {list(PASSAGE_SCALES)}")

    db = service._db
    columns = [
        "passage_id", "corpus", "doc_id", "pub_year", "scale",
        "char_start", "char_end", "word_start", "word_end",
        "token_start", "token_end",
    ]

    seen_ids: set[str] = set()
    pending: list[dict] = []

    def materialise(records, conn):
        metas = fetch_passage_texts(conn, records)

        for record, meta in zip(records, metas):
            passage_id = str(record["passage_id"])

            if passage_id in seen_ids:
                raise ValueError(f"Duplicate passage_id: {passage_id}")

            seen_ids.add(passage_id)

            passage_text = (meta or {}).get("passage_text")

            if not passage_text or not passage_text.strip():
                raise ValueError(
                    f"Missing text for passage {passage_id}; "
                    "check corpus/document/token offsets"
                )

            yield PassageDocument(
                passage_id=passage_id,
                text=passage_text,
                corpus=str(record["corpus"]),
                doc_id=str(record["doc_id"]),
                pub_year=int(record["pub_year"]),
                scale=str(record["scale"]),
                metadata={
                    "title": (meta or {}).get("title"),
                    "author": (meta or {}).get("author"),
                    "filepath": (meta or {}).get("filepath"),
                },
            )

    table_names = candidate_tables(
        db, representation, start_year, end_year
    )

    with get_connection(
        application_name="retrieval-eval-bm25-build"
    ) as conn:

        for table_name in table_names:
            table = db.open_table(table_name)

            # This LanceDB version exposes to_arrow(), not query().to_batches().
            arrow = table.to_arrow().select(columns)

            for record in arrow.to_pylist():
                year = record["pub_year"]

                if not start_year <= year <= end_year:
                    continue

                if record["scale"] != scale:
                    continue

                pending.append(record)

                if len(pending) >= batch_size:
                    yield from materialise(pending, conn)
                    pending = []

        if pending:
            yield from materialise(pending, conn)