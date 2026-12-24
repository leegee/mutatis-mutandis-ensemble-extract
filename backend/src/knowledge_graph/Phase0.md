# Phase 0 design: extreme bodily whiteness knowledge graph

**Draft for review, 22 December 2026**

## Summary

Version 0 is a `kg` schema inside the existing PostgreSQL corpus database, covering a proposed 86 EEBO-TCP editions (85 works, approximately 17.3 million words, printings of 1539–1699).

Text remains in `public.tokens`; the graph stores token ranges and evidence supporting its relationships. It does not duplicate the corpus text.

The initial schema is defined in `kg_schema.sql`.

The six Tier 1 editions are an initial test case for validating ingestion, evidence storage, motif classification and graph queries. They are not a separate corpus or the intended limit of the first implementation.

## 1. Scope and terminology

The graph records how historical texts describe bodies and how those descriptions participate in wider literary and cultural meanings.

It does not diagnose historical people. In particular, *albinism* is a modern analytical category and must not automatically be attributed to historical descriptions of whiteness.

### Initial motif distinctions

| Motif | Meaning | Notes |
|---|---|---|
| `congenital-whiteness` | A person described as born white, particularly in contrast with familial or population expectations | Potentially relevant to albinism; not itself a diagnosis |
| `extreme-whiteness` | Bodily whiteness explicitly marked as exceptional | Includes praise formulas; requires referent classification |
| `pallor` | Loss or absence of normal bodily colour | May be enduring or transient |
| `blanching` | A change towards whiteness or paleness | Often associated with fear, sickness, death or emotion |

Snow, ivory, alabaster and marble are initially treated as related metaphorical motifs or descriptive comparisons, rather than automatically as instances of bodily whiteness.

### Interpretative dimensions

Each `instantiates` or `metaphorises_as` relationship should support the following classifications in its attributes:

**Referent**
- `literal-body`
- `figurative-body`
- `non-bodily`

**Duration**
- `congenital`
- `habitual`
- `transient`
- `unspecified`

**Valence**
- `praise`
- `wonder`
- `stigma`
- `neutral`
- `mixed`
- `unspecified`

These classifications describe different aspects of a passage and should not be collapsed into a single category.

The model should also allow the physical feature being described to be distinguished from its interpretation. For example, congenital bodily whiteness is an observation; its representation as wondrous, pathological or threatening is an interpretation.

The graph should preserve this distinction rather than treating a modern analytical classification as something necessarily asserted by the original author.

Further physical-feature distinctions (skin, hair, eyes, generalised pallor and so on) can be introduced as the motif vocabulary develops.

## 2. Nodes

The initial node types are:

- `work`
- `edition`
- `text_span`
- `lemma`
- `form`
- `motif`
- `person`
- `place`
- `collocate_profile`

Every node has a stable key.

A `text_span` node represents a passage within an edition. Its token range is held in `kg.passage`, with no separate copy of the text.

### Structural hierarchy — deferred

The initial implementation does not attempt to reconstruct the internal structural hierarchy of texts (chapters, paragraphs, scenes, speeches, headings, marginal notes and similar units).

This is a known limitation and a future development task.

For now, token positions provide the means of identifying passages. The existing `token.token_idx` values will eventually be used to locate those passages within the original source text/XML.

The eventual objective is to recover structural context where possible, but this should not be a prerequisite for the initial graph.

## 3. Link to the corpus database

| Graph | Corpus | Link |
|---|---|---|
| `kg.edition` | `documents` | `doc_id`, assumed to match the TCP ID |
| `kg.passage` | `tokens` | First and last `token_idx` |
| Lemma nodes | `token` | `canonical`, created only for lemmas under study |

There are no foreign keys into the corpus tables, so deletion and re-ingestion can continue to work as before.

After re-ingestion, `kg.stale_evidence()` identifies cited passages whose quotations no longer match their token ranges.

This initially checks cited passages only.

The assumed correspondence between `doc_id` and TCP ID must be confirmed against the actual database schema.

## 4. Edges

Initial relationship types:

