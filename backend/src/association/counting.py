"""
association/counting.py - build context spans and count associates, in Postgres.

Pipeline (all TEMP tables, one connection):

  assoc_members   every token whose lower(token) is a member of any set
  assoc_anchor    members that qualify: for one set, all of them; for k > 1 sets, a
                  member of set i qualifies if EVERY other set has a member within
                  +/-W tokens of it (so the query is symmetric in the sets)
  assoc_span      windows +/-W around anchors, MERGED per document (gaps-and-islands)
                  (window 'doc' = whole document containing all sets)
  assoc_ctx       per (bin, word): tokens, documents, spans containing the word

Counting is by token position within merged spans, so a position is never counted
twice however many members surround it. Member forms themselves are excluded from
the associates (and from the context totals).
"""

from __future__ import annotations

from collections import defaultdict

from association.baseline import ELIGIBLE_RE, scope_sql, stop_list
from association.concept_sets import ConceptSet, validate_disjoint
from association.dedupe import DedupeOptions, cluster_near_duplicates, content_tokens
from mutatis_mutandis.lib.corpus_logging import get_logger

logger = get_logger("association.counting")

INT_MAX = 2_147_483_647


def bin_expr(col: str, bin_years: int | None) -> str:
    if not bin_years:
        return "NULL::int"
    b = int(bin_years)
    return f"(floor(({col})::numeric / {b}) * {b})::int"


def _anchor_sql(n_sets: int, w: int) -> str:
    if n_sets == 1:
        return "SELECT corpus, doc_id, pub_year, token_idx FROM assoc_members"
    parts = []
    for i in range(n_sets):
        others = " AND ".join(
            "EXISTS (SELECT 1 FROM assoc_members b "
            "WHERE b.corpus = a.corpus AND b.doc_id = a.doc_id AND b.set_idx = "
            f"{j} AND b.token_idx BETWEEN a.token_idx - {w} AND a.token_idx + {w})"
            for j in range(n_sets) if j != i
        )
        parts.append(
            "SELECT a.corpus, a.doc_id, a.pub_year, a.token_idx "
            f"FROM assoc_members a WHERE a.set_idx = {i} AND {others}"
        )
    return "\nUNION ALL\n".join(parts)


_FETCH_SPAN_TOKENS = """
    SELECT s.span_id, s.bin_start, s.pub_year, array_agg(lower(t.token) ORDER BY t.token_idx)
    FROM assoc_span s
    JOIN tokens t ON t.corpus = s.corpus AND t.doc_id = s.doc_id
                 AND t.token_idx BETWEEN s.lo AND s.hi
    GROUP BY s.span_id, s.bin_start, s.pub_year
"""


def _mark_duplicates(conn, opts: DedupeOptions) -> dict:
    """
    Cluster near-duplicate spans WITHIN each time bin. The earliest-dated span of a
    cluster is the representative; the others get rep_id = representative's span_id.
    """
    stop = set(stop_list())
    by_bin = defaultdict(lambda: {"ids": [], "years": [], "toks": []})
    with conn.cursor(name="assoc_dedupe_fetch") as cur:
        cur.itersize = 5000
        cur.execute(_FETCH_SPAN_TOKENS)
        for span_id, bin_start, year, toks in cur:
            b = by_bin[bin_start]
            b["ids"].append(span_id)
            b["years"].append(year if year is not None else 10**9)
            b["toks"].append(content_tokens(toks, stop))

    mapping, total, clusters, dups = [], 0, 0, 0
    for b in by_bin.values():
        total += len(b["ids"])
        labels = cluster_near_duplicates(
            b["toks"], shingle=opts.shingle, min_shared=opts.min_shared,
            min_overlap=opts.min_overlap, max_posting=opts.max_posting,
        )
        groups = defaultdict(list)
        for i, lab in enumerate(labels):
            groups[int(lab)].append(i)
        for members in groups.values():
            if len(members) < 2:
                continue
            rep = min(members, key=lambda i: (b["years"][i], b["ids"][i]))
            clusters += 1
            dups += len(members) - 1
            mapping.extend((b["ids"][i], b["ids"][rep], len(members)) for i in members)

    with conn.cursor() as cur:
        if mapping:
            cur.execute("CREATE TEMP TABLE assoc_dup_map (span_id bigint, rep_id bigint, dup_n int)")
            with cur.copy("COPY assoc_dup_map (span_id, rep_id, dup_n) FROM STDIN") as cp:
                for row in mapping:
                    cp.write_row(row)
            cur.execute(
                "UPDATE assoc_span s SET rep_id = m.rep_id, dup_n = m.dup_n "
                "FROM assoc_dup_map m WHERE s.span_id = m.span_id"
            )
            cur.execute("DROP TABLE assoc_dup_map")
    logger.info("dedupe: %d spans, %d duplicate clusters, %d spans folded into a representative",
                total, clusters, dups)
    return {"spans": total, "clusters": clusters, "duplicate_spans": dups}


