
from pathlib import Path
import unicodedata

from transformers import AutoTokenizer

# Keep this identical to the model path used in lib/macberth.py.
MODEL_DIR = (
    Path(__file__).resolve().parents[1]
    / "lib"
    / "macberth-huggingface"
)

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_DIR,
    local_files_only=True,
)

examples = [
    "risyng̛",
    "risyng",
    "son̄",
    "son",
    "of̘",
    "of",
    "fuƚƚ",
    "full",
    "cleritℏ",
    "clerith",
    "þe",
    "the",
    "ȝif",
    "yif",
    "wiþ",
    "with",
    "Aȝen",
    "aȝen",
]

normalizer = getattr(
    getattr(tokenizer, "backend_tokenizer", None),
    "normalizer",
    None,
)


def describe_characters(text):
    return " ".join(
        f"{char!r}=U+{ord(char):04X}"
        f"({unicodedata.name(char, 'UNKNOWN')})"
        f"[{unicodedata.category(char)}]"
        for char in text
    )


def inspect(text):
    print("=" * 90)
    print(f"TEXT: {text!r}")
    print(f"CHARS: {describe_characters(text)}")

    # 1. Direct access to the fast tokenizer's normaliser.
    if normalizer is not None:
        normalised = normalizer.normalize_str(text)
        print(f"NORMALISED: {normalised!r}")
    else:
        print("NORMALISED: not directly exposed by this tokenizer")

    # 2. Ordinary tokenisation.
    encoded = tokenizer(
        text,
        add_special_tokens=False,
    )
    tokens = tokenizer.convert_ids_to_tokens(
        encoded["input_ids"]
    )
    print(f"ORDINARY TOKENS: {tokens}")

    # 3. Pretokenised mode used by the passage encoder.
    words = text.split()
    encoded_words = tokenizer(
        [words],
        is_split_into_words=True,
        add_special_tokens=False,
    )
    word_tokens = tokenizer.convert_ids_to_tokens(
        encoded_words["input_ids"][0]
    )
    print(f"PRETOKENISED TOKENS: {word_tokens}")

    # 4. Check whether the token sequence changes when
    #    combining marks are removed explicitly.
    without_marks = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )
    if without_marks != text:
        encoded_clean = tokenizer(
            without_marks,
            add_special_tokens=False,
        )
        clean_tokens = tokenizer.convert_ids_to_tokens(
            encoded_clean["input_ids"]
        )
        print(f"WITHOUT Mn MARKS: {without_marks!r}")
        print(f"WITHOUT Mn TOKENS: {clean_tokens}")


print(f"Tokenizer class: {type(tokenizer).__name__}")
print(f"Fast tokenizer: {tokenizer.is_fast}")
print(f"Model directory: {MODEL_DIR}")
print(f"Vocabulary size: {tokenizer.vocab_size}")

print("\nTokenizer configuration:")
print(f"do_lower_case: {getattr(tokenizer, 'do_lower_case', None)}")
print(f"init_kwargs: {tokenizer.init_kwargs}")

for example in examples:
    inspect(example)
