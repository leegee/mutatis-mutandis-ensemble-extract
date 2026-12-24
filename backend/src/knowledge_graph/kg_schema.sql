
-- Literary knowledge graph, schema v0.4
-- PostgreSQL 14+
--
-- Text remains in public.tokens. The graph stores token ranges,
-- not duplicated source text.
--
-- Run once, in the existing corpus database:
--   psql -v ON_ERROR_STOP=1 -f kg_schema.sql
--
-- Graph node type 'text_span' is represented relationally by kg.passage.

BEGIN;

CREATE SCHEMA kg;
SET LOCAL search_path = kg;

-- ---------------------------------------------------------------------
-- 1. Controlled vocabularies
-- ---------------------------------------------------------------------

CREATE TYPE node_type AS ENUM (
  'work',
  'edition',
  'text_span',
  'lemma',
  'form',
  'motif',
  'person',
  'place',
  'collocate_profile'
);

CREATE TYPE edge_type AS ENUM (
  'appears_in',
  'instantiates',
  'collocates_with',
  'describes',
  'contrasts_with',
  'alludes_to',
  'metaphorises_as',
  'contains',
  'associated_with'
);

CREATE TYPE provenance AS ENUM (
  'structural',
  'reference',
  'pattern',
  'embedding',
  'ai-gated',
  'hand'
);

CREATE TYPE edge_status AS ENUM (
  'candidate',
  'accepted',
  'rejected',
  'disputed'
);

CREATE TYPE evidence_type AS ENUM (
  'textual',
  'structural',
  'statistical',
  'interpretative',
  'reference'
);

-- ---------------------------------------------------------------------
-- 2. Nodes
-- ---------------------------------------------------------------------

CREATE TABLE node (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type node_type NOT NULL,
  key text NOT NULL,
  label text NOT NULL,
  attrs jsonb NOT NULL DEFAULT '{}',
  UNIQUE (type, key)
);

-- A node's type is fundamental to edge validation and subtype tables.
-- Change its type by creating a new node and updating references,
-- not by changing this field in place.

CREATE FUNCTION protect_node_type()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
BEGIN
  IF NEW.type IS DISTINCT FROM OLD.type THEN
    RAISE EXCEPTION
      'node type is immutable (node %: % -> %)',
      OLD.id, OLD.type, NEW.type;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER node_type_immutable
BEFORE UPDATE OF type ON node
FOR EACH ROW
EXECUTE FUNCTION protect_node_type();

-- ---------------------------------------------------------------------
-- 3. Editions and passages
-- ---------------------------------------------------------------------

CREATE TABLE edition (
  node_id bigint PRIMARY KEY REFERENCES node,
  work_id bigint NOT NULL REFERENCES node,
  tcp_id text NOT NULL UNIQUE,
  year int,
  genre text NOT NULL,
  licence text NOT NULL,
  doc_id text NOT NULL UNIQUE
);

CREATE FUNCTION check_edition_nodes()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
DECLARE
  edition_node_type node_type;
  work_node_type node_type;
BEGIN
  SELECT type INTO edition_node_type
    FROM node WHERE id = NEW.node_id;

  SELECT type INTO work_node_type
    FROM node WHERE id = NEW.work_id;

  IF edition_node_type IS DISTINCT FROM 'edition'::node_type THEN
    RAISE EXCEPTION
      'edition.node_id % must refer to an edition node',
      NEW.node_id;
  END IF;

  IF work_node_type IS DISTINCT FROM 'work'::node_type THEN
    RAISE EXCEPTION
      'edition.work_id % must refer to a work node',
      NEW.work_id;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER edition_node_types
BEFORE INSERT OR UPDATE ON edition
FOR EACH ROW
EXECUTE FUNCTION check_edition_nodes();

CREATE TABLE passage (
  node_id bigint PRIMARY KEY REFERENCES node,
  edition_id bigint NOT NULL REFERENCES edition(node_id),
  first_idx int NOT NULL,
  last_idx int NOT NULL CHECK (last_idx >= first_idx),
  UNIQUE (edition_id, first_idx, last_idx)
);

CREATE FUNCTION check_passage_node()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
DECLARE
  passage_node_type node_type;
BEGIN
  SELECT type INTO passage_node_type
    FROM node WHERE id = NEW.node_id;

  IF passage_node_type IS DISTINCT FROM 'text_span'::node_type THEN
    RAISE EXCEPTION
      'passage.node_id % must refer to a text_span node',
      NEW.node_id;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER passage_node_type
