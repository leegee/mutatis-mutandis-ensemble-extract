#!/usr/bin/env python
"""Prepare Corpus of Middle English Prose and Verse (CME) XML for MLM training.

The extraction retains corrected readings and applies the CME language
annotations at every XML level. An annotation is inherited by descendants
until a more specific LANG annotation overrides it. Only annotated foreign
material and material marked LANG="eng" is removed; unannotated material is
not automatically classified as Middle English.

Run from the backend repository root:
    python src/train-model/cme_prepare.py

Optional overrides:
    python src/train-model/cme_prepare.py --input-dir D:/corpora/CME \
        --output-dir D:/corpora/CME-prepared

Defaults come from mutatis_mutandis.lib.corpus_config, with environment
fallbacks MUTATIS_CME_XML_DIR and MUTATIS_CME_PROCESSED_DIR.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from mutatis_mutandis.lib.corpus_logging import logger
from mutatis_mutandis.lib.corpus_config import (
    CORPUS_INPUT_DIRS,
    CME_PROCESSED_DIR as DEFAULT_OUTPUT_DIR,
    OUT_DIR,
)


DEFAULT_INPUT_DIR = CORPUS_INPUT_DIRS.get("cme")

# ---------------------------------------------------------------------------
# Extraction and language policy
# ---------------------------------------------------------------------------

BLOCK_TAGS = {"HEAD", "P", "L"}
DROP_TAGS = {"DEL", "SIC", "NOTE"}
DROP_CONTAINER_TAGS = {"HEADNOTE"}

# Codes verified against block_audit.csv. Keep enm: it denotes Middle English.
# Exclude eng: the CME uses it for an English translation (e.g. CME00045).
EXCLUDED_LANGUAGE_CODES = {
    "eng": "English translation (LANG=eng)",
    "oe": "Old English",
    "l": "Latin",
    "la": "Latin",
    "lat": "Latin",
    "latin": "Latin",
    "f": "French",
    "fr": "French",
    "fre": "French",
    "fra": "French",
    "french": "French",
    "gre": "Greek",
    "grc": "Greek",
    "greek": "Greek",
    "h": "Hebrew/transliteration",
    "he": "Hebrew",
    "heb": "Hebrew",
    "hebrew": "Hebrew",
    "ger" : "German",
    "g": "Greek",
    "i": "Italian",
}

KNOWN_LANGUAGE_CODES = (
    set(EXCLUDED_LANGUAGE_CODES)
    | {"enm", "enn", "oe", "ger", "g", "i"}
    | {
        "enm ger",
        "enm lat",
        "enm ger lat",
        "enm lat ger",
        "enm eng",
        "eng enm",
        "enm fre",
        "enm eng lat",
    }
)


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


def language_on(element: ET.Element) -> str | None:
    value = attr_by_local_name(element, "LANG")
    if not value:
        return None

    value = value.strip().lower()
    return "enm" if value == "enn" else value


def language_exclusion(language: str | None) -> str | None:
    """Return the exclusion reason for a recognised language code."""
    if not language:
        return None
    code = language.strip().lower()
    if code.startswith("lat-"):
        return "Latin"
    return EXCLUDED_LANGUAGE_CODES.get(code)


def log_unrecognised_language_annotations(
    root: ET.Element,
    doc_id: str,
) -> None:
    """Log every unrecognised LANG annotation, without changing extraction."""

    def walk(
        element: ET.Element,
        ancestry: tuple[str, ...] = (),
        inherited_language: str | None = None,
    ) -> None:
        tag = local_name(element.tag)
        current_ancestry = ancestry + (tag,)

        own_language = language_on(element)

        if (
            own_language
            and own_language not in KNOWN_LANGUAGE_CODES
            and not own_language.startswith("lat-")
        ):
            excerpt = _normalise_block_text(
                "".join(element.itertext())
            )[:300]

            logger.warning(
                "Unrecognised CME LANG annotation: "
                "doc_id=%s element=%s LANG=%r inherited=%r ancestry=%s text=%r",
                doc_id,
                tag,
                own_language,
                inherited_language,
                " > ".join(current_ancestry),
                excerpt,
            )

        effective_language = own_language or inherited_language

        for child in list(element):
            walk(
                child,
                current_ancestry,
                effective_language,
            )

    walk(root)


def _normalise_block_text(value: str) -> str:
    # XML indentation and line wrapping should not become arbitrary spaces.
    return re.sub(r"\s+", " ", value).strip()


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\wȝþðæœƿ]+\b", text, flags=re.UNICODE))


@dataclass
class RenderStats:
    excluded_words_by_language: Counter[str] = field(default_factory=Counter)
    excluded_fragments_by_language: Counter[str] = field(default_factory=Counter)
    unrecognised_language_codes: Counter[str] = field(default_factory=Counter)

    @property
    def excluded_word_count(self) -> int:
        return sum(self.excluded_words_by_language.values())


@dataclass
class ExtractionAudit:
    source_block_count: int = 0
    partially_filtered_block_count: int = 0
    fully_excluded_block_count: int = 0
    excluded_words_by_language: Counter[str] = field(default_factory=Counter)
    excluded_fragments_by_language: Counter[str] = field(default_factory=Counter)
    unrecognised_language_codes: Counter[str] = field(default_factory=Counter)

    @property
    def excluded_word_count(self) -> int:
        return sum(self.excluded_words_by_language.values())


@dataclass
class TextBlock:
    text: str
    kind: str
    stanza_key: tuple[int, ...]
    excluded_word_count: int = 0
    excluded_languages: tuple[str, ...] = ()


def render_corrected(
    element: ET.Element,
    inherited_language: str | None = None,
    stats: RenderStats | None = None,
    *,
    filter_languages: bool = True,
) -> str:
    """Render corrected text, inheriting LANG and retaining parent-language tails.

    A child's tail belongs to its parent, not to the child. Thus a removed
    Latin/French/eng element does not remove the English text immediately
    following it. A more specific LANG on a descendant overrides its parent.
    """
    own_language = language_on(element)
    effective_language = own_language or inherited_language
    exclusion = language_exclusion(effective_language) if filter_languages else None
    if (
        filter_languages
        and stats is not None
        and own_language is not None
        and own_language not in KNOWN_LANGUAGE_CODES
        and not own_language.startswith("lat-")
    ):
        stats.unrecognised_language_codes[own_language] += 1
    pieces: list[str] = []

    def append_text(value: str | None, language: str | None, reason: str | None) -> None:
        if not value:
            return
        if reason:
            if stats is not None:
                stats.excluded_words_by_language[language or "(unspecified)"] += word_count(value)
                stats.excluded_fragments_by_language[language or "(unspecified)"] += 1
        else:
            pieces.append(value)

    append_text(element.text, effective_language, exclusion)

    for child in list(element):
        tag = local_name(child.tag)

        if tag in DROP_TAGS:
            # The child's tail is still part of the parent and is handled below.
            pass
        elif tag == "CHOICE":
            correction = next(
                (c for c in list(child) if local_name(c.tag) == "CORR"),
                None,
            )
            if correction is not None:
                choice_language = language_on(child) or effective_language
                pieces.append(
                    render_corrected(
                        correction,
                        choice_language,
                        stats,
                        filter_languages=filter_languages,
                    )
                )
            # No CORR: omit the entire choice rather than fall back to SIC.
        else:
            child_text = render_corrected(
                child,
                effective_language,
                stats,
                filter_languages=filter_languages,
            )
            pieces.append(child_text)
            # If an inline foreign-language element disappears entirely,
            # keep a boundary so adjacent English words cannot fuse.
            child_language = language_on(child) or effective_language
            if (
                filter_languages
                and not child_text
                and language_exclusion(child_language)
            ):
                pieces.append(" ")

        # A tail is governed by the parent element's effective language.
        append_text(child.tail, effective_language, exclusion)

    return "".join(pieces)


def inherited_language_for(root: ET.Element, target: ET.Element) -> str | None:
    """Find the effective LANG on target's ancestors (excluding target itself)."""
    def walk(node: ET.Element, inherited: str | None) -> tuple[bool, str | None]:
        if node is target:
            return True, inherited
        effective = language_on(node) or inherited
        for child in list(node):
            found, result = walk(child, effective)
            if found:
                return True, result
        return False, None

    found, result = walk(root, None)
    if not found:
        raise ValueError("Target BODY is not contained in the XML root")
    return result


