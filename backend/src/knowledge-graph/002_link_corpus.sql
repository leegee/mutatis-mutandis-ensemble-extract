-- Links schema kg to the existing public.documents / public.tokens.
-- Run after 001_schema.sql, in the same database. Changes nothing in public.
-- No foreign keys into public on purpose, so re-ingestion works as before.
BEGIN;
ALTER TABLE kg.edition ADD COLUMN doc_id text UNIQUE;

-- Token range of a span, filled by the ingester.
CREATE TABLE kg.span_tokens (
  span_id      bigint PRIMARY KEY REFERENCES kg.text_span,
  first_idx    int NOT NULL,
  last_idx     int NOT NULL CHECK (last_idx >= first_idx),
  tokens_hash  text NOT NULL      -- md5 of the tokens in range, space-joined
);
COMMIT;

-- Drift check, run after any re-ingestion. A plain function (not a view), so
-- init_db's DROP ... CASCADE cannot take it away with the tables.
CREATE FUNCTION kg.broken_links()
RETURNS TABLE (tcp_id text, span_id bigint, problem text) LANGUAGE sql STABLE AS $$
  SELECT e.tcp_id, NULL::bigint, 'document missing'
    FROM kg.edition e LEFT JOIN public.documents d ON d.doc_id = e.doc_id
   WHERE d.doc_id IS NULL
  UNION ALL
  SELECT e.tcp_id, s.span_id, 'tokens changed'
    FROM kg.span_tokens s
    JOIN kg.text_span t ON t.node_id = s.span_id
    JOIN kg.edition e ON e.node_id = t.edition_id
   WHERE s.tokens_hash IS DISTINCT FROM (
         SELECT md5(string_agg(k.token, ' ' ORDER BY k.token_idx)) FROM public.tokens k
          WHERE k.doc_id = e.doc_id AND k.token_idx BETWEEN s.first_idx AND s.last_idx)
$$;
