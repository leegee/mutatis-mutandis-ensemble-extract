
#!/usr/bin/env python
"""
cme_block_audit.py

Audit CME XML at block level before preparing the Middle English
continued-pretraining corpus.

This script deliberately does not filter or modify the source corpus.

It reuses the extraction policy from cme_prepare.py:
* Select the BODY containing the greatest amount of extractable text.
* Extract HEAD, P and L blocks, including verse lines inside LG.
* Keep CORR; discard SIC, DEL and NOTE.
* Keep ADD.
* For CHOICE, use CORR only.
* Exclude SEG LANG="lat" from extracted block text.
* Preserve stanza boundaries and original spelling.

Additional audit information:
* XML ancestry for each extracted block.
* Explicit language annotations in the block and its ancestors.
* Text and word count for manual review.
* An editable classification field in the CSV.

Classifications are deliberately left blank. No automatic language
classification or exclusion is performed.

Run from the backend repository root:
    python src/train-model/cme_block_audit.py

Optional:
    python src/train-model/cme_block_audit.py --output-dir "D:/cme-audit"
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from mutatis_mutandis.lib.corpus_config import (
    CORPUS_INPUT_DIRS,
    OUT_DIR,
)


DEFAULT_INPUT_DIR = CORPUS_INPUT_DIRS.get("cme")
DEFAULT_OUTPUT_DIR = OUT_DIR / "cme_block_audit"

BLOCK_TAGS = {"HEAD", "P", "L"}
DROP_TAGS = {"DEL", "SIC", "NOTE"}
LATIN_LANGS = {"l", "lat", "la", "latin"}


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------

def local_name(tag: str) -> str:
    """Return an XML local name, ignoring an optional namespace."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].upper()


def attr_by_local_name(
    element: ET.Element,
    wanted: str,
) -> str | None:
    wanted = wanted.upper()

    for key, value in element.attrib.items():
        if local_name(key) == wanted:
            return value

    return None


def element_attributes(element: ET.Element) -> dict[str, str]:
    """Return attributes using their original XML names."""
    return dict(element.attrib)


def ancestry_entry(element: ET.Element) -> dict:
    return {
        "tag": local_name(element.tag),
        "attributes": element_attributes(element),
    }


def _normalise_block_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def render_corrected(element: ET.Element) -> str:
    """
    Render text according to the established CME extraction policy.

    Tails are handled by the parent, so text following a discarded
    inline element is retained.
    """
    pieces: list[str] = []

    if element.text:
        pieces.append(element.text)

    for child in list(element):
        tag = local_name(child.tag)

        if tag in DROP_TAGS:
            pass

        elif tag == "SEG":
            lang = (
                attr_by_local_name(child, "LANG") or ""
            ).strip().lower()

            if lang not in LATIN_LANGS and not lang.startswith("lat-"):
                pieces.append(render_corrected(child))

        elif tag == "CHOICE":
            correction = next(
                (
                    c for c in list(child)
                    if local_name(c.tag) == "CORR"
                ),
                None,
            )

            if correction is not None:
                pieces.append(render_corrected(correction))

        else:
            pieces.append(render_corrected(child))

        if child.tail:
            pieces.append(child.tail)

    return "".join(pieces)


# ---------------------------------------------------------------------------
# Language annotations
# ---------------------------------------------------------------------------

def get_language_annotations(
    element: ET.Element,
) -> list[dict]:
    """
    Find explicit language annotations within an element.

    This records annotations; it does not infer a language.

    Latin SEG elements are recorded even though their text is omitted
    from the extracted block, allowing us to see where the existing
    extraction policy has already removed material.
    """
    annotations: list[dict] = []

    for node in element.iter():
        lang = (
            attr_by_local_name(node, "LANG")
            or attr_by_local_name(node, "XML:LANG")
        )

        if not lang:
            continue

        annotations.append({
            "element": local_name(node.tag),
            "language": lang,
            "text": _normalise_block_text(
                render_corrected(node)
            ),
            "excluded_by_existing_policy": (
                local_name(node.tag) == "SEG"
                and (
                    lang.strip().lower() in LATIN_LANGS
                    or lang.strip().lower().startswith("lat-")
                )
            ),
        })

    return annotations


