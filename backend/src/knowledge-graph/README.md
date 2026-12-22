# Bootstrap Plan: Literary Knowledge Graph for Extreme Bodily Whiteness / Albinism

**Goal**: A provenance-aware, inspectable knowledge graph over historical English literature, with strong support for the symbolic semantics of extreme bodily whiteness, albinism, pallor, and related motifs. Start small, evidence-first, and expand deliberately.

**Guiding principles**
- Every edge must carry verifiable evidence (literal quotation + source reference).
- Prefer deterministic + high-precision methods before broad AI inference.
- Reuse existing assets (EEBO-TCP, TEI pipelines, MacBERTh, HistoRAG, collocate work).
- Keep the core data model simple (nodes + edges + provenance) so the graph remains queryable and visualisable.
- Solo-developer friendly: ship a usable v0.1 quickly, then iterate.

---

## Phase 0 – Foundations (1–2 weeks)

**Objective**: Decide scope, data model, and tooling so later work is coherent.

- [ ] Define initial corpus scope
  - Suggested: focused EEBO-TCP subset rich in bodily description
    (medical tracts, travel writing, romances, selected drama, religious prose, 1500–1700).
  - Start with 50–150 works rather than the whole EEBO.

- [ ] Finalise core node types (v0)
  - Text units: work, edition, text-span (paragraph / scene / speech)
  - Lexical: lemma, form
  - Motif: extreme-whiteness, albinism, pallor, blanching, snow/ivory/marble metaphors, etc.
  - Character / person (minimal at first)
  - Place (optional in v0)

- [ ] Finalise core edge types + provenance classes
  - Edge types: appears_in, instantiates, collocates_with, describes, contrasts_with, alludes_to, metaphorises_as
  - Provenance: structural | reference | pattern | embedding | ai-gated | hand

- [ ] Choose storage
  - Nodes + edges in Postgres (or SQLite for pure local)
  - Optional: LanceDB / Parquet / Zarr for embeddings and large span features
  - Alias / resolution table for variant names and spellings

- [ ] Decide evidence rules
  - Minimum quotation length
  - Required fields on every edge (source ref, excerpt, confidence, provenance, method)

**Deliverable**: Short design doc + empty schema.

---

## Phase 1 – Structural Skeleton + Seed Motifs (2–3 weeks)

**Objective**: A navigable graph that already contains real text structure and high-precision motif seeds.

1. Ingest selected EEBO-TCP / TEI works
   - Preserve hierarchy (work → text units)
   - Store clean text spans with stable IDs and source references

2. Build structural edges
   - work contains text-span, sequential ordering, etc. (pure code)

3. Create seed motif nodes
   - Hand-curate or semi-automatically extract a high-precision seed set of passages that clearly instantiate extreme bodily whiteness / albinism / marked pallor.

4. Link seeds
   - `text-span` —instantiates→ `motif:extreme-whiteness` (and related motifs)
   - Attach the exact quotation as evidence

5. Basic entity resolution for the seed set
   - Simple alias table for the most frequent character/person names appearing in the seeds

**Deliverable**: Queryable graph with structural hierarchy + a few hundred high-quality motif instantiations. Can already answer “show me every clear instance of extreme bodily whiteness in this corpus.”

---

## Phase 2 – Lexical & Collocate Layer (2–4 weeks)

**Objective**: Connect the motif layer to language using your existing strengths.

- Run (or reuse) MacBERTh-based vocabulary discovery and collocate profiles around the seed set and key lemmas (*white*, *pale*, *blanch*, *snow*, *ivory*, *marble*, *ghost*, *albin-*, etc.).
- Create lemma and collocate-profile nodes.
- Add edges:
  - lemma collocates_with lemma (with statistical evidence)
  - text-span contains lemma
  - motif associated_with lemma / collocate profile
- Store embedding vectors (MacBERTh or derived) for later semantic expansion.
- Optional: simple diachronic slicing if your existing pipelines support it.

**Deliverable**: Ability to move from a motif → its linguistic realisations → concrete passages, all with evidence.

---

## Phase 3 – Controlled Expansion + Light AI (3–6 weeks)

**Objective**: Grow coverage without destroying precision.

1. Pattern-based expansion
   - High-precision regex / dependency / frame patterns for bodily description + colour/whiteness terms.

2. Embedding-based retrieval
   - Use seed passages as queries against the corpus (HistoRAG-style or direct vector search).
   - Human or semi-automatic review before promoting to the main graph.

3. Gated AI proposals (optional but powerful)
   - Model may only propose from a candidate list of existing nodes.
   - Must return a literal quotation that can be verified by code.
   - Fixed relation vocabulary + confidence floor.
   - Everything that fails the gates is discarded or sent to a review queue.

4. Minimal character / person layer
   - Resolve the most frequent names that co-occur with the motif seeds.

**Deliverable**: Graph that is significantly larger but still inspectable. Most edges still carry strong evidence.

---

## Phase 4 – First Interactive View (parallel or after Phase 2)

**Objective**: Make the graph explorable the way Firmament is.

- Simple Three.js (or Deck.gl / custom) point-cloud or force layout.
- Colour by node type or motif strength.
- Click node → show connected constellation + evidence inspector.
- Basic layout modes: chronological, motif-centric, work-centric.
- Filters for provenance class and edge type.
- Pathfinding between two nodes (shortest evidence-backed path).

Start with a 2D or simple 3D view; polish later.

**Deliverable**: A usable web interface that already feels like a research instrument rather than a static database.

---

## Phase 5 – Hardening & Research Workflow (ongoing)

- Alias / entity resolution improvements (especially variant Early Modern spellings).
- Private research layer for hypotheses and rejected readings.
- Export to TEI, RDF, or simple CSV/JSON for citation.
- Integration with your existing HistoRAG / semantic search tools.
- Documentation of every major design decision and known limitations (Firmament-style transparency).
- Periodic quality audits (sample edges, check evidence fidelity).

---

## Suggested Tech Stack (aligned with your current work)

| Layer              | Suggestion                          | Notes |
|--------------------|-------------------------------------|-------|
| Source texts       | EEBO-TCP + your TEI pipelines       | Already in progress |
| Embeddings         | MacBERTh + existing collocate work  | Core strength |
| Graph storage      | Postgres (nodes, edges, provenance) | Simple, reliable |
| Vector / features  | LanceDB, Parquet, or Zarr           | Matches your infrastructure preferences |
| Backend            | Python (FastAPI) or TypeScript      | Whichever you prefer for speed |
| Frontend           | SolidJS or plain TS + Three.js      | You have SolidJS experience |
| Evidence verification | Simple string / span matching    | Non-negotiable |

---

## Success Criteria for v0.1 (ship target)

- [ ] Structural hierarchy for the initial corpus is complete
- [ ] ≥ 200–500 high-precision motif instantiations with real quotations
- [ ] Lexical / collocate layer connected to the motifs
- [ ] Every public edge has inspectable evidence
- [ ] Basic interactive view that lets you fly/select/filter
- [ ] Clear documentation of what is deterministic vs inferred

---

## Risks & Mitigations

- **Entity resolution hell** → Start extremely narrow; expand only what is needed for the motif work.
- **AI noise** → Keep the gates strict; prefer pattern + embedding retrieval first.
- **Scope creep** → Protect the “extreme bodily whiteness” focus; other motifs can wait.
- **Evidence fatigue** → Automate verification as much as possible; human review only on the promotion queue.