BEFORE INSERT OR UPDATE ON passage
FOR EACH ROW
EXECUTE FUNCTION check_passage_node();

-- ---------------------------------------------------------------------
-- 4. Methods and provenance
-- ---------------------------------------------------------------------

CREATE TABLE method (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL,
  version text NOT NULL,
  provenance provenance NOT NULL,
  params jsonb NOT NULL DEFAULT '{}',
  UNIQUE (name, version),
  UNIQUE (id, provenance)
);

-- ---------------------------------------------------------------------
-- 5. Permitted edge types
-- ---------------------------------------------------------------------

CREATE TABLE edge_rule (
  type edge_type NOT NULL,
  src node_type NOT NULL,
  dst node_type NOT NULL,
  PRIMARY KEY (type, src, dst)
);

INSERT INTO edge_rule (type, src, dst) VALUES
  ('appears_in',       'person',           'text_span'),
  ('appears_in',       'place',            'text_span'),
  ('appears_in',       'lemma',            'text_span'),
  ('appears_in',       'form',             'text_span'),

  ('instantiates',     'text_span',        'motif'),

  ('collocates_with',  'lemma',            'lemma'),

  ('describes',        'text_span',        'person'),
  ('describes',        'text_span',        'place'),

  ('contrasts_with',   'motif',            'motif'),
  ('contrasts_with',   'text_span',        'text_span'),

  ('alludes_to',       'text_span',        'text_span'),
  ('alludes_to',       'text_span',        'work'),

  ('metaphorises_as',  'text_span',        'motif'),

  ('contains',         'motif',            'motif'),

  ('associated_with',  'motif',            'lemma'),
  ('associated_with',  'motif',            'collocate_profile');

-- ---------------------------------------------------------------------
-- 6. Edges
-- ---------------------------------------------------------------------

CREATE TABLE edge (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

  src_id bigint NOT NULL REFERENCES node,
  dst_id bigint NOT NULL REFERENCES node,
  type edge_type NOT NULL,

  provenance provenance NOT NULL,
  method_id int NOT NULL,

  -- Score produced by the method, where applicable.
  -- This is not the same as human confidence.
  method_score real
    CHECK (method_score IS NULL OR method_score BETWEEN 0 AND 1),

  -- Human assessment of confidence, where recorded.
  review_confidence real
    CHECK (
      review_confidence IS NULL
      OR review_confidence BETWEEN 0 AND 1
    ),

  status edge_status NOT NULL DEFAULT 'candidate',
  reviewed_by text,

  attrs jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),

  FOREIGN KEY (method_id, provenance)
    REFERENCES method (id, provenance),

  UNIQUE (src_id, dst_id, type, method_id),

  -- An accepted embedding- or AI-derived edge must have been reviewed.
  CONSTRAINT inferred_needs_review CHECK (
    status <> 'accepted'
    OR provenance NOT IN ('embedding', 'ai-gated')
    OR reviewed_by IS NOT NULL
  ),

  -- AI-derived edges must have a recorded method score of at least .7.
  -- The explicit IS NOT NULL is important: CHECK constraints otherwise
  -- accept NULL/UNKNOWN results.
  CONSTRAINT ai_floor CHECK (
    provenance <> 'ai-gated'
    OR (
      method_score IS NOT NULL
      AND method_score >= 0.7
    )
  )
);

CREATE INDEX edge_dst_type_idx ON edge (dst_id, type);
CREATE INDEX edge_src_type_idx ON edge (src_id, type);
CREATE INDEX edge_status_idx ON edge (status);

CREATE FUNCTION check_edge_types()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
      FROM edge_rule r
      JOIN node s ON s.id = NEW.src_id
      JOIN node d ON d.id = NEW.dst_id
     WHERE r.type = NEW.type
       AND r.src = s.type
       AND r.dst = d.type
  ) THEN
    RAISE EXCEPTION
      'edge type % not allowed between nodes % and %',
      NEW.type, NEW.src_id, NEW.dst_id;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER edge_types
BEFORE INSERT OR UPDATE ON edge
FOR EACH ROW
EXECUTE FUNCTION check_edge_types();

-- ---------------------------------------------------------------------
-- 7. Evidence
-- ---------------------------------------------------------------------

-- Evidence is separate from edges: one edge may have multiple
-- supporting evidence records.
--
-- Textual and interpretative evidence require a passage and quotation.
-- Structural, statistical and reference evidence may instead use
-- source_ref and/or evidence_attrs.
--
-- A quotation, whenever supplied, must be tied to a passage and must
-- match the current normalised token sequence exactly.

