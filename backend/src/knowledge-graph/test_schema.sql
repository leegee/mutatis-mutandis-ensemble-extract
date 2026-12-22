-- Smoke test for 001_schema.sql. Run with psql; everything is rolled back.
-- Expect five "PASS" notices.
\set ON_ERROR_STOP 1
BEGIN;
SET LOCAL search_path = kg;
INSERT INTO node(type,key,label) VALUES ('work','w','w'),('edition','e','e'),('text_span','s','s'),('motif','m','m');
INSERT INTO edition SELECT e.id,w.id,'TEST',1625,'travel','CC0',repeat('a',64) FROM node e, node w WHERE e.key='e' AND w.key='w';
INSERT INTO text_span SELECT s.id,e.id,NULL,'paragraph',1,'/p[1]',NULL,
  'These are as white as any white man.','these are as white as any white man.' FROM node s, node e WHERE s.key='s' AND e.key='e';
INSERT INTO method(name,version,provenance) VALUES ('manual','1','hand'),('llm','1','ai-gated');
DO $$
DECLARE s bigint; m bigint; h int; a int; e bigint;
  ins text := 'INSERT INTO kg.edge(src_id,dst_id,type,provenance,method_id,confidence,status) VALUES ($1,$2,$3::kg.edge_type,$4::kg.provenance,$5,0.9,$6::kg.edge_status)';
BEGIN
  SELECT id INTO s FROM node WHERE key='s';  SELECT id INTO m FROM node WHERE key='m';
  SELECT id INTO h FROM method WHERE name='manual';  SELECT id INTO a FROM method WHERE name='llm';
  EXECUTE ins || ' RETURNING id' INTO e USING s,m,'instantiates','hand',h,'accepted';
  INSERT INTO evidence(edge_id,span_id,start_char,end_char,quote) VALUES (e,s,0,36,'These are as white as any white man.');
  SET CONSTRAINTS ALL IMMEDIATE; SET CONSTRAINTS ALL DEFERRED;
  BEGIN INSERT INTO evidence(edge_id,span_id,start_char,end_char,quote) VALUES (e,s,0,36,'These are as white as any white men.');
    RAISE 'FAIL misquote'; EXCEPTION WHEN raise_exception THEN IF SQLERRM LIKE 'FAIL%' THEN RAISE; END IF; RAISE NOTICE 'PASS misquote rejected'; END;
  BEGIN EXECUTE ins USING m,s,'instantiates','hand',h,'candidate';
    RAISE 'FAIL direction'; EXCEPTION WHEN raise_exception THEN IF SQLERRM LIKE 'FAIL%' THEN RAISE; END IF; RAISE NOTICE 'PASS wrong direction rejected'; END;
  BEGIN EXECUTE ins USING s,m,'instantiates','ai-gated',a,'accepted';
    RAISE 'FAIL review'; EXCEPTION WHEN check_violation THEN RAISE NOTICE 'PASS unreviewed AI edge rejected'; END;
  BEGIN UPDATE text_span SET text='changed' WHERE node_id=s;
    RAISE 'FAIL frozen'; EXCEPTION WHEN raise_exception THEN IF SQLERRM LIKE 'FAIL%' THEN RAISE; END IF; RAISE NOTICE 'PASS cited text frozen'; END;
  BEGIN EXECUTE ins USING s,m,'metaphorises_as','hand',h,'candidate'; SET CONSTRAINTS ALL IMMEDIATE;
    RAISE 'FAIL bare'; EXCEPTION WHEN raise_exception THEN IF SQLERRM LIKE 'FAIL%' THEN RAISE; END IF; RAISE NOTICE 'PASS edge without evidence rejected'; END;
END $$;
ROLLBACK;
