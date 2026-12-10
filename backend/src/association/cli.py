"""
association/cli.py

Run from backend/src. Steps 1-4 are one-off setup. Do NOT type the "(optional: ...)" notes.

    1. python -m association.cli init
    2. python -m association.cli import-sets --module mutatis_mutandis.lib.corpus_albinism --attr CONCEPT_SETS
    3. python -m association.cli add-set --name HAIR --members hair haire hayre hayr
    4. python -m association.cli baseline --name eng5 --base-bin 5
         (optional: --corpora eebo,ecco   --min-year 1600 --max-year 1650   --replace)

    python -m association.cli sets
    python -m association.cli run --sets WHITE HAIR --window 10 --bin 25 --baseline eng5
    python -m association.cli show --run <run_id> --bin 1600 --top 30
"""

from __future__ import annotations

import argparse
import importlib

from association.baseline import DEFAULT_BASE_BIN, build_baseline
from association.concept_sets import (
    ConceptSet, from_canonical_rule, list_concept_sets, load_concept_set, save_concept_set,
)
from association.run import run_association
from association.schema import init_schema
from mutatis_mutandis.lib.corpus_db import get_connection

SORTS = {"q": "q_value ASC, g2 DESC", "g2": "g2 DESC", "ppmi": "ppmi DESC", "count": "count DESC"}


def _window(s: str):
    return "doc" if s == "doc" else int(s)


def _set_ref(s: str):
    name, _, ver = s.partition(":")
    return name, (int(ver) if ver else None)


def main() -> None:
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
    p.add_argument("--no-contexts", action="store_true")
    p.add_argument("--label")

    p = sub.add_parser("show")
    p.add_argument("--run", required=True)
    p.add_argument("--bin", type=int, help="bin_start; omit for the single-bin case")
    p.add_argument("--top", type=int, default=30)
    p.add_argument("--sort", choices=SORTS, default="q")
    p.add_argument("--max-q", type=float, default=0.05)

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
            run_id = run_association(
                conn, sets, window=_window(args.window), bin_years=args.bin or None,
                baseline_name=args.baseline, min_count=args.min_count,
                min_docs=args.min_docs, keep_contexts=not args.no_contexts, label=args.label,
            )
            print(f"run_id: {run_id}" if run_id else "no contexts found")

        elif args.cmd == "show":
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT bin_start, n_contexts, n_docs, context_tokens, baseline_tokens, "
                    "n_tested, n_untestable, n_inconsistent FROM assoc_run_bin "
                    "WHERE run_id = %s ORDER BY bin_start NULLS FIRST", (args.run,))
                bins = cur.fetchall()
                if not bins:
                    raise SystemExit(f"No results for run {args.run!r}")
                if args.bin is None and any(b[0] is not None for b in bins):
                    print(f"{'bin':>6}{'spans':>8}{'docs':>7}{'ctx_tok':>10}{'bin_tok':>13}"
                          f"{'tested':>8}{'untest':>8}{'incons':>8}")
                    for b in bins:
                        print(f"{b[0]:>6}{b[1]:>8}{b[2]:>7}{b[3]:>10}{b[4]:>13}{b[5]:>8}{b[6]:>8}{b[7]:>8}")
                    print("\nRe-run with --bin <bin> to see the associates for one bin.")
                    return
                cur.execute(
                    f"""
                    SELECT word, count, n_docs, n_contexts, ppmi, g2, q_value
                    FROM assoc_result
                    WHERE run_id = %s AND bin_start IS NOT DISTINCT FROM %s
                      AND direction > 0 AND q_value <= %s
                    ORDER BY {SORTS[args.sort]} LIMIT %s
                    """,
                    (args.run, args.bin, args.max_q, args.top),
                )
                print(f"{'word':<22}{'count':>8}{'docs':>7}{'ctx':>7}{'ppmi':>8}{'G2':>10}{'q':>10}")
                for w, c, d, x, pp, g, q in cur.fetchall():
                    print(f"{w:<22}{c:>8}{d:>7}{x:>7}{pp:>8.2f}{g:>10.1f}{q:>10.2g}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
