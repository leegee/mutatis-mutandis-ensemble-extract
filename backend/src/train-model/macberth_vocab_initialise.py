
"""
macberth_vocab_initialise.py - Initialise MacBERTh models with extended Middle English vocabularies.

Experiments:
    A: 500 most frequent eligible candidates overall.
    C: 250 thorn/yogh candidates + 250 other candidates.

For each experiment:
    - Load the original MacBERTh tokenizer and MLM model.
    - Calculate original WordPiece decompositions.
    - Initialise new token embeddings using the mean of their
      constituent original input embeddings.
    - Extend the tokenizer and resize the model embeddings.
    - Verify the input/output embedding dimensions and weight tying.
    - Save model and tokenizer separately.
    - Reload and verify the saved checkpoint.

The original MacBERTh checkpoint is never modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

import torch
from transformers import (
    AddedToken,
    AutoModelForMaskedLM,
    AutoTokenizer,
)

from mutatis_mutandis.lib.corpus_config import OUT_DIR
from mutatis_mutandis.lib.macberth import MACBERTH_MODEL_PATH


CANDIDATE_FILES = {
    "A": "vocabulary_set_A_overall_500.csv",
    "C": "vocabulary_set_C_combined_500.csv",
}


def read_candidates(candidate_dir: Path) -> dict[str, list[str]]:
    candidates = {}

    for name, filename in CANDIDATE_FILES.items():
        path = candidate_dir / filename

        if not path.exists():
            raise FileNotFoundError(path)

        with path.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            reader = csv.DictReader(handle)

            if "word" not in (reader.fieldnames or []):
                raise ValueError(f"No 'word' column in {path}")

            words = [
                row["word"].strip()
                for row in reader
                if row.get("word", "").strip()
            ]

        if len(words) != 500:
            raise ValueError(
                f"Set {name}: expected 500 entries, got {len(words)}"
            )

        if len(set(words)) != 500:
            raise ValueError(f"Set {name} contains duplicate entries")

        candidates[name] = words

    return candidates


def load_tokenizer(model_dir: Path):
    tokenizer = AutoTokenizer.from_pretrained(
        model_dir,
        local_files_only=True,
        use_fast=True,
    )

    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required.")

    return tokenizer


def load_model(model_dir: Path):
    return AutoModelForMaskedLM.from_pretrained(
        model_dir,
        local_files_only=True,
    )


def original_decomposition(tokenizer, word: str) -> list[int]:
    """
    Obtain the original WordPiece decomposition using the same
    pre-tokenised input route as the MacBERTh passage encoder.
    """
    result = tokenizer(
        [word],
        is_split_into_words=True,
        add_special_tokens=False,
    )

    return result["input_ids"]


def calculate_initial_embeddings(
    tokenizer,
    model,
    words: list[str],
) -> tuple[torch.Tensor, list[dict]]:
    """
    Calculate mean original input embeddings for each candidate.

    This must happen before adding the new vocabulary entries
    and resizing the model.
    """
    input_embeddings = model.get_input_embeddings()
    original_weights = input_embeddings.weight.detach()

    initial_vectors = []
    decomposition_records = []

    unknown_id = tokenizer.unk_token_id

    for word in words:
        original_ids = original_decomposition(tokenizer, word)

        if not original_ids:
            raise ValueError(
                f"Empty original decomposition for {word!r}"
            )

        if unknown_id is not None and unknown_id in original_ids:
            raise ValueError(
                f"Candidate {word!r} contains [UNK] in its "
                f"original decomposition: {original_ids}"
            )

        # Mean of the original constituent WordPiece embeddings.
        ids_tensor = torch.tensor(
            original_ids,
            dtype=torch.long,
            device=original_weights.device,
        )

        vector = original_weights[ids_tensor].mean(dim=0)

        initial_vectors.append(vector)

        decomposition_records.append({
            "word": word,
            "original_ids": original_ids,
            "original_pieces": tokenizer.convert_ids_to_tokens(
                original_ids
            ),
        })

    return torch.stack(initial_vectors), decomposition_records


def add_vocabulary(tokenizer, words: list[str]) -> int:
    tokens = [
        AddedToken(
            word,
            single_word=True,
            normalized=True,
            lstrip=False,
            rstrip=False,
            special=False,
        )
        for word in words
    ]

    return tokenizer.add_tokens(tokens, special_tokens=False)


def initialise_model(
    model,
    tokenizer,
    words: list[str],
    initial_vectors: torch.Tensor,
    original_vocab_size: int,
) -> dict:
    """
    Resize model embeddings and initialise the new input rows.

    If the MLM output embeddings are not tied to the input
    embeddings, initialise their new rows separately using
    the same vectors.
    """
    added_ids = [
        tokenizer.convert_tokens_to_ids(word)
        for word in words
    ]

    if len(set(added_ids)) != len(words):
        raise RuntimeError("New vocabulary entries have duplicate IDs.")

    if any(token_id < original_vocab_size for token_id in added_ids):
        raise RuntimeError(
            "At least one candidate did not receive a new vocabulary ID."
        )

    # Resize the model's vocabulary-dependent parameters.
    model.resize_token_embeddings(len(tokenizer))

    # Explicitly restore tying where supported by the model.
    model.tie_weights()

    input_embeddings = model.get_input_embeddings()

    if input_embeddings.weight.shape[0] != len(tokenizer):
        raise RuntimeError(
            "Input embedding size does not match tokenizer vocabulary."
        )

    ids_tensor = torch.tensor(
        added_ids,
        dtype=torch.long,
        device=input_embeddings.weight.device,
    )

    vectors = initial_vectors.to(
        device=input_embeddings.weight.device,
        dtype=input_embeddings.weight.dtype,
    )

    with torch.no_grad():
        input_embeddings.weight[ids_tensor] = vectors

    output_embeddings = model.get_output_embeddings()

    if output_embeddings is None:
        raise RuntimeError("Model has no MLM output embeddings.")

    if output_embeddings.weight.shape[0] != len(tokenizer):
        raise RuntimeError(
            "Output embedding size does not match tokenizer vocabulary."
        )

    tied = (
        input_embeddings.weight.data_ptr()
        == output_embeddings.weight.data_ptr()
    )

    if not tied:
        output_ids = ids_tensor.to(
            output_embeddings.weight.device
        )

        output_vectors = vectors.to(
            device=output_embeddings.weight.device,
            dtype=output_embeddings.weight.dtype,
        )

        with torch.no_grad():
            output_embeddings.weight[output_ids] = output_vectors

    output_bias = getattr(output_embeddings, "bias", None)

    if output_bias is not None:
        if output_bias.shape[0] != len(tokenizer):
            raise RuntimeError(
                "MLM output bias size does not match vocabulary."
            )

    if model.config.vocab_size != len(tokenizer):
        raise RuntimeError(
            "Model config vocab_size does not match tokenizer."
        )

    return {
        "added_entries": len(words),
        "original_vocabulary_size": original_vocab_size,
        "extended_vocabulary_size": len(tokenizer),
        "input_embedding_shape": list(input_embeddings.weight.shape),
        "output_embedding_shape": list(output_embeddings.weight.shape),
        "input_output_weights_tied": tied,
        "output_bias_shape": (
            list(output_bias.shape)
            if output_bias is not None
            else None
        ),
    }


def verify_extended_tokenizer(tokenizer, words: list[str]) -> None:
    for word in words:
        raw_ids = tokenizer(
            word,
            add_special_tokens=False,
        )["input_ids"]

        pretokenised_ids = tokenizer(
            [word],
            is_split_into_words=True,
            add_special_tokens=False,
        )["input_ids"]

        if len(raw_ids) != 1:
            raise RuntimeError(
                f"{word!r} is not one token in ordinary encoding: "
                f"{raw_ids}"
            )

        if len(pretokenised_ids) != 1:
            raise RuntimeError(
                f"{word!r} is not one token in pre-tokenised encoding: "
                f"{pretokenised_ids}"
            )


def prepare_experiment(
    name: str,
    words: list[str],
    model_dir: Path,
    output_dir: Path,
    overwrite: bool,
) -> dict:
    save_dir = output_dir / f"model_{name}"

    if save_dir.exists():
        if not overwrite:
            raise FileExistsError(
                f"{save_dir} already exists. "
                "Use --overwrite to replace it."
            )
        shutil.rmtree(save_dir)

    save_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'=' * 65}")
    print(f"Preparing experiment {name}")
    print(f"{'=' * 65}")

    print("Loading original tokenizer...")
    tokenizer = load_tokenizer(model_dir)

    original_vocab_size = len(tokenizer)
    original_vocab = tokenizer.get_vocab()

    print("Loading original masked-language model...")
    model = load_model(model_dir)

    if model.get_input_embeddings().weight.shape[0] != original_vocab_size:
        raise RuntimeError(
            "Original model and tokenizer vocabulary sizes differ."
        )

    print("Calculating original WordPiece embeddings...")
    initial_vectors, decomposition_records = (
        calculate_initial_embeddings(
            tokenizer,
            model,
            words,
        )
    )

    print("Adding vocabulary entries...")
    added_count = add_vocabulary(tokenizer, words)

    if added_count != len(words):
        raise RuntimeError(
            f"Expected to add {len(words)} entries; "
            f"added {added_count}."
        )

    print("Verifying extended tokenizer...")
    verify_extended_tokenizer(tokenizer, words)

    print("Resizing and initialising model embeddings...")
    model_info = initialise_model(
        model,
        tokenizer,
        words,
        initial_vectors,
        original_vocab_size,
    )

    # Check that every original vocabulary entry retains its ID.
    extended_vocab = tokenizer.get_vocab()

    original_vocab_preserved = all(
        extended_vocab.get(token) == token_id
        for token, token_id in original_vocab.items()
    )

    if not original_vocab_preserved:
        raise RuntimeError(
            "Original vocabulary IDs have changed."
        )

    print("Saving model and tokenizer...")
    model.save_pretrained(save_dir)
    tokenizer.save_pretrained(save_dir)

    # Release the original in-memory model before reload.
    del model

    print("Reloading saved checkpoint...")
    reloaded_tokenizer = load_tokenizer(save_dir)
    reloaded_model = load_model(save_dir)

    verify_extended_tokenizer(reloaded_tokenizer, words)

    if len(reloaded_tokenizer) != model_info["extended_vocabulary_size"]:
        raise RuntimeError("Reloaded tokenizer vocabulary size differs.")

    if (
        reloaded_model.get_input_embeddings().weight.shape[0]
        != len(reloaded_tokenizer)
    ):
        raise RuntimeError(
            "Reloaded model input embedding size is incorrect."
        )

    if (
        reloaded_model.get_output_embeddings().weight.shape[0]
        != len(reloaded_tokenizer)
    ):
        raise RuntimeError(
            "Reloaded model output embedding size is incorrect."
        )

    reloaded_tied = (
        reloaded_model.get_input_embeddings().weight.data_ptr()
        == reloaded_model.get_output_embeddings().weight.data_ptr()
    )

    report = {
        "experiment": name,
        "model_source": str(model_dir.resolve()),
        "saved_checkpoint": str(save_dir.resolve()),
        "candidate_count": len(words),
        "embedding_initialisation": (
            "Mean of original constituent WordPiece input embeddings"
        ),
        "original_vocabulary_preserved": original_vocab_preserved,
        "model": model_info,
        "reloaded": {
            "tokenizer_vocabulary_size": len(reloaded_tokenizer),
            "model_config_vocabulary_size": (
                reloaded_model.config.vocab_size
            ),
            "input_embedding_shape": list(
                reloaded_model.get_input_embeddings().weight.shape
            ),
            "output_embedding_shape": list(
                reloaded_model.get_output_embeddings().weight.shape
            ),
            "input_output_weights_tied": reloaded_tied,
            "all_candidates_single_token": True,
        },
        "decompositions": decomposition_records,
    }

    report_path = output_dir / f"initialisation_{name}.json"

    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Checkpoint saved: {save_dir}")
    print(f"Report saved:     {report_path}")
    print("Verification passed.")

    del reloaded_model
    del reloaded_tokenizer

    return report


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--candidate-dir",
        type=Path,
        default=OUT_DIR / "macberth_vocab_candidates",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=MACBERTH_MODEL_PATH,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUT_DIR / "macberth_vocab_initialised",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
    )

    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    candidates = read_candidates(args.candidate_dir)

    reports = {}

    for name in ("A", "C"):
        reports[name] = prepare_experiment(
            name=name,
            words=candidates[name],
            model_dir=args.model_dir,
            output_dir=args.output_dir,
            overwrite=args.overwrite,
        )

    summary = {
        "model_source": str(args.model_dir.resolve()),
        "candidate_source": str(args.candidate_dir.resolve()),
        "output_directory": str(args.output_dir.resolve()),
        "experiments": {
            name: {
                "candidate_count": report["candidate_count"],
                "saved_checkpoint": report["saved_checkpoint"],
                "original_vocabulary_preserved": (
                    report["original_vocabulary_preserved"]
                ),
                "reloaded": report["reloaded"],
            }
            for name, report in reports.items()
        },
    }

    summary_path = args.output_dir / "initialisation_summary.json"

    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nBoth initialisation experiments completed successfully.")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
