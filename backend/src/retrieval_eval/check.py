from collections import defaultdict

from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR
from mutatis_mutandis.lib.corpus_db import get_connection
from mutatis_mutandis.fast_api.service import PassageSearchService
from mutatis_mutandis.fast_api.texts import fetch_passage_texts
from mutatis_mutandis.fast_api.core import candidate_tables

START_YEAR = 1400
END_YEAR = 1600
BATCH_SIZE = 256
SCALES = ("local", "medium", "broad")

service = PassageSearchService(LANCE_INDEXES_DIR)

tables = candidate_tables(
    service._db,
    representation="l8",
    start_year=START_YEAR,
    end_year=END_YEAR,
)

records_by_scale = defaultdict(list)

for name in tables:
    arrow = service._db.open_table(name).to_arrow()

    for record in arrow.to_pylist():
        year = record["pub_year"]
        scale = record["scale"]

        if START_YEAR <= year <= END_YEAR and scale in SCALES:
            records_by_scale[scale].append(record)

conn = get_connection()

try:
    for scale in SCALES:
        records = records_by_scale[scale]
        missing = 0
        empty = 0
        total_chars = 0
        min_chars = None
        max_chars = 0

        print(f"\n{scale.upper()}: {len(records):,} passages")

        for start in range(0, len(records), BATCH_SIZE):
            batch = records[start:start + BATCH_SIZE]
            texts = fetch_passage_texts(conn, batch)

            for record, result in zip(batch, texts):
                text = result["passage_text"]

                if text is None:
                    missing += 1
                    continue

                length = len(text)
                total_chars += length
                min_chars = length if min_chars is None else min(min_chars, length)
                max_chars = max(max_chars, length)

                if not text.strip():
                    empty += 1

        print("  Missing:", missing)
        print("  Empty:", empty)
        print("  Total characters:", f"{total_chars:,}")
        print("  Min text length:", min_chars)
        print("  Max text length:", max_chars)

finally:
    conn.close()