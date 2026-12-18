#!/usr/bin/env python
"""Storage-independent continued-MLM trainer for MacBERTh.

This script trains one condition per invocation (Control, A, or C). It reads
frozen document-level JSONL manifests, resolves each relative_path beneath the
supplied corpus directory, and never modifies the source corpus or starting
checkpoint.

Tokenisation deliberately follows the existing CME diagnostics and vocabulary
experiments: whitespace-split words are passed to the fast tokenizer with
is_split_into_words=True. Documents are tokenised independently; no sequence
contains tokens from two different documents.

The script uses a small custom PyTorch loop rather than Trainer so that
mid-epoch checkpoints include optimiser, scheduler, RNG and batch-position
state. Training masks are regenerated deterministically from the run seed,
epoch and batch number. Validation masks are fixed across epochs.

Example (run from Colab after placing inputs on local disk):

python macberth_mlm_train.py \
  --condition A \
  --model-dir /content/work/macberth-mlm/input/models/A \
  --corpus-dir /content/work/macberth-mlm/input/corpus/texts \
  --train-manifest /content/work/macberth-mlm/input/training_manifest.jsonl \
  --validation-manifest /content/work/macberth-mlm/input/validation_manifest.jsonl \
  --output-dir /content/work/macberth-mlm/runs/A \
  --epochs 10 --precision fp16

Resume by adding:
  --resume-from latest

Dependencies: torch, transformers, numpy. Tested design target is the
AutoModelForMaskedLM / fast-tokenizer interface used by the existing
MacBERTh vocabulary-initialisation scripts.
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import platform
import random
import shutil
import sys
import time
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import torch
from torch.nn.utils import clip_grad_norm_
from transformers import AutoModelForMaskedLM, AutoTokenizer


CACHE_FORMAT_VERSION = "macberth-doc-blocks-v1"
TRAINER_VERSION = "macberth-continued-mlm-v1"
# Provenance only (excluded from the resume fingerprint). Bump freely.
TRAINER_REVISION = "2-resume-compat"

# Fields that describe the environment or where files happen to live, not what
# the training run computes. Content hashes of the model, manifests and texts
# remain in the fingerprint, so these exclusions do not weaken the check.
FINGERPRINT_EXCLUDED = frozenset({
    "created_at", "config_fingerprint", "trainer_revision",
    "packages", "device",
    "initial_model_dir", "corpus_dir", "training_manifest", "validation_manifest",
})
# Values assumed for fields that older run_config.json files do not contain.
# Runs started before a field existed behaved as these defaults describe.
CONFIG_DEFAULTS = {"batch_order": "document"}


def normalised_config(config: dict[str, Any]) -> dict[str, Any]:
    merged = {**CONFIG_DEFAULTS, **config}
    return {k: v for k, v in merged.items() if k not in FINGERPRINT_EXCLUDED}


def config_fingerprint_of(config: dict[str, Any]) -> str:
    return sha256_json(normalised_config(config))


def config_differences(saved: dict[str, Any], current: dict[str, Any]) -> list[str]:
    a, b = normalised_config(saved), normalised_config(current)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def sha256_directory(path: Path) -> dict[str, str]:
    """Hash every regular file in a model/tokenizer directory."""
    result: dict[str, str] = {}
    for file_path in sorted(p for p in path.rglob("*") if p.is_file()):
        result[str(file_path.relative_to(path)).replace(os.sep, "/")] = (
            sha256_file(file_path)
        )
    if not result:
        raise RuntimeError(f"No files found in model directory: {path}")
    return result


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON in {path}, line {line_number}: {exc}"
                ) from exc
            if not isinstance(record, dict):
                raise ValueError(
                    f"Expected an object in {path}, line {line_number}"
                )
            records.append(record)
    if not records:
        raise ValueError(f"Manifest contains no records: {path}")
    return records


def resolve_manifest_documents(
    manifest_path: Path,
    corpus_dir: Path,
) -> list[dict[str, Any]]:
    """Validate manifest identity, paths and frozen whitespace word counts."""
    corpus_root = corpus_dir.resolve(strict=True)
    records = read_jsonl(manifest_path)
    seen: set[str] = set()
    resolved: list[dict[str, Any]] = []

    for index, record in enumerate(records, start=1):
        doc_id = str(record.get("doc_id", "")).strip()
        relative_path = str(record.get("relative_path", "")).strip()
        if not doc_id or not relative_path:
            raise ValueError(
                f"Manifest record {index} needs doc_id and relative_path"
            )
        if doc_id in seen:
            raise ValueError(f"Duplicate doc_id in {manifest_path}: {doc_id}")
        seen.add(doc_id)

        # Manifests may have been produced on Windows; accept either path
        # separator when resolving them on Colab/Linux.
        portable_relative_path = relative_path.replace("\\", "/")
        candidate = (corpus_root / portable_relative_path).resolve(strict=True)
        try:
            candidate.relative_to(corpus_root)
        except ValueError as exc:
            raise ValueError(
                f"Manifest path escapes corpus directory: {relative_path}"
            ) from exc
        if not candidate.is_file():
            raise FileNotFoundError(candidate)

        text = candidate.read_text(encoding="utf-8", errors="replace")
        actual_words = len(text.split())
        expected_words = record.get("word_count")
        if expected_words is not None and int(expected_words) != actual_words:
            raise ValueError(
                f"Whitespace word-count mismatch for {doc_id}: "
                f"manifest={expected_words}, file={actual_words}"
            )
        if actual_words == 0:
            raise ValueError(f"Document has no whitespace-delimited words: {doc_id}")

        resolved.append({
            "doc_id": doc_id,
            "path": candidate,
            "relative_path": relative_path,
            "word_count": actual_words,
            "sha256": sha256_file(candidate),
        })

    return resolved


def tokenizer_fingerprint(tokenizer) -> str:
    vocab = tokenizer.get_vocab()
    payload = {
        "vocab": sorted(vocab.items(), key=lambda item: (item[1], item[0])),
        "special_tokens_map": tokenizer.special_tokens_map,
        "padding_side": tokenizer.padding_side,
        "truncation_side": tokenizer.truncation_side,
    }
    return sha256_json(payload)



def _append_sequence(
    input_store: array.array,
    attention_store: array.array,
    special_store: array.array,
    payload_ids: list[int],
    tokenizer,
    max_length: int,
) -> None:
    cls_id = tokenizer.cls_token_id
    sep_id = tokenizer.sep_token_id
    pad_id = tokenizer.pad_token_id

    if cls_id is None or sep_id is None:
        raise RuntimeError("Tokenizer must define CLS and SEP token IDs")
    if pad_id is None:
        raise RuntimeError("Tokenizer has no pad_token_id")

    # BERT single-sequence format: [CLS] payload [SEP]
    sequence = [int(cls_id)] + [int(x) for x in payload_ids] + [int(sep_id)]

    if len(sequence) > max_length:
        raise RuntimeError(
            f"Constructed sequence length {len(sequence)} exceeds {max_length}"
        )

    # 1 = special token, 0 = ordinary payload token.
    special_mask = [1] + [0] * len(payload_ids) + [1]

    padding = max_length - len(sequence)

    input_store.extend(sequence)
    input_store.extend([int(pad_id)] * padding)

    attention_store.extend([1] * len(sequence))
    attention_store.extend([0] * padding)

    # Padding is also marked as special, so MLM never masks it.
    special_store.extend(special_mask)
    special_store.extend([1] * padding)


def tokenise_document(
    document: dict[str, Any],
    tokenizer,
    max_length: int,
    words_per_batch: int,
    input_store: array.array,
    attention_store: array.array,
    special_store: array.array,
) -> dict[str, Any]:
    """Tokenise one document and append its independent fixed-width blocks."""
    special_count = tokenizer.num_special_tokens_to_add(pair=False)
    payload_capacity = max_length - special_count
    if payload_capacity < 1:
        raise ValueError("max_length leaves no room for lexical tokens")

    start_sequence = len(input_store) // max_length
    pending: list[int] = []
    total_wordpieces = 0
    word_batch: list[str] = []

    def consume_words(words: list[str]) -> None:
        nonlocal pending, total_wordpieces
        if not words:
            return
        encoded = tokenizer(
            words,
            is_split_into_words=True,
            add_special_tokens=False,
        )
        ids = encoded["input_ids"]
        # The existing vocabulary tests use this same pre-tokenised route:
        # a list of whitespace-delimited words represents one sequence.
        if ids and isinstance(ids[0], list):
            if len(ids) != 1:
                raise RuntimeError(
                    "Unexpected batched tokenizer output for pre-tokenised words"
                )
            ids = ids[0]
        total_wordpieces += len(ids)
        combined = pending + [int(token_id) for token_id in ids]
        cursor = 0
        while len(combined) - cursor >= payload_capacity:
            payload = combined[cursor:cursor + payload_capacity]
            _append_sequence(
                input_store, attention_store, special_store,
                payload, tokenizer, max_length,
            )
            cursor += payload_capacity
        pending = combined[cursor:]

    text = document["path"].read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        for word in line.split():
            word_batch.append(word)
            if len(word_batch) >= words_per_batch:
                consume_words(word_batch)
                word_batch = []
    if word_batch:
        consume_words(word_batch)

    # Retain the final partial block. It is padded by the model collator;
    # it is not joined to the next document.
    if pending:
        _append_sequence(
            input_store, attention_store, special_store,
            pending, tokenizer, max_length,
        )

    end_sequence = len(input_store) // max_length
    if end_sequence <= start_sequence:
        raise RuntimeError(f"No token sequences produced for {document['doc_id']}")

    return {
        "doc_id": document["doc_id"],
        "relative_path": document["relative_path"],
        "word_count": document["word_count"],
        "wordpiece_count": total_wordpieces,
        "sequence_start": start_sequence,
        "sequence_end": end_sequence,
        "sequence_count": end_sequence - start_sequence,
    }


def prepare_token_cache(
    documents: list[dict[str, Any]],
    tokenizer,
    max_length: int,
    cache_dir: Path,
    manifest_sha256: str,
    split_name: str,
    words_per_batch: int = 8192,
) -> dict[str, Any]:
    """Create or load a tokenizer-specific, fixed-width token cache."""
    tokenizer_hash = tokenizer_fingerprint(tokenizer)
    corpus_hash = sha256_json([
        (doc["doc_id"], doc["relative_path"], doc["sha256"])
        for doc in documents
    ])
    cache_key = sha256_json({
        "format": CACHE_FORMAT_VERSION,
        "tokenizer": tokenizer_hash,
        "max_length": max_length,
        "manifest": manifest_sha256,
        "corpus": corpus_hash,
        "split": split_name,
    })
    final_dir = cache_dir / cache_key
    metadata_path = final_dir / "cache_metadata.json"

    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("cache_key") == cache_key:
            required = [
                final_dir / "input_ids.npy",
                final_dir / "attention_mask.npy",
                final_dir / "special_tokens_mask.npy",
            ]
            if all(path.is_file() for path in required):
                print(f"Using existing {split_name} token cache: {final_dir}")
                return metadata

    cache_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = cache_dir / f"{cache_key}.building"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    input_store = array.array("i")
    attention_store = array.array("B")
    special_store = array.array("B")
    document_rows: list[dict[str, Any]] = []

    print(f"Tokenising {len(documents)} {split_name} documents...")
    for index, document in enumerate(documents, start=1):
        row = tokenise_document(
            document=document,
            tokenizer=tokenizer,
            max_length=max_length,
            words_per_batch=words_per_batch,
            input_store=input_store,
            attention_store=attention_store,
            special_store=special_store,
        )
        document_rows.append(row)
        if index % 20 == 0 or index == len(documents):
            print(
                f"  {split_name}: {index}/{len(documents)} documents; "
                f"{row['sequence_end']:,} cumulative sequences"
            )

    if input_store.itemsize != 4:
        raise RuntimeError("Expected a 4-byte signed integer array for token IDs")
    total_sequences = len(input_store) // max_length
    expected_values = total_sequences * max_length
    if not (
        len(input_store) == expected_values
        and len(attention_store) == expected_values
        and len(special_store) == expected_values
    ):
        raise RuntimeError("Token cache arrays have inconsistent lengths")

    np.save(
        temp_dir / "input_ids.npy",
        np.frombuffer(input_store, dtype=np.int32).reshape(total_sequences, max_length),
    )
    np.save(
        temp_dir / "attention_mask.npy",
        np.frombuffer(attention_store, dtype=np.uint8).reshape(total_sequences, max_length),
    )
    np.save(
        temp_dir / "special_tokens_mask.npy",
        np.frombuffer(special_store, dtype=np.uint8).reshape(total_sequences, max_length),
    )

    metadata = {
        "cache_format": CACHE_FORMAT_VERSION,
        "cache_key": cache_key,
        "split": split_name,
        "created_at": utc_now(),
        "tokenizer_fingerprint": tokenizer_hash,
        "manifest_sha256": manifest_sha256,
        "corpus_fingerprint": corpus_hash,
        "max_length": max_length,
        "documents": document_rows,
        "document_count": len(document_rows),
        "sequence_count": total_sequences,
        "word_count": sum(row["word_count"] for row in document_rows),
        "wordpiece_count": sum(row["wordpiece_count"] for row in document_rows),
    }
    (temp_dir / "cache_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if final_dir.exists():
        shutil.rmtree(final_dir)
    temp_dir.replace(final_dir)
    print(
        f"Cached {total_sequences:,} {split_name} sequences "
        f"({metadata['wordpiece_count']:,} WordPieces)"
    )
    return metadata


def load_cache_arrays(cache_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.load(cache_dir / "input_ids.npy", mmap_mode="r"),
        np.load(cache_dir / "attention_mask.npy", mmap_mode="r"),
        np.load(cache_dir / "special_tokens_mask.npy", mmap_mode="r"),
    )


def make_batches(
    documents: list[dict[str, Any]],
    batch_size: int,
    shuffle_documents: bool,
    seed: int,
    epoch_index: int,
    batch_order: str = "document",
) -> Iterator[tuple[int, list[int]]]:
    """Yield (batch_index, sequence_indices).

    batch_order="document" (default, original behaviour): shuffle document
    order each epoch; a document's blocks stay consecutive, so a batch is
    mostly adjacent blocks of one text.
    batch_order="sequence": shuffle individual blocks across all documents each
    epoch. Blocks still never contain tokens from two documents.
    Both are deterministic functions of (seed, epoch_index).
    """
    if batch_order not in ("document", "sequence"):
        raise ValueError(f"Unknown batch_order: {batch_order}")

    if batch_order == "sequence":
        indices = [
            index
            for document in documents
            for index in range(
                int(document["sequence_start"]), int(document["sequence_end"])
            )
        ]
        if shuffle_documents:
            random.Random(seed + epoch_index).shuffle(indices)
        for batch_index, offset in enumerate(range(0, len(indices), batch_size)):
            yield batch_index, indices[offset:offset + batch_size]
        return

    ordered = list(documents)
    if shuffle_documents:
        random.Random(seed + epoch_index).shuffle(ordered)

    batch: list[int] = []
    batch_index = 0
    for document in ordered:
        for sequence_index in range(
            int(document["sequence_start"]), int(document["sequence_end"])
        ):
            batch.append(sequence_index)
            if len(batch) == batch_size:
                yield batch_index, batch
                batch_index += 1
                batch = []
    if batch:
        yield batch_index, batch


def collate_batch(
    indices: list[int],
    input_ids: np.ndarray,
    attention_mask: np.ndarray,
    special_mask: np.ndarray,
    device: torch.device,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    index_array = np.asarray(indices, dtype=np.int64)
    ids = torch.tensor(np.asarray(input_ids[index_array]).copy(), dtype=torch.long)
    attention = torch.tensor(
        np.asarray(attention_mask[index_array]).copy(), dtype=torch.long
    )
    special = torch.tensor(
        np.asarray(special_mask[index_array]).copy(), dtype=torch.bool
    )
    return ids.to(device), attention.to(device), special.to(device)


def make_masked_inputs(
    input_ids: torch.Tensor,
    attention_mask: torch.Tensor,
    special_mask: torch.Tensor,
    tokenizer,
    probability: float,
    seed: int,
) -> tuple[torch.Tensor, torch.Tensor, int]:
    generator = torch.Generator(device="cpu")
    generator.manual_seed(seed % (2**63 - 1))

    eligible = attention_mask.bool() & ~special_mask
    selected = torch.rand(input_ids.shape, generator=generator) < probability
    selected = selected.to(input_ids.device) & eligible

    # Ensure a batch never produces an all-ignored MLM target by chance.
    if not selected.any():
        candidates = torch.nonzero(eligible, as_tuple=False)
        if candidates.numel() == 0:
            raise RuntimeError("Batch contains no maskable tokens")
        choice = int(torch.randint(len(candidates), (1,), generator=generator).item())
        row, column = candidates[choice].tolist()
        selected[row, column] = True

    labels = input_ids.clone()
    labels[~selected] = -100
    masked = input_ids.clone()

    replace_draw = torch.rand(input_ids.shape, generator=generator).to(input_ids.device)
    mask_positions = selected & (replace_draw < 0.8)
    random_positions = selected & (replace_draw >= 0.8) & (replace_draw < 0.9)

    masked[mask_positions] = int(tokenizer.mask_token_id)
    random_count = int(random_positions.sum().item())
    if random_count:
        random_ids = torch.randint(
            low=0,
            high=len(tokenizer),
            size=(random_count,),
            generator=generator,
            dtype=torch.long,
        ).to(input_ids.device)
        masked[random_positions] = random_ids

    return masked, labels, int(selected.sum().item())


def autocast_context(device: torch.device, precision: str):
    if device.type != "cuda" or precision == "no":
        return nullcontext()
    if precision == "fp16":
        return torch.autocast(device_type="cuda", dtype=torch.float16)
    if precision == "bf16":
        return torch.autocast(device_type="cuda", dtype=torch.bfloat16)
    raise ValueError(f"Unsupported precision: {precision}")


def make_optimizer(model, learning_rate: float, weight_decay: float):
    decay_parameters = []
    no_decay_parameters = []
    for name, parameter in model.named_parameters():
        if not parameter.requires_grad:
            continue
        if name.endswith("bias") or "LayerNorm.weight" in name or "layer_norm.weight" in name:
            no_decay_parameters.append(parameter)
        else:
            decay_parameters.append(parameter)
    return torch.optim.AdamW(
        [
            {"params": decay_parameters, "weight_decay": weight_decay},
            {"params": no_decay_parameters, "weight_decay": 0.0},
        ],
        lr=learning_rate,
        betas=(0.9, 0.999),
        eps=1e-8,
    )


def make_scheduler(optimizer, total_steps: int, warmup_ratio: float):
    warmup_steps = int(round(total_steps * warmup_ratio))

    def scale(step: int) -> float:
        if warmup_steps and step < warmup_steps:
            return float(step + 1) / float(max(1, warmup_steps))
        remaining = max(0, total_steps - step)
        decay_steps = max(1, total_steps - warmup_steps)
        return float(remaining) / float(decay_steps)

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, scale)
    return scheduler, warmup_steps


def save_json_atomic(path: Path, value: Any) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(value, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temp.replace(path)


def rng_state() -> dict[str, Any]:
    state: dict[str, Any] = {
        "python": random.getstate(),
        "numpy": np.random.get_state(),
        "torch": torch.get_rng_state(),
    }
    if torch.cuda.is_available():
        state["cuda"] = torch.cuda.get_rng_state_all()
    return state


def restore_rng_state(state: dict[str, Any]) -> None:
    random.setstate(state["python"])
    np.random.set_state(state["numpy"])
    torch.set_rng_state(state["torch"])
    if "cuda" in state and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["cuda"])


def save_checkpoint(
    output_dir: Path,
    name: str,
    model,
    tokenizer,
    optimizer,
    scheduler,
    scaler,
    state: dict[str, Any],
) -> Path:
    checkpoints_dir = output_dir / "checkpoints"
    checkpoints_dir.mkdir(parents=True, exist_ok=True)
    destination = checkpoints_dir / name
    temp_dir = checkpoints_dir / f"{name}.building"
    if destination.exists():
        # A same-named directory can survive a crash between publishing it and
        # updating latest_checkpoint.json. Replace it only if nothing points at
        # it; never replace the checkpoint the run would resume from.
        pointer_path = output_dir / "latest_checkpoint.json"
        referenced = None
        if pointer_path.is_file():
            try:
                referenced = json.loads(
                    pointer_path.read_text(encoding="utf-8")
                ).get("checkpoint")
            except (OSError, ValueError):
                referenced = None
        if referenced == f"checkpoints/{name}":
            raise FileExistsError(
                f"Refusing to overwrite the current resume checkpoint: {destination}"
            )
        print(f"Replacing stale unreferenced checkpoint: {destination}")
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    model.save_pretrained(temp_dir / "model", safe_serialization=True)
    tokenizer.save_pretrained(temp_dir / "model")
    torch.save(
        {
            "optimizer": optimizer.state_dict(),
            "scheduler": scheduler.state_dict(),
            "scaler": scaler.state_dict() if scaler is not None else None,
            "rng": rng_state(),
        },
        temp_dir / "training_state.pt",
    )
    (temp_dir / "state.json").write_text(
        json.dumps(state, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if destination.exists():
        shutil.rmtree(destination)
    temp_dir.replace(destination)
    save_json_atomic(output_dir / "latest_checkpoint.json", {
        "checkpoint": str(destination.relative_to(output_dir)).replace(os.sep, "/"),
        "saved_at": utc_now(),
        "global_step": state["global_step"],
        "epoch_index": state["epoch_index"],
        "next_batch_index": state["next_batch_index"],
    })
    # Keep every epoch checkpoint, but only the newest periodic step
    # checkpoint. This bounds storage while retaining a recent recovery point.
    if name.startswith("step-"):
        for old_step in checkpoints_dir.glob("step-*"):
            if old_step != destination and old_step.is_dir():
                shutil.rmtree(old_step)
    return destination


def load_resume_checkpoint(
    resume_from: str,
    output_dir: Path,
) -> Path:
    if resume_from == "latest":
        pointer = output_dir / "latest_checkpoint.json"
        if not pointer.is_file():
            raise FileNotFoundError(f"No latest checkpoint pointer: {pointer}")
        relative = json.loads(pointer.read_text(encoding="utf-8"))["checkpoint"]
        checkpoint = (output_dir / relative).resolve(strict=True)
    else:
        checkpoint = Path(resume_from).resolve(strict=True)
    if not (checkpoint / "model").is_dir():
        raise FileNotFoundError(f"Checkpoint model directory missing: {checkpoint}")
    if not (checkpoint / "training_state.pt").is_file():
        raise FileNotFoundError(f"Checkpoint training state missing: {checkpoint}")
    return checkpoint


def upsert_metric(path: Path, metric: dict[str, Any]) -> None:
    """Write one metric row per epoch, tolerating interruption around saves."""
    rows: list[dict[str, Any]] = []
    if path.exists():
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    replaced = False
    for index, row in enumerate(rows):
        if int(row.get("epoch", -1)) == int(metric["epoch"]):
            rows[index] = metric
            replaced = True
            break
    if not replaced:
        rows.append(metric)
    rows.sort(key=lambda row: int(row["epoch"]))
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    temp.replace(path)


def train(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not args.resume_from and (output_dir / "run_config.json").exists():
        raise FileExistsError(
            f"Run already exists at {output_dir}; use --resume-from latest "
            "or choose a new output directory."
        )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cpu" and args.precision != "no":
        print("Precision option ignored on CPU; using full precision.")
    if (
        device.type == "cuda"
        and args.precision == "bf16"
        and not torch.cuda.is_bf16_supported()
    ):
        raise RuntimeError("BF16 was requested but this CUDA device does not support it")

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    train_manifest = args.train_manifest.resolve(strict=True)
    validation_manifest = args.validation_manifest.resolve(strict=True)
    corpus_dir = args.corpus_dir.resolve(strict=True)
    initial_model_dir = args.model_dir.resolve(strict=True)
    if not initial_model_dir.is_dir():
        raise NotADirectoryError(initial_model_dir)

    train_records = resolve_manifest_documents(train_manifest, corpus_dir)
    validation_records = resolve_manifest_documents(validation_manifest, corpus_dir)
    train_ids = {row["doc_id"] for row in train_records}
    validation_ids = {row["doc_id"] for row in validation_records}
    overlap = train_ids & validation_ids
    if overlap:
        raise ValueError(f"Training/validation document overlap: {sorted(overlap)[:10]}")

    train_manifest_hash = sha256_file(train_manifest)
    validation_manifest_hash = sha256_file(validation_manifest)
    input_hashes_payload = {
        "training_manifest_sha256": train_manifest_hash,
        "validation_manifest_sha256": validation_manifest_hash,
        "training_text_sha256": {
            row["doc_id"]: row["sha256"] for row in train_records
        },
        "validation_text_sha256": {
            row["doc_id"]: row["sha256"] for row in validation_records
        },
    }
    training_corpus_fingerprint = sha256_json([
        (row["doc_id"], row["relative_path"], row["sha256"])
        for row in train_records
    ])
    validation_corpus_fingerprint = sha256_json([
        (row["doc_id"], row["relative_path"], row["sha256"])
        for row in validation_records
    ])
    model_file_hashes = sha256_directory(initial_model_dir)
    model_fingerprint = sha256_json(model_file_hashes)

    resume_checkpoint = None
    if args.resume_from:
        resume_checkpoint = load_resume_checkpoint(args.resume_from, output_dir)
        model_load_dir = resume_checkpoint / "model"
    else:
        model_load_dir = initial_model_dir

    tokenizer = AutoTokenizer.from_pretrained(
        model_load_dir,
        local_files_only=True,
        use_fast=True,
    )
    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required")
    if tokenizer.mask_token_id is None or tokenizer.pad_token_id is None:
        raise RuntimeError("Tokenizer must define mask_token_id and pad_token_id")
    if args.max_length > int(getattr(tokenizer, "model_max_length", args.max_length)):
        raise ValueError(
            f"max_length {args.max_length} exceeds tokenizer model_max_length "
            f"{tokenizer.model_max_length}"
        )

    model = AutoModelForMaskedLM.from_pretrained(
        model_load_dir,
        local_files_only=True,
    )
    embedding_rows = int(model.get_input_embeddings().weight.shape[0])
    if embedding_rows != len(tokenizer):
        raise RuntimeError(
            f"Model/tokenizer vocabulary mismatch: model={embedding_rows}, "
            f"tokenizer={len(tokenizer)}"
        )
    if int(model.config.vocab_size) != len(tokenizer):
        raise RuntimeError(
            f"Model config vocab_size={model.config.vocab_size}, "
            f"tokenizer size={len(tokenizer)}"
        )
    max_positions = getattr(model.config, "max_position_embeddings", None)
    if max_positions is not None and args.max_length > int(max_positions):
        raise ValueError(
            f"max_length {args.max_length} exceeds the model's "
            f"max_position_embeddings ({max_positions})"
        )
    model.to(device)

    cache_root = output_dir / "tokenized_cache"
    train_cache_meta = prepare_token_cache(
        train_records, tokenizer, args.max_length,
        cache_root, train_manifest_hash, "training",
    )
    validation_cache_meta = prepare_token_cache(
        validation_records, tokenizer, args.max_length,
        cache_root, validation_manifest_hash, "validation",
    )
    train_cache_dir = cache_root / train_cache_meta["cache_key"]
    validation_cache_dir = cache_root / validation_cache_meta["cache_key"]
    train_arrays = load_cache_arrays(train_cache_dir)
    validation_arrays = load_cache_arrays(validation_cache_dir)

    # Attach the cached sequence ranges to the manifest-order document records.
    train_ranges = train_cache_meta["documents"]
    validation_ranges = validation_cache_meta["documents"]
    if [row["doc_id"] for row in train_ranges] != [row["doc_id"] for row in train_records]:
        raise RuntimeError("Training cache document order does not match manifest")
    if [row["doc_id"] for row in validation_ranges] != [row["doc_id"] for row in validation_records]:
        raise RuntimeError("Validation cache document order does not match manifest")

    for target, source in zip(train_records, train_ranges):
        target.update({
            "sequence_start": source["sequence_start"],
            "sequence_end": source["sequence_end"],
        })
    for target, source in zip(validation_records, validation_ranges):
        target.update({
            "sequence_start": source["sequence_start"],
            "sequence_end": source["sequence_end"],
        })

    total_train_batches = math.ceil(
        train_cache_meta["sequence_count"] / args.batch_size
    )
    steps_per_epoch = math.ceil(
        total_train_batches / args.gradient_accumulation_steps
    )
    total_optimizer_steps = steps_per_epoch * args.epochs

    config = {
        "trainer_version": TRAINER_VERSION,
        "created_at": utc_now(),
        "condition": args.condition,
        "initial_model_dir": str(initial_model_dir),
        "initial_model_fingerprint": model_fingerprint,
        "initial_model_files_sha256": model_file_hashes,
        "corpus_dir": str(corpus_dir),
        "training_manifest": str(train_manifest),
        "training_manifest_sha256": train_manifest_hash,
        "training_corpus_fingerprint": training_corpus_fingerprint,
        "validation_manifest": str(validation_manifest),
        "validation_manifest_sha256": validation_manifest_hash,
        "validation_corpus_fingerprint": validation_corpus_fingerprint,
        "training_documents": len(train_records),
        "validation_documents": len(validation_records),
        "training_words": sum(row["word_count"] for row in train_records),
        "validation_words": sum(row["word_count"] for row in validation_records),
        "training_sequences": train_cache_meta["sequence_count"],
        "validation_sequences": validation_cache_meta["sequence_count"],
        "training_wordpieces": train_cache_meta["wordpiece_count"],
        "validation_wordpieces": validation_cache_meta["wordpiece_count"],
        "tokenizer_fingerprint": tokenizer_fingerprint(tokenizer),
        "vocabulary_size": len(tokenizer),
        "max_length": args.max_length,
        "mlm_probability": args.mlm_probability,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "gradient_accumulation_steps": args.gradient_accumulation_steps,
        "effective_batch_sequences": args.batch_size * args.gradient_accumulation_steps,
        "learning_rate": args.learning_rate,
        "weight_decay": args.weight_decay,
        "warmup_ratio": args.warmup_ratio,
        "warmup_steps": int(round(total_optimizer_steps * args.warmup_ratio)),
        "estimated_optimizer_steps_per_epoch": steps_per_epoch,
        "estimated_total_optimizer_steps": total_optimizer_steps,
        "max_grad_norm": args.max_grad_norm,
        "precision": args.precision,
        "seed": args.seed,
        "shuffle_documents_each_epoch": True,
        "batch_order": args.batch_order,
        "trainer_revision": TRAINER_REVISION,
        "training_masking": "dynamic; deterministic from seed/epoch/batch index",
        "validation_masking": "fixed across epochs; deterministic from seed/batch index",
        "final_partial_document_blocks": "retained and padded; never joined across documents",
        "device": str(device),
        "packages": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": __import__("transformers").__version__,
            "numpy": np.__version__,
        },
    }
    # The fingerprint covers only what determines the training computation;
    # timestamps, package versions, device and file locations are excluded
    # (see FINGERPRINT_EXCLUDED) so an interrupted run can resume on a
    # different Colab image or mount point.
    config_fingerprint = config_fingerprint_of(config)
    config["config_fingerprint"] = config_fingerprint

    config_path = output_dir / "run_config.json"
    if resume_checkpoint is None:
        save_json_atomic(config_path, config)
        (output_dir / "metrics.jsonl").touch(exist_ok=True)
    else:
        if not config_path.is_file():
            raise FileNotFoundError(f"Cannot resume without {config_path}")
        existing_config = json.loads(config_path.read_text(encoding="utf-8"))
        differences = config_differences(existing_config, config)
        if differences:
            raise ValueError(
                "Run configuration differs from the saved configuration in: "
                + ", ".join(differences)
                + ". Resume requires the same model, manifests and training parameters."
            )
    save_json_atomic(output_dir / "input_hashes.json", input_hashes_payload)

    optimizer = make_optimizer(model, args.learning_rate, args.weight_decay)
    scheduler, warmup_steps = make_scheduler(
        optimizer, total_optimizer_steps, args.warmup_ratio
    )
    scaler = (
        torch.amp.GradScaler("cuda")
        if device.type == "cuda" and args.precision == "fp16"
        else None
    )

    state = {
        "epoch_index": 0,
        "next_batch_index": 0,
        "global_step": 0,
        "best_validation_loss": None,
        "epoch_training_loss_sum": 0.0,
        "epoch_masked_tokens": 0,
        "started_at": utc_now(),
    }

    if resume_checkpoint is not None:
        state = json.loads((resume_checkpoint / "state.json").read_text(encoding="utf-8"))
        saved = torch.load(
            resume_checkpoint / "training_state.pt",
            map_location="cpu",
            weights_only=False,
        )
        optimizer.load_state_dict(saved["optimizer"])
        scheduler.load_state_dict(saved["scheduler"])
        if scaler is not None and saved.get("scaler") is not None:
            scaler.load_state_dict(saved["scaler"])
        restore_rng_state(saved["rng"])
        # Repair the small crash window between checkpoint publication and
        # metrics/best-pointer publication.
        if state.get("last_metric"):
            upsert_metric(output_dir / "metrics.jsonl", state["last_metric"])
        if state.get("best_checkpoint_name"):
            save_json_atomic(output_dir / "best_checkpoint.json", {
                "checkpoint": state["best_checkpoint_name"],
                "epoch": state.get("best_validation_epoch"),
                "validation_loss": state.get("best_validation_loss"),
            })
        print(
            f"Resuming at epoch {state['epoch_index'] + 1}, "
            f"batch {state['next_batch_index']}, global step {state['global_step']}"
        )

    print(f"Device: {device}; precision: {args.precision}")
    print(
        f"Training: {train_cache_meta['sequence_count']:,} sequences, "
        f"{len(train_records)} documents; validation: "
        f"{validation_cache_meta['sequence_count']:,} sequences, "
        f"{len(validation_records)} documents"
    )
    print(
        f"Estimated optimiser steps: {steps_per_epoch:,}/epoch, "
        f"{total_optimizer_steps:,} total"
    )

    for epoch_index in range(int(state["epoch_index"]), args.epochs):
        model.train()
        start_batch = int(state["next_batch_index"]) if epoch_index == int(state["epoch_index"]) else 0
        epoch_start_time = time.time()
        epoch_start_global_step = int(state["global_step"])
        batch_iterator = make_batches(
            train_records,
            args.batch_size,
            shuffle_documents=True,
            seed=args.seed,
            epoch_index=epoch_index,
            batch_order=args.batch_order,
        )
        pending_group: list[tuple[int, list[int]]] = []
        epoch_batch_count = 0

        def run_optimizer_group(group: list[tuple[int, list[int]]]) -> tuple[int, float, int, bool]:
            nonlocal state
            prepared = []
            group_masked_total = 0
            for batch_index, sequence_indices in group:
                ids, attention, special = collate_batch(
                    sequence_indices, *train_arrays, device
                )
                mask_seed = args.seed + 10_000_019 * (epoch_index + 1) + batch_index
                masked_ids, labels, masked_count = make_masked_inputs(
                    ids, attention, special, tokenizer,
                    args.mlm_probability, mask_seed,
                )
                prepared.append((masked_ids, labels, attention, masked_count))
                group_masked_total += masked_count
            if group_masked_total == 0:
                raise RuntimeError("No MLM targets in optimiser group")

            optimizer.zero_grad(set_to_none=True)
            weighted_loss_sum = 0.0
            for masked_ids, labels, attention, masked_count in prepared:
                with autocast_context(device, args.precision):
                    outputs = model(
                        input_ids=masked_ids,
                        attention_mask=attention,
                        labels=labels,
                    )
                    loss = outputs.loss
                if not torch.isfinite(loss):
                    raise RuntimeError(
                        f"Non-finite training loss at epoch {epoch_index + 1}, "
                        f"batch {group[0][0]}"
                    )
                weighted_loss = loss * (masked_count / group_masked_total)
                if scaler is not None:
                    scaler.scale(weighted_loss).backward()
                else:
                    weighted_loss.backward()
                weighted_loss_sum += float(loss.detach().float().item()) * masked_count

            if scaler is not None:
                scaler.unscale_(optimizer)
            clip_grad_norm_(model.parameters(), args.max_grad_norm)
            optimizer_updated = True
            if scaler is not None:
                previous_scale = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                optimizer_updated = scaler.get_scale() >= previous_scale
            else:
                optimizer.step()
            if optimizer_updated:
                scheduler.step()
                state["global_step"] = int(state["global_step"]) + 1
            state["epoch_training_loss_sum"] = float(state["epoch_training_loss_sum"]) + weighted_loss_sum
            state["epoch_masked_tokens"] = int(state["epoch_masked_tokens"]) + group_masked_total
            next_batch = group[-1][0] + 1
            state["epoch_index"] = epoch_index
            state["next_batch_index"] = next_batch
            return next_batch, weighted_loss_sum, group_masked_total, optimizer_updated

        for batch_index, sequence_indices in batch_iterator:
            epoch_batch_count += 1
            if batch_index < start_batch:
                continue
            pending_group.append((batch_index, sequence_indices))
            if len(pending_group) == args.gradient_accumulation_steps:
                next_batch, _, _, optimizer_updated = run_optimizer_group(pending_group)
                pending_group = []
                if (
                    optimizer_updated
                    and args.checkpoint_every_steps > 0
                    and int(state["global_step"]) % args.checkpoint_every_steps == 0
                ):
                    checkpoint_state = dict(state)
                    checkpoint_state["saved_at"] = utc_now()
                    path = save_checkpoint(
                        output_dir,
                        f"step-{int(state['global_step']):09d}",
                        model, tokenizer, optimizer, scheduler, scaler,
                        checkpoint_state,
                    )
                    print(f"Saved resumable checkpoint: {path}")

        if pending_group:
            run_optimizer_group(pending_group)

        # A resume checkpoint may have been taken after the last batch but
        # before validation; this path still performs validation and closes the epoch.
        train_masked = int(state["epoch_masked_tokens"])
        train_loss = (
            float(state["epoch_training_loss_sum"]) / train_masked
            if train_masked else None
        )
        validation_loss, validation_masked = evaluate(
            model=model,
            tokenizer=tokenizer,
            arrays=validation_arrays,
            documents=validation_records,
            device=device,
            precision=args.precision,
            mlm_probability=args.mlm_probability,
            seed=args.seed + 900_000_001,
            batch_size=args.batch_size,
        )
        if not math.isfinite(validation_loss):
            raise RuntimeError(f"Non-finite validation loss after epoch {epoch_index + 1}")

        improved = (
            state["best_validation_loss"] is None
            or validation_loss < float(state["best_validation_loss"])
        )
        if improved:
            state["best_validation_loss"] = validation_loss
            state["best_validation_epoch"] = epoch_index + 1
            state["best_checkpoint_name"] = f"checkpoints/epoch-{epoch_index + 1:04d}"

        metric = {
            "timestamp": utc_now(),
            "epoch": epoch_index + 1,
            "training_loss": train_loss,
            "training_masked_tokens": train_masked,
            "validation_loss": validation_loss,
            "validation_masked_tokens": validation_masked,
            "validation_is_fixed_masking": True,
            "global_step": state["global_step"],
            "learning_rate": scheduler.get_last_lr()[0],
            "epoch_seconds": round(time.time() - epoch_start_time, 2),
            "training_sequences": train_cache_meta["sequence_count"],
            "validation_sequences": validation_cache_meta["sequence_count"],
            "optimizer_steps_this_epoch": int(state["global_step"]) - epoch_start_global_step,
            "estimated_optimizer_steps_this_epoch": steps_per_epoch,
            "best_validation_so_far": state["best_validation_loss"],
        }
        state["last_metric"] = metric
        state["epoch_index"] = epoch_index + 1
        state["next_batch_index"] = 0
        state["epoch_training_loss_sum"] = 0.0
        state["epoch_masked_tokens"] = 0
        state["last_completed_epoch"] = epoch_index + 1
        state["last_validation_loss"] = validation_loss
        state["saved_at"] = utc_now()
        epoch_checkpoint = save_checkpoint(
            output_dir,
            f"epoch-{epoch_index + 1:04d}",
            model, tokenizer, optimizer, scheduler, scaler,
            dict(state),
        )
        upsert_metric(output_dir / "metrics.jsonl", metric)
        if improved:
            save_json_atomic(output_dir / "best_checkpoint.json", {
                "checkpoint": str(epoch_checkpoint.relative_to(output_dir)).replace(os.sep, "/"),
                "epoch": epoch_index + 1,
                "validation_loss": validation_loss,
            })

        train_loss_text = f"{train_loss:.6f}" if train_loss is not None else "n/a"
        print(
            f"Epoch {epoch_index + 1}/{args.epochs}: "
            f"train loss={train_loss_text}; validation loss={validation_loss:.6f}; "
            f"masked train/validation={train_masked:,}/{validation_masked:,}; "
            f"elapsed={metric['epoch_seconds']:.1f}s"
        )

    best_pointer = json.loads(
        (output_dir / "best_checkpoint.json").read_text(encoding="utf-8")
    )
    best_model_dir = output_dir / best_pointer["checkpoint"] / "model"
    final_summary = {
        "completed_at": utc_now(),
        "condition": args.condition,
        "best_model_dir": str(best_model_dir),
        "best_checkpoint": best_pointer["checkpoint"],
        "global_step": state["global_step"],
        "epochs_completed": state["epoch_index"],
        "best_validation_loss": state["best_validation_loss"],
        "training_sequences": train_cache_meta["sequence_count"],
        "validation_sequences": validation_cache_meta["sequence_count"],
        "training_wordpieces": train_cache_meta["wordpiece_count"],
        "validation_wordpieces": validation_cache_meta["wordpiece_count"],
        "training_documents": len(train_records),
        "validation_documents": len(validation_records),
    }
    save_json_atomic(output_dir / "run_summary.json", final_summary)
    return final_summary


def evaluate(
    model,
    tokenizer,
    arrays: tuple[np.ndarray, np.ndarray, np.ndarray],
    documents: list[dict[str, Any]],
    device: torch.device,
    precision: str,
    mlm_probability: float,
    seed: int,
    batch_size: int,
) -> tuple[float, int]:
    model.eval()
    loss_sum = 0.0
    masked_total = 0
    batch_index = 0
    with torch.no_grad():
        for _, sequence_indices in make_batches(
            documents,
            batch_size,
            shuffle_documents=False,
            seed=seed,
            epoch_index=0,
        ):
            ids, attention, special = collate_batch(
                sequence_indices, *arrays, device
            )
            masked_ids, labels, masked_count = make_masked_inputs(
                ids, attention, special, tokenizer,
                mlm_probability, seed + batch_index,
            )
            batch_index += 1
            with autocast_context(device, precision):
                outputs = model(
                    input_ids=masked_ids,
                    attention_mask=attention,
                    labels=labels,
                )
            loss_sum += float(outputs.loss.float().item()) * masked_count
            masked_total += masked_count
    if masked_total == 0:
        raise RuntimeError("Validation produced no masked tokens")
    return loss_sum / masked_total, masked_total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Continue MacBERTh masked-language-model pre-training."
    )
    parser.add_argument("--condition", choices=["control", "A", "C"], required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--corpus-dir", type=Path, required=True)
    parser.add_argument("--train-manifest", type=Path, required=True)
    parser.add_argument("--validation-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--gradient-accumulation-steps", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--warmup-ratio", type=float, default=0.06)
    parser.add_argument("--mlm-probability", type=float, default=0.15)
    parser.add_argument("--max-grad-norm", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--checkpoint-every-steps", type=int, default=500)
    parser.add_argument(
        "--batch-order", choices=["document", "sequence"], default="document",
        help="'document' (default, original behaviour) keeps each document's "
             "blocks consecutive; 'sequence' shuffles blocks across documents.",
    )
    parser.add_argument("--precision", choices=["no", "fp16", "bf16"], default="fp16")
    parser.add_argument("--resume-from", default=None, help="Checkpoint path or 'latest'.")
    args = parser.parse_args()

    if args.epochs < 1 or args.max_length < 4:
        parser.error("--epochs must be >=1 and --max-length must be >=4")
    if args.batch_size < 1 or args.gradient_accumulation_steps < 1:
        parser.error("Batch size and gradient accumulation must be >=1")
    if not 0.0 < args.mlm_probability < 1.0:
        parser.error("--mlm-probability must be between 0 and 1")
    if args.learning_rate <= 0 or args.weight_decay < 0:
        parser.error("Invalid optimiser parameters")
    if not 0.0 <= args.warmup_ratio < 1.0:
        parser.error("--warmup-ratio must be in [0,1)")
    if args.max_grad_norm <= 0:
        parser.error("--max-grad-norm must be positive")
    if args.checkpoint_every_steps < 0:
        parser.error("--checkpoint-every-steps cannot be negative")
    return args


def main() -> None:
    args = parse_args()
    result = train(args)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
