"""
cme_normalise.py

Create a separate, conservatively normalised training representation
of the extracted CME corpus.

Original extracted texts are never modified.

Default policy:
    Remove U+031B COMBINING HORN, identified as an OCR representation
    of a cursive manuscript mark.

All other characters are retained unless explicitly requested with
--remove-codepoint.

Outputs:
    output-dir/
        texts/              Normalised text files, preserving relative paths
        manifest.jsonl      Per-document processing record
        summary.json        Corpus-level processing statistics

No Unicode NFC/NFKC normalisation is applied.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR, OUT_DIR
from mutatis_mutandis.lib.text_normalisation import (
    normalise_model_text,
)

DEFAULT_REMOVE = {
    0x031B,  # COMBINING HORN
}

TRACKED_CHARACTERS = {
    0x019A,  # ƚ
    0x0142,  # ł
    0x210F,  # ℏ
    0x0180,  # ƀ
    0x031B,  # COMBINING HORN
    0x0304,  # COMBINING MACRON
    0x0318,  # COMBINING LEFT TACK BELOW
}

CHARACTER_SUBSTITUTIONS = {
    "U+019A": "l",
    "U+0142": "l",
    "U+210F": "h",
    "U+0180": "b",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def codepoint_name(cp: int) -> str:
    return f"U+{cp:04X}"


def parse_codepoint(value: str) -> int:
    """Parse a Unicode code point such as U+031B or 031B."""
    value = value.strip().upper()

    if value.startswith("U+"):
        value = value[2:]

    try:
        cp = int(value, 16)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid Unicode code point: {value}"
        ) from exc

    if cp < 0 or cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        raise argparse.ArgumentTypeError(
            f"Invalid Unicode scalar value: U+{cp:04X}"
        )

    return cp


def count_characters(text: str, codepoints: set[int]) -> dict[str, int]:
    counts = Counter(ord(char) for char in text)

    return {
        codepoint_name(cp): counts.get(cp, 0)
        for cp in sorted(codepoints)
    }


def remove_codepoints(text: str, codepoints: set[int]) -> str:
    """Remove only the explicitly selected code points."""
    translation = {cp: None for cp in codepoints}
    return text.translate(translation)


def read_text(path: Path) -> tuple[str, bytes]:
    """
    Read UTF-8 text, preserving line endings.

    utf-8-sig also handles a possible UTF-8 BOM.
    """
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    return text, raw


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    # newline="" prevents Python from translating line endings.
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a separate normalised CME training corpus."
    )

    parser.add_argument("--input-dir", type=Path, default=CME_PROCESSED_DIR / "texts")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR / "macberth_diagnostics")

    parser.add_argument(
        "--remove-codepoint",
        action="append",
        type=parse_codepoint,
        default=[],
        metavar="U+XXXX",
        help=(
            "Additional Unicode code point to remove. "
            "May be supplied more than once."
        ),
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow existing output files to be overwritten.",
    )

    args = parser.parse_args()

    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve()

    if not input_dir.is_dir():
        parser.error(f"Input directory does not exist: {input_dir}")

    if input_dir == output_dir or input_dir in output_dir.parents:
        parser.error(
            "Output directory must not be the input directory "
            "or a directory inside it."
        )

    files = sorted(input_dir.rglob("*.txt"))

    if not files:
        parser.error(f"No .txt files found in {input_dir}")

    extra_remove = set(args.remove_codepoint)
    remove_set = DEFAULT_REMOVE | extra_remove

    # Check for existing outputs before starting, avoiding a partially
    # processed corpus if an overwrite would be necessary.
    destinations = [
        output_dir / "texts" / path.relative_to(input_dir)
        for path in files
    ]

    existing = [path for path in destinations if path.exists()]

    if existing and not args.overwrite:
        parser.error(
            f"{len(existing)} output file(s) already exist. "
            "Use --overwrite to replace them."
        )

    manifest_path = output_dir / "manifest.jsonl"
    summary_path = output_dir / "summary.json"

    if not args.overwrite and (manifest_path.exists() or summary_path.exists()):
        parser.error(
            "Output manifest or summary already exists. "
            "Use --overwrite to replace them."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_records = []
    total_input_chars = 0
    total_output_chars = 0
    total_input_words = 0
    total_output_words = 0

    corpus_before = Counter()
    corpus_after = Counter()
    total_removed = Counter()
    total_substituted = Counter()

    print(f"Input:  {input_dir}")
    print(f"Output: {output_dir}")
    print(f"Documents: {len(files)}")
    print("Character substitutions:", CHARACTER_SUBSTITUTIONS)
    print(
        "Removing:",
        ", ".join(codepoint_name(cp) for cp in sorted(remove_set)),
    )
    print()

    for index, source_path in enumerate(files, start=1):
        relative_path = source_path.relative_to(input_dir)
        destination_path = output_dir / "texts" / relative_path

        original, original_bytes = read_text(source_path)
        normalised = normalise_model_text(original)

        if extra_remove:
            normalised = remove_codepoints(normalised, extra_remove)

        before_counts = count_characters(original, TRACKED_CHARACTERS)
        after_counts = count_characters(normalised, TRACKED_CHARACTERS)

        removed_counts = {
            codepoint_name(cp): original.count(chr(cp))
            for cp in sorted(remove_set)
        }

        substituted_counts = {
            codepoint: original.count(chr(int(codepoint[2:], 16)))
            for codepoint in CHARACTER_SUBSTITUTIONS
        }

        for cp in TRACKED_CHARACTERS:
            name = codepoint_name(cp)
            corpus_before[name] += before_counts[name]
            corpus_after[name] += after_counts[name]

        for name, count in removed_counts.items():
            total_removed[name] += count

        for name, count in substituted_counts.items():
            total_substituted[name] += count

        write_text(destination_path, normalised)

        output_bytes = normalised.encode("utf-8")

        input_words = len(original.split())
        output_words = len(normalised.split())

        total_input_chars += len(original)
        total_output_chars += len(normalised)
        total_input_words += input_words
        total_output_words += output_words

        record = {
            "doc_id": relative_path.stem,
            "source": relative_path.as_posix(),
            "output": (
                Path("texts") / relative_path
            ).as_posix(),
            "input_sha256": sha256(original_bytes),
            "output_sha256": sha256(output_bytes),
            "input_char_count": len(original),
            "output_char_count": len(normalised),
            "input_word_count": input_words,
            "output_word_count": output_words,
            "tracked_characters_before": before_counts,
            "tracked_characters_after": after_counts,
            "removed_characters": removed_counts,
            "substituted_characters": substituted_counts,
        }

        manifest_records.append(record)

        if index % 25 == 0 or index == len(files):
            print(f"Processed {index}/{len(files)}")

    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in manifest_records:
            handle.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    summary = {
        "documents_processed": len(files),
        "input_directory": str(input_dir),
        "output_directory": str(output_dir),
        "policy": {
            "removed_codepoints": [
                {
                    "codepoint": codepoint_name(cp),
                    "character": chr(cp),
                }
                for cp in sorted(remove_set)
            ],
            "character_substitutions": CHARACTER_SUBSTITUTIONS,
            "unicode_normalisation": "none",
            "unlisted_characters": "preserved",
            "line_endings": "preserved",
            "original_files_modified": False,
        },
        "totals": {
            "input_characters": total_input_chars,
            "output_characters": total_output_chars,
            "input_words": total_input_words,
            "output_words": total_output_words,
            "removed_characters": dict(total_removed),
            "substituted_characters": dict(total_substituted),
        },
        "tracked_characters_before": dict(corpus_before),
        "tracked_characters_after": dict(corpus_after),
    }

    with summary_path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    print()
    print("Completed.")
    print(f"Documents: {len(files):,}")
    print(f"Input words:  {total_input_words:,}")
    print(f"Output words: {total_output_words:,}")
    print()
    print("Removed characters:")

    for name, count in sorted(total_removed.items()):
        print(f"  {name}: {count:,}")

    print()
    print(f"Manifest: {manifest_path}")
    print(f"Summary:  {summary_path}")


if __name__ == "__main__":
    main()
