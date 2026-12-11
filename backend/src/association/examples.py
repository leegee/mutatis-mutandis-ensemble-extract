"""association/examples.py - show the actual context passages behind a result."""

from __future__ import annotations


def clip(text: str, width: int = 420) -> str:
    """Shorten a passage to ~width chars, centred on the first highlighted word."""
    if len(text) <= width:
        return text
    centre = text.find("«")
    centre = len(text) // 2 if centre < 0 else centre
    start = max(0, min(centre - width // 2, len(text) - width))
    end = start + width
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def run_forms(conn, run_id: str) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT concept_sets FROM assoc_run WHERE run_id = %s", (run_id,))
        row = cur.fetchone()
    if row is None:
        raise SystemExit(f"No such run {run_id!r}")
    return sorted({f for s in row[0] for f in s["members"]})


_SQL = """
WITH hit AS (
    SELECT DISTINCT c.corpus, c.doc_id, c.lo, c.hi, c.dup_n, lower(t.token) AS word
    FROM assoc_context c
    JOIN tokens t ON t.corpus = c.corpus AND t.doc_id = c.doc_id
                 AND t.token_idx BETWEEN c.lo AND c.hi
    WHERE c.run_id = %(run)s
      AND c.bin_start IS NOT DISTINCT FROM %(bin)s
      AND (c.span_id IS NULL OR c.span_id = c.rep_id)
      AND lower(t.token) = ANY(%(words)s)
), pick AS (
    SELECT *, row_number() OVER (PARTITION BY word ORDER BY random()) AS rn FROM hit
)
SELECT p.word, p.doc_id, COALESCE(p.dup_n, 1), d.author, d.title, d.pub_year,
       string_agg(
           CASE WHEN lower(t.token) = p.word THEN '«' || t.token || '»'
                WHEN lower(t.token) = ANY(%(forms)s) THEN '[' || t.token || ']'
                ELSE t.token END,
           ' ' ORDER BY t.token_idx) AS passage
FROM pick p
JOIN tokens t ON t.corpus = p.corpus AND t.doc_id = p.doc_id
             AND t.token_idx BETWEEN p.lo AND p.hi
JOIN documents d ON d.corpus = p.corpus AND d.doc_id = p.doc_id
WHERE p.rn <= %(n)s
GROUP BY p.word, p.corpus, p.doc_id, p.lo, p.hi, p.dup_n, d.author, d.title, d.pub_year
"""


def fetch_examples(conn, run_id: str, bin_start: int | None, words: list[str],
                   per_word: int = 1) -> dict[str, list[dict]]:
    """
    Random example passages per word. «word» marks the associate, [form] marks
    concept-set members. A dedupe representative carries dup_n = cluster size.
    """
    if not words or per_word < 1:
        return {}
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM assoc_context WHERE run_id = %s", (run_id,))
        if cur.fetchone()[0] == 0:
            return {}
        cur.execute(_SQL, {"run": run_id, "bin": bin_start, "words": list(words),
                           "forms": run_forms(conn, run_id), "n": per_word})
        out: dict[str, list[dict]] = {}
        for word, doc_id, dup_n, author, title, year, passage in cur.fetchall():
            out.setdefault(word, []).append({
                "doc_id": doc_id, "dup_n": dup_n, "author": author or "Unknown author",
                "title": title or doc_id, "year": year, "text": passage,
            })
    return out