def inherited_language_annotations(
    ancestry: list[dict],
) -> list[dict]:
    """Collect explicit LANG attributes on the block's ancestors."""
    result = []

    for entry in ancestry:
        attrs = entry["attributes"]

        for key, value in attrs.items():
            if local_name(key) in {"LANG", "XML:LANG"}:
                result.append({
                    "element": entry["tag"],
                    "language": value,
                })

    return result


# ---------------------------------------------------------------------------
# Block extraction
# ---------------------------------------------------------------------------

@dataclass
class TextBlock:
    text: str
    kind: str
    stanza_key: tuple[int, ...]
    ancestry: list[dict]
    language_annotations: list[dict]
    inherited_language_annotations: list[dict]


def iter_text_blocks(
    body: ET.Element,
) -> Iterator[TextBlock]:
    """
    Yield selected blocks in document order.

    The ancestry records the path from BODY to the extracted block.
    LG containers contribute stanza identity but are not emitted.
    """
    stanza_counter = 0

    def walk(
        node: ET.Element,
        stanza_key: tuple[int, ...],
        ancestry: list[dict],
    ) -> Iterator[TextBlock]:
        nonlocal stanza_counter

        tag = local_name(node.tag)
        current_ancestry = ancestry + [ancestry_entry(node)]

        if tag in BLOCK_TAGS:
            text = _normalise_block_text(
                render_corrected(node)
            )

            if text:
                yield TextBlock(
                    text=text,
                    kind=tag.lower(),
                    stanza_key=stanza_key,
                    ancestry=current_ancestry,
                    language_annotations=get_language_annotations(node),
                    inherited_language_annotations=(
                        inherited_language_annotations(current_ancestry)
                    ),
                )

            return

        if tag == "LG":
            stanza_counter += 1
            stanza_key = stanza_key + (stanza_counter,)

        for child in list(node):
            yield from walk(
                child,
                stanza_key,
                current_ancestry,
            )

    yield from walk(body, (), [])


def extract_body(root: ET.Element) -> ET.Element | None:
    """
    Select the BODY containing the greatest amount of extractable text.

    This is the same selection rule as cme_prepare.py.
    """
    candidates = [
        element for element in root.iter()
        if local_name(element.tag) == "BODY"
    ]

    if not candidates:
        return None

    def score(body: ET.Element) -> tuple[int, int]:
        blocks = list(iter_text_blocks(body))
        return (
            len(blocks),
            sum(len(block.text) for block in blocks),
        )

    return max(candidates, key=score)


# ---------------------------------------------------------------------------
# Audit records
# ---------------------------------------------------------------------------

def word_count(text: str) -> int:
    return len(
        re.findall(
            r"\b[\wȝþðæœƿ]+\b",
            text,
            flags=re.UNICODE,
        )
    )


def process_file(
    xml_path: Path,
    input_dir: Path,
) -> list[dict]:
    relative_path = xml_path.relative_to(input_dir)

    tree = ET.parse(xml_path)
    root = tree.getroot()

    body = extract_body(root)

    if body is None:
        raise ValueError("No BODY element found")

    blocks = list(iter_text_blocks(body))

    records = []

    for index, block in enumerate(blocks, start=1):
        records.append({
            "doc_id": xml_path.stem,
            "source_file": relative_path.as_posix(),
            "block_index": index,
            "kind": block.kind,
            "stanza_key": list(block.stanza_key),
            "xml_ancestry": block.ancestry,
            "inherited_language_annotations": (
                block.inherited_language_annotations
            ),
            "language_annotations": block.language_annotations,
            "word_count": word_count(block.text),
            "character_count": len(block.text),
            "text": block.text,

            # Deliberately blank: manual classification follows.
            "classification": "",
            "review_note": "",
        })

    return records


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

JSON_FIELDS = [
    "doc_id",
    "source_file",
    "block_index",
    "kind",
    "stanza_key",
    "xml_ancestry",
    "inherited_language_annotations",
    "language_annotations",
    "word_count",
    "character_count",
    "text",
    "classification",
    "review_note",
]

CSV_FIELDS = JSON_FIELDS


