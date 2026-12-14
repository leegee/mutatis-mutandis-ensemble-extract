"""association/run.py - run one association query and write results to Postgres."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import datetime

import numpy as np
from psycopg.types.json import Jsonb

from association.baseline import load_baseline, stop_hash
from association.concept_sets import ConceptSet, validate_disjoint
from association.counting import bin_expr, build_contexts
from association.dedupe import DedupeOptions
from association.stats import (
    InconsistentCounts,
    association_stats,
    benjamini_hochberg,
)
from mutatis_mutandis.lib.corpus_logging import get_logger

logger = get_logger("association.run")

RESULT_COLS = (
    "run_id, bin_start, word, count, n_docs, n_contexts, context_tokens, "
    "baseline_count, baseline_tokens, expected, pmi, ppmi, g2, p_value, "
    "q_value, direction, count_raw"
)


def _by_bin(cur, sql, params=None) -> dict:
    cur.execute(sql, params or ())
    return {b: int(n) for b, n in cur.fetchall()}


def run_association(conn, sets: list[ConceptSet], *, window: int | str,
                    bin_years: int | None, baseline_name: str,
                    min_count: int = 5, min_docs: int = 3,
                    keep_contexts: bool = True, label: str | None = None,
                    dedupe: DedupeOptions | None = None) -> str:
    if any(s.version is None for s in sets):
        raise ValueError("Concept sets must be saved (versioned) before running; see save_concept_set")
    validate_disjoint(sets)

    base = load_baseline(conn, baseline_name)
    bid, base_bin, scope = base["baseline_id"], base["base_bin"], base["scope"]
    if bin_years and bin_years % base_bin:
        raise SystemExit(f"bin must be a multiple of the baseline's {base_bin}-year granularity")

    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    forms = sorted({f for s in sets for f in s.members})
    params = {
        "min_count": min_count, "min_docs": min_docs, "stop_hash": stop_hash(),
        "scope": scope, "counting": "merged-span token positions; members excluded",
        "test": "G2 (1 d.o.f., two-sided) with BH-FDR per bin",
        "dedupe": None if dedupe is None else {
            "shingle": dedupe.shingle, "min_shared": dedupe.min_shared,
            "min_overlap": dedupe.min_overlap, "max_posting": dedupe.max_posting,
            "representative": "earliest pub_year within bin",
        },
    }

    summary = build_contexts(conn, sets, window, bin_years, scope, dedupe)
    if not summary["spans"]:
        conn.rollback()
        logger.warning("No contexts found; nothing written")
        return ""

    agg = lambda col: bin_expr(col, bin_years)  # noqa: E731

    with conn.cursor() as cur:
        ctx_tokens = _by_bin(cur, "SELECT bin_start, sum(n) FROM assoc_ctx GROUP BY 1")
        span_stats = {}
        cur.execute(
            "SELECT bin_start, count(*) FILTER (WHERE rep_id = span_id), count(*), "
            "count(DISTINCT doc_id) FILTER (WHERE rep_id = span_id) FROM assoc_span GROUP BY 1")
        for b, n_ctx, n_raw, n_docs in cur.fetchall():
            span_stats[b] = (n_ctx, n_raw, n_docs)

        base_total = _by_bin(
            cur,
            f"SELECT {agg('bin_start')}, sum(n) FROM assoc_baseline_total "
            "WHERE baseline_id = %s GROUP BY 1", (bid,),
        )
        member_total = _by_bin(
            cur,
            f"SELECT {agg('bin_start')}, sum(n) FROM assoc_baseline_vocab "
            "WHERE baseline_id = %s AND tok = ANY(%s) GROUP BY 1", (bid, forms),
        )

        cur.execute(
            f"""
            SELECT c.bin_start, c.tok, c.n, c.n_raw, c.n_docs, c.n_contexts, COALESCE(b.k, 0)
            FROM assoc_ctx c
            LEFT JOIN (
                SELECT {agg('v.bin_start')} AS bin_start, v.tok, sum(v.n) AS k
                FROM assoc_baseline_vocab v
                WHERE v.baseline_id = %(bid)s
                  AND v.tok IN (SELECT tok FROM assoc_ctx WHERE n >= %(mc)s AND n_docs >= %(md)s)
                GROUP BY 1, 2
            ) b ON b.tok = c.tok AND b.bin_start IS NOT DISTINCT FROM c.bin_start
            WHERE c.n >= %(mc)s AND c.n_docs >= %(md)s
            """,
            {"bid": bid, "mc": min_count, "md": min_docs},
        )
        candidates = cur.fetchall()
    logger.info("%d candidate (bin, word) rows after min_count/min_docs", len(candidates))

    rows_by_bin = defaultdict(list)
    for r in candidates:
        rows_by_bin[r[0]].append(r)

    out_rows, bin_rows = [], []
    for b in sorted(rows_by_bin, key=lambda x: (x is None, x)):
        n1 = ctx_tokens.get(b, 0)
        N = base_total.get(b, 0) - member_total.get(b, 0)
        if N <= 0:
            logger.warning("bin %s: no baseline tokens; skipped", b)
            continue

        tested, n_untestable, n_incons = [], 0, 0
        for _, tok, a, a_raw, n_docs, n_ctx, K in rows_by_bin[b]:
            try:
                res = association_stats(int(a), n1, int(K), N)
            except InconsistentCounts:
                n_incons += 1
                continue
            if res is None:
                n_untestable += 1
                continue
            tested.append((tok, int(a), int(a_raw), n_docs, n_ctx, int(K), res))

        if n_incons:
            logger.warning("bin %s: %d words inconsistent with the baseline "
                           "(rebuild it if the corpus changed)", b, n_incons)
        if not tested:
            continue

        q = benjamini_hochberg(np.array([t[5]["p_value"] for t in tested]))
        for (tok, a, a_raw, n_docs, n_ctx, K, res), qv in zip(tested, q):
            out_rows.append((
                run_id, b, tok, a, n_docs, n_ctx, n1, K, N,
                res["expected"], res["pmi"], res["ppmi"], res["g2"],
                res["p_value"], float(qv), res["direction"], a_raw,
            ))
        n_spans, n_raw_spans, n_span_docs = span_stats.get(b, (None, None, None))
        bin_rows.append((run_id, b, n_spans, n_raw_spans, n_span_docs, n1, N,
                         len(tested), n_untestable, n_incons))

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO assoc_run (run_id, label, concept_sets, window_spec, bin_years, "
            "baseline_id, params) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (run_id, label, Jsonb([s.snapshot() for s in sets]), str(window),
             bin_years, bid, Jsonb(params)),
        )
        cur.executemany(
            "INSERT INTO assoc_run_bin (run_id, bin_start, n_contexts, n_spans_raw, n_docs, "
            "context_tokens, baseline_tokens, n_tested, n_untestable, n_inconsistent) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", bin_rows,
        )
        with cur.copy(f"COPY assoc_result ({RESULT_COLS}) FROM STDIN") as cp:
            for r in out_rows:
                cp.write_row(r)
        if keep_contexts:
            cur.execute(
                "INSERT INTO assoc_context (run_id, corpus, doc_id, lo, hi, bin_start, "
                "span_id, rep_id, dup_n) "
                "SELECT %s, corpus, doc_id, lo, hi, bin_start, span_id, rep_id, dup_n "
                "FROM assoc_span", (run_id,),
            )
    conn.commit()
    logger.info("Run %s: %d result rows across %d bin(s)", run_id, len(out_rows), len(bin_rows))
    return run_id
