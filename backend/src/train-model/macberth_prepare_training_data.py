
"""
macberth_prepare_training_data.py - Audit the normalised CME corpus and create a reproducible document-level train/validation split for MacBERTh continued MLM training.

Language detection is advisory only. No documents are automatically
excluded. Exclusions must be supplied explicitly in a text file.

Outputs:
    document_audit.csv
    training_manifest.jsonl
    validation_manifest.jsonl
    split_summary.json

The original corpus files and model checkpoints are never modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from mutatis_mutandis.lib.corpus_config import OUT_DIR


# DEFAULT_CORPUS_DIR = OUT_DIR / "macberth_diagnostics" / "texts"
DEFAULT_CORPUS_DIR = OUT_DIR / "cme_processed" / "texts"
# DEFAULT_SOURCE_MANIFEST = OUT_DIR / "cme_processed" / "manifest.jsonl"
DEFAULT_SOURCE_MANIFEST = OUT_DIR / "cme_processed" / "manifest.jsonl"
DEFAULT_OUTPUT_DIR = OUT_DIR / "macberth_training_data"


def load_source_manifest(path: Path) -> dict[str, dict[str, Any]]:
    """Load the CME extraction manifest, indexed by document ID."""
    records: dict[str, dict[str, Any]] = {}

    if not path.exists():
        print(f"Warning: source manifest not found: {path}")
        return records

    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"Warning: invalid JSON on manifest line {line_number}: {exc}")
                continue

            doc_id = record.get("doc_id")
            if doc_id:
                records[str(doc_id)] = record

    return records


def load_exclusions(path: Path | None) -> set[str]:
    """Read one document ID per line; ignore blank lines and comments."""
    excluded = {
        "CME00034",
        "aca1723",  # Mixed ME, modern English, French, Latin and German.
        "CME00046",  # Unmarked modern English and Latin.
    }

    if path is None:
        return excluded

    if not path.exists():
        raise FileNotFoundError(f"Exclusion file not found: {path}")

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            excluded.add(line)

    return excluded


def sample_text(text: str, max_chars: int) -> str:
    """
    Sample from the beginning, middle and end of a document.

    This reduces the risk of classifying a document from a short
    opening section alone.
    """
    if len(text) <= max_chars:
        return text

    section_length = max_chars // 3
    remainder = max_chars - (section_length * 3)

    starts = [
        0,
        max(0, (len(text) // 2) - (section_length // 2)),
        max(0, len(text) - section_length),
    ]

    lengths = [
        section_length,
        section_length,
        section_length + remainder,
    ]

    return "\n".join(
        text[start:start + length]
        for start, length in zip(starts, lengths)
    )


def detect_language(
    text: str,
    max_chars: int,
) -> dict[str, Any]:
    """
    Advisory document-level language detection.

    Requires the optional `langdetect` package. If it is unavailable,
    the audit still runs and language fields are marked unavailable.
    """
    try:
        from langdetect import DetectorFactory, detect_langs
        from langdetect.lang_detect_exception import LangDetectException
    except ImportError:
        return {
            "language": "unavailable",
            "confidence": None,
            "alternatives": "",
            "classification": "unavailable",
        }

    DetectorFactory.seed = 0
    sample = sample_text(text, max_chars)

    try:
        results = detect_langs(sample)
    except LangDetectException:
        return {
            "language": "uncertain",
            "confidence": None,
            "alternatives": "",
            "classification": "uncertain",
        }

    if not results:
        return {
            "language": "uncertain",
            "confidence": None,
            "alternatives": "",
            "classification": "uncertain",
        }

    top = results[0]
    language = top.lang
    confidence = float(top.prob)

    alternatives = ";".join(
        f"{item.lang}:{item.prob:.3f}"
        for item in results[:3]
    )

    if confidence < 0.80:
        classification = "uncertain"
    elif language == "en":
        classification = "likely_english"
    elif language == "la":
        classification = "possible_latin"
    elif language == "de":
        classification = "possible_german"
    else:
        classification = "other"

    return {
        "language": language,
        "confidence": round(confidence, 4),
        "alternatives": alternatives,
        "classification": classification,
    }


def read_document(path: Path) -> tuple[str, int, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return text, len(text), len(text.split())


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit CME documents and prepare a fixed MLM data split."
    )
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=DEFAULT_CORPUS_DIR,
    )
    parser.add_argument(
        "--source-manifest",
        type=Path,
        default=DEFAULT_SOURCE_MANIFEST,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    parser.add_argument(
        "--exclude-file",
        type=Path,
        default=None,
        help="Optional text file containing document IDs to exclude.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--validation-fraction",
        type=float,
        default=0.10,
    )
    parser.add_argument(
        "--language-sample-chars",
        type=int,
        default=30_000,
    )
    args = parser.parse_args()

    if not 0.0 < args.validation_fraction < 1.0:
        parser.error("--validation-fraction must be between 0 and 1")

    if not args.corpus_dir.is_dir():
        raise NotADirectoryError(args.corpus_dir)

    args.output_dir.mkdir(parents=True, exist_ok=True)

    source_metadata = load_source_manifest(args.source_manifest)
    exclusions = load_exclusions(args.exclude_file)

    text_files = sorted(args.corpus_dir.rglob("*.txt"))
    if not text_files:
        raise RuntimeError(f"No .txt files found in {args.corpus_dir}")

    audit_records: list[dict[str, Any]] = []
    eligible_records: list[dict[str, Any]] = []
    seen_doc_ids: set[str] = set()

    for index, path in enumerate(text_files, start=1):
        doc_id = path.stem

        if doc_id in seen_doc_ids:
            raise ValueError(
                f"Duplicate document ID from filename stems: {doc_id}"
            )
        seen_doc_ids.add(doc_id)

        text, char_count, word_count = read_document(path)
        language = detect_language(text, args.language_sample_chars)
        metadata = source_metadata.get(doc_id, {})

        excluded = doc_id in exclusions

        record = {
            "doc_id": doc_id,
            "filename": path.name,
            "relative_path": str(path.relative_to(args.corpus_dir)),
            "word_count": word_count,
            "char_count": char_count,
            "title": metadata.get("title", ""),
            "author": metadata.get("author", ""),
            "editor": metadata.get("editor", ""),
            "source_manifest_found": bool(metadata),
            "detected_language": language["language"],
            "language_confidence": language["confidence"],
            "language_alternatives": language["alternatives"],
            "language_classification": language["classification"],
            "excluded": excluded,
            "exclusion_reason": "explicitly excluded by corpus policy" if excluded else "",
        }

        audit_records.append(record)

        if not excluded:
            eligible_records.append(record)

        if index % 25 == 0:
            print(f"Audited {index}/{len(text_files)} documents")

    unknown_exclusions = exclusions - seen_doc_ids
    if unknown_exclusions:
        print(
            "Warning: exclusion IDs not found in corpus: "
            + ", ".join(sorted(unknown_exclusions))
        )

    # Fixed, document-level random split.
    rng = random.Random(args.seed)
    shuffled = eligible_records.copy()
    rng.shuffle(shuffled)

    if len(shuffled) < 2:
        raise RuntimeError("At least two eligible documents are required.")

    validation_count = max(
        1,
        round(len(shuffled) * args.validation_fraction),
    )
    validation_count = min(validation_count, len(shuffled) - 1)

    validation_ids = {
        record["doc_id"]
        for record in shuffled[:validation_count]
    }

    training_records = []
    validation_records = []

    for record in eligible_records:
        # Keep training manifests deliberately small and independent
        # of publication dates or other bibliographic metadata.
        training_record = {
            "doc_id": record["doc_id"],
            "filename": record["filename"],
            "relative_path": record["relative_path"],
            "word_count": record["word_count"],
            "char_count": record["char_count"],
            "detected_language": record["detected_language"],
            "language_classification": record["language_classification"],
        }

        if record["doc_id"] in validation_ids:
            validation_records.append(training_record)
        else:
            training_records.append(training_record)

    # Audit CSV.
    audit_path = args.output_dir / "document_audit.csv"
    fieldnames = list(audit_records[0].keys())

    with audit_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(audit_records)

    # Split manifests.
    training_path = args.output_dir / "training_manifest.jsonl"
    validation_path = args.output_dir / "validation_manifest.jsonl"

    write_jsonl(training_path, training_records)
    write_jsonl(validation_path, validation_records)

    # Summary.
    language_counts = Counter(
        record["language_classification"]
        for record in audit_records
    )

    included_words = sum(
        record["word_count"]
        for record in eligible_records
    )

    training_words = sum(
        record["word_count"]
        for record in training_records
    )

    validation_words = sum(
        record["word_count"]
        for record in validation_records
    )

    summary = {
        "corpus_directory": str(args.corpus_dir.resolve()),
        "source_manifest": str(args.source_manifest.resolve()),
        "output_directory": str(args.output_dir.resolve()),
        "seed": args.seed,
        "validation_fraction_requested": args.validation_fraction,
        "validation_fraction_actual": (
            len(validation_records) / len(eligible_records)
        ),
        "language_detection": {
            "method": "langdetect, advisory only",
            "sample_chars_per_document": args.language_sample_chars,
            "automatic_language_exclusion": False,
        },
        "documents": {
            "discovered": len(audit_records),
            "excluded_explicitly": len(exclusions & seen_doc_ids),
            "included": len(eligible_records),
            "training": len(training_records),
            "validation": len(validation_records),
            "source_metadata_matched": sum(
                bool(record["source_manifest_found"])
                for record in audit_records
            ),
        },
        "words": {
            "included_total": included_words,
            "training": training_words,
            "validation": validation_words,
        },
        "language_classification_counts": dict(language_counts),
        "files": {
            "audit": audit_path.name,
            "training_manifest": training_path.name,
            "validation_manifest": validation_path.name,
        },
    }

    summary_path = args.output_dir / "split_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nCorpus preparation complete.")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
