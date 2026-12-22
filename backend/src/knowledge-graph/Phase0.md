# Phase 0 design: extreme bodily whiteness knowledge graph

Draft for review, 22 December 2026

## Summary

Version 0 is a PostgreSQL graph over 86 EEBO-TCP editions (85 works, about 17.3 million words, printings of 1539–1699). The schema refuses an edge whose quotation is missing or does not match the source text. No texts are loaded yet.

## Scope and terms

The graph records how texts describe bodies. It does not diagnose historical people, so three things stay separate:

| Motif | Meaning | Note |
| --- | --- | --- |
| congenital-whiteness | A person described as born white, especially against familial or national expectation | “Albinism” is our analytic label, not automatically the text’s claim |
| extreme-whiteness | Bodily whiteness marked as exceptional | Includes praise formulas, which need a referent tag |
| pallor, blanching | Lasting or passing loss of colour | Fear, sickness, death, love |

Each `instantiates` or `metaphorises_as` edge carries three attributes in `attrs`: **referent** (literal body, figurative body, non-bodily), **duration** (congenital, habitual, transient) and **valence** (praise, wonder, stigma, neutral, mixed). Snow, ivory, alabaster and marble are motif nodes under `contains`.

## Nodes

The types are work, edition, text\_span, lemma, form, motif, person, place and collocate\_profile. Every node has a stable key, such as `A71307:p.0042`. A span keeps two texts: `text` (diplomatic, used for quotation checks) and `norm_text` (search only).

## Edges

| Edge | From → to |
| --- | --- |
| appears\_in | person, place, lemma, form → span |
| instantiates, metaphorises\_as | span → motif |
| collocates\_with | lemma → lemma |
| describes | span → person, place |
| contrasts\_with | motif → motif, span → span |
| alludes\_to | span → span, work |
| contains | motif → motif |
| associated\_with | motif → lemma, collocate profile |

Two changes from the plan: `associated_with` is added because Phase 2 uses it, and text structure (work contains span) is read from the span table through the `structural_edge` view, since it has no quotation to offer.

Provenance classes are structural, reference, pattern, embedding, ai-gated and hand. Each edge also names a versioned method.

## Evidence rules

1. Every edge row needs at least one quotation of 20 characters or more, checked when the transaction commits.
2. The quotation must equal the span text at the stored character offsets. Offsets count Unicode code points, so convert them in a JavaScript front end.
3. Cited span text is frozen. A new transcription means new spans.
4. Embedding and ai-gated edges cannot be accepted without a named reviewer. AI proposals below 0.7 confidence are refused.
5. Edges start as `candidate`; rejected ones are kept. Only accepted edges appear in `public_evidence`.
6. A collocation edge stores its statistic, window and corpus slice in `attrs`, plus at least one example quotation.

Confidence means the reviewer’s or method’s certainty that the edge holds. It is not motif strength. The limit on which nodes an AI may propose belongs in the Phase 3 pipeline, not in the schema.

## Initial corpus

Titles were chosen by hand for bodily description, matched to the TCP catalogue, downloaded and counted for whiteness terms. **Tier 1** (6 editions) has passages directly on congenital or anomalous whiteness. **Tier 2** (19) has at least 3 term hits per 10,000 words. **Tier 3** (61) is the rest. Counts are raw word matches, not verified motif instances. The full list, with hashes and source links, is in `corpus_v0.csv`.

### Tier 1 anchors

- **Purchas, Pilgrimes part 2 (1625, A71307)**, on the Dondos of Loango: “These are as white as any white man.”
- **Boyle, Colours (1664, A28975)** quotes that passage, giving a first `alludes_to` chain. The two are not independent witnesses.
- **Heliodorus, Æthiopian historie (1569, A02897)**: “thou werte borne white, whiche colour is ſtrange amonge the Ethiopians”
- **Bulwer, Anthropometamorphosis (1653, A77798)**: “The Spaniards call theſe Albinos”
- **Ogilby, Africa (1670, A70735)**: “The Portugueſe call theſe white Moors, Albinoes”
- **Ludolf, Ethiopia (1682, A49450)**, on the “Leuc-Ethiopes” or white Ethiopians, citing Pliny.

### All works by genre

- **Medical:** Elyot, Lemnius (two), Vicary, Batman upon Bartholome, Barrough, Huarte, Guillemeau, Crooke, Burton, Paré, Cogan, Ferrand, Bulwer, Sharp.
- **Natural history and philosophy:** Topsell, Pliny, Digby, Browne, Porta, Boyle, Cavendish, and Bulwer’s 1654 reissue (A30109, not counted as a separate work).
- **Travel and geography:** Laudonnière, Raleigh, Linschoten, Leo Africanus, Coryate, Purchas (Pilgrimage; Pilgrimes parts 1 and 2), Lithgow, Herbert, Ligon, Ogilby, Josselyn, Ludolf, Wafer.
- **Romance:** Heliodorus, Lyly, Longus, Greene, Sidney, Spenser, Lodge, Tasso, Achilles Tatius, Ariosto, Ford’s Parismus, Wroth, the Argenis epitome.
- **Drama:** Marlowe, Kyd, Tourneur (two), Webster (two), Jonson, Massinger, Shakespeare First Folio, John Ford (two), Beaumont and Fletcher, Middleton.
- **Poetry:** Golding’s and Sandys’s Ovid, Sidney, Shakespeare (two), Daniel, Marlowe, Drayton, Fletcher’s Purple Island, Donne, Carew, Crashaw, Milton, Herrick, Lovelace, Marvell.
- **Religious:** Foxe, Andrewes, Hall, Adams, Donne, Taylor.

## What the probe showed about ingestion

- **String matches mislead.** Many `albin-` hits are names such as Albinus. Linschoten’s “white Moors” describes a people’s complexion, not albinism. Keep pattern hits as candidates.
- **Markup breaks sentences.** Margin notes sit inside running text. Store them as separate `note` spans so quotations stay continuous.
- **Spelling needs a search copy.** Long s, u/v and i/j variation, line-end hyphens and illegible gaps all affect recall.
- **Large books skew counts.** Foxe and Purchas are very long. Sample or ingest them by section, and report rates as well as totals.
- **Dates are printing dates.** Translations and classical sources need composition dates before any diachronic claim.

## Known gaps and open decisions

- Religious prose is thin, and religious symbolism of whiteness is probably under-covered. Wafer’s longer New Voyage is not in the list; only his short 1699 account is.
- Should Tier 3 works with few hits stay as contrast material, or wait until Phase 3?
- Should the v0.1 target of 200–500 instantiations set a minimum share for congenital whiteness? Such passages are likely to be far rarer than praise and pallor.

## Next step

Write the ingester for the six Tier 1 editions, then hand-label their passages. That will test the span model and the motif definitions before the full corpus is loaded.