CREATE TABLE evidence (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

  edge_id bigint NOT NULL
    REFERENCES edge ON DELETE CASCADE,

  evidence_type evidence_type NOT NULL,

  passage_id bigint
    REFERENCES passage,

  quote text,

  source_ref text,

  evidence_attrs jsonb NOT NULL DEFAULT '{}',

  reviewer text,
  created_at timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT textual_evidence_requires_quote CHECK (
    evidence_type NOT IN ('textual', 'interpretative')
    OR (
      passage_id IS NOT NULL
      AND quote IS NOT NULL
      AND char_length(quote) >= 20
    )
  ),

  CONSTRAINT quote_requires_passage CHECK (
    quote IS NULL OR passage_id IS NOT NULL
  ),

  CONSTRAINT evidence_requires_source CHECK (
    passage_id IS NOT NULL
    OR source_ref IS NOT NULL
    OR evidence_attrs <> '{}'::jsonb
  )
);

CREATE INDEX evidence_edge_idx ON evidence (edge_id);
CREATE INDEX evidence_passage_idx ON evidence (passage_id);
CREATE INDEX evidence_type_idx ON evidence (evidence_type);

-- ---------------------------------------------------------------------
-- 8. Passage text and quotation validation
-- ---------------------------------------------------------------------

-- Reconstruct the stored, normalised quotation from public.tokens.
-- This deliberately uses the corpus's existing tokenisation and
-- normalisation. It does not attempt diplomatic transcription.

CREATE FUNCTION passage_text(p bigint)
RETURNS text
LANGUAGE sql
STABLE
AS $$
  SELECT string_agg(t.token, ' ' ORDER BY t.token_idx)
    FROM kg.passage s
    JOIN kg.edition e
      ON e.node_id = s.edition_id
    JOIN public.tokens t
      ON t.doc_id = e.doc_id
     AND t.token_idx BETWEEN s.first_idx AND s.last_idx
   WHERE s.node_id = p
  HAVING count(*) = max(s.last_idx - s.first_idx + 1);
$$;

CREATE FUNCTION check_quote()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
BEGIN
  IF NEW.quote IS NOT NULL
     AND NEW.quote IS DISTINCT FROM passage_text(NEW.passage_id) THEN
    RAISE EXCEPTION
      'quotation does not match the tokens of passage %',
      NEW.passage_id;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER quote_matches
BEFORE INSERT OR UPDATE ON evidence
FOR EACH ROW
EXECUTE FUNCTION check_quote();

-- ---------------------------------------------------------------------
-- 9. Freeze cited passage ranges
-- ---------------------------------------------------------------------

-- Once a passage has been cited, its token range and edition association
-- cannot be changed. Create a new passage node if a different range
-- is needed.

CREATE FUNCTION protect_passage()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
BEGIN
  IF EXISTS (
    SELECT 1
      FROM evidence
     WHERE passage_id = OLD.node_id
  ) THEN
    RAISE EXCEPTION
      'passage % is cited by evidence; its range is frozen',
      OLD.node_id;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER cited_passage
BEFORE UPDATE ON passage
FOR EACH ROW
EXECUTE FUNCTION protect_passage();

-- ---------------------------------------------------------------------
-- 10. Stale evidence report
-- ---------------------------------------------------------------------

-- Reports quotations that no longer match their token ranges.
-- Non-quotation evidence is intentionally excluded.

CREATE FUNCTION stale_evidence()
RETURNS TABLE (
  evidence_id bigint,
  doc_id text,
  quote text
)
LANGUAGE sql
STABLE
AS $$
  SELECT
    v.id,
    e.doc_id,
    v.quote
  FROM kg.evidence v
  JOIN kg.passage p
    ON p.node_id = v.passage_id
  JOIN kg.edition e
    ON e.node_id = p.edition_id
  WHERE v.quote IS NOT NULL
    AND v.quote IS DISTINCT FROM kg.passage_text(p.node_id);
$$;

-- ---------------------------------------------------------------------
-- 11. Require at least one evidence record per edge
-- ---------------------------------------------------------------------

-- This is deferred so an edge and its evidence can be inserted in the
-- same transaction.

CREATE FUNCTION require_evidence()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
DECLARE
  edge_to_check bigint;
