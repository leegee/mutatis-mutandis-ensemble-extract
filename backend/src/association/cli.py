"""
association/cli.py

Run from backend/src. Steps 1-4 are one-off setup (re-run `init` after upgrading:
it migrates existing tables). Do NOT type the "(optional: ...)" notes.

    1. python -m association.cli init
    2. python -m association.cli import-sets --module mutatis_mutandis.lib.corpus_albinism --attr CONCEPT_SETS
    3. python -m association.cli add-set --name HAIR --members hair haire hayre hayr
    4. python -m association.cli baseline --name eng5 --base-bin 5
         (optional: --corpora eebo,ecco   --min-year 1600 --max-year 1650   --replace)

    python -m association.cli sets
    python -m association.cli run --sets WHITE HAIR --window 10 --bin 25 --baseline eng5
         (optional: --dedupe   --label NAME   --min-count 5 --min-docs 3)
    python -m association.cli show --run <run_id>                    # lists the bins
    python -m association.cli show --run <run_id> --bin 1650 --top 30
         (optional: --examples 3 (0 = none)   --width 420   --sort g2   --max-q 1)
    python -m association.cli contexts --run <run_id> --bin 1650 --word canst --limit 15

Passages: «word» marks the associate, [form] marks a concept-set member. "xN" means
N near-duplicate contexts were folded into that one (only with --dedupe).
"""

from __future__ import annotations

import argparse
import importlib
import sys

from association.baseline import DEFAULT_BASE_BIN, build_baseline
from association.concept_sets import (
    ConceptSet, from_canonical_rule, list_concept_sets, load_concept_set, save_concept_set,
)
from association.dedupe import DedupeOptions
from association.examples import clip, fetch_examples
from association.run import run_association
from association.schema import init_schema
from mutatis_mutandis.lib.corpus_db import get_connection

SORTS = {"q": "q_value ASC, g2 DESC", "g2": "g2 DESC", "ppmi": "ppmi DESC", "count": "count DESC"}


def _window(s: str):
    return "doc" if s == "doc" else int(s)


def _set_ref(s: str):
    name, _, ver = s.partition(":")
    return name, (int(ver) if ver else None)


