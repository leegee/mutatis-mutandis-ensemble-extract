
import json
import re

from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR

CORPUS_DIR = CME_PROCESSED_DIR / "texts"
MANIFEST_PATH = CME_PROCESSED_DIR / "manifest.jsonl"
EXCLUDED = {"CME00034"}

word_pattern = re.compile(
    r"\b[\wȝþðæœƿ]+\b",
    flags=re.UNICODE,
)

records = [
    json.loads(line)
    for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
    if line.strip()
]

by_id = {}
duplicates = []

for record in records:
    doc_id = record["doc_id"]
    if doc_id in by_id:
        duplicates.append(doc_id)
    by_id[doc_id] = record

manifest_total = 0
file_total = 0
excluded_manifest = 0
excluded_file_total = 0
mismatches = []
missing_files = []
referenced_files = set()

for doc_id, record in sorted(by_id.items()):
    output_file = record.get("output_file")

    if not output_file:
        continue

    path = CME_PROCESSED_DIR / output_file
    referenced_files.add(path.resolve())

    recorded = record["word_count"]
    manifest_total += recorded

    if doc_id in EXCLUDED:
        excluded_manifest += recorded

    if not path.exists():
        missing_files.append((doc_id, str(path)))
        continue

    text = path.read_text(encoding="utf-8")
    actual = len(word_pattern.findall(text))

    if doc_id in EXCLUDED:
        excluded_file_total += actual
    else:
        file_total += actual

    if recorded != actual:
        mismatches.append((doc_id, recorded, actual, actual - recorded))

actual_files = {
    p.resolve()
    for p in CORPUS_DIR.rglob("*.txt")
}

extra_files = actual_files - referenced_files
unreferenced_manifest_files = referenced_files - actual_files

print(f"Manifest records:               {len(records):,}")
print(f"Unique document IDs:            {len(by_id):,}")
print(f"Duplicate document IDs:         {duplicates}")
print(f"Text files on disk:             {len(actual_files):,}")
print(f"Manifest-referenced files:      {len(referenced_files):,}")
print()
print(f"Manifest word total:            {manifest_total:,}")
print(f"Manifest excluding CME00034:    {manifest_total - excluded_manifest:,}")
print(f"Recounted file total:            {file_total + excluded_file_total:,}")
print(f"Recounted excluding CME00034:   {file_total:,}")
print()
print(f"Per-document count mismatches:  {len(mismatches):,}")
print(f"Missing referenced files:       {len(missing_files):,}")
print(f"Unreferenced text files:        {len(extra_files):,}")
print(f"Manifest paths not on disk:     {len(unreferenced_manifest_files):,}")

if mismatches:
    print("\nLargest per-document mismatches:")
    for doc_id, recorded, actual, difference in sorted(
        mismatches, key=lambda x: abs(x[3]), reverse=True
    )[:20]:
        print(
            f"{doc_id:15} manifest={recorded:>9,} "
            f"file={actual:>9,} difference={difference:>9,}"
        )

if missing_files:
    print("\nMissing files:")
    for item in missing_files[:20]:
        print(item)

if extra_files:
    print("\nUnreferenced files:")
    for path in sorted(extra_files)[:20]:
        print(path)
