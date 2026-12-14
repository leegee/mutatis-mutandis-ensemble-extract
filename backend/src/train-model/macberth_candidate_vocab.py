
"""
macberth_candidate_vocab.py

Build a frequency-weighted inventory of Middle English forms
that may benefit from extending the MacBERTh WordPiece vocabulary.

The original corpus and tokenizer are never modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import unicodedata
from collections import Counter
from pathlib import Path

from transformers import AutoTokenizer

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR, OUT_DIR


MODEL_DIR = (
    Path(__file__).resolve().parents[1]
    / "lib"
    / "macberth-huggingface"
)

TEXT_PATTERN = "*.txt"

# Keep apostrophes, including leading apostrophes in forms such as 'tis.
APOSTROPHES = {"'", "’"}


def strip_edge_punctuation(word: str) -> str:
    """Remove punctuation at the edges, retaining apostrophes."""
    start = 0
    end = len(word)

    while start < end:
        char = word[start]
        if (
            unicodedata.category(char).startswith("P")
            and char not in APOSTROPHES
        ):
            start += 1
        else:
            break

    while end > start:
        char = word[end - 1]
        if (
            unicodedata.category(char).startswith("P")
            and char not in APOSTROPHES
        ):
            end -= 1
        else:
            break

    return word[start:end]


def has_non_ascii_letter(word: str) -> bool:
    return any(
        ord(char) > 127
        and unicodedata.category(char).startswith("L")
        for char in word
    )


def normalise_for_report(word: str, normalizer) -> str:
    if normalizer is not None:
        return normalizer.normalize_str(word)
    return word.lower()


def count_words(input_dir: Path) -> tuple[Counter, int, int]:
    """Count corpus forms, returning counts and corpus totals."""
    frequencies = Counter()
    documents = 0
    whitespace_tokens = 0

    files = sorted(input_dir.rglob(TEXT_PATTERN))

    if not files:
        raise FileNotFoundError(
            f"No {TEXT_PATTERN} files found under {input_dir}"
        )

    for path in files:
        documents += 1

        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                for raw_word in line.split():
                    whitespace_tokens += 1
                    word = strip_edge_punctuation(raw_word)

                    if word:
                        frequencies[word] += 1

    return frequencies, documents, whitespace_tokens


def tokenise_types(
    frequencies: Counter,
    tokenizer,
    batch_size: int,
):
    """Tokenise unique word forms in batches."""
    words = list(frequencies)
    normalizer = getattr(
        getattr(tokenizer, "backend_tokenizer", None),
        "normalizer",
        None,
    )

    results = []

    for start in range(0, len(words), batch_size):
        batch = words[start:start + batch_size]

        encoded = tokenizer(
            [[word] for word in batch],
            is_split_into_words=True,
            add_special_tokens=False,
            truncation=False,
        )

        for index, word in enumerate(batch):
            ids = encoded["input_ids"][index]
            pieces = tokenizer.convert_ids_to_tokens(ids)

            results.append({
                "word": word,
                "normalised": normalise_for_report(
                    word, normalizer
                ),
                "frequency": frequencies[word],
                "pieces": pieces,
                "piece_count": len(pieces),
                "is_unk": "[UNK]" in pieces,
                "has_thorn": "þ" in word or "Þ" in word,
                "has_yogh": "ȝ" in word or "Ȝ" in word,
                "has_non_ascii_letter": has_non_ascii_letter(word),
            })

    return results


def write_tsv(path: Path, rows: list[dict], columns: list[str]):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=columns,
            delimiter="\t",
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in rows:
            output = dict(row)

            if isinstance(output.get("pieces"), list):
                output["pieces"] = " ".join(output["pieces"])

            if isinstance(output.get("reasons"), list):
                output["reasons"] = "; ".join(output["reasons"])

            writer.writerow(output)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input-dir", type=Path, default=CME_PROCESSED_DIR / "texts")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR / "macberth_diagnostics")
    parser.add_argument("--model-dir", type=Path, default="src/lib/macberth-huggingface")

    parser.add_argument( "--batch-size", type=int, default=512, )
    parser.add_argument( "--min-frequency", type=int, default=20,
        help="Minimum frequency for ordinary fragmented candidates.",
    )
    parser.add_argument( "--min-historical-frequency", type=int, default=10,
        help="Minimum frequency for forms containing thorn or yogh.",
    )
    parser.add_argument( "--min-unk-frequency", type=int, default=2,
        help="Minimum frequency for unknown-word candidates.",
    )
    parser.add_argument( "--min-pieces", type=int, default=3,
        help="Minimum WordPiece count for ordinary candidates.",
    )

    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading tokenizer: {args.model_dir}")

    tokenizer = AutoTokenizer.from_pretrained(
        args.model_dir,
        local_files_only=True,
    )

    print(f"Vocabulary size: {tokenizer.vocab_size}")
    print(f"Counting forms in: {args.input_dir}")

    frequencies, documents, whitespace_tokens = count_words(
        args.input_dir
    )

    print(f"Documents: {documents:,}")
    print(f"Whitespace tokens: {whitespace_tokens:,}")
    print(f"Distinct forms: {len(frequencies):,}")
    print("Tokenising distinct forms...")

    rows = tokenise_types(
        frequencies,
        tokenizer,
        args.batch_size,
    )

    candidates = []
    unknowns = []

    for row in rows:
        reasons = []
        frequency = row["frequency"]

        if row["is_unk"]:
            unknowns.append(row)

            if frequency >= args.min_unk_frequency:
                reasons.append("unknown")

        if (
            row["has_thorn"] or row["has_yogh"]
        ) and frequency >= args.min_historical_frequency:
            reasons.append("thorn/yogh")

        if (
            row["piece_count"] >= args.min_pieces
            and frequency >= args.min_frequency
            and not row["is_unk"]
        ):
            reasons.append("fragmented")

        if (
            row["has_non_ascii_letter"]
            and frequency >= args.min_historical_frequency
        ):
            reasons.append("non-ASCII letter")

        if reasons:
            candidate = dict(row)
            candidate["reasons"] = reasons

            # Estimated number of WordPieces saved if this form
            # were represented by one token instead.
            candidate["estimated_piece_savings"] = (
                frequency * max(row["piece_count"] - 1, 0)
                if not row["is_unk"]
                else 0
            )

            candidates.append(candidate)

    # Unknown forms first; otherwise rank by estimated savings.
    candidates.sort(
        key=lambda row: (
            not row["is_unk"],
            -row["frequency"] if row["is_unk"] else
            -row["estimated_piece_savings"],
            -row["frequency"],
            row["word"],
        )
    )

    unknowns.sort(
        key=lambda row: (-row["frequency"], row["word"])
    )

    all_rows = sorted(
        rows,
        key=lambda row: (-row["frequency"], row["word"]),
    )

    candidate_columns = [
        "word",
        "normalised",
        "frequency",
        "pieces",
        "piece_count",
        "is_unk",
        "has_thorn",
        "has_yogh",
        "has_non_ascii_letter",
        "estimated_piece_savings",
        "reasons",
    ]

    ordinary_columns = [
        "word",
        "normalised",
        "frequency",
        "pieces",
        "piece_count",
        "is_unk",
        "has_thorn",
        "has_yogh",
        "has_non_ascii_letter",
    ]

    write_tsv(
        args.output_dir / "vocabulary_candidates.tsv",
        candidates,
        candidate_columns,
    )

    write_tsv(
        args.output_dir / "unknown_words.tsv",
        unknowns,
        ordinary_columns,
    )

    write_tsv(
        args.output_dir / "all_word_stats.tsv",
        all_rows,
        ordinary_columns,
    )

    summary = {
        "documents": documents,
        "whitespace_tokens": whitespace_tokens,
        "distinct_forms": len(frequencies),
        "tokenizer_vocabulary_size": tokenizer.vocab_size,
        "candidate_forms": len(candidates),
        "unknown_forms": len(unknowns),
        "unknown_occurrences": sum(
            row["frequency"] for row in unknowns
        ),
        "candidate_occurrences": sum(
            row["frequency"] for row in candidates
        ),
        "candidate_reasons": {
            reason: sum(
                reason in row["reasons"]
                for row in candidates
            )
            for reason in (
                "unknown",
                "thorn/yogh",
                "fragmented",
                "non-ASCII letter",
            )
        },
        "settings": {
            "min_frequency": args.min_frequency,
            "min_historical_frequency": (
                args.min_historical_frequency
            ),
            "min_unk_frequency": args.min_unk_frequency,
            "min_pieces": args.min_pieces,
            "batch_size": args.batch_size,
        },
    }

    with (
        args.output_dir / "summary.json"
    ).open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    print("\nFinished.")
    print(json.dumps(summary, indent=2))
    print(f"\nOutput: {args.output_dir}")


if __name__ == "__main__":
    main()
