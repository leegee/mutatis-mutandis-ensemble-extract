
"""
macberth_vocab_candidates.py

Analyse MacBERTh WordPiece fragmentation across a complete corpus.

Outputs:
    all_candidates.csv
        All frequent fragmented lexical forms, including forms containing
        punctuation, with eligibility information.

    thorn_yogh_candidates.csv
        Fragmented forms containing thorn or yogh.

    vocabulary_budgets.csv
        Estimated token savings for different eligible vocabulary budgets.

    vocabulary_set_A_overall_500.csv
    vocabulary_set_B_thorn_yogh_500.csv
    vocabulary_set_C_combined_500.csv
        Reproducible candidate selections with metadata.

    vocabulary_set_A_overall_500.txt
    vocabulary_set_B_thorn_yogh_500.txt
    vocabulary_set_C_combined_500.txt
        One proposed vocabulary entry per line.

    summary.json
        Corpus-wide diagnostics and vocabulary-selection metadata.

This script does not modify the corpus, tokenizer, or model.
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
from mutatis_mutandis.lib.macberth import MACBERTH_MODEL_PATH


DEFAULT_INPUT_DIR = (
    Path(__file__).resolve().parents[3]
    / "out"
    / "macberth_diagnostics"
    / "texts"
)

DEFAULT_OUTPUT_DIR = OUT_DIR / "macberth_vocab_candidates"

VOCABULARY_BUDGET = 500
COMBINED_GRAPHEME_BUDGET = 250
MIN_FREQUENCY = 5


def is_lexical_char(char: str) -> bool:
    """Return True for letters, numbers and combining marks."""
    return unicodedata.category(char)[0] in {"L", "N", "M"}


def strip_boundary_punctuation(word: str) -> str:
    """
    Remove punctuation and symbols from the beginning and end of a
    whitespace-delimited token.

    Internal punctuation is retained. This is for diagnostic counting
    only; it does not alter the source text.
    """
    start = 0
    end = len(word)

    while start < end and not is_lexical_char(word[start]):
        start += 1

    while end > start and not is_lexical_char(word[end - 1]):
        end -= 1

    return word[start:end]


def contains_punctuation_or_symbol(word: str) -> bool:
    """Return True if a form contains punctuation, symbols or separators."""
    return any(
        unicodedata.category(char)[0] not in {"L", "N", "M"}
        for char in word
    )


def contains_other_special(word: str) -> bool:
    """
    Identify non-ASCII characters other than thorn and yogh.

    This is descriptive only. It does not imply that the character
    should be normalised or excluded.
    """
    return any(
        ord(char) > 127 and char not in {"þ", "ȝ"}
        for char in word
    )


def contains_combining_mark(word: str) -> bool:
    return any(
        unicodedata.category(char).startswith("M")
        for char in word
    )


def read_word_frequencies(input_dir: Path) -> tuple[Counter, dict]:
    """Read all text files and count lexical whitespace-delimited words."""
    frequencies = Counter()

    files = sorted(input_dir.rglob("*.txt"))

    if not files:
        raise FileNotFoundError(f"No .txt files found in {input_dir}")

    total_whitespace_tokens = 0
    punctuation_only_tokens = 0
    empty_after_stripping = 0
    documents_processed = 0

    for file_path in files:
        documents_processed += 1

        with file_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                for raw_word in line.split():
                    total_whitespace_tokens += 1

                    word = strip_boundary_punctuation(raw_word)

                    if not word:
                        punctuation_only_tokens += 1
                        continue

                    # MacBERTh's tokenizer is lower-casing.
                    word = word.lower()

                    if not any(is_lexical_char(char) for char in word):
                        empty_after_stripping += 1
                        continue

                    frequencies[word] += 1

    stats = {
        "documents_processed": documents_processed,
        "total_whitespace_tokens": total_whitespace_tokens,
        "punctuation_only_tokens": punctuation_only_tokens,
        "empty_after_stripping": empty_after_stripping,
        "lexical_token_count": sum(frequencies.values()),
        "distinct_lexical_forms": len(frequencies),
    }

    return frequencies, stats


def tokenise_word(tokenizer, word: str) -> tuple[list[str], int]:
    """
    Tokenise one lexical form using the tokenizer's fast backend.

    Punctuation pieces are excluded from the lexical fragmentation
    count, although the complete token sequence is retained.
    """
    encoding = tokenizer.backend_tokenizer.encode(
        word,
        add_special_tokens=False,
    )

    pieces = encoding.tokens

    lexical_pieces = [
        piece
        for piece in pieces
        if not is_punctuation_piece(piece)
    ]

    return pieces, len(lexical_pieces)


def is_punctuation_piece(piece: str) -> bool:
    """Identify tokenizer pieces consisting only of punctuation/symbols."""
    if piece == "[UNK]":
        return False

    if piece.startswith("##"):
        piece = piece[2:]

    if not piece:
        return True

    return not any(is_lexical_char(char) for char in piece)


def segmentation_type(row: dict) -> str:
    """
    Describe the observed segmentation without making morphological
    claims about the word.
    """
    has_thorn = row["contains_thorn"]
    has_yogh = row["contains_yogh"]

    if has_thorn and has_yogh:
        return "thorn_and_yogh"

    if has_thorn:
        return "thorn"

    if has_yogh:
        return "yogh"

    if row["contains_other_special"]:
        return "other_special_character"

    return "ordinary_word"


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def rank_candidates(rows: list[dict]) -> list[dict]:
    """Deterministic ranking by frequency, savings, then lexical form."""
    return sorted(
        rows,
        key=lambda row: (
            -row["frequency"],
            -row["estimated_tokens_saved"],
            row["word"],
        ),
    )


def is_eligible_candidate(row: dict) -> bool:
    """
    Eligibility rules for vocabulary additions.

    Retain historically distinctive and ordinary lexical forms.
    Exclude punctuation/symbol-bearing forms.
    """
    return (
        not row["contains_punctuation"]
        and row["piece_count"] > 1
    )


def make_selection(
    candidates: list[dict],
    *,
    selection_name: str,
    selection_group: str,
    budget: int,
) -> list[dict]:
    """Select a ranked candidate set and annotate its selection rank."""
    selected = rank_candidates(candidates)[:budget]

    return [
        {
            **row,
            "selection_name": selection_name,
            "selection_group": selection_group,
            "selection_rank": rank,
        }
        for rank, row in enumerate(selected, 1)
    ]


def write_vocabulary_set(
    output_dir: Path,
    filename_stem: str,
    rows: list[dict],
    fields: list[str],
) -> dict:
    """Write CSV metadata and a plain-text vocabulary list."""
    csv_path = output_dir / f"{filename_stem}.csv"
    txt_path = output_dir / f"{filename_stem}.txt"

    write_csv(csv_path, rows, fields)

    with txt_path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(row["word"] + "\n")

    return {
        "entries": len(rows),
        "csv": str(csv_path),
        "text": str(txt_path),
        "estimated_tokens_saved": sum(
            row["estimated_tokens_saved"] for row in rows
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyse MacBERTh vocabulary fragmentation."
    )

    parser.add_argument( "--input-dir", type=Path, default=DEFAULT_INPUT_DIR, )
    parser.add_argument( "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, )
    parser.add_argument( "--model-dir", type=Path, default=MACBERTH_MODEL_PATH, )

    parser.add_argument(
        "--min-frequency",
        type=int,
        default=MIN_FREQUENCY,
        help="Minimum word frequency for candidate CSVs.",
    )

    args = parser.parse_args()

    if args.min_frequency < 1:
        parser.error("--min-frequency must be at least 1")

    if not args.input_dir.is_dir():
        raise FileNotFoundError(args.input_dir)

    if not args.model_dir.is_dir():
        raise FileNotFoundError(args.model_dir)

    args.output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Input corpus: {args.input_dir}")
    print(f"Model:        {args.model_dir}")
    print(f"Output:       {args.output_dir}")
    print("\nReading corpus and counting word frequencies...")

    frequencies, corpus_stats = read_word_frequencies(args.input_dir)

    print(f"Documents: {corpus_stats['documents_processed']:,}")
    print(f"Words:     {corpus_stats['lexical_token_count']:,}")
    print(f"Types:     {corpus_stats['distinct_lexical_forms']:,}")

    print("\nLoading tokenizer...")

    tokenizer = AutoTokenizer.from_pretrained(
        args.model_dir,
        local_files_only=True,
        use_fast=True,
    )

    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required.")

    print("Tokenising distinct word forms...")

    results = {}
    total_subword_tokens = 0
    total_fragmented_words = 0
    total_unknown_occurrences = 0
    total_unknown_words = 0

    for index, (word, frequency) in enumerate(frequencies.items(), 1):
        pieces, lexical_piece_count = tokenise_word(tokenizer, word)

        results[word] = {
            "frequency": frequency,
            "pieces": pieces,
            "piece_count": lexical_piece_count,
        }

        total_subword_tokens += frequency * lexical_piece_count

        if lexical_piece_count > 1:
            total_fragmented_words += frequency

        if "[UNK]" in pieces:
            total_unknown_occurrences += frequency
            total_unknown_words += 1

        if index % 100_000 == 0:
            print(f"  Processed {index:,} / {len(frequencies):,} forms")

    lexical_word_count = corpus_stats["lexical_token_count"]

    mean_pieces = (
        total_subword_tokens / lexical_word_count
        if lexical_word_count
        else 0
    )

    # Build diagnostic candidate rows.
    candidates = []

    for word, result in results.items():
        if (
            result["frequency"] >= args.min_frequency
            and result["piece_count"] > 1
        ):
            row = {
                "word": word,
                "frequency": result["frequency"],
                "piece_count": result["piece_count"],
                "pieces": " ".join(result["pieces"]),
                "estimated_tokens_saved": (
                    result["frequency"] * (result["piece_count"] - 1)
                ),
                "contains_thorn": "þ" in word,
                "contains_yogh": "ȝ" in word,
                "contains_other_special": contains_other_special(word),
                "contains_combining_mark": contains_combining_mark(word),
                "contains_punctuation": contains_punctuation_or_symbol(word),
            }

            row["segmentation_type"] = segmentation_type(row)
            row["eligible_for_vocabulary"] = is_eligible_candidate(row)

            candidates.append(row)

    candidates = rank_candidates(candidates)

    all_fields = [
        "word",
        "frequency",
        "piece_count",
        "pieces",
        "estimated_tokens_saved",
        "contains_thorn",
        "contains_yogh",
        "contains_other_special",
        "contains_combining_mark",
        "contains_punctuation",
        "segmentation_type",
        "eligible_for_vocabulary",
    ]

    write_csv(
        args.output_dir / "all_candidates.csv",
        candidates,
        all_fields,
    )

    thorn_yogh = [
        row for row in candidates
        if row["contains_thorn"] or row["contains_yogh"]
    ]

    write_csv(
        args.output_dir / "thorn_yogh_candidates.csv",
        thorn_yogh,
        all_fields,
    )

    # Restrict vocabulary selection and budget estimates to eligible forms.
    eligible = [
        row for row in candidates
        if row["eligible_for_vocabulary"]
    ]

    eligible_thorn_yogh = [
        row for row in eligible
        if row["contains_thorn"] or row["contains_yogh"]
    ]

    eligible_other = [
        row for row in eligible
        if not row["contains_thorn"] and not row["contains_yogh"]
    ]

    # Check that all three requested experiments can be populated.
    if len(eligible) < VOCABULARY_BUDGET:
        raise RuntimeError(
            f"Only {len(eligible)} eligible candidates are available; "
            f"{VOCABULARY_BUDGET} are required."
        )

    if len(eligible_thorn_yogh) < VOCABULARY_BUDGET:
        raise RuntimeError(
            f"Only {len(eligible_thorn_yogh)} eligible thorn/yogh "
            f"candidates are available; {VOCABULARY_BUDGET} are required."
        )

    if len(eligible_thorn_yogh) < COMBINED_GRAPHEME_BUDGET:
        raise RuntimeError(
            "Not enough eligible thorn/yogh candidates for the "
            "combined experiment."
        )

    if len(eligible_other) < COMBINED_GRAPHEME_BUDGET:
        raise RuntimeError(
            "Not enough eligible non-thorn/yogh candidates for the "
            "combined experiment."
        )

    # Experiment A: most frequent eligible forms overall.
    set_a = make_selection(
        eligible,
        selection_name="A",
        selection_group="overall",
        budget=VOCABULARY_BUDGET,
    )

    # Experiment B: most frequent eligible thorn/yogh forms.
    set_b = make_selection(
        eligible_thorn_yogh,
        selection_name="B",
        selection_group="thorn_yogh",
        budget=VOCABULARY_BUDGET,
    )

    # Experiment C: 250 thorn/yogh and 250 other eligible forms.
    set_c_graphemes = make_selection(
        eligible_thorn_yogh,
        selection_name="C",
        selection_group="thorn_yogh",
        budget=COMBINED_GRAPHEME_BUDGET,
    )

    set_c_other = make_selection(
        eligible_other,
        selection_name="C",
        selection_group="other",
        budget=COMBINED_GRAPHEME_BUDGET,
    )

    set_c = set_c_graphemes + set_c_other

    # Reassign a single overall rank to the combined set.
    set_c = [
        {
            **row,
            "selection_rank": rank,
        }
        for rank, row in enumerate(set_c, 1)
    ]

    selection_fields = all_fields + [
        "selection_name",
        "selection_group",
        "selection_rank",
    ]

    selections = {
        "A_overall_500": write_vocabulary_set(
            args.output_dir,
            "vocabulary_set_A_overall_500",
            set_a,
            selection_fields,
        ),
        "B_thorn_yogh_500": write_vocabulary_set(
            args.output_dir,
            "vocabulary_set_B_thorn_yogh_500",
            set_b,
            selection_fields,
        ),
        "C_combined_500": write_vocabulary_set(
            args.output_dir,
            "vocabulary_set_C_combined_500",
            set_c,
            selection_fields,
        ),
    }

    # Budget estimates use eligible candidates only.
    budget_rows = []

    for budget in (100, 250, 500, 1000, 2000, 5000):
        selected = eligible[:budget]

        saved_tokens = sum(
            row["estimated_tokens_saved"]
            for row in selected
        )

        budget_rows.append({
            "candidate_budget": budget,
            "actual_candidates_available": len(selected),
            "estimated_tokens_saved": saved_tokens,
            "estimated_mean_pieces_after": (
                (total_subword_tokens - saved_tokens)
                / lexical_word_count
                if lexical_word_count
                else 0
            ),
        })

    write_csv(
        args.output_dir / "vocabulary_budgets.csv",
        budget_rows,
        [
            "candidate_budget",
            "actual_candidates_available",
            "estimated_tokens_saved",
            "estimated_mean_pieces_after",
        ],
    )

    # Separate statistics for thorn and yogh.
    thorn_words = [
        result
        for word, result in results.items()
        if "þ" in word
    ]

    yogh_words = [
        result
        for word, result in results.items()
        if "ȝ" in word
    ]

    def grapheme_stats(items: list[dict]) -> dict:
        total_frequency = sum(item["frequency"] for item in items)

        fragmented_frequency = sum(
            item["frequency"]
            for item in items
            if item["piece_count"] > 1
        )

        return {
            "distinct_forms": len(items),
            "total_occurrences": total_frequency,
            "fragmented_occurrences": fragmented_frequency,
            "percentage_fragmented": (
                100 * fragmented_frequency / total_frequency
                if total_frequency
                else 0
            ),
        }

    excluded_punctuation = [
        row for row in candidates
        if row["contains_punctuation"]
    ]

    summary = {
        **corpus_stats,
        "tokenizer": {
            "model_directory": str(args.model_dir),
            "vocabulary_size": len(tokenizer),
            "do_lower_case": getattr(tokenizer, "do_lower_case", None),
        },
        "fragmentation": {
            "total_wordpiece_tokens": total_subword_tokens,
            "mean_pieces_per_word": mean_pieces,
            "fragmented_word_occurrences": total_fragmented_words,
            "percentage_words_fragmented": (
                100 * total_fragmented_words / lexical_word_count
                if lexical_word_count
                else 0
            ),
            "distinct_fragmented_forms": len(candidates),
            "unknown_word_occurrences": total_unknown_occurrences,
            "distinct_unknown_forms": total_unknown_words,
        },
        "thorn": grapheme_stats(thorn_words),
        "yogh": grapheme_stats(yogh_words),
        "candidate_selection": {
            "minimum_frequency": args.min_frequency,
            "diagnostic_candidates": len(candidates),
            "eligible_candidates": len(eligible),
            "excluded_punctuation_candidates": len(excluded_punctuation),
            "eligible_thorn_yogh_candidates": len(eligible_thorn_yogh),
            "eligible_other_candidates": len(eligible_other),
            "ranking": [
                "frequency descending",
                "estimated tokens saved descending",
                "word ascending",
            ],
            "eligibility_policy": (
                "Fragmented forms with minimum frequency; "
                "exclude internal punctuation, symbols and separators."
            ),
            "segmentation_type_policy": (
                "Descriptive character-based categories only; "
                "no automatic morphological analysis."
            ),
            "selections": selections,
        },
        "outputs": {
            "all_candidates": str(
                args.output_dir / "all_candidates.csv"
            ),
            "thorn_yogh_candidates": str(
                args.output_dir / "thorn_yogh_candidates.csv"
            ),
            "vocabulary_budgets": str(
                args.output_dir / "vocabulary_budgets.csv"
            ),
        },
    }

    summary_path = args.output_dir / "summary.json"

    with summary_path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    print("\n--- Results ---")
    print(f"Mean pieces per word: {mean_pieces:.4f}")
    print(
        "Fragmented word occurrences: "
        f"{total_fragmented_words:,} "
        f"({100 * total_fragmented_words / lexical_word_count:.2f}%)"
    )
    print(f"Distinct fragmented forms: {len(candidates):,}")
    print(f"Eligible vocabulary candidates: {len(eligible):,}")
    print(f"Excluded punctuation candidates: {len(excluded_punctuation):,}")

    print("\nThorn:")
    print(json.dumps(summary["thorn"], indent=2))

    print("\nYogh:")
    print(json.dumps(summary["yogh"], indent=2))

    print("\nVocabulary selections:")
    print(json.dumps(selections, indent=2))

    print(f"\nOutputs written to: {args.output_dir}")


if __name__ == "__main__":
    main()
