-- Literary knowledge graph, schema v0 (PostgreSQL 14+).
-- Apply to an empty database:  psql -d litkg -v ON_ERROR_STOP=1 -f 001_schema.sql
BEGIN;
CREATE SCHEMA kg;
SET LOCAL search_path = kg;

CREATE TYPE node_type   AS ENUM ('work','edition','text_span','lemma','form','motif','person','place','collocate_profile');
CREATE TYPE edge_type   AS ENUM ('appears_in','instantiates','collocates_with','describes','contrasts_with','alludes_to','metaphorises_as','contains','associated_with');
CREATE TYPE provenance  AS ENUM ('structural','reference','pattern','embedding','ai-gated','hand');
CREATE TYPE edge_status AS ENUM ('candidate','accepted','rejected');
CREATE TYPE span_kind   AS ENUM ('div','paragraph','line_group','line','speech','note','head');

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
  sha256    text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

CREATE TABLE text_span (
  node_id     bigint PRIMARY KEY REFERENCES node,
  edition_id  bigint NOT NULL REFERENCES edition,
  parent_id   bigint REFERENCES text_span,
  kind        span_kind NOT NULL,
  seq         int NOT NULL,          -- document order within the edition
  xml_path    text NOT NULL,
  page_ref    text,
  text        text NOT NULL,         -- diplomatic transcription; quotations are checked against this
  norm_text   text NOT NULL,         -- search copy only (long s, line-end hyphens, etc.)
  UNIQUE (edition_id, seq)
);
CREATE INDEX ON text_span (parent_id);
CREATE INDEX text_span_fts ON text_span USING gin (to_tsvector('simple', norm_text));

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

CREATE TABLE evidence (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  edge_id     bigint NOT NULL REFERENCES edge ON DELETE CASCADE,
  span_id     bigint NOT NULL REFERENCES text_span,
  start_char  int NOT NULL CHECK (start_char >= 0),   -- 0-based, in code points
  end_char    int NOT NULL,                           -- exclusive
  quote       text NOT NULL CHECK (char_length(quote) >= 20),
  CHECK (end_char - start_char = char_length(quote))
);
CREATE INDEX ON evidence (edge_id);
CREATE INDEX ON evidence (span_id);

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

-- Gate 2: the quotation must be exactly what is at those offsets.
CREATE FUNCTION check_quote() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
BEGIN
  IF NEW.quote IS DISTINCT FROM
     (SELECT substr(text, NEW.start_char + 1, NEW.end_char - NEW.start_char)
        FROM text_span WHERE node_id = NEW.span_id) THEN
    RAISE EXCEPTION 'quotation does not match span % at [%, %)', NEW.span_id, NEW.start_char, NEW.end_char;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER quote_matches BEFORE INSERT OR UPDATE ON evidence
  FOR EACH ROW EXECUTE FUNCTION check_quote();

-- Gate 3: cited text cannot change underneath its evidence.
CREATE FUNCTION protect_cited_text() RETURNS trigger LANGUAGE plpgsql SET search_path = kg AS $$
BEGIN
  IF NEW.text IS DISTINCT FROM OLD.text AND EXISTS (SELECT 1 FROM evidence WHERE span_id = OLD.node_id) THEN
    RAISE EXCEPTION 'span % is cited by evidence; its text is frozen', OLD.node_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER cited_text BEFORE UPDATE ON text_span
  FOR EACH ROW EXECUTE FUNCTION protect_cited_text();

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

-- Structure is read from text_span itself, so it needs no quotations.
CREATE VIEW structural_edge AS
  SELECT coalesce(parent_id, edition_id) AS src_id, node_id AS dst_id, 'contains'::text AS type, seq
    FROM text_span;

CREATE VIEW public_evidence AS
  SELECT e.id AS edge_id, s.key AS source, e.type, d.key AS target, e.provenance, m.name AS method,
         m.version, e.confidence, v.quote, ed.tcp_id, ed.year, t.page_ref, t.xml_path
    FROM edge e
    JOIN node s ON s.id = e.src_id  JOIN node d ON d.id = e.dst_id
    JOIN method m ON m.id = e.method_id
    JOIN evidence v ON v.edge_id = e.id
    JOIN text_span t ON t.node_id = v.span_id
    JOIN edition ed ON ed.node_id = t.edition_id
   WHERE e.status = 'accepted';
COMMIT;
