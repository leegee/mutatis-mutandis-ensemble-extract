-- Literary knowledge graph, schema v0.1 (PostgreSQL 14+). Text stays in public.tokens.
-- The only kg schema file. Run once, in the corpus database:
--   psql -v ON_ERROR_STOP=1 -f kg_schema.sql
BEGIN;
CREATE SCHEMA kg;
SET LOCAL search_path = kg;

CREATE TYPE node_type   AS ENUM ('work','edition','text_span','lemma','form','motif','person','place','collocate_profile');
CREATE TYPE edge_type   AS ENUM ('appears_in','instantiates','collocates_with','describes','contrasts_with','alludes_to','metaphorises_as','contains','associated_with');
CREATE TYPE provenance  AS ENUM ('structural','reference','pattern','embedding','ai-gated','hand');
CREATE TYPE edge_status AS ENUM ('candidate','accepted','rejected');

CREATE TABLE node (
  id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type   node_type NOT NULL,
  key    text NOT NULL,              -- stable human-readable ID, e.g. A71307:p.0042
  label  text NOT NULL,
  attrs  jsonb NOT NULL DEFAULT '{}',
  UNIQUE (type, key)
);

CREATE TABLE edition (
  node_id   bigint PRIMARY KEY REFERENCES node,
  work_id   bigint NOT NULL REFERENCES node,
  tcp_id    text NOT NULL UNIQUE,
  year      int,                     -- year of this printing, not of composition
  genre     text NOT NULL,
  licence   text NOT NULL,
  doc_id    text NOT NULL UNIQUE      -- public.documents.doc_id; deliberately no FK
);

-- A passage is only a token range: no text is copied.
CREATE TABLE passage (
  node_id     bigint PRIMARY KEY REFERENCES node,   -- node.type = 'text_span'
  edition_id  bigint NOT NULL REFERENCES edition,
  first_idx   int NOT NULL,
  last_idx    int NOT NULL CHECK (last_idx >= first_idx),
  UNIQUE (edition_id, first_idx, last_idx)
);

CREATE TABLE method (
  id          int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name        text NOT NULL,
  version     text NOT NULL,
  provenance  provenance NOT NULL,
  params      jsonb NOT NULL DEFAULT '{}',
  UNIQUE (name, version),
  UNIQUE (id, provenance)
);

-- Which node types each edge type may join.
CREATE TABLE edge_rule (
  type edge_type, src node_type, dst node_type,
  PRIMARY KEY (type, src, dst)
);
INSERT INTO edge_rule VALUES
 ('appears_in','person','text_span'), ('appears_in','place','text_span'),
 ('appears_in','lemma','text_span'),  ('appears_in','form','text_span'),
 ('instantiates','text_span','motif'),
 ('collocates_with','lemma','lemma'),
 ('describes','text_span','person'),  ('describes','text_span','place'),
 ('contrasts_with','motif','motif'),  ('contrasts_with','text_span','text_span'),
 ('alludes_to','text_span','text_span'), ('alludes_to','text_span','work'),
 ('metaphorises_as','text_span','motif'),
 ('contains','motif','motif'),
 ('associated_with','motif','lemma'), ('associated_with','motif','collocate_profile');

CREATE TABLE edge (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  src_id       bigint NOT NULL REFERENCES node,
  dst_id       bigint NOT NULL REFERENCES node,
  type         edge_type NOT NULL,
  provenance   provenance NOT NULL,
  method_id    int NOT NULL,
  confidence   real NOT NULL CHECK (confidence BETWEEN 0 AND 1),
  status       edge_status NOT NULL DEFAULT 'candidate',
  reviewed_by  text,
  attrs        jsonb NOT NULL DEFAULT '{}',
  created_at   timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (method_id, provenance) REFERENCES method (id, provenance),
  UNIQUE (src_id, dst_id, type, method_id),
  CONSTRAINT inferred_needs_review CHECK
    (status <> 'accepted' OR provenance NOT IN ('embedding','ai-gated') OR reviewed_by IS NOT NULL),
  CONSTRAINT ai_floor CHECK (provenance <> 'ai-gated' OR confidence >= 0.7)
);
CREATE INDEX ON edge (dst_id, type);

