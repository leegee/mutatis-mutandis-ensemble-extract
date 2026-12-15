# MacBERTh adaptation for Middle English

## Vocabulary-extension tokenizer tests

The three candidate sets were tested against the original MacBERTh tokenizer using the complete normalised CME corpus.

Each candidate set contained 500 entries. The tests confirmed that:

- All 500 entries were added successfully.
- Every candidate was represented by exactly one token in both ordinary and pre-tokenised encoding.
- All entries remained single tokens after saving and reloading the tokenizer.
- The original 30,000 vocabulary entries retained their original token IDs.
- Each variant was saved to a separate tokenizer directory; the original tokenizer was not modified.

### Measured corpus-wide results

The test used the same whitespace-pretokenised counting procedure for the original and extended tokenizers.

| Measure | Original | A: Overall | B: Thorn/yogh | C: Combined |
|---|---:|---:|---:|---:|
| Vocabulary size | 30,000 | 30,500 | 30,500 | 30,500 |
| Whitespace-delimited words | 17,666,794 | 17,666,794 | 17,666,794 | 17,666,794 |
| WordPiece tokens | 29,027,999 | 26,392,703 | 27,377,028 | 26,457,558 |
| Mean pieces per word | 1.6431 | 1.4939 | 1.5496 | 1.4976 |
| Tokens saved | — | 2,635,296 | 1,650,971 | 2,570,441 |
| Reduction in tokens | — | 9.08% | 5.69% | 8.86% |
| Candidates successfully represented by one token | — | 500/500 | 500/500 | 500/500 |

The measured savings are close to the candidate-generation estimates, although the two sets of figures are not identical because they use different counting procedures.

Set A produces the largest reduction in token count. Set C achieves approximately 97.5% of A's measured savings while reserving half of its entries for thorn/yogh forms.

Set B is less effective as a general vocabulary extension, saving approximately 984,000 fewer tokens than A.

These results demonstrate improved tokenisation efficiency, not improved semantic performance. The new vocabulary entries still require meaningful embedding initialisation and continued MLM training.

The word and token counts above belong to the corpus and counting procedure used for these tokenizer tests. They should not be assumed to describe the final annotation-filtered CME training corpus prepared subsequently.

## Planned experiments

The next stage will compare vocabulary strategies under controlled continued MLM pre-training.

Following the tokenizer tests, two vocabulary extensions have been selected for the initial training experiments:

| Experiment | Vocabulary selection | Purpose |
|---|---|---|
| A | 500 most frequent eligible candidates overall | General Middle English vocabulary adaptation; token-efficiency reference |
| C | 250 thorn/yogh candidates and 250 other frequent candidates | Combined adaptation, retaining substantial coverage of historical orthography |

Set B, containing the 500 most frequent eligible thorn/yogh candidates, has been tested but will not be included in the initial training experiments. Its measured token savings were appreciably lower than those of A and C.

The original, unmodified MacBERTh model will be retained as the baseline.

A further control is planned: continued MLM pre-training with the original vocabulary and no vocabulary extension. This will help distinguish improvements attributable to continued exposure to Middle English from improvements attributable to vocabulary changes themselves.

### Candidate selection

Candidates are selected from the complete normalised corpus according to frequency and existing tokenizer fragmentation.

The selection process distinguishes:

- Forms containing historically significant characters, particularly thorn and yogh.
- Other frequent Middle English lexical forms.
- Potentially useful morphological segmentation.
- Punctuation-bearing forms and transcriptional artefacts requiring exclusion or manual review.

Punctuation-bearing candidates are excluded from the current vocabulary selections. The selection process does not automatically assume that every multi-piece segmentation is undesirable: some splits may represent useful morphological structure.

### Embedding initialisation

New vocabulary entries are initialised from their existing WordPiece components, using the mean of the constituent token embeddings as a starting point.

For example:

