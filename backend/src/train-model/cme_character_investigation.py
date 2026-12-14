
"""
cme_character_investigation.py

Investigate unusual Unicode characters in extracted CME texts.

Reports:
    character_totals.tsv
    character_documents.tsv
    character_occurrences.tsv

The source text is read but never modified or normalised.
"""

from __future__ import annotations

import argparse
import csv
import unicodedata
from collections import Counter
from pathlib import Path

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR, OUT_DIR


TARGETS = (
    "\u019A",  # ƚ LATIN SMALL LETTER L WITH BAR
    "\u210F",  # ℏ PLANCK CONSTANT OVER TWO PI
    "\u0180",  # ƀ LATIN SMALL LETTER B WITH STROKE
    "\u031B",  # COMBINING HORN
    "\u0304",  # COMBINING MACRON
    "\u0318",  # COMBINING LEFT TACK BELOW
)


def describe_character(char: str) -> dict[str, str]:
    return {
        "character": char,
        "codepoint": f"U+{ord(char):04X}",
        "unicode_name": unicodedata.name(char, "UNKNOWN"),
        "nfkc": unicodedata.normalize("NFKC", char),
    }


def write_tsv(path: Path, fieldnames: list[str], rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames,
            delimiter="\t",
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)


def investigate(
    input_dir: Path,
    output_dir: Path,
    context_chars: int = 70,
) -> None:
    files = sorted(input_dir.rglob("*.txt"))

    if not files:
        raise SystemExit(f"No .txt files found under {input_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)

    totals = Counter()
    document_counts = Counter()
    document_rows = []
    occurrence_rows = []

    for file_index, path in enumerate(files, start=1):
        text = path.read_text(encoding="utf-8", errors="replace")
        doc_id = path.stem

        per_document = Counter()

        for char in TARGETS:
            start = 0

            while True:
                pos = text.find(char, start)
                if pos == -1:
                    break

                per_document[char] += 1
                totals[char] += 1

                line_number = text.count("\n", 0, pos) + 1

                left = max(0, pos - context_chars)
                right = min(len(text), pos + len(char) + context_chars)

                context = text[left:right]
                context = (
                    context
                    .replace("\r", "\\r")
                    .replace("\n", "\\n")
                    .replace("\t", "\\t")
                )

                occurrence_rows.append({
                    "doc_id": doc_id,
                    "character": char,
                    "codepoint": f"U+{ord(char):04X}",
                    "line": line_number,
                    "offset": pos,
                    "context": context,
                })

                start = pos + 1

        for char, count in per_document.items():
            document_counts[char] += 1

            document_rows.append({
                "doc_id": doc_id,
                "character": char,
                "codepoint": f"U+{ord(char):04X}",
                "unicode_name": unicodedata.name(char, "UNKNOWN"),
                "count": count,
            })

        if file_index % 25 == 0:
            print(f"Processed {file_index}/{len(files)} documents")

    total_rows = []

    for char in TARGETS:
        info = describe_character(char)
        total_rows.append({
            **info,
            "frequency": totals[char],
            "document_count": document_counts[char],
        })

    document_rows.sort(
        key=lambda r: (r["character"], -r["count"], r["doc_id"])
    )

    occurrence_rows.sort(
        key=lambda r: (r["character"], r["doc_id"], r["offset"])
    )

    write_tsv(
        output_dir / "character_totals.tsv",
        [
            "character",
            "codepoint",
            "unicode_name",
            "nfkc",
            "frequency",
            "document_count",
        ],
        total_rows,
    )

    write_tsv(
        output_dir / "character_documents.tsv",
        [
            "doc_id",
            "character",
            "codepoint",
            "unicode_name",
            "count",
        ],
        document_rows,
    )

    write_tsv(
        output_dir / "character_occurrences.tsv",
        [
            "doc_id",
            "character",
            "codepoint",
            "line",
            "offset",
            "context",
        ],
        occurrence_rows,
    )

    print()
    print(f"Documents processed: {len(files)}")
    print()
    print("Character totals:")

    for row in total_rows:
        print(
            f"{row['character']} "
            f"{row['codepoint']}: "
            f"{row['frequency']:,} occurrences "
            f"in {row['document_count']} documents"
        )

    print()
    print(f"Reports written to: {output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument("--input-dir", type=Path, default=CME_PROCESSED_DIR / "texts")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR / "macberth_diagnostics")
    parser.add_argument( "--context-chars", type=int, default=70, )

    args = parser.parse_args()

    investigate(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        context_chars=args.context_chars,
    )


if __name__ == "__main__":
    main()