def build_contexts(conn, sets: list[ConceptSet], window: int | str,
                   bin_years: int | None, scope: dict,
                   dedupe: DedupeOptions | None = None) -> dict:
    """
    Populate assoc_span / assoc_ctx. Returns {'members', 'anchors', 'spans', 'dedupe'}.

    assoc_span carries span_id, and rep_id = the representative span (itself unless
    dedupe folded it into an earlier near-duplicate). assoc_ctx counts:
      n       tokens in representative spans only   (used for the statistics)
      n_raw   tokens in all spans                   (kept for comparison)
    Without dedupe every span is its own representative, so n = n_raw.
    """
    if dedupe is not None and window == "doc":
        raise ValueError("dedupe is not supported with whole-document windows")
    validate_disjoint(sets)
    if window != "doc":
        window = int(window)
        if window < 0:
            raise ValueError("window must be >= 0 or 'doc'")
    n_sets = len(sets)
    forms = sorted({f for s in sets for f in s.members})
    frag, sparams = scope_sql(scope)
    summary = {}

    with conn.cursor() as cur:
        for t in ("assoc_forms", "assoc_members", "assoc_anchor", "assoc_span", "assoc_ctx"):
            cur.execute(f"DROP TABLE IF EXISTS {t}")

        cur.execute("CREATE TEMP TABLE assoc_forms (form text PRIMARY KEY, set_idx int NOT NULL)")
        cur.executemany(
            "INSERT INTO assoc_forms (form, set_idx) VALUES (%s, %s)",
            [(f, i) for i, s in enumerate(sets) for f in sorted(s.members)],
        )

        cur.execute(
            f"""
            CREATE TEMP TABLE assoc_members AS
            SELECT t.corpus, t.doc_id, t.token_idx, f.set_idx, d.pub_year
            FROM assoc_forms f
            JOIN tokens t ON lower(t.token) = f.form
            JOIN documents d ON d.corpus = t.corpus AND d.doc_id = t.doc_id
            WHERE d.pub_year IS NOT NULL
              {frag}
            """,
            sparams,
        )
        cur.execute("CREATE INDEX ON assoc_members (corpus, doc_id, set_idx, token_idx)")
        cur.execute("ANALYZE assoc_members")
        cur.execute("SELECT count(*) FROM assoc_members")
        summary["members"] = cur.fetchone()[0]
        logger.info("%d member occurrences", summary["members"])

        bin_sql = bin_expr("min(pub_year)", bin_years)

        if window == "doc":
            cur.execute(
                f"""
                CREATE TEMP TABLE assoc_span AS
                SELECT corpus, doc_id, 0 AS lo, {INT_MAX} AS hi,
                       min(pub_year) AS pub_year, {bin_sql} AS bin_start
                FROM assoc_members
                GROUP BY corpus, doc_id
                HAVING count(DISTINCT set_idx) = {n_sets}
                """
            )
            summary["anchors"] = None
        else:
            cur.execute(f"CREATE TEMP TABLE assoc_anchor AS {_anchor_sql(n_sets, window)}")
            cur.execute("SELECT count(*) FROM assoc_anchor")
            summary["anchors"] = cur.fetchone()[0]
            logger.info("%d anchors (window +/-%d)", summary["anchors"], window)
            cur.execute(
                f"""
                CREATE TEMP TABLE assoc_span AS
                WITH w AS (
                    SELECT corpus, doc_id, pub_year,
                           token_idx - {window} AS lo, token_idx + {window} AS hi
                    FROM assoc_anchor
                ), o AS (
                    SELECT *, max(hi) OVER (PARTITION BY corpus, doc_id ORDER BY lo, hi
                                            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_hi
                    FROM w
                ), g AS (
                    SELECT *, sum(CASE WHEN prev_hi IS NULL OR lo > prev_hi THEN 1 ELSE 0 END)
                                  OVER (PARTITION BY corpus, doc_id ORDER BY lo, hi) AS grp
                    FROM o
                )
                SELECT corpus, doc_id, min(lo) AS lo, max(hi) AS hi,
                       min(pub_year) AS pub_year, {bin_sql} AS bin_start
                FROM g
                GROUP BY corpus, doc_id, grp
                """
            )

        cur.execute("ALTER TABLE assoc_span ADD COLUMN span_id bigserial")
        cur.execute("ALTER TABLE assoc_span ADD COLUMN rep_id bigint, "
                    "ADD COLUMN dup_n int NOT NULL DEFAULT 1")
        cur.execute("UPDATE assoc_span SET rep_id = span_id")
        cur.execute("CREATE INDEX ON assoc_span (corpus, doc_id)")
        cur.execute("CREATE INDEX ON assoc_span (span_id)")
        cur.execute("ANALYZE assoc_span")
        cur.execute("SELECT count(*) FROM assoc_span")
        summary["spans"] = cur.fetchone()[0]
        logger.info("%d merged context spans", summary["spans"])

        summary["dedupe"] = None
        if summary["spans"] and dedupe is not None:
            summary["dedupe"] = _mark_duplicates(conn, dedupe)

        if summary["spans"]:
            cur.execute(
                """
                CREATE TEMP TABLE assoc_ctx AS
                SELECT s.bin_start,
                       lower(t.token) AS tok,
                       count(*) FILTER (WHERE s.rep_id = s.span_id) AS n,
                       count(*) AS n_raw,
                       count(DISTINCT s.doc_id) FILTER (WHERE s.rep_id = s.span_id) AS n_docs,
                       count(DISTINCT (s.doc_id, s.lo)) FILTER (WHERE s.rep_id = s.span_id) AS n_contexts
                FROM assoc_span s
                JOIN tokens t
                  ON t.corpus = s.corpus AND t.doc_id = s.doc_id
                 AND t.token_idx BETWEEN s.lo AND s.hi
                WHERE lower(t.token) ~ %(re)s
                  AND NOT lower(t.token) = ANY(%(stop)s)
                  AND NOT lower(t.token) = ANY(%(forms)s)
                GROUP BY 1, 2
                """,
                {"re": ELIGIBLE_RE, "stop": stop_list(), "forms": forms},
            )
            cur.execute("CREATE INDEX ON assoc_ctx (tok)")
            cur.execute("ANALYZE assoc_ctx")
    return summary
