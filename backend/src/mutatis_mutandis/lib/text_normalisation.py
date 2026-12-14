"""
src/mutatis_mutandis/lib/text_normalisation.py - Shared normalisation of historical text for MacBERTh model input.

Original source text is never modified.
"""

CHARACTER_TRANSLATION = str.maketrans({
    "\u019A": "l",   # ƚ -> l
    "\u0142": "l",   # ł -> l
    "\u210F": "h",   # ℏ -> h
    "\u0180": "b",   # ƀ -> b
    "\u031B": None,  # combining horn: remove
})


def normalise_model_text(text: str) -> str:
    """Apply the shared character normalisation policy."""
    return text.translate(CHARACTER_TRANSLATION)
