"""
association/baseline.py - the PMI / G2 baseline.

For every time bin: the frequency of every eligible word type (`vocab`) and the
number of eligible tokens (`total`). Built once per scope with a single GROUP BY
over `tokens`, stored at base_bin granularity (default 5 years). Runs may use
any bin size that is a multiple of base_bin (e.g. 25), aggregated at query time.

Eligible token = lower(token) is purely alphabetic, length >= 2, not in
passage_stem.STOP. (No POS, per the current decision.) The same predicate is
used for context counts, so the two sides of the contingency table agree.
"""

from __future__ import annotations

import hashlib
import json

from mutatis_mutandis.lib.corpus_logging import get_logger
from mutatis_mutandis.lib.passage_stem import STOP

logger = get_logger("association.baseline")

ELIGIBLE_RE = r"^[[:alpha:]]{2,}$"
DEFAULT_BASE_BIN = 5


def stop_list() -> list[str]:
    return sorted(STOP)


def stop_hash() -> str:
    return hashlib.sha256(" ".join(stop_list()).encode()).hexdigest()[:16]


def scope_sql(scope: dict, alias: str = "d") -> tuple[str, dict]:
    """scope: {corpora: [...]|None, english_only: bool, min_year, max_year}"""
    clauses, params = [], {}
    if scope.get("corpora"):
        clauses.append(f"AND {alias}.corpus = ANY(%(corpora)s)")
        params["corpora"] = list(scope["corpora"])
    if scope.get("english_only", True):
        clauses.append(f"AND ({alias}.lang = 'eng' OR {alias}.lang IS NULL)")
    if scope.get("min_year") is not None:
        clauses.append(f"AND {alias}.pub_year >= %(min_year)s")
        params["min_year"] = int(scope["min_year"])
    if scope.get("max_year") is not None:
        clauses.append(f"AND {alias}.pub_year <= %(max_year)s")
        params["max_year"] = int(scope["max_year"])
    return "\n".join(clauses), params


def build_baseline(conn, name: str, scope: dict, base_bin: int = DEFAULT_BASE_BIN,
                   replace: bool = False) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT baseline_id FROM assoc_baseline WHERE name = %s", (name,))
        row = cur.fetchone()
        if row and not replace:
            raise SystemExit(f"Baseline {name!r} exists; use --replace to rebuild it")
        if row:
            cur.execute("DELETE FROM assoc_baseline WHERE baseline_id = %s", (row[0],))
        cur.execute(
            "INSERT INTO assoc_baseline (name, base_bin, scope, stop_hash) "
            "VALUES (%s, %s, %s::jsonb, %s) RETURNING baseline_id",
            (name, base_bin, json.dumps(scope), stop_hash()),
        )
        bid = cur.fetchone()[0]

        frag, params = scope_sql(scope)
        params.update(bid=bid, bb=base_bin, stop=stop_list(), re=ELIGIBLE_RE)

        cur.execute("SET work_mem = '1GB'")
        logger.info("Building baseline %s (id %d, %d-year bins): one pass over tokens", name, bid, base_bin)
        cur.execute(
            f"""
            INSERT INTO assoc_baseline_vocab (baseline_id, bin_start, tok, n)
            SELECT %(bid)s::int,
                   (floor(d.pub_year::numeric / %(bb)s) * %(bb)s)::int,
                   lower(t.token),
                   count(*)
            FROM tokens t
            JOIN documents d ON d.corpus = t.corpus AND d.doc_id = t.doc_id
            WHERE d.pub_year IS NOT NULL
              {frag}
              AND lower(t.token) ~ %(re)s
              AND NOT lower(t.token) = ANY(%(stop)s)
            GROUP BY 2, 3
            """,
            params,
        )
        cur.execute(
            """
            INSERT INTO assoc_baseline_total (baseline_id, bin_start, n)
            SELECT baseline_id, bin_start, sum(n)
            FROM assoc_baseline_vocab WHERE baseline_id = %s
            GROUP BY 1, 2
            """,
            (bid,),
        )
        cur.execute("SELECT count(*), sum(n) FROM assoc_baseline_vocab WHERE baseline_id = %s", (bid,))
        types, tokens = cur.fetchone()
    conn.commit()
    logger.info("Baseline %s: %s (bin, type) rows, %s eligible tokens", name, types, tokens)
    return bid


def load_baseline(conn, name: str) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT baseline_id, base_bin, scope, stop_hash FROM assoc_baseline WHERE name = %s",
            (name,),
        )
        row = cur.fetchone()
    if row is None:
        raise SystemExit(f"No baseline {name!r}; build one with the `baseline` command")
    bid, base_bin, scope, shash = row
    if shash != stop_hash():
        raise SystemExit(
            f"Baseline {name!r} was built with a different stop list; rebuild it with --replace"
        )
    return {"baseline_id": bid, "base_bin": base_bin, "scope": scope, "name": name}