-- quote = the passage's tokens joined by single spaces.
CREATE TABLE evidence (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  edge_id     bigint NOT NULL REFERENCES edge ON DELETE CASCADE,
  passage_id  bigint NOT NULL REFERENCES passage,
  quote       text NOT NULL CHECK (char_length(quote) >= 20)
);
CREATE INDEX ON evidence (edge_id);
CREATE INDEX ON evidence (passage_id);

CREATE TABLE alias (
  alias       text NOT NULL,
  node_id     bigint NOT NULL REFERENCES node,
  source      text NOT NULL,
  PRIMARY KEY (alias, node_id)
);

-- Gate 1: endpoints must match edge_rule.
CREATE FUNCTION check_edge_types() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM edge_rule r, node s, node d
                 WHERE s.id = NEW.src_id AND d.id = NEW.dst_id
                   AND r.type = NEW.type AND r.src = s.type AND r.dst = d.type) THEN
    RAISE EXCEPTION 'edge type % not allowed between nodes % and %', NEW.type, NEW.src_id, NEW.dst_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER edge_types BEFORE INSERT OR UPDATE ON edge
  FOR EACH ROW EXECUTE FUNCTION check_edge_types();

CREATE FUNCTION passage_text(p bigint) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT string_agg(t.token, ' ' ORDER BY t.token_idx)
    FROM kg.passage s
    JOIN kg.edition e ON e.node_id = s.edition_id
    JOIN public.tokens t ON t.doc_id = e.doc_id AND t.token_idx BETWEEN s.first_idx AND s.last_idx
   WHERE s.node_id = p
  HAVING count(*) = max(s.last_idx - s.first_idx + 1)     -- NULL if any token is absent
$$;

-- Gate 2: the quotation must match the tokens when it is written.
CREATE FUNCTION check_quote() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
BEGIN
  IF NEW.quote IS DISTINCT FROM passage_text(NEW.passage_id) THEN
    RAISE EXCEPTION 'quotation does not match the tokens of passage %', NEW.passage_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER quote_matches BEFORE INSERT OR UPDATE ON evidence
  FOR EACH ROW EXECUTE FUNCTION check_quote();

-- Gate 3: a cited passage cannot be moved. Changes to tokens are found by stale_evidence().
CREATE FUNCTION protect_passage() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM evidence WHERE passage_id = OLD.node_id) THEN
    RAISE EXCEPTION 'passage % is cited by evidence; its range is frozen', OLD.node_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER cited_passage BEFORE UPDATE ON passage
  FOR EACH ROW EXECUTE FUNCTION protect_passage();

CREATE FUNCTION stale_evidence()
RETURNS TABLE (evidence_id bigint, doc_id text, quote text) LANGUAGE sql STABLE AS $$
  SELECT v.id, e.doc_id, v.quote
    FROM kg.evidence v
    JOIN kg.passage p ON p.node_id = v.passage_id
    JOIN kg.edition e ON e.node_id = p.edition_id
   WHERE v.quote IS DISTINCT FROM kg.passage_text(p.node_id)
$$;

-- Gate 4: at COMMIT, every edge has at least one quotation.
CREATE FUNCTION require_evidence() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
DECLARE e bigint;
BEGIN
  IF TG_TABLE_NAME = 'edge' THEN e := NEW.id; ELSE e := OLD.edge_id; END IF;
  IF EXISTS (SELECT 1 FROM edge WHERE id = e)
     AND NOT EXISTS (SELECT 1 FROM evidence WHERE edge_id = e) THEN
    RAISE EXCEPTION 'edge % has no evidence', e;
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER edge_has_evidence AFTER INSERT ON edge
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION require_evidence();
CREATE CONSTRAINT TRIGGER evidence_not_orphaned AFTER DELETE OR UPDATE ON evidence
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION require_evidence();

CREATE VIEW public_evidence AS
  SELECT e.id AS edge_id, s.key AS source, e.type, d.key AS target, e.provenance, m.name AS method,
         m.version, e.confidence, v.quote, ed.tcp_id, ed.year, ed.doc_id, p.first_idx, p.last_idx
    FROM edge e
    JOIN node s ON s.id = e.src_id  JOIN node d ON d.id = e.dst_id
    JOIN method m ON m.id = e.method_id
    JOIN evidence v ON v.edge_id = e.id
    JOIN passage p ON p.node_id = v.passage_id
    JOIN edition ed ON ed.node_id = p.edition_id
   WHERE e.status = 'accepted';
COMMIT;
