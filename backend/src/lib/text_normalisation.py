# src/lib/text_normalisation.py

CHARACTER_TRANSLATION = str.maketrans({
    "\u019A": "l",  # ƚ -> l
    "\u0142": "l",  # ł -> l
    "\u210F": "h",  # ℏ -> h
    "\u0180": "b",  # ƀ -> b
})


def normalise_model_text(text: str) -> str:
    """Normalise selected historical transcription characters for model input."""
    return text.translate(CHARACTER_TRANSLATION)