| Edge | From → to |
|---|---|
| `appears_in` | Person, place, lemma, form → text_span |
| `instantiates` | text_span → motif |
| `metaphorises_as` | text_span → motif |
| `collocates_with` | lemma → lemma |
| `describes` | text_span → person, place |
| `contrasts_with` | motif → motif, text_span → text_span |
| `alludes_to` | text_span → text_span, work |
| `contains` | motif → motif |
| `associated_with` | motif → lemma, collocate_profile |

`associated_with` is included because Phase 2 requires a way of connecting motifs to linguistic realisations and collocate profiles.

The `contains` relationship describes motif relationships, such as snow or ivory being associated with a broader whiteness motif. It is not interchangeable with `associated_with`.

### Textual dependence

The graph should eventually be able to record relationships between accounts and descriptions, including:

- Direct observation or account.
- Quotation or repetition of an earlier account.
- Translation.
- Compilation.
- Independent description.

This is particularly important for the initial Purchas/Boyle example: the two passages are not independent witnesses.

Textual dependence can initially be represented through `alludes_to` and appropriate edge attributes, with more detailed relationship types introduced if required.

## 5. Provenance

Every edge must identify its provenance class and the versioned method responsible for creating it.

Initial provenance classes:

- `structural`
- `reference`
- `pattern`
- `embedding`
- `ai-gated`
- `hand`

These describe how a relationship was identified, not how certain it is.

### Confidence and review

Confidence means the researcher's or method's assessment of whether the relationship holds. It does not represent motif strength.

The implementation should distinguish:

- `method_score`: a computational score, where applicable.
- `review_confidence`: a researcher's assessment.
- `status`: `candidate`, `accepted`, `rejected` or `disputed`.

Scores from different methods should not automatically be treated as comparable probabilities.

Embedding and AI-gated edges cannot be accepted without a named reviewer.

AI proposals below 0.7 confidence are refused.

The restriction on which existing nodes an AI system may propose belongs in the Phase 3 pipeline, not in the database schema.

Rejected relationships are retained for audit and research purposes. Only accepted relationships appear in the public evidence view.

## 6. Evidence model

Edges and their supporting evidence are separate entities.

This allows one relationship to have multiple supporting passages, and one passage to support multiple relationships.

### Edge

An edge records:

- Source node.
- Target node.
- Relationship type.
- Status.
- Provenance.
- Method and method version.
- Confidence information.
- Relationship-specific attributes.

### Evidence

An evidence record is associated with an edge and records the material supporting that relationship.

Initial evidence fields:

- `evidence_id`
- `edge_id`
- `evidence_type`
- `passage_id` (leads to `doc_id` and the token range)
- `quote`
- `source_ref` (where available)
- `evidence_attrs`
- `reviewer`
- `created_at`

Evidence types should distinguish textual, structural, statistical and interpretative support.

A single edge may have multiple evidence records.

### Evidence rules

1. Every edge must have at least one supporting evidence record.
2. Every evidence record must identify its source or supporting data.
3. Textual evidence must include a quotation of at least 20 characters.
4. The quotation must equal the relevant passage's tokens joined by single spaces, using the existing ingestion normalisation.
5. The quotation must be checked against the token range when it is written.
6. Token ranges are frozen when evidence is recorded. Later changes to the underlying tokens are reported by `kg.stale_evidence()`, not silently accepted.
7. Embedding and AI-gated relationships require a named reviewer before acceptance.
8. Rejected relationships and their evidence are retained.
9. Only accepted relationships appear in `public_evidence`.
10. Collocation relationships must record their statistic, window and corpus slice, together with at least one illustrative example quotation.
11. An accepted `instantiates` or `metaphorises_as` relationship requires textual evidence from its own source passage.

The database enforces rule 11. The statistical requirements in rule 10 are not yet enforced.

### Quotation representation

The initial implementation uses the existing normalised token representation.

It does not introduce a second quotation-normalisation system or attempt to preserve diplomatic transcription independently of ingestion.

The stored quotation is the relevant token range joined by single spaces.

The original source text/XML remains authoritative for publication and diplomatic transcription.

The existing `token.token_idx` values will eventually provide the means of locating the passage in the source text/XML.

This leaves exact source reconstruction and structural location as future development work rather than expanding the initial schema.

