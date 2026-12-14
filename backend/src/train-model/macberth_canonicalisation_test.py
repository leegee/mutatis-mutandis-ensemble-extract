
"""
macberth_canonicalisation_test.py

Compare MacBERTh tokenisation under alternative character mappings.

No corpus files, tokenizer files or model weights are modified.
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

APOSTROPHES = {"'", "’"}

CONDITIONS = {
    "A_original": {},
    "B_lbar": {
        "\u019A": "l",  # ƚ -> l
    },
    "C_combined": {
        "\u019A": "l",  # ƚ -> l
        "\u0142": "l",  # ł -> l
        "\u210F": "h",  # ℏ -> h
    },
}


def strip_edge_punctuation(word: str) -> str:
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


def read_frequencies(input_dir: Path) -> Counter:
    frequencies = Counter()
    files = sorted(input_dir.rglob("*.txt"))

    if not files:
        raise FileNotFoundError(
            f"No .txt files found under {input_dir}"
        )

    for file_path in files:
        with file_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                for raw_word in line.split():
                    word = strip_edge_punctuation(raw_word)
                    if word:
                        frequencies[word] += 1

    return frequencies


def apply_mapping(word: str, mapping: dict[str, str]) -> str:
    for source, target in mapping.items():
        word = word.replace(source, target)
    return word


def tokenise_batch(tokenizer, words: list[str]) -> list[list[str]]:
    encoded = tokenizer(
        [[word] for word in words],
        is_split_into_words=True,
        add_special_tokens=False,
        truncation=False,
    )

    return [
        tokenizer.convert_ids_to_tokens(ids)
        for ids in encoded["input_ids"]
    ]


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

            writer.writerow(output)


def analyse_condition(
    name: str,
    mapping: dict[str, str],
    frequencies: Counter,
    tokenizer,
    batch_size: int,
    output_dir: Path,
) -> dict:

    words = list(frequencies)

    total_occurrences = sum(frequencies.values())
    unknown_types = []
    unknown_characters = Counter()
    unknown_character_occurrences = Counter()

    mapped_forms = set()
    mapped_collisions = Counter()

    total_wordpieces = 0
    total_extra_pieces = 0

    unknown_type_count = 0
    unknown_occurrence_count = 0

    whole_unk_types = 0
    whole_unk_occurrences = 0

    partial_unk_types = 0
    partial_unk_occurrences = 0

    token_count_by_piece_count = Counter()

    for start in range(0, len(words), batch_size):
        original_batch = words[start:start + batch_size]

        mapped_batch = [
            apply_mapping(word, mapping)
            for word in original_batch
        ]

        mapped_forms.update(mapped_batch)

        for original, mapped in zip(original_batch, mapped_batch):
            mapped_collisions[mapped] += 1

        token_batches = tokenise_batch(
            tokenizer,
            mapped_batch,
        )

        for original, mapped, pieces in zip(
            original_batch,
            mapped_batch,
            token_batches,
        ):
            frequency = frequencies[original]
            piece_count = len(pieces)

            total_wordpieces += frequency * piece_count
            total_extra_pieces += frequency * max(piece_count - 1, 0)
            token_count_by_piece_count[piece_count] += frequency

            has_unk = "[UNK]" in pieces
            whole_unk = pieces == ["[UNK]"]

            if not has_unk:
                continue

            unknown_type_count += 1
            unknown_occurrence_count += frequency

            if whole_unk:
                whole_unk_types += 1
                whole_unk_occurrences += frequency
            else:
                partial_unk_types += 1
                partial_unk_occurrences += frequency

            unknown_types.append({
                "original": original,
                "mapped": mapped,
                "frequency": frequency,
                "pieces": pieces,
                "whole_word_unk": whole_unk,
            })

            for char in set(mapped):
                if unicodedata.category(char).startswith("L"):
                    unknown_characters[char] += 1
                    unknown_character_occurrences[char] += frequency

    unknown_types.sort(
        key=lambda row: (-row["frequency"], row["original"])
    )

    unknown_rows = []

    for row in unknown_types:
        unknown_rows.append({
            **row,
            "pieces": row["pieces"],
        })

    write_tsv(
        output_dir / f"{name}_unknowns.tsv",
        unknown_rows,
        [
            "original",
            "mapped",
            "frequency",
            "pieces",
            "whole_word_unk",
        ],
    )

    character_rows = []

    for char, type_count in unknown_characters.most_common():
        character_rows.append({
            "character": char,
            "codepoint": f"U+{ord(char):04X}",
            "unicode_name": unicodedata.name(char, "UNKNOWN"),
            "unknown_word_types": type_count,
            "unknown_word_occurrences": (
                unknown_character_occurrences[char]
            ),
        })

    write_tsv(
        output_dir / f"{name}_unknown_characters.tsv",
        character_rows,
        [
            "character",
            "codepoint",
            "unicode_name",
            "unknown_word_types",
            "unknown_word_occurrences",
        ],
    )

    summary = {
        "condition": name,
        "mapping": {
            f"U+{ord(source):04X}": target
            for source, target in mapping.items()
        },
        "total_word_occurrences": total_occurrences,
        "distinct_original_forms": len(frequencies),
        "distinct_mapped_forms": len(mapped_forms),
        "mapped_form_collisions": (
            len(frequencies) - len(mapped_forms)
        ),
        "unknown_types": unknown_type_count,
        "unknown_occurrences": unknown_occurrence_count,
        "unknown_occurrence_percentage": (
            100 * unknown_occurrence_count / total_occurrences
        ),
        "whole_word_unk_types": whole_unk_types,
        "whole_word_unk_occurrences": whole_unk_occurrences,
        "partial_unk_types": partial_unk_types,
        "partial_unk_occurrences": partial_unk_occurrences,
        "total_wordpieces": total_wordpieces,
        "average_wordpieces_per_occurrence": (
            total_wordpieces / total_occurrences
        ),
        "extra_wordpieces": total_extra_pieces,
        "average_extra_wordpieces_per_occurrence": (
            total_extra_pieces / total_occurrences
        ),
        "piece_count_occurrences": {
            str(k): v
            for k, v in sorted(token_count_by_piece_count.items())
        },
    }

    with (
        output_dir / f"{name}_summary.json"
    ).open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    return summary


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input-dir", type=Path, default=CME_PROCESSED_DIR / "texts")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR / "macberth_diagnostics")
    parser.add_argument("--model-dir", type=Path, default="src/lib/macberth-huggingface")
    parser.add_argument("--batch-size", type=int, default=512)

    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(
        args.model_dir,
        local_files_only=True,
    )

    print("Counting corpus forms...")
    frequencies = read_frequencies(args.input_dir)

    print(f"Distinct forms: {len(frequencies):,}")
    print(f"Total occurrences: {sum(frequencies.values()):,}")

    summaries = []

    for name, mapping in CONDITIONS.items():
        print(f"\nTesting {name}: {mapping}")

        summary = analyse_condition(
            name=name,
            mapping=mapping,
            frequencies=frequencies,
            tokenizer=tokenizer,
            batch_size=args.batch_size,
            output_dir=args.output_dir,
        )

        summaries.append(summary)

        print(
            f"Unknown occurrences: "
            f"{summary['unknown_occurrences']:,}"
        )
        print(
            f"Whole-word unknown occurrences: "
            f"{summary['whole_word_unk_occurrences']:,}"
        )
        print(
            f"Average WordPieces: "
            f"{summary['average_wordpieces_per_occurrence']:.4f}"
        )

    comparison_columns = [
        "condition",
        "unknown_types",
        "unknown_occurrences",
        "unknown_occurrence_percentage",
        "whole_word_unk_occurrences",
        "partial_unk_occurrences",
        "average_wordpieces_per_occurrence",
        "average_extra_wordpieces_per_occurrence",
        "distinct_mapped_forms",
        "mapped_form_collisions",
    ]

    write_tsv(
        args.output_dir / "comparison.tsv",
        summaries,
        comparison_columns,
    )

    with (
        args.output_dir / "comparison.json"
    ).open("w", encoding="utf-8") as handle:
        json.dump(summaries, handle, indent=2, ensure_ascii=False)

    print("\nComparison:")
    for summary in summaries:
        print(
            f"{summary['condition']:15} "
            f"unknown={summary['unknown_occurrences']:>8,} "
            f"whole={summary['whole_word_unk_occurrences']:>8,} "
            f"pieces={summary['average_wordpieces_per_occurrence']:.4f}"
        )

    print(f"\nResults written to: {args.output_dir}")


if __name__ == "__main__":
    main()
