#!/usr/bin/env python
"""
Prepare Corpus of Middle English Prose and Verse (CME) XML for continued
masked-language-model training.

Extraction policy
-----------------
* Read the main <BODY>, not the front matter.
* Extract <HEAD>, <P>, and <L> blocks (including verse lines nested in <LG>).
* Preserve paragraph/heading/line boundaries and stanza separation.
* Keep corrected readings in <CORR>; discard <SIC> and <DEL>.
* Keep <ADD>; discard editorial <NOTE> material.
* For <CHOICE>, use <CORR> only. If no <CORR> is present, omit the choice.
* Exclude <SEG LANG="lat">; retain other text and preserve original spelling.
* Use the XML filename stem as doc_id. The CME IDG ID is retained as source_id,
  because it is not unique across the sample files examined.

Run from the backend repository root:
    python src/train-model/cme_prepare.py

Optional overrides:
    python src/train-model/cme_prepare.py --input-dir "D:/corpora/CME" \
        --output-dir "D:/corpora/CME-prepared"

The default directories are read from mutatis_mutandis.lib.corpus_config:
    CME_XML_DIR and CME_PROCESSED_DIR
They can also be overridden with MUTATIS_CME_XML_DIR and
MUTATIS_CME_PROCESSED_DIR environment variables.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from mutatis_mutandis.lib.corpus_logging import logger
from mutatis_mutandis.lib.corpus_config import (
    CORPUS_INPUT_DIRS,
    CME_PROCESSED_DIR as DEFAULT_OUTPUT_DIR,
)

DEFAULT_INPUT_DIR = CORPUS_INPUT_DIRS.get('cme')


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------

BLOCK_TAGS = {"HEAD", "P", "L"}
DROP_TAGS = {"DEL", "SIC", "NOTE"}
LATIN_LANGS = {"lat", "la", "latin"}


def local_name(tag: str) -> str:
    """Return an XML local name, ignoring an optional namespace."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].upper()


def attr_by_local_name(element: ET.Element, wanted: str) -> str | None:
    wanted = wanted.upper()
    for key, value in element.attrib.items():
        if local_name(key) == wanted:
            return value
    return None


def _normalise_block_text(value: str) -> str:
    # XML indentation and line wrapping should not become arbitrary spaces.
    # Preserve Unicode letters, historical spelling, and punctuation.
    return re.sub(r"\s+", " ", value).strip()


def render_corrected(element: ET.Element) -> str:
    """
    Render an element's text according to the corrected-reading policy.

    Tails are handled by the parent, so text following a discarded inline
    element is retained.
    """
    pieces: list[str] = []

    if element.text:
        pieces.append(element.text)

    for child in list(element):
        tag = local_name(child.tag)

        if tag in DROP_TAGS:
            pass
        elif tag == "SEG":
            lang = (attr_by_local_name(child, "LANG") or "").strip().lower()
            if lang not in LATIN_LANGS and not lang.startswith("lat-"):
                pieces.append(render_corrected(child))
        elif tag == "CHOICE":
            correction = next(
                (c for c in list(child) if local_name(c.tag) == "CORR"),
                None,
            )
            if correction is not None:
                pieces.append(render_corrected(correction))
            # No CORR: omit the entire choice rather than fall back to SIC.
        else:
            pieces.append(render_corrected(child))

        if child.tail:
            pieces.append(child.tail)

    return "".join(pieces)


@dataclass
class TextBlock:
    text: str
    kind: str
    stanza_key: tuple[int, ...]


def iter_text_blocks(body: ET.Element) -> Iterator[TextBlock]:
    """
    Yield selected blocks in document order.

    <LG> containers contribute stanza identity but are not emitted as text.
    The tuple key also copes with nested line-group structures.
    """
    stanza_counter = 0

    def walk(node: ET.Element, stanza_key: tuple[int, ...]) -> Iterator[TextBlock]:
        nonlocal stanza_counter

        tag = local_name(node.tag)

        if tag in BLOCK_TAGS:
            text = _normalise_block_text(render_corrected(node))
            if text:
                yield TextBlock(text=text, kind=tag.lower(), stanza_key=stanza_key)
            return

        if tag == "LG":
            stanza_counter += 1
            stanza_key = stanza_key + (stanza_counter,)

        for child in list(node):
            yield from walk(child, stanza_key)

    yield from walk(body, ())


def extract_body(root: ET.Element) -> ET.Element | None:
    """Select the BODY containing the greatest amount of extractable text.

    Some CME files contain small nested BODY elements inside quoted material
    in the front matter (for example, a Latin printing licence). Taking the
    first BODY in document order can therefore select that fragment instead
    of the actual main text. Score every BODY using the same block extractor
    used for preparation and choose the richest candidate.
    """
    candidates = [
        element for element in root.iter()
        if local_name(element.tag) == "BODY"
    ]
    if not candidates:
        return None

    def score(body: ET.Element) -> tuple[int, int]:
        blocks = list(iter_text_blocks(body))
        return (len(blocks), sum(len(block.text) for block in blocks))

    return max(candidates, key=score)


def blocks_to_text(blocks: list[TextBlock]) -> str:
    output: list[str] = []
    previous_stanza: tuple[int, ...] | None = None

    for block in blocks:
        if output and block.stanza_key != previous_stanza and (
            block.stanza_key or previous_stanza
        ):
            # Blank line between stanza groups; verse lines within a stanza
            # remain adjacent, separated by a single newline.
            output.append("")
        output.append(block.text)
        previous_stanza = block.stanza_key

    return "\n".join(output).strip()


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