### Evidence verification

`kg.stale_evidence()` checks whether stored quotations continue to correspond to their cited token ranges.

Future extensions may also check:

- Missing documents.
- Changed source files.
- Changed tokenisation versions.
- Changed source locations.

These are not prerequisites for the initial implementation.

### Relation-specific validation

Evidence requirements should reflect the relationship being asserted.

For example:

| Relationship | Supporting evidence |
|---|---|
| `appears_in` | Source and token or structural locator |
| `instantiates` | Textual quotation and interpretative classification |
| `metaphorises_as` | Textual quotation and metaphorical interpretation |
| `collocates_with` | Statistical result, parameters and example passages |
| `alludes_to` | Supporting textual comparison and source references |
| `contains` | Motif classification and rationale |

A generic `attrs` JSONB field provides flexibility, but should not be the only mechanism for validating relationship-specific requirements.

## 7. Initial corpus

The proposed corpus contains 86 EEBO-TCP editions representing 85 works, with approximately 17.3 million words and printing dates from 1539 to 1699.

Titles were selected manually for their potential relevance to bodily description, matched against the TCP catalogue, downloaded and counted for whiteness-related terms.

### Corpus tiers

| Tier | Editions | Selection criterion |
|---|---:|---|
| Tier 1 | 6 | Passages directly concerning congenital or anomalous whiteness |
| Tier 2 | 19 | At least 3 relevant term hits per 10,000 words |
| Tier 3 | 61 | Remaining selected works |

Counts are raw word matches, not verified motif instances.

The full list, including hashes and source links, is in `corpus_v0.csv`.

### Tier 1 anchors

The six Tier 1 editions are an initial test set for the graph implementation.

- **Purchas, Pilgrimes part 2 (1625, A71307)**, on the Dondos of Loango: "These are as white as any white man."
- **Boyle, Colours (1664, A28975)** quotes the Purchas passage, providing an initial example of textual dependence. These are not independent witnesses.
- **Heliodorus, Æthiopian historie (1569, A02897)**: "thou werte borne white, whiche colour is ſtrange amonge the Ethiopians"
- **Bulwer, Anthropometamorphosis (1653, A77798)**: "The Spaniards call theſe Albinos"
- **Ogilby, Africa (1670, A70735)**: "The Portugueſe call theſe white Moors, Albinoes"
- **Ludolf, Ethiopia (1682, A49450)**, on the "Leuc-Ethiopes" or white Ethiopians, citing Pliny.

These provide a useful range of test cases: comparative bodily description, congenital whiteness, explicit historical terminology and classical-source transmission.

The test set is intended to validate the data model and evidence workflow, not to establish the eventual distribution of motifs across the corpus.

### Works by genre

**Medical:** Elyot, Lemnius (two), Vicary, Batman upon Bartholome, Barrough, Huarte, Guillemeau, Crooke, Burton, Paré, Cogan, Ferrand, Bulwer, Sharp.

**Natural history and philosophy:** Topsell, Pliny, Digby, Browne, Porta, Boyle, Cavendish, and Bulwer's 1654 reissue (A30109, not counted as a separate work).

**Travel and geography:** Laudonnière, Raleigh, Linschoten, Leo Africanus, Coryate, Purchas (Pilgrimage; Pilgrimes parts 1 and 2), Lithgow, Herbert, Ligon, Ogilby, Josselyn, Ludolf, Wafer.

**Romance:** Heliodorus, Lyly, Longus, Greene, Sidney, Spenser, Lodge, Tasso, Achilles Tatius, Ariosto, Ford's Parismus, Wroth, the Argenis epitome.

**Drama:** Marlowe, Kyd, Tourneur (two), Webster (two), Jonson, Massinger, Shakespeare First Folio, John Ford (two), Beaumont and Fletcher, Middleton.

**Poetry:** Golding's and Sandys's Ovid, Sidney, Shakespeare (two), Daniel, Marlowe, Drayton, Fletcher's Purple Island, Donne, Carew, Crashaw, Milton, Herrick, Lovelace, Marvell.

**Religious:** Foxe, Andrewes, Hall, Adams, Donne, Taylor.

### Corpus limitations

