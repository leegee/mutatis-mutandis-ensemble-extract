"""
macberth_diagnostics.py

Diagnose the existing MacBERTh tokenizer against the extracted Corpus of Middle English Prose and Verse.

Outputs:
    summary.json
    graphemes.tsv
    fragmented_words.tsv
    non_ascii_ngrams.tsv

Does not modify the tokenizer or model.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import unicodedata
from pathlib import Path

from transformers import AutoTokenizer

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR, OUT_DIR
from mutatis_mutandis.lib.macberth import MACBERTH_MODEL_PATH


WORD_RE = re.compile(r"\S+")


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input-dir", type=Path, default=CME_PROCESSED_DIR / "texts")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR / "macberth_diagnostics")
    parser.add_argument("--model-dir", type=Path, default=MACBERTH_MODEL_PATH)

    parser.add_argument(
        "--max-words",
        type=int,
        default=1_000_000,
        help="Maximum whitespace-delimited words to inspect; 0 means all.",
    )
    parser.add_argument("--batch-size", type=int, default=2048)
    parser.add_argument("--min-word-frequency", type=int, default=3)
    parser.add_argument("--top", type=int, default=500)

    return parser.parse_args()


def write_tsv(path, headers, rows):
    import csv

    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=headers,
            delimiter="\t",
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)


def iter_words(path):
    with path.open(
        "r",
        encoding="utf-8-sig",
        errors="replace",
    ) as f:
        for line in f:
            yield from WORD_RE.findall(line)


def main():
    args = parse_args()

    if not args.input_dir.is_dir():
        raise FileNotFoundError(args.input_dir)

    if not args.model_dir.is_dir():
        raise FileNotFoundError(args.model_dir)

    if args.batch_size < 1:
        raise ValueError("--batch-size must be positive")

    paths = sorted(args.input_dir.glob("*.txt"))

    if not paths:
        raise FileNotFoundError(
            f"No .txt files found in {args.input_dir}"
        )

    print(f"Loading tokenizer: {args.model_dir}")

    tokenizer = AutoTokenizer.from_pretrained(
        args.model_dir,
        local_files_only=True,
        use_fast=True,
    )

    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required.")

    unk_id = tokenizer.unk_token_id

    # Character and character-sequence statistics.
    char_counts = collections.Counter()
    bigram_counts = collections.Counter()
    trigram_counts = collections.Counter()

    # Whole-word tokenisation statistics.
    word_counts = collections.Counter()
    fragmented_words = collections.Counter()
    fragmentation_histogram = collections.Counter()

    total_words = 0
    total_subwords = 0
    total_unknown_words = 0
    total_unknown_pieces = 0
    total_characters = 0

    pending = []
    words_seen = 0
    documents_processed = 0

    def process_batch(words):
        nonlocal total_words
        nonlocal total_subwords
        nonlocal total_unknown_words
        nonlocal total_unknown_pieces

        if not words:
            return

        # Each example contains one pre-split word. This allows us
        # to measure the WordPiece fragmentation of individual words.
        encoded = tokenizer(
            [[word] for word in words],
            is_split_into_words=True,
            add_special_tokens=False,
            truncation=False,
            padding=False,
        )

        for word, ids in zip(words, encoded["input_ids"]):
            pieces = len(ids)

            total_words += 1
            total_subwords += pieces

            word_counts[word] += 1
            fragmentation_histogram[pieces] += 1

            unknowns = (
                sum(token_id == unk_id for token_id in ids)
                if unk_id is not None
                else 0
            )

            if unknowns:
                total_unknown_words += 1
                total_unknown_pieces += unknowns

            if pieces > 1:
                fragmented_words[word] += 1

    stop = False

    for path in paths:
        documents_processed += 1

        for word in iter_words(path):
            if args.max_words and words_seen >= args.max_words:
                stop = True
                break

            words_seen += 1
            pending.append(word)

            for char in word:
                char_counts[char] += 1
                total_characters += 1

            # Count only sequences containing non-ASCII characters.
            for i in range(len(word) - 1):
                sequence = word[i:i + 2]
                if any(ord(c) > 127 for c in sequence):
                    bigram_counts[sequence] += 1

            for i in range(len(word) - 2):
                sequence = word[i:i + 3]
                if any(ord(c) > 127 for c in sequence):
                    trigram_counts[sequence] += 1

            if len(pending) >= args.batch_size:
                process_batch(pending)
                pending.clear()

        if stop:
            break

    process_batch(pending)

    # ---------------------------------------------------------
    # Grapheme coverage
    # ---------------------------------------------------------

    grapheme_rows = []

    for char, count in char_counts.most_common():
        ids = tokenizer.encode(
            char,
            add_special_tokens=False,
        )

        tokens = tokenizer.convert_ids_to_tokens(ids)

        grapheme_rows.append({
            "character": char,
            "codepoint": f"U+{ord(char):04X}",
            "unicode_name": unicodedata.name(
                char,
                "UNNAMED",
            ),
            "frequency": count,
            "isolated_token_count": len(ids),
            "isolated_tokens": " ".join(tokens),
            "contains_unknown": (
                unk_id in ids if unk_id is not None else False
            ),
        })

    # ---------------------------------------------------------
    # Frequently fragmented words
    # ---------------------------------------------------------

    fragmented_rows = []

    for word, count in fragmented_words.most_common():
        frequency = word_counts[word]

        if frequency < args.min_word_frequency:
            continue

        ids = tokenizer.encode(
            word,
            add_special_tokens=False,
        )

        tokens = tokenizer.convert_ids_to_tokens(ids)

        fragmented_rows.append({
            "word": word,
            "frequency": frequency,
            "subword_count": len(ids),
            "tokens": " ".join(tokens),
            "unknown_pieces": (
                sum(token_id == unk_id for token_id in ids)
                if unk_id is not None else 0
            ),
        })

        if len(fragmented_rows) >= args.top:
            break

    # ---------------------------------------------------------
    # Non-ASCII character sequences
    # ---------------------------------------------------------

    ngram_rows = []

    for label, counter in (
        ("bigram", bigram_counts),
        ("trigram", trigram_counts),
    ):
        for sequence, count in counter.most_common(args.top):
            ngram_rows.append({
                "type": label,
                "sequence": sequence,
                "codepoints": " ".join(
                    f"U+{ord(c):04X}" for c in sequence
                ),
                "frequency": count,
            })

    # ---------------------------------------------------------
    # Summary
    # ---------------------------------------------------------

    multiple_pieces = sum(
        count
        for pieces, count in fragmentation_histogram.items()
        if pieces > 1
    )

    summary = {
        "input_directory": str(args.input_dir.resolve()),
        "model_directory": str(args.model_dir.resolve()),
        "documents_available": len(paths),
        "documents_processed": documents_processed,
        "whitespace_tokens_read": words_seen,
        "words_tokenised": total_words,
        "characters_read": total_characters,
        "distinct_characters": len(char_counts),
        "total_subword_tokens": total_subwords,
        "mean_subwords_per_word": (
            total_subwords / total_words
            if total_words else None
        ),
        "words_split_into_multiple_pieces": multiple_pieces,
        "percentage_words_split": (
            100 * multiple_pieces / total_words
            if total_words else None
        ),
        "fragmentation_distribution": {
            str(k): v
            for k, v in sorted(fragmentation_histogram.items())
        },
        "unknown_token": tokenizer.unk_token,
        "unknown_token_id": unk_id,
        "words_containing_unknown": total_unknown_words,
        "percentage_words_containing_unknown": (
            100 * total_unknown_words / total_words
            if total_words else None
        ),
        "unknown_subword_occurrences": total_unknown_pieces,
        "vocabulary_size": len(tokenizer),
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)

    with (
        args.output_dir / "summary.json"
    ).open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    write_tsv(
        args.output_dir / "graphemes.tsv",
        [
            "character",
            "codepoint",
            "unicode_name",
            "frequency",
            "isolated_token_count",
            "isolated_tokens",
            "contains_unknown",
        ],
        grapheme_rows,
    )

    write_tsv(
        args.output_dir / "fragmented_words.tsv",
        [
            "word",
            "frequency",
            "subword_count",
            "tokens",
            "unknown_pieces",
        ],
        fragmented_rows,
    )

    write_tsv(
        args.output_dir / "non_ascii_ngrams.tsv",
        [
            "type",
            "sequence",
            "codepoints",
            "frequency",
        ],
        ngram_rows,
    )

    print("\nDiagnostic summary:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    print(f"\nReports written to: {args.output_dir}")


if __name__ == "__main__":
    main()