def write_outputs(
    records: list[dict],
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    jsonl_path = output_dir / "block_audit.jsonl"
    csv_path = output_dir / "block_audit.csv"
    summary_path = output_dir / "summary.json"

    with jsonl_path.open(
        "w",
        encoding="utf-8",
        newline="\n",
    ) as stream:
        for record in records:
            stream.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    with csv_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=CSV_FIELDS,
            extrasaction="ignore",
        )
        writer.writeheader()

        for record in records:
            row = {}

            for field in CSV_FIELDS:
                value = record.get(field, "")

                if isinstance(value, (list, dict)):
                    value = json.dumps(
                        value,
                        ensure_ascii=False,
                    )

                row[field] = value

            writer.writerow(row)

    document_ids = sorted({
        record["doc_id"] for record in records
    })

    kind_counts: dict[str, int] = {}

    for record in records:
        kind = record["kind"]
        kind_counts[kind] = kind_counts.get(kind, 0) + 1

    language_counts: dict[str, int] = {}

    for record in records:
        for annotation in record["language_annotations"]:
            lang = annotation["language"]
            language_counts[lang] = (
                language_counts.get(lang, 0) + 1
            )

    summary = {
        "documents_processed": len(document_ids),
        "blocks_extracted": len(records),
        "total_words": sum(
            record["word_count"] for record in records
        ),
        "block_types": kind_counts,
        "explicit_language_annotations": language_counts,
        "classification_policy": (
            "No automatic classification or exclusion. "
            "Classification and review_note are blank for manual review."
        ),
        "extraction_policy": "corrected_reading_only_v2",
        "outputs": {
            "jsonl": jsonl_path.name,
            "csv": csv_path.name,
        },
    }

    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit CME XML blocks for historical-language review."
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"CME XML directory (default: {DEFAULT_INPUT_DIR})",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Audit output directory (default: {DEFAULT_OUTPUT_DIR})",
    )

    parser.add_argument(
        "--strict",
        action="store_true",
        help="Stop at the first malformed XML file.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.input_dir is None:
        raise ValueError(
            "No CME input directory configured. "
            "Supply --input-dir or configure CORPUS_INPUT_DIRS['cme']."
        )

    input_dir = args.input_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()

    if not input_dir.is_dir():
        raise NotADirectoryError(
            f"CME input directory does not exist: {input_dir}"
        )

    xml_files = sorted(
        path for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".xml"
    )

    if not xml_files:
        raise FileNotFoundError(
            f"No XML files found under {input_dir}"
        )

    all_records: list[dict] = []
    failures = []

    for index, xml_path in enumerate(xml_files, start=1):
        try:
            records = process_file(xml_path, input_dir)
            all_records.extend(records)

            print(
                f"[{index}/{len(xml_files)}] {xml_path.stem}: "
                f"{len(records):,} blocks, "
                f"{sum(r['word_count'] for r in records):,} words"
            )

        except Exception as exc:
            failure = {
                "source_file": xml_path.relative_to(
                    input_dir
                ).as_posix(),
                "doc_id": xml_path.stem,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }

            failures.append(failure)

            print(
                f"[{index}/{len(xml_files)}] ERROR "
                f"{xml_path.name}: {exc}",
                file=sys.stderr,
            )

            if args.strict:
                raise

    write_outputs(all_records, output_dir)

    if failures:
        error_path = output_dir / "errors.jsonl"

        error_path.write_text(
            "".join(
                json.dumps(item, ensure_ascii=False) + "\n"
                for item in failures
            ),
            encoding="utf-8",
        )

    print("\nCME block audit complete")
    print(f"  XML files:       {len(xml_files):,}")
    print(f"  Documents:       {len({r['doc_id'] for r in all_records}):,}")
    print(f"  Blocks:          {len(all_records):,}")
    print(
        f"  Words:           "
        f"{sum(r['word_count'] for r in all_records):,}"
    )
    print(f"  Failed:          {len(failures):,}")
    print(f"  Output:          {output_dir}")
    print(f"  JSONL:           {output_dir / 'block_audit.jsonl'}")
    print(f"  CSV:             {output_dir / 'block_audit.csv'}")
    print(f"  Summary:         {output_dir / 'summary.json'}")


if __name__ == "__main__":
    main()