def iter_text_blocks(
    body: ET.Element,
    inherited_language: str | None = None,
    audit: ExtractionAudit | None = None,
) -> Iterator[TextBlock]:
    """Yield retained HEAD/P/L blocks in document order with stanza identity."""
    stanza_counter = 0

    def walk(
        node: ET.Element,
        stanza_key: tuple[int, ...],
        inherited: str | None,
    ) -> Iterator[TextBlock]:
        nonlocal stanza_counter
        tag = local_name(node.tag)

        if tag in DROP_CONTAINER_TAGS:
            return

        if tag in BLOCK_TAGS:
            if audit is not None:
                audit.source_block_count += 1
            render_stats = RenderStats()
            if inherited and inherited not in KNOWN_LANGUAGE_CODES and not inherited.startswith("lat-"):
                render_stats.unrecognised_language_codes[inherited] += 1
            text = _normalise_block_text(
                render_corrected(node, inherited, render_stats)
            )

            if audit is not None:
                audit.unrecognised_language_codes.update(
                    render_stats.unrecognised_language_codes
                )

            if audit is not None and render_stats.excluded_fragments_by_language:
                audit.excluded_words_by_language.update(
                    render_stats.excluded_words_by_language
                )
                audit.excluded_fragments_by_language.update(
                    render_stats.excluded_fragments_by_language
                )
                if text:
                    audit.partially_filtered_block_count += 1
                else:
                    audit.fully_excluded_block_count += 1

            if text:
                yield TextBlock(
                    text=text,
                    kind=tag.lower(),
                    stanza_key=stanza_key,
                    excluded_word_count=render_stats.excluded_word_count,
                    excluded_languages=tuple(sorted(render_stats.excluded_words_by_language)),
                )
            return

        effective = language_on(node) or inherited
        if tag == "LG":
            stanza_counter += 1
            stanza_key = stanza_key + (stanza_counter,)

        for child in list(node):
            yield from walk(child, stanza_key, effective)

    yield from walk(body, (), inherited_language)