BEGIN
  IF TG_TABLE_NAME = 'edge' THEN

    edge_to_check := NEW.id;

    IF EXISTS (
      SELECT 1 FROM edge WHERE id = edge_to_check
    )
    AND NOT EXISTS (
      SELECT 1 FROM evidence WHERE edge_id = edge_to_check
    ) THEN
      RAISE EXCEPTION
        'edge % has no evidence',
        edge_to_check;
    END IF;

  ELSIF TG_TABLE_NAME = 'evidence' THEN

    -- Check the old edge when evidence is deleted or moved.
    edge_to_check := OLD.edge_id;

    IF EXISTS (
      SELECT 1 FROM edge WHERE id = edge_to_check
    )
    AND NOT EXISTS (
      SELECT 1 FROM evidence WHERE edge_id = edge_to_check
    ) THEN
      RAISE EXCEPTION
        'edge % has no evidence',
        edge_to_check;
    END IF;

    -- On UPDATE, also check the new edge.
    IF TG_OP = 'UPDATE' THEN
      edge_to_check := NEW.edge_id;

      IF EXISTS (
        SELECT 1 FROM edge WHERE id = edge_to_check
      )
      AND NOT EXISTS (
        SELECT 1 FROM evidence WHERE edge_id = edge_to_check
      ) THEN
        RAISE EXCEPTION
          'edge % has no evidence',
          edge_to_check;
      END IF;
    END IF;

  END IF;

  RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER edge_has_evidence
AFTER INSERT OR UPDATE ON edge
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION require_evidence();

CREATE CONSTRAINT TRIGGER evidence_not_orphaned
AFTER DELETE OR UPDATE ON evidence
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION require_evidence();

-- An accepted instantiates or metaphorises_as edge needs textual evidence
-- from its own source passage. Candidates may still be incomplete.

CREATE FUNCTION require_source_quote()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = kg
AS $$
DECLARE
  ids bigint[];
  bad bigint;
BEGIN
  IF TG_TABLE_NAME = 'edge' THEN
    ids := ARRAY[NEW.id];
  ELSIF TG_OP = 'UPDATE' THEN
    ids := ARRAY[OLD.edge_id, NEW.edge_id];
  ELSE
    ids := ARRAY[OLD.edge_id];
  END IF;

  SELECT e.id INTO bad
    FROM edge e
   WHERE e.id = ANY (ids)
     AND e.status = 'accepted'
     AND e.type IN ('instantiates', 'metaphorises_as')
     AND NOT EXISTS (
       SELECT 1 FROM evidence v
        WHERE v.edge_id = e.id
          AND v.evidence_type = 'textual'
          AND v.passage_id = e.src_id
     )
   LIMIT 1;

  IF bad IS NOT NULL THEN
    RAISE EXCEPTION
      'accepted edge % needs a textual quotation from its source passage', bad;
  END IF;

  RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER edge_has_source_quote
AFTER INSERT OR UPDATE ON edge
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION require_source_quote();

CREATE CONSTRAINT TRIGGER evidence_keeps_source_quote
AFTER DELETE OR UPDATE ON evidence
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION require_source_quote();

-- ---------------------------------------------------------------------
-- 12. Aliases
-- ---------------------------------------------------------------------

CREATE TABLE alias (
  alias text NOT NULL,
  node_id bigint NOT NULL REFERENCES node,
  source text NOT NULL,
  PRIMARY KEY (alias, node_id)
);

CREATE INDEX alias_lookup_idx ON alias (alias);

-- ---------------------------------------------------------------------
-- 13. Accepted evidence view
-- ---------------------------------------------------------------------

-- One row per evidence record supporting an accepted edge.
-- Passage and edition fields are nullable because some evidence
-- is statistical, structural or reference-based rather than textual.

CREATE VIEW public_evidence AS
  SELECT
    e.id AS edge_id,

    s.key AS source,
    e.type,
    d.key AS target,

    e.provenance,
    m.name AS method,
    m.version,

    e.method_score,
    e.review_confidence,
    e.reviewed_by,

    e.status,
    e.attrs AS edge_attrs,

    v.id AS evidence_id,
    v.evidence_type,
    v.quote,
    v.source_ref,
    v.evidence_attrs,
    v.reviewer AS evidence_reviewer,
    v.created_at AS evidence_created_at,

    ed.tcp_id,
    ed.year,
    ed.doc_id,

    p.first_idx,
    p.last_idx

  FROM kg.edge e

  JOIN kg.node s
    ON s.id = e.src_id

  JOIN kg.node d
    ON d.id = e.dst_id

  JOIN kg.method m
    ON m.id = e.method_id

  JOIN kg.evidence v
    ON v.edge_id = e.id

  LEFT JOIN kg.passage p
    ON p.node_id = v.passage_id

  LEFT JOIN kg.edition ed
    ON ed.node_id = p.edition_id

  WHERE e.status = 'accepted';

COMMIT;