def first_element_text(root: ET.Element, names: set[str]) -> str | None:
    names = {name.upper() for name in names}
    for element in root.iter():
        if local_name(element.tag) in names:
            value = _normalise_block_text(render_corrected(element))
            if value:
                return value
    return None


def get_source_id(root: ET.Element) -> str | None:
    for element in root.iter():
        if local_name(element.tag) == "IDG":
            return attr_by_local_name(element, "ID")
    return None


def get_publication_date(root: ET.Element) -> str | None:
    for element in root.iter():
        if local_name(element.tag) == "DATE":
            value = (
                attr_by_local_name(element, "VALUE")
                or attr_by_local_name(element, "WHEN")
                or _normalise_block_text(render_corrected(element))
            )
            if value:
                return value
    return None


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\wȝþðæœƿ]+\b", text, flags=re.UNICODE))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Processing
# ---------------------------------------------------------------------------

def process_file(
    xml_path: Path,
    input_dir: Path,
    output_dir: Path,
    *,
    overwrite: bool = False,
) -> dict:
    relative_path = xml_path.relative_to(input_dir)
    doc_id = xml_path.stem  # User-approved stable identifier from filename.
    output_path = output_dir / "texts" / f"{doc_id}.txt"

    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"{output_path} already exists; use --overwrite to replace it"
        )

    tree = ET.parse(xml_path)
    root = tree.getroot()
    body = extract_body(root)
    if body is None:
        raise ValueError("No <BODY> element found")

    blocks = list(iter_text_blocks(body))
    text = blocks_to_text(blocks)
    if not text:
        raise ValueError("No non-empty HEAD, P, or L blocks found in BODY")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text + "\n", encoding="utf-8", newline="\n")

    return {
        "doc_id": doc_id,
        "source_id": get_source_id(root),
        "source_file": relative_path.as_posix(),
        "output_file": output_path.relative_to(output_dir).as_posix(),
        "title": first_element_text(root, {"TITLE"}),
        "author": first_element_text(root, {"AUTHOR"}),
        "editor": first_element_text(root, {"EDITOR"}),
        "publication_date": get_publication_date(root),
        "sha256": sha256_file(xml_path),
        "word_count": word_count(text),
        "character_count": len(text),
        "block_count": len(blocks),
        "block_types": {
            kind: sum(1 for block in blocks if block.kind == kind)
            for kind in sorted({block.kind for block in blocks})
        },
        "extraction_policy": "corrected_reading_only_v1",
    }


def prepare_corpus(
    input_dir: Path,
    output_dir: Path,
    *,
    overwrite: bool = False,
    strict: bool = False,
) -> tuple[int, int]:
    input_dir = input_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()

    if not input_dir.is_dir():
        raise NotADirectoryError(f"CME input directory does not exist: {input_dir}")

    xml_files = sorted(
        path for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".xml"
    )
    if not xml_files:
        raise FileNotFoundError(f"No .xml files found under {input_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    # Prevent silent overwrites if two subdirectories contain the same basename.
    stems: dict[str, Path] = {}
    collisions: list[tuple[str, Path, Path]] = []
    for path in xml_files:
        stem = path.stem
        if stem in stems:
            collisions.append((stem, stems[stem], path))
        else:
            stems[stem] = path

    if collisions:
        details = "; ".join(
            f"{stem}: {first.relative_to(input_dir)} and {second.relative_to(input_dir)}"
            for stem, first, second in collisions
        )
        raise ValueError(
            "Filename-stem collisions prevent using each filename as a unique "
            f"doc_id: {details}"
        )

    successes = 0
    failures = 0
    total_words = 0
    seen_hashes: dict[str, str] = {}

    # Rebuild the manifest for this run, rather than appending stale entries.
    with manifest_path.open("w", encoding="utf-8", newline="\n") as manifest, \
         errors_path.open("w", encoding="utf-8", newline="\n") as errors:
        for index, xml_path in enumerate(xml_files, start=1):
            try:
                record = process_file(
                    xml_path, input_dir, output_dir, overwrite=overwrite
                )
                prior = seen_hashes.get(record["sha256"])
                if prior:
                    record["duplicate_content_of"] = prior
                else:
                    seen_hashes[record["sha256"]] = record["doc_id"]

                manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
                manifest.flush()
                successes += 1
                total_words += record["word_count"]
                print(
                    f"[{index}/{len(xml_files)}] {record['doc_id']}: "
                    f"{record['word_count']:,} words, "
                    f"{record['block_count']:,} blocks"
                    + (f" (duplicate content of {prior})" if prior else "")
                )
            except Exception as exc:
                failures += 1
                error_record = {
                    "source_file": xml_path.relative_to(input_dir).as_posix(),
                    "doc_id": xml_path.stem,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
                errors.write(json.dumps(error_record, ensure_ascii=False) + "\n")
                errors.flush()
                print(
                    f"[{index}/{len(xml_files)}] ERROR {xml_path.name}: {exc}",
                    file=sys.stderr,
                )
                if strict:
                    raise

    print("\nCME preparation complete")
    print(f"  XML files:   {len(xml_files):,}")
    print(f"  Processed:   {successes:,}")
    print(f"  Failed:      {failures:,}")
    print(f"  Word total:  {total_words:,}")
    print(f"  Texts:       {output_dir / 'texts'}")
    print(f"  Manifest:    {manifest_path}")
    print(f"  Errors:      {errors_path}")
    return successes, failures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract corrected-reading CME text from XML."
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
        help=f"Prepared corpus directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing per-document text files.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Stop at the first malformed or unsupported XML file.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prepare_corpus(
        args.input_dir,
        args.output_dir,
        overwrite=args.overwrite,
        strict=args.strict,
    )


if __name__ == "__main__":
    main()