- Religious prose is relatively thin; religious symbolism of whiteness may be under-represented.
- Wafer's longer New Voyage is not included; only his short 1699 account is present.
- Tier 3 works may be useful as contrast material even where they have few initial keyword hits.
- Printing dates are not necessarily composition dates. Translations and classical sources require separate chronological treatment before diachronic conclusions can be drawn.

## 8. What the ingestion probe showed

- **String matches mislead.** Many `albin-` hits are names such as Albinus. Linschoten's "white Moors" describes a people's complexion, not necessarily albinism. Pattern hits must remain candidates.
- **Notes interrupt passages.** `ingest.py` keeps most marginal notes inline, so a quotation may include them.
- **Spelling affects recall.** Tokens retain long s, so searches must allow for this, as well as u/v and i/j variation and illegible gaps.
- **Long books may be skipped.** EEBO files exceeding `MAX_TOKENS_IN_DOC` are not loaded, and the configured year range also applies. Purchas part 2 has approximately 1.3 million tokens.
- **Windowed loading drops context.** `--windows` keeps only text near seed terms. Core editions must be loaded without it.
- **Partial loads can persist.** Metadata and tokens are copied separately, so a failed token copy may leave a document that subsequent runs skip.
- **Dates are printing dates.** Translations and classical sources need composition dates before diachronic claims are made.

## 9. Future research dimensions

These are acknowledged as future extensions rather than requirements for the initial schema.

### Chronology and transmission

Eventually distinguish:

- Composition date.
- Translation date.
- Printing date.
- Edition date.
- Date of an earlier source being quoted or adapted.

This will be important for investigating the transmission of classical and medieval descriptions.

### Related motifs

The graph should be capable of expanding beyond the initial focus without conflating related motifs with albinism.

Potential research relationships include:

- White skin and white hair.
- White hair and old age.
- Whiteness and divinity.
- Whiteness and death.
- Whiteness and monstrosity.
- Whiteness and foreignness.
- Whiteness and beauty.
- Whiteness and fear.

These relationships may explain the wider symbolic environment in which extraordinary bodily whiteness was interpreted.

## 10. Open decisions and known gaps

- Should Tier 3 works with few hits remain as contrast material, or wait until Phase 3?
- How should the motif vocabulary distinguish physical features from interpretative categories as it expands?
- What is the most reliable future method of recovering structural hierarchy and source locations from TEI/XML?
- How should textual dependence be represented in greater detail?
- How should the graph accommodate composition, translation and printing dates without confusing them?
- How should the initial corpus be supplemented to improve religious-prose coverage?

The 200–500 target for motif instantiations should apply to the broader motif family, not to congenital whiteness alone.

Congenital-whiteness passages are likely to be substantially rarer. A more meaningful target is exhaustive identification and review of plausible instances within the initial corpus.

## 11. Next step: six-edition prototype

Load the six Tier 1 editions with `ingest.py`.

Confirm their `doc_id` values, token limits and successful ingestion before proceeding.

Use them to test:

1. Token-range passage identification.
2. Quotation extraction and verification using existing normalisation.
3. Multiple evidence records supporting individual edges.
4. Multiple edges supported by the same passage.
5. Motif classification and interpretative attributes.
6. Candidate, accepted, rejected and disputed relationships.
7. Textual dependence between Purchas and Boyle.
8. Basic graph queries returning passages with their supporting evidence.
9. `kg.stale_evidence()` after a controlled token change or re-ingestion test.

The six editions should establish whether the schema works with real corpus material before the remaining corpus is loaded.

Structural hierarchy recovery, source/XML quotation reconstruction and richer chronological metadata remain explicitly deferred.

## 12. Initial implementation deliverables

- `kg_schema.sql`
- PostgreSQL `kg` schema with nodes, edges and evidence.
- Stable node identifiers and relationship types.
- Evidence validation and `kg.stale_evidence()`.
- `public_evidence` view exposing accepted, evidence-backed relationships.
- Six-edition test corpus loaded and validated.
- A small set of hand-reviewed motif instances and working research queries.

The objective is a minimal, inspectable and reproducible knowledge graph that can grow without requiring a redesign of the underlying corpus infrastructure.