\[
E(\text{þe}) =
\frac{E(\text{þ}) + E(\text{##e})}{2}
\]

The same principle is applied to the constituent pieces of other candidate forms.

The model's embedding matrix is resized to accommodate the new entries. The initialised embeddings are then updated during continued MLM pre-training.

This provides a reproducible initialisation strategy, although it does not guarantee that the resulting embeddings will be optimal. The implementation verifies that the masked-language-model output embeddings and tied weights are handled correctly when resizing the vocabulary.

The original MacBERTh checkpoint and tokenizer remain unchanged. Separate model checkpoints and tokenizers are maintained for A and C.

## CME corpus preparation and language filtering

The CME preparation script (`src/train-model/cme_prepare.py`) selects the main `<BODY>` content and extracts `<HEAD>`, `<P>` and `<L>` blocks. It excludes entire `<HEADNOTE>` containers, including their descendants, because modern editorial prose can occur inside `<BODY>` rather than only in front matter. It retains corrected readings (`<CORR>`), additions (`<ADD>`) and original spelling; it discards `<SIC>`, `<DEL>` and editorial `<NOTE>` material. For `<CHOICE>`, it uses `<CORR>` only and does not fall back to `<SIC>`.

The `<HEADNOTE>` rule is a conservative structural exclusion: it removes a recognised class of editorial material without attempting to classify every heading or every untagged passage as either medieval or modern.

### Language policy

Language filtering is applied to XML annotations at every element level, not only to `<SEG>`. A `LANG` annotation on an enclosing element is inherited by its descendants; a more specific annotation on a descendant overrides it. This allows the script to remove an annotated passage or section without removing the surrounding English text. Text following a removed inline annotation (the XML element's tail) is retained according to the parent language.

The current policy is:

- Retain `enm` (Middle English).
- Exclude `eng` (English translation; confirmed in `CME00045`).
- Exclude annotated Latin (`l`, `la`, `lat`, `latin`, including `lat-*`).
- Exclude annotated French (`f`, `fr`, `fre`, `fra`, `french`).
- Exclude annotated Greek (`gre`, `grc`, `greek`).
- Exclude annotated Hebrew/transliterated Hebrew (`h`, `he`, `heb`, `hebrew`).
- Exclude explicitly annotated Old English (`oe`).
- Match codes case-insensitively, so `L`, `LAT`, `Lat` and similar variants are handled consistently.

These mappings are based on the language codes and text samples inspected in `block_audit.csv`. Unannotated material is retained: absence of a language tag is not evidence that a block is Middle English. Unrecognised `LANG` values are also retained and listed in `unrecognised_language_codes` in the manifest and summary, rather than silently discarded. German editorial prose and any other untagged modern-English material still require separate review. No automatic language detector is used by the extraction script to classify those blocks.

A block-level experiment with `langdetect` was evaluated and rejected for this purpose. It classified genuine Middle English as English with high confidence; for example, `'Waylaway' was evere her songe.` was returned as `en:1.000`. The detector therefore does not reliably distinguish Middle English from modern English, and its confidence score does not make that distinction meaningful. The separate document-level language detection used by the training-data audit remains advisory only (see below).

Combined document-level language annotations may describe an edition containing several languages; they are not, by themselves, grounds for excluding an entire document. Filtering is based on the annotations applying to the individual text being rendered.

### Audit and outputs

The block-level XML language-annotation audit covers 297 documents, 1,278,087 blocks and 17,315,449 pre-filter words. These are audit-input figures from the earlier audit, not counts from the latest extraction or post-filter corpus totals.

The complete CME preparation run has now been completed successfully:

| Measure | Result |
|---|---:|
| XML files | 297 |
| Processed | 297 |
| Failed | 0 |
| Retained words | 17,022,415 |
| Partially filtered blocks | 1,681 |
| Fully excluded blocks | 35,715 |
| Excluded words | 325,680 |

The excluded-word breakdown was:

| Language code | Excluded words |
|---|---:|
| `eng` | 266,394 |
| `f` | 9 |
| `fr` | 319 |
| `fre` | 3,174 |
| `gre` | 13 |
| `greek` | 44 |
| `h` | 3 |
| `l` | 1,333 |
| `lat` | 54,391 |

The preparation outputs are held in:

```text
out/
└── cme_processed/
    ├── texts/
    ├── manifest.jsonl
    ├── summary.json
    └── errors.jsonl
```

This is the prepared corpus now designated as the input for the MacBERTh training-data audit. The earlier `macberth_diagnostics/texts` output belongs to the development and diagnostic workflow and is no longer the default training corpus.

The per-document `manifest.jsonl` records retained word and block counts, source block count, partially filtered and fully excluded block counts, excluded word counts by language code, unrecognised language codes, and the extraction/filter policy versions. `summary.json` aggregates retained words, excluded words by language, and unrecognised language-code occurrences across the run. A document whose selected text is entirely excluded is recorded with status `no_retained_target_language` and no text file; it is not treated as a malformed XML failure. Errors remain in `errors.jsonl`.

The annotation-based filtering implementation has been run against the complete CME XML directory. The resulting output is a successful extraction, but it does not establish that every retained word is Middle English. Some modern editorial English may remain where it is not structurally identified or distinguished by the available XML annotations. Unannotated German editorial material and other untagged modern-English material also remain potential sources of contamination. The corpus should therefore be treated as a conservatively filtered historical-text collection, not as a perfectly purified Middle English corpus.

The latest extraction excludes `<HEADNOTE>` containers. Because this changes the structural extraction behaviour, the extraction-policy identifier should be incremented from `corrected_reading_language_filtered_v2` to `corrected_reading_language_filtered_v3` in the preparation script before the next extraction is frozen. The language-filter policy identifier remains `inherited_lang_exclude_foreign_and_eng_retain_enm_v1`. Until that code change and a subsequent run have been made, manifests from the latest run may still carry the previous extraction-policy identifier; it should not be mistaken for a complete description of the current structural rules.

The audit-input word count and the final retained/excluded counts should not be treated as directly interchangeable without accounting for their different counting stages and inputs. The full extraction's `summary.json` is the authoritative record of its output totals.

## Training-data audit and document-level split

The script `src/train-model/macberth_prepare_training_data.py` audits the prepared CME documents and creates reproducible document-level training and validation manifests for continued MLM pre-training.

Its default input paths are:

```python
DEFAULT_CORPUS_DIR = OUT_DIR / "cme_processed" / "texts"
DEFAULT_SOURCE_MANIFEST = OUT_DIR / "cme_processed" / "manifest.jsonl"
DEFAULT_OUTPUT_DIR = OUT_DIR / "macberth_training_data"
```

The diagnostic corpus is not used as the default input.

The script:

- Reads the prepared text files and records document-level character and whitespace-word counts.
- Matches documents to the CME extraction manifest to recover bibliographic metadata.
- Performs advisory document-level language detection using the optional `langdetect` package.
- Records language classifications and confidence values for subsequent inspection.
- Applies exclusions only when document IDs are explicitly supplied in an exclusion file.
- Creates a reproducible random split at document level, using a fixed seed (42 by default).
- Writes a document audit, training manifest, validation manifest and split summary.

Language detection is advisory only. No documents are automatically excluded on the basis of its results. In particular, a `likely_english` classification does not establish that a document is modern English or Middle English, and a different or uncertain classification does not by itself establish that a document is unsuitable.

The default validation fraction is 10%. The same resulting training and validation manifests must be used for all three continued-pretraining experiments: the original-vocabulary control, A and C. The split must not be independently regenerated for each experiment.

The script produces:

```text
out/
└── macberth_training_data/
    ├── document_audit.csv
    ├── training_manifest.jsonl
    ├── validation_manifest.jsonl
    └── split_summary.json
```

The document-level audit and split were completed against an earlier version of the prepared CME corpus. Subsequent extraction changes, including the exclusion of `<HEADNOTE>` containers, mean that those audit results and manifests are now provisional. Regenerate the audit and document-level split against the latest `cme_processed` output before freezing the manifests. Then inspect the updated language classifications, document counts, word counts and unmatched source-manifest records; review any documents that warrant explicit exclusion; and freeze the resulting manifests for all experiments.

The document-level split prevents passages from the same document appearing in both training and validation. It does not necessarily prevent related editions or versions of the same work appearing on opposite sides of the split; this remains a possible consideration when interpreting validation results.

## Experimental controls

To make the comparisons meaningful:

- All variants will start from the same original MacBERTh checkpoint.
- The same filtered training corpus and document-level training/validation split will be used.
- Training parameters and training exposure will be held constant as far as possible.
- The original-vocabulary control will receive the same continued-pretraining treatment.
- The original model and tokenizer will remain unchanged.
- Each adapted tokenizer and checkpoint will be saved separately.
- Evaluation will use the same held-out data and retrieval queries across variants.

## Evaluation

The primary objective is improved semantic retrieval, rather than tokenisation efficiency in isolation.

Evaluation will distinguish:

1. **Tokenisation efficiency:** fragmentation, mean pieces per word, unknown-token frequency and sequence-length effects.
2. **MLM training behaviour:** training and validation loss, including evidence of overfitting.
3. **Semantic retrieval:** performance on the same judged queries and relevant passages used for the existing baseline evaluation.

Retrieval measures will include Recall@10 and Recall@30, alongside other existing ranking measures where appropriate.

The experiments should establish whether vocabulary extension improves retrieval beyond what can be achieved by continued MLM pre-training with the original vocabulary.

No adapted model will replace the existing production encoder solely on the basis of lower fragmentation or improved MLM loss.

## Reproducibility and research reporting

The following should be retained for eventual methodological reporting:

- CME source collection and extraction code.
- Corpus manifest, document counts and word counts, including the language-filtered manifest.
- Text-normalisation policy and character substitution/removal statistics.
- Language-audit data, annotation mappings, filtering policy and unresolved-code reports.
- Original MacBERTh model and tokenizer configuration.
- Full-corpus tokenizer diagnostic outputs.
- Candidate-generation script and candidate CSV files.
- Exact vocabulary additions for each experimental variant.
- Tokenizer-extension test reports and saved tokenizers.
- Embedding-initialisation method.
- Training-data audit, explicit exclusion decisions, document-level split manifests and split summary.
- Training configuration, checkpoints and training logs.
- Evaluation queries, relevance judgements and retrieval results.

This documentation is intended to support a transparent account of the adaptation process, its motivation, and the empirical effects of vocabulary extension on Middle English semantic retrieval.

## Current status

**Completed:**

- CME corpus download and initial extraction.
- Corpus normalisation for model input.
- Inspection of the existing MacBERTh tokenizer.
- Initial tokenizer diagnostics.
- Full-corpus fragmentation and unknown-token analysis.
- Candidate vocabulary generation and preliminary budget estimates.
- Construction of three 500-entry candidate sets.
- Successful tokenizer-extension tests for A, B and C.
- Verification that all candidate entries are recognised as single tokens before and after saving and reloading.
- Measurement of actual corpus-wide token savings for all three variants.
- Embedding initialisation and vocabulary resizing for A and C, with checks of embedding dimensions and tied weights.
- Block-level CME language audit and identification of the principal annotated language codes.
- Synthetic tests of the annotation-based language-filtering implementation.
- Complete CME preparation run: 297/297 XML files processed successfully, with zero failures and 17,022,415 retained words.
- Structural exclusion of `<HEADNOTE>` containers, including their descendant blocks.
- Evaluation and rejection of block-level `langdetect` as a means of distinguishing Middle English from modern English.

**Decisions:**

- Retain A (500 most frequent eligible candidates overall) and C (250 thorn/yogh plus 250 other candidates) for the initial continued-pretraining experiments.
- Retain B as a completed comparison, but do not include it in the first training runs.
- Use the original-vocabulary continued-pretraining model as a control.
- Initialise new vocabulary embeddings from the mean of their original WordPiece embeddings.
- Preserve the original MacBERTh checkpoint and tokenizer as an unchanged baseline.
- Retain `enm` and exclude annotated `eng` and identified foreign-language passages/sections during CME preparation.
- Exclude explicitly annotated Old English (`oe`) from the target Middle English training corpus.
- Keep unannotated material for separate review rather than treating it automatically as Middle English or modern English.
- Exclude recognised `<HEADNOTE>` containers from the extracted BODY content.
- Use `out/cme_processed/texts` and its matching manifest as the default input to the training-data audit.
- Use one fixed document-level training/validation split across all three experiments.

**Next:**

1. Regenerate `macberth_prepare_training_data.py` outputs against the latest `cme_processed` corpus.
1. Inspect `document_audit.csv`, `split_summary.json`, language classifications, document and word counts, and unmatched source-manifest records.
1. Review unannotated material for modern English and foreign editorial content; decide whether further document-level exclusions are justified.
1. Freeze the filtered document selection and the resulting training/validation manifests.
1. Prepare and run the three controlled continued-MLM experiments: original vocabulary, A and C.
1. Evaluate language-modelling behaviour and semantic retrieval against the unchanged original MacBERTh baseline.

No vocabulary changes have been made to the original model, and no adapted model has yet been trained. The earlier training-data audit and split must not be treated as final for the updated extraction.