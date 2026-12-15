from pathlib import Path
from mutatis_mutandis.lib.corpus_config import CME_PROCESSED_DIR

path = CME_PROCESSED_DIR / "texts" / "CME00000.txt"

text = path.read_text(encoding="utf-8")

print("Characters:", len(text))
print("Whitespace items:", len(text.split()))
print("Beginning:\n", text[:2000])
print("\nEnd:\n", text[-1000:])