def extract_body(root: ET.Element) -> ET.Element | None:
    """Choose the BODY with the largest retained HEAD/P/L content."""
    candidates = [e for e in root.iter() if local_name(e.tag) == "BODY"]
    if not candidates:
        return None

    def score(body: ET.Element) -> tuple[int, int]:
        inherited = inherited_language_for(root, body)
        blocks = list(iter_text_blocks(body, inherited_language=inherited))
        return len(blocks), sum(len(block.text) for block in blocks)

    return max(candidates, key=score)


def blocks_to_text(blocks: list[TextBlock]) -> str:
    output: list[str] = []
    previous_stanza: tuple[int, ...] | None = None
    for block in blocks:
        if output and block.stanza_key != previous_stanza and (
            block.stanza_key or previous_stanza
        ):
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
            value = _normalise_block_text(
                render_corrected(element, filter_languages=False)
            )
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
                or _normalise_block_text(
                    render_corrected(element, filter_languages=False)
                )
            )
            if value:
                return value
    return None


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
    doc_id = xml_path.stem
    output_path = output_dir / "texts" / f"{doc_id}.txt"

    tree = ET.parse(xml_path)
    root = tree.getroot()

    log_unrecognised_language_annotations(root, xml_path.stem)

    body = extract_body(root)
    if body is None:
        raise ValueError("No <BODY> element found")

    audit = ExtractionAudit()
    inherited = inherited_language_for(root, body)
    blocks = list(
        iter_text_blocks(body, inherited_language=inherited, audit=audit)
    )
    text = blocks_to_text(blocks)

    if not text and audit.fully_excluded_block_count == 0:
        raise ValueError("No non-empty HEAD, P, or L blocks found in BODY")

    output_file: str | None = None
    status = "prepared"
    if text:
        if output_path.exists() and not overwrite:
            raise FileExistsError(
                f"{output_path} already exists; use --overwrite to replace it"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text + "\n", encoding="utf-8", newline="\n")
        output_file = output_path.relative_to(output_dir).as_posix()
    else:
        # A wholly foreign-language/eng document is an expected exclusion,
        # not a malformed-file failure. Remove stale prior output only when
        # overwrite was explicitly requested.
        if output_path.exists():
            if not overwrite:
                raise FileExistsError(
                    f"{output_path} exists but this run retains no target-language text; "
                    "use a fresh output directory or --overwrite to remove the stale file"
                )
            output_path.unlink()
        status = "no_retained_target_language"

    return {
        "doc_id": doc_id,
        "source_id": get_source_id(root),
        "source_file": relative_path.as_posix(),
        "output_file": output_file,
        "status": status,
        "title": first_element_text(root, {"TITLE"}),
        "author": first_element_text(root, {"AUTHOR"}),
        "editor": first_element_text(root, {"EDITOR"}),
        "publication_date": get_publication_date(root),
        "sha256": sha256_file(xml_path),
        "word_count": word_count(text),
        "character_count": len(text),
        "block_count": len(blocks),
        "source_block_count": audit.source_block_count,
        "partially_filtered_block_count": audit.partially_filtered_block_count,
        "fully_excluded_block_count": audit.fully_excluded_block_count,
        "excluded_word_count": audit.excluded_word_count,
        "excluded_words_by_language": dict(sorted(audit.excluded_words_by_language.items())),
        "excluded_fragments_by_language": dict(sorted(audit.excluded_fragments_by_language.items())),
        "unrecognised_language_codes": dict(sorted(audit.unrecognised_language_codes.items())),
        "block_types": {
            kind: sum(1 for block in blocks if block.kind == kind)
            for kind in sorted({block.kind for block in blocks})
        },
        "extraction_policy": "corrected_reading_language_filtered_v3",
        "language_filter_policy": "inherited_lang_exclude_foreign_and_eng_retain_enm_v1",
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

    stems: dict[str, Path] = {}
    collisions: list[tuple[str, Path, Path]] = []
    for path in xml_files:
        if path.stem in stems:
            collisions.append((path.stem, stems[path.stem], path))
        else:
            stems[path.stem] = path
    if collisions:
        details = "; ".join(
            f"{stem}: {first.relative_to(input_dir)} and {second.relative_to(input_dir)}"
            for stem, first, second in collisions
        )
        raise ValueError(
            "Filename-stem collisions prevent using each filename as a unique "
            f"doc_id: {details}"
        )

    successes = failures = total_words = 0
    total_excluded_words = Counter()
    total_unrecognised_language_codes = Counter()
    total_partial_blocks = total_full_blocks = 0
    seen_hashes: dict[str, str] = {}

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
                total_excluded_words.update(record["excluded_words_by_language"])
                total_unrecognised_language_codes.update(record["unrecognised_language_codes"])
                total_partial_blocks += record["partially_filtered_block_count"]
                total_full_blocks += record["fully_excluded_block_count"]
                logger.debug(
                    f"[{index}/{len(xml_files)}] {record['doc_id']}: "
                    f"{record['word_count']:,} retained words, "
                    f"{record['block_count']:,} retained blocks, "
                    f"{record['excluded_word_count']:,} excluded words"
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

    summary = {
        "documents_found": len(xml_files),
        "documents_processed": successes,
        "documents_failed": failures,
        "retained_words": total_words,
        "partially_filtered_blocks": total_partial_blocks,
        "fully_excluded_blocks": total_full_blocks,
        "excluded_words_by_language": dict(sorted(total_excluded_words.items())),
        "unrecognised_language_codes": dict(sorted(total_unrecognised_language_codes.items())),
        "extraction_policy": "corrected_reading_language_filtered_v3",
        "language_filter_policy": "inherited_lang_exclude_foreign_and_eng_retain_enm_v1",
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    logger.info("\nCME preparation complete")
    logger.info(f"  XML files:            {len(xml_files):,}")
    logger.info(f"  Processed:            {successes:,}")
    logger.info(f"  Failed:               {failures:,}")
    logger.info(f"  Retained words:       {total_words:,}")
    logger.info(f"  Partially filtered:   {total_partial_blocks:,} blocks")
    logger.info(f"  Fully excluded:       {total_full_blocks:,} blocks")
    logger.info(f"  Excluded words:       {sum(total_excluded_words.values()):,}")
    for language, count in sorted(total_excluded_words.items()):
        logger.info(f"    excluded {language}: {count:,}")
    for language, count in sorted(total_unrecognised_language_codes.items()):
        logger.info(f"    unrecognised LANG={language}: {count:,} block occurrences")
    logger.info(f"  Texts:                {output_dir / 'texts'}")
    logger.info(f"  Manifest:             {manifest_path}")
    logger.info(f"  Summary:              {summary_path}")
    logger.info(f"  Errors:               {errors_path}")
    return successes, failures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract corrected-reading CME text from XML with language filtering."
    )
    parser.add_argument(
        "--input-dir", type=Path, default=DEFAULT_INPUT_DIR,
        help=f"CME XML directory (default: {DEFAULT_INPUT_DIR})",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
        help=f"Prepared corpus directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Replace existing per-document text files.",
    )
    parser.add_argument(
        "--strict", action="store_true",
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
