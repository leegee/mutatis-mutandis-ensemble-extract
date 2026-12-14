
"""
Test three Middle English vocabulary extensions for MacBERTh.

For each of A, B and C:
  1. Load a fresh original tokenizer.
  2. Add 500 whole-word AddedToken entries.
  3. Test ordinary and pre-tokenised encoding.
  4. Save and reload the tokenizer.
  5. Repeat the tests after reload.
  6. Measure actual token counts over the normalised corpus.

The original MacBERTh tokenizer/model files are never modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import zipfile
from collections import Counter
from pathlib import Path

from transformers import AddedToken, AutoTokenizer

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR, OUT_DIR
from mutatis_mutandis.lib.macberth import MACBERTH_MODEL_PATH

SETS = {
    "A": "vocabulary_set_A_overall_500.txt",
    "B": "vocabulary_set_B_thorn_yogh_500.txt",
    "C": "vocabulary_set_C_combined_500.txt",
}


def read_candidates(candidate_dir: Path) -> dict[str, list[str]]:
    """Read the three selection CSVs produced by macberth_vocab_candidates.py."""

    patterns = {
        "A": "vocabulary_set_A_overall_500.csv",
        "B": "vocabulary_set_B_thorn_yogh_500.csv",
        "C": "vocabulary_set_C_combined_500.csv",
    }

    result = {}

    for set_name, filename in patterns.items():
        path = candidate_dir / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Candidate selection not found: {path}"
            )

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)

            if "word" not in (reader.fieldnames or []):
                raise ValueError(
                    f"No 'word' column in {path}"
                )

            words = [
                row["word"].strip()
                for row in reader
                if row.get("word", "").strip()
            ]

        if len(words) != 500:
            raise ValueError(
                f"Set {set_name}: expected 500 entries, found {len(words)}"
            )

        if len(set(words)) != len(words):
            raise ValueError(
                f"Set {set_name} contains duplicate entries"
            )

        result[set_name] = words

    return result


def load_tokenizer(model_dir: Path):
    tokenizer = AutoTokenizer.from_pretrained(
        model_dir,
        local_files_only=True,
        use_fast=True,
    )

    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required.")

    return tokenizer


def add_vocabulary(tokenizer, words: list[str]) -> int:
    """
    Add normalised, whole-word tokens.

    single_word=True prevents matching the candidate as an arbitrary
    substring inside a longer word.
    """
    tokens = [
        AddedToken(
            word,
            single_word=True,
            normalized=True,
            lstrip=False,
            rstrip=False,
            special=False,
        )
        for word in words
    ]

    return tokenizer.add_tokens(tokens, special_tokens=False)


def encode_raw(tokenizer, word: str) -> list[int]:
    return tokenizer(
        word,
        add_special_tokens=False,
    )["input_ids"]


def encode_pretokenised(tokenizer, word: str) -> list[int]:
    return tokenizer(
        [word],
        is_split_into_words=True,
        add_special_tokens=False,
    )["input_ids"]


def test_words(tokenizer, words: list[str]) -> dict:
    failures = []
    successful = 0

    for word in words:
        raw_ids = encode_raw(tokenizer, word)
        pretokenised_ids = encode_pretokenised(tokenizer, word)

        raw_ok = len(raw_ids) == 1
        pretokenised_ok = len(pretokenised_ids) == 1

        if raw_ok and pretokenised_ok:
            successful += 1
        else:
            failures.append({
                "word": word,
                "raw_tokens": tokenizer.convert_ids_to_tokens(
                    raw_ids
                ),
                "pretokenised_tokens": tokenizer.convert_ids_to_tokens(
                    pretokenised_ids
                ),
                "raw_ids": raw_ids,
                "pretokenised_ids": pretokenised_ids,
            })

    return {
        "tested": len(words),
        "successful": successful,
        "failed": len(failures),
        "failures": failures,
    }


def count_corpus_tokens(
    tokenizer,
    corpus_dir: Path,
    words_per_batch: int = 8192,
) -> dict:
    """
    Count tokens using the same whitespace-pretokenised approach
    as the MacBERTh passage encoder.

    No special tokens are added.
    """
    total_words = 0
    total_tokens = 0
    documents = 0

    for path in sorted(corpus_dir.rglob("*.txt")):
        documents += 1
        batch = []

        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                for word in line.split():
                    batch.append(word)

                    if len(batch) >= words_per_batch:
                        encoded = tokenizer(
                            batch,
                            is_split_into_words=True,
                            add_special_tokens=False,
                        )
                        total_words += len(batch)
                        total_tokens += len(encoded["input_ids"])
                        batch.clear()

        if batch:
            encoded = tokenizer(
                batch,
                is_split_into_words=True,
                add_special_tokens=False,
            )
            total_words += len(batch)
            total_tokens += len(encoded["input_ids"])

    return {
        "documents": documents,
        "whitespace_words": total_words,
        "subword_tokens": total_tokens,
        "mean_subwords_per_word": (
            total_tokens / total_words if total_words else None
        ),
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument( "--output-dir", type=Path, default=OUT_DIR / "macberth_vocab_tests", )
    parser.add_argument( "--model-dir", type=Path, default=MACBERTH_MODEL_PATH, )
    parser.add_argument( "--candidate-dir", type=Path, default=Path(OUT_DIR / "macberth_vocab_candidates"), )
    parser.add_argument( "--corpus-dir", type=Path, default=Path(OUT_DIR / "macberth_diagnostics" / "texts"), )
    parser.add_argument( "--skip-corpus-counts", action="store_true", )

    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    candidates = read_candidates(args.candidate_dir)

    print("Loading original tokenizer...")
    baseline = load_tokenizer(args.model_dir)

    baseline_vocab_size = len(baseline)
    baseline_original_vocab = baseline.get_vocab()

    print(f"Original vocabulary size: {baseline_vocab_size:,}")

    baseline_counts = None

    if not args.skip_corpus_counts:
        print("\nCounting original corpus tokens...")
        baseline_counts = count_corpus_tokens(
            baseline,
            args.corpus_dir,
        )
        print(json.dumps(baseline_counts, indent=2))

    report = {
        "model_dir": str(args.model_dir.resolve()),
        "candidate_dir": str(args.candidate_dir.resolve()),
        "original_vocabulary_size": baseline_vocab_size,
        "baseline_corpus_counts": baseline_counts,
        "sets": {},
    }

    for set_name, words in candidates.items():
        print(f"\n{'=' * 60}")
        print(f"Testing set {set_name}")
        print(f"{'=' * 60}")

        tokenizer = load_tokenizer(args.model_dir)

        before_size = len(tokenizer)

        added_count = add_vocabulary(tokenizer, words)

        after_size = len(tokenizer)

        print(f"Entries requested: {len(words)}")
        print(f"Entries added:     {added_count}")
        print(f"Vocabulary size:   {before_size:,} -> {after_size:,}")

        # Test before saving.
        before_save_test = test_words(tokenizer, words)

        # Save to an independent directory.
        save_dir = args.output_dir / f"tokenizer_{set_name}"
        save_dir.mkdir(parents=True, exist_ok=True)
        tokenizer.save_pretrained(save_dir)

        # Reload and repeat.
        reloaded = load_tokenizer(save_dir)
        after_reload_test = test_words(reloaded, words)

        # Verify that the saved tokenizer retains the original vocabulary.
        reloaded_vocab = reloaded.get_vocab()

        original_vocab_preserved = all(
            reloaded_vocab.get(token) == token_id
            for token, token_id in baseline_original_vocab.items()
        )

        # Count actual corpus tokens with the reloaded tokenizer.
        adapted_counts = None
        actual_savings = None

        if baseline_counts is not None:
            print("Counting corpus with adapted tokenizer...")
            adapted_counts = count_corpus_tokens(
                reloaded,
                args.corpus_dir,
            )

            actual_savings = (
                baseline_counts["subword_tokens"]
                - adapted_counts["subword_tokens"]
            )

        result = {
            "requested_entries": len(words),
            "added_entries": added_count,
            "vocabulary_size_before": before_size,
            "vocabulary_size_after": after_size,
            "before_save_test": before_save_test,
            "after_reload_test": after_reload_test,
            "original_vocabulary_preserved": original_vocab_preserved,
            "saved_tokenizer_dir": str(save_dir.resolve()),
            "adapted_corpus_counts": adapted_counts,
            "actual_corpus_tokens_saved": actual_savings,
        }

        report["sets"][set_name] = result

        # Save failures separately for inspection.
        failure_path = (
            args.output_dir / f"failures_{set_name}.json"
        )

        failure_path.write_text(
            json.dumps(
                {
                    "before_save": before_save_test["failures"],
                    "after_reload": after_reload_test["failures"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        print(
            "One-token success before save: "
            f"{before_save_test['successful']}/500"
        )
        print(
            "One-token success after reload: "
            f"{after_reload_test['successful']}/500"
        )
        print(
            f"Original vocabulary preserved: {original_vocab_preserved}"
        )

        if actual_savings is not None:
            print(f"Actual corpus tokens saved: {actual_savings:,}")

    report_path = args.output_dir / "tokenizer_test_report.json"

    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"\nReport written to: {report_path.resolve()}")


if __name__ == "__main__":
    main()