def _print_example(ex: dict, width: int) -> None:
    mult = f" x{ex['dup_n']}" if ex["dup_n"] and ex["dup_n"] > 1 else ""
    print(f"      {ex['year'] or '?'} {ex['author']}, {ex['title'][:60]} ({ex['doc_id']}){mult}")
    print(f"      {clip(ex['text'], width)}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")

    p = sub.add_parser("import-sets")
    p.add_argument("--module", required=True)
    p.add_argument("--attr", default="CONCEPT_SETS")
    p.add_argument("--only", help="comma-separated names")

    p = sub.add_parser("add-set", help="define or update a concept set by hand")
    p.add_argument("--name", required=True)
    p.add_argument("--members", nargs="+", required=True)
    p.add_argument("--reject", nargs="*", default=[], help="forms that must never be members")
    p.add_argument("--seed", nargs="*", default=[], help="seed terms, recorded for provenance")

    sub.add_parser("sets", help="list saved concept sets")

    p = sub.add_parser("baseline")
    p.add_argument("--name", required=True)
    p.add_argument("--base-bin", type=int, default=DEFAULT_BASE_BIN)
    p.add_argument("--corpora", help="comma-separated; default all")
    p.add_argument("--min-year", type=int)
    p.add_argument("--max-year", type=int)
    p.add_argument("--all-languages", action="store_true")
    p.add_argument("--replace", action="store_true")

    p = sub.add_parser("run")
    p.add_argument("--sets", nargs="+", required=True, help="NAME or NAME:VERSION")
    p.add_argument("--window", default="10", help="integer N (+/-N tokens) or 'doc'")
    p.add_argument("--bin", type=int, default=25, help="bin width in years; 0 = single bin")
    p.add_argument("--baseline", required=True)
    p.add_argument("--min-count", type=int, default=5)
    p.add_argument("--min-docs", type=int, default=3)
    p.add_argument("--no-contexts", action="store_true", help="do not store spans (disables passages)")
    p.add_argument("--label")
    p.add_argument("--dedupe", action="store_true",
                   help="count near-duplicate contexts (repeated quotation) once")
    p.add_argument("--dedupe-min-shared", type=int, default=3,
                   help="shared word-pair shingles needed to call two contexts duplicates")
    p.add_argument("--dedupe-min-overlap", type=float, default=0.5,
                   help="fraction of the smaller context's shingles that must be shared")

    p = sub.add_parser("show")
    p.add_argument("--run", required=True)
    p.add_argument("--bin", type=int, help="bin_start; omit to list the run's bins")
    p.add_argument("--top", type=int, default=30)
    p.add_argument("--sort", choices=SORTS, default="q")
    p.add_argument("--max-q", type=float, default=0.05)
    p.add_argument("--examples", type=int, default=1, help="passages shown per word (0 = none)")
    p.add_argument("--width", type=int, default=420, help="max characters per passage")

    p = sub.add_parser("contexts", help="show passages containing one word")
    p.add_argument("--run", required=True)
    p.add_argument("--bin", type=int, help="bin_start (omit for a single-bin run)")
    p.add_argument("--word", required=True)
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--width", type=int, default=600)

    args = ap.parse_args()
    conn = get_connection(application_name="association")
    try:
        if args.cmd == "init":
            init_schema(conn)
            print("schema ready")

        elif args.cmd == "import-sets":
            rules = getattr(importlib.import_module(args.module), args.attr)
            only = set(args.only.split(",")) if args.only else None
            for name, rule in rules.items():
                if only and name not in only:
                    continue
                cs = save_concept_set(conn, from_canonical_rule(name, rule))
                print(f"{cs.name} v{cs.version}: {len(cs.members)} members")

        elif args.cmd == "add-set":
            cs = save_concept_set(conn, ConceptSet(
                name=args.name, members=frozenset(args.members),
                rejected=frozenset(args.reject), seed_terms=tuple(args.seed),
                model={"source": "cli"},
            ))
            print(f"{cs.name} v{cs.version}: {len(cs.members)} members")

        elif args.cmd == "sets":
            for name, version, n, created in list_concept_sets(conn):
                print(f"{name:<20} v{version:<3} {n:>4} members   {created:%Y-%m-%d %H:%M}")

        elif args.cmd == "baseline":
            scope = {
                "corpora": args.corpora.split(",") if args.corpora else None,
                "english_only": not args.all_languages,
                "min_year": args.min_year, "max_year": args.max_year,
            }
            build_baseline(conn, args.name, scope, args.base_bin, args.replace)

        elif args.cmd == "run":
            sets = [load_concept_set(conn, *_set_ref(s)) for s in args.sets]
            dedupe = DedupeOptions(min_shared=args.dedupe_min_shared,
                                   min_overlap=args.dedupe_min_overlap) if args.dedupe else None
            run_id = run_association(
                conn, sets, window=_window(args.window), bin_years=args.bin or None,
                baseline_name=args.baseline, min_count=args.min_count,
                min_docs=args.min_docs, keep_contexts=not args.no_contexts,
                label=args.label, dedupe=dedupe,
            )
            print(f"run_id: {run_id}" if run_id else "no contexts found")

        elif args.cmd == "show":
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT bin_start, n_contexts, n_spans_raw, n_docs, context_tokens, "
                    "baseline_tokens, n_tested, n_untestable, n_inconsistent FROM assoc_run_bin "
                    "WHERE run_id = %s ORDER BY bin_start NULLS FIRST", (args.run,))
                bins = cur.fetchall()
                if not bins:
                    raise SystemExit(f"No results for run {args.run!r}")
                if args.bin is None and any(b[0] is not None for b in bins):
                    print(f"{'bin':>6}{'spans':>8}{'raw':>8}{'docs':>7}{'ctx_tok':>10}{'bin_tok':>13}"
                          f"{'tested':>8}{'untest':>8}{'incons':>8}")
                    for b in bins:
                        raw = b[2] if b[2] is not None else b[1]
                        print(f"{b[0]:>6}{b[1]:>8}{raw:>8}{b[3]:>7}{b[4]:>10}{b[5]:>13}"
                              f"{b[6]:>8}{b[7]:>8}{b[8]:>8}")
                    print("\nRe-run with --bin <bin> to see the associates for one bin.")
                    return
                cur.execute(
                    f"""
                    SELECT word, count, count_raw, n_docs, n_contexts, ppmi, g2, q_value
                    FROM assoc_result
                    WHERE run_id = %s AND bin_start IS NOT DISTINCT FROM %s
                      AND direction > 0 AND q_value <= %s
                    ORDER BY {SORTS[args.sort]} LIMIT %s
                    """,
                    (args.run, args.bin, args.max_q, args.top),
                )
                rows = cur.fetchall()

            examples = fetch_examples(conn, args.run, args.bin, [r[0] for r in rows], args.examples)
            if args.examples and not examples and rows:
                print("(no stored contexts for this run, so no passages; it was run with --no-contexts)")
            print(f"{'word':<22}{'count':>8}{'raw':>7}{'docs':>7}{'ctx':>7}{'ppmi':>8}{'G2':>10}{'q':>10}")
            for w, c, craw, d, x, pp, g, q in rows:
                print(f"{w:<22}{c:>8}{(craw if craw is not None else c):>7}{d:>7}{x:>7}"
                      f"{pp:>8.2f}{g:>10.1f}{q:>10.2g}")
                for ex in examples.get(w, []):
                    _print_example(ex, args.width)

        elif args.cmd == "contexts":
            found = fetch_examples(conn, args.run, args.bin, [args.word.lower()], args.limit)
            hits = found.get(args.word.lower(), [])
            if not hits:
                print("no passages (check --bin, the word, and that the run kept its contexts)")
            for ex in hits:
                _print_example(ex, args.width)
                print()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
