-- Smoke test for kg_schema.sql v0.4. Run in a database that has the schema applied:
--   psql -v ON_ERROR_STOP=1 -f test_schema.sql
-- Everything is rolled back (sequence numbers still advance). Expect 13 PASS notices.
\set ON_ERROR_STOP 1
BEGIN;
SET LOCAL search_path = kg, public;

INSERT INTO public.documents (corpus, doc_id, filepath) VALUES ('kgtest', 'KGTEST', 'none');
INSERT INTO public.tokens (corpus, doc_id, token_idx, token)
  SELECT 'kgtest', 'KGTEST', i - 1, w
    FROM unnest(string_to_array('these are as white as any white man .', ' ')) WITH ORDINALITY AS x(w, i);

INSERT INTO node (type, key, label)
  SELECT t::node_type, 'kgtest', 'test' FROM unnest(ARRAY['work','edition','text_span','motif']) t;
INSERT INTO node (type, key, label) VALUES ('text_span', 'kgtest2', 'test');
INSERT INTO edition
  SELECT e.id, w.id, 'KGTEST', 1625, 'travel', 'CC0', 'KGTEST'
    FROM node e, node w WHERE (e.type, e.key) = ('edition','kgtest') AND (w.type, w.key) = ('work','kgtest');
INSERT INTO passage
  SELECT p.id, e.node_id, 0, 8 FROM node p, edition e
   WHERE (p.type, p.key) = ('text_span','kgtest') AND e.tcp_id = 'KGTEST';
INSERT INTO passage
  SELECT p.id, e.node_id, 1, 8 FROM node p, edition e
   WHERE (p.type, p.key) = ('text_span','kgtest2') AND e.tcp_id = 'KGTEST';
INSERT INTO method (name, version, provenance) VALUES ('kgtest-hand','1','hand'), ('kgtest-ai','1','ai-gated');

-- Runs a statement that must fail with the expected message.
CREATE FUNCTION pg_temp.refused(label text, stmt text, expect text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  BEGIN
    EXECUTE stmt;
    SET CONSTRAINTS ALL IMMEDIATE;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM NOT LIKE expect THEN RAISE EXCEPTION 'FAIL %: wrong error: %', label, SQLERRM; END IF;
    RAISE NOTICE 'PASS %', label;
    RETURN;
  END;
  RAISE EXCEPTION 'FAIL %: statement was accepted', label;
END $$;

DO $$
DECLARE
  s bigint; s2 bigint; m bigint; h int; a int; e bigint;
  q text := 'these are as white as any white man .';
  ins text := 'INSERT INTO kg.edge (src_id,dst_id,type,provenance,method_id,status,method_score) VALUES (%s,%s,%L,%L,%s,%L,%L)';
BEGIN
  SELECT id INTO s FROM node WHERE (type,key) = ('text_span','kgtest');
  SELECT id INTO m FROM node WHERE (type,key) = ('motif','kgtest');
  SELECT id INTO s2 FROM node WHERE (type,key) = ('text_span','kgtest2');
  SELECT id INTO h FROM method WHERE name = 'kgtest-hand';
  SELECT id INTO a FROM method WHERE name = 'kgtest-ai';

  INSERT INTO edge (src_id,dst_id,type,provenance,method_id,status)
    VALUES (s,m,'instantiates','hand',h,'accepted') RETURNING id INTO e;
  INSERT INTO evidence (edge_id,evidence_type,passage_id,quote) VALUES (e,'textual',s,q);
  SET CONSTRAINTS ALL IMMEDIATE; SET CONSTRAINTS ALL DEFERRED;
  IF (SELECT count(*) FROM public_evidence WHERE edge_id = e) <> 1 THEN RAISE EXCEPTION 'FAIL view'; END IF;
  RAISE NOTICE 'PASS accepted edge appears in public_evidence';

  PERFORM pg_temp.refused('misquote rejected',
    format('INSERT INTO kg.evidence (edge_id,evidence_type,passage_id,quote) VALUES (%s,%L,%s,%L)',
           e, 'textual', s, 'these are as white as any white men .'), 'quotation does not match%');
  PERFORM pg_temp.refused('textual evidence needs a quotation',
    format('INSERT INTO kg.evidence (edge_id,evidence_type,passage_id) VALUES (%s,%L,%s)', e, 'textual', s),
    '%textual_evidence_requires_quote%');
  PERFORM pg_temp.refused('wrong edge direction rejected',
    format(ins, m, s, 'instantiates', 'hand', h, 'candidate', NULL), 'edge type % not allowed%');
  PERFORM pg_temp.refused('unreviewed AI edge rejected',
    format(ins, s, m, 'instantiates', 'ai-gated', a, 'accepted', 0.9), '%inferred_needs_review%');
  PERFORM pg_temp.refused('AI score floor',
    format(ins, s, m, 'instantiates', 'ai-gated', a, 'candidate', 0.5), '%ai_floor%');
  PERFORM pg_temp.refused('edge without evidence rejected',
    format(ins, s, m, 'metaphorises_as', 'hand', h, 'candidate', NULL), 'edge % has no evidence');
  PERFORM pg_temp.refused('cited passage is frozen',
    format('UPDATE kg.passage SET last_idx = 7 WHERE node_id = %s', s), '%range is frozen%');

  PERFORM pg_temp.refused('reference alone cannot support an accepted edge',
    format('WITH x AS (%s RETURNING id) INSERT INTO kg.evidence (edge_id,evidence_type,source_ref) SELECT id,%L,%L FROM x',
           format(ins, s, m, 'metaphorises_as', 'hand', h, 'accepted', NULL), 'reference', 'x'),
    'accepted edge % needs a textual quotation%');
  PERFORM pg_temp.refused('quotation from another passage is not enough',
    format('WITH x AS (%s RETURNING id) INSERT INTO kg.evidence (edge_id,evidence_type,passage_id,quote) SELECT id,%L,%s,kg.passage_text(%s) FROM x',
           format(ins, s, m, 'metaphorises_as', 'hand', h, 'accepted', NULL), 'textual', s2, s2),
    'accepted edge % needs a textual quotation%');
  INSERT INTO evidence (edge_id,evidence_type,source_ref) VALUES (e,'reference','x');
  RAISE NOTICE 'PASS extra reference record allowed';
  PERFORM pg_temp.refused('source quotation cannot be removed',
    format('DELETE FROM kg.evidence WHERE edge_id = %s AND evidence_type = %L', e, 'textual'),
    'accepted edge % needs a textual quotation%');

  UPDATE public.tokens SET token = 'men' WHERE doc_id = 'KGTEST' AND token_idx = 7;
  IF (SELECT count(*) FROM stale_evidence() WHERE doc_id = 'KGTEST') <> 1 THEN
    RAISE EXCEPTION 'FAIL stale'; END IF;
  RAISE NOTICE 'PASS changed token reported as stale';
END $$;
ROLLBACK;
