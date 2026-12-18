#!/usr/bin/env python
"""Free space by deleting optimiser state from superseded epoch checkpoints.

Each epoch-*/ checkpoint holds model/ (needed to use that epoch's weights) and
training_state.pt (optimiser/scheduler/RNG; only needed to RESUME). This script
removes training_state.pt from every epoch checkpoint except the one named by
latest_checkpoint.json, so the run stays resumable and every epoch's model
remains available. It never touches model/ or step-* checkpoints.

Dry run by default. Run it after a condition has finished.

  python prune_checkpoints.py /content/work/macberth-mlm/runs/control
  python prune_checkpoints.py RUN_DIR --apply
  python prune_checkpoints.py RUN_DIR --hub-repo leegee23/albinism-passages --condition control --apply
"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path


def latest_name(run_dir: Path) -> str | None:
    pointer = run_dir / "latest_checkpoint.json"
    if not pointer.is_file():
        return None
    return Path(json.loads(pointer.read_text(encoding="utf-8"))["checkpoint"]).name


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_dir", type=Path)
    p.add_argument("--apply", action="store_true", help="Actually delete (default: dry run).")
    p.add_argument("--hub-repo", help="Also remove the same files from this Hub dataset repo.")
    p.add_argument("--condition", help="Condition name (needed with --hub-repo).")
    args = p.parse_args()

    keep = latest_name(args.run_dir)
    if keep is None:
        print("No latest_checkpoint.json; refusing to prune a run with no resume pointer.")
        return 1
    print(f"Keeping resume state of: {keep}")

    victims = [
        d / "training_state.pt"
        for d in sorted((args.run_dir / "checkpoints").glob("epoch-*"))
        if d.is_dir() and d.name != keep and (d / "training_state.pt").is_file()
    ]
    total = sum(v.stat().st_size for v in victims)
    for v in victims:
        print(f"  {'DELETE' if args.apply else 'would delete'} {v}  ({v.stat().st_size / 1e6:,.0f} MB)")
        if args.apply:
            v.unlink()
    print(f"Local: {len(victims)} file(s), {total / 1e9:.2f} GB {'freed' if args.apply else 'reclaimable'}.")

    if args.hub_repo:
        if not args.condition:
            p.error("--condition is required with --hub-repo")
        from huggingface_hub import HfApi
        token = os.environ.get("HF_TOKEN")
        api = HfApi(token=token)
        base = f"macberth-mlm/runs/{args.condition}/checkpoints/"
        remote = [
            f for f in api.list_repo_files(args.hub_repo, repo_type="dataset")
            if f.startswith(base) and f.endswith("/training_state.pt")
            and "/epoch-" in f and f"/{keep}/" not in f
        ]
        for f in remote:
            print(f"  {'DELETE' if args.apply else 'would delete'} hub:{f}")
        if args.apply and remote:
            api.delete_files(args.hub_repo, delete_patterns=remote, repo_type="dataset",
                             commit_message=f"Prune superseded optimiser state ({args.condition})")
        print(f"Hub: {len(remote)} file(s) {'deleted' if args.apply else 'would be deleted'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
