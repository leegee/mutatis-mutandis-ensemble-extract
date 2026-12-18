# MacBERTh Continued Pre-training: Progress Note

**Date:** 15 December 2026
**Status:** Corpus and model preparation complete; continued MLM training not yet started.

## Aim

Adapt MacBERTh to Middle English for semantic search and computational analysis, while retaining the original model as a baseline.

The work investigates whether continued masked-language-model (MLM) pre-training on a substantial Middle English corpus can improve MacBERTh's representations of the language, and whether extending its WordPiece vocabulary before continued pre-training offers additional benefits.

A particular concern is that MacBERTh was not trained on a Middle English distribution. Its existing tokenizer can represent many historically significant characters, but its segmentation of common Middle English forms is often inefficient. This may affect both the amount of information available to the model within a fixed sequence length and the quality of the representations it learns.

The intention is to test this empirically rather than assume that vocabulary extension necessarily improves semantic performance. The primary outcome of interest is semantic retrieval, not tokenisation efficiency in isolation.

## Experimental design at a glance

The initial experiment consists of three continued-pretraining conditions:

| Condition | Starting model | Vocabulary | Role |
|---|---|---|---|
| Control | Original MacBERTh | Original 30,000 entries | Measures the effect of continued Middle English MLM pre-training without vocabulary extension |
| A | Initialised A checkpoint | Original vocabulary plus 500 general frequent candidates | Tests general Middle English vocabulary adaptation |
| C | Initialised C checkpoint | Original vocabulary plus 250 thorn/yogh candidates and 250 other frequent candidates | Tests a combined strategy with substantial coverage of historical orthography |

Set B (500 thorn/yogh candidates) was tested at tokenizer level but is not included in the initial training runs. The original MacBERTh checkpoint and tokenizer remain unchanged.

The three conditions will use the same frozen corpus, document-level training/validation split, trainer implementation and principal hyperparameters. They will be trained on Google Colab because the available workstation has no usable GPU. The trainer itself will be independent of the transfer/storage mechanism and will operate on local input and output directories.

## Corpus preparation

### Source collection and extraction

The source collection is the Corpus of Middle English Prose and Verse (CME) XML collection. A preparation pipeline writes one plain-text file per document, together with a manifest, summary and error log.

The current extraction policy:

- selects the main `<BODY>` content;
- extracts `<HEAD>`, `<P>` and `<L>` blocks;
- excludes entire `<HEADNOTE>` containers, including their descendants, because modern editorial prose can occur inside `<BODY>` rather than only in front matter;
- retains corrected readings (`<CORR>`) and additions (`<ADD>`), preserving source spelling;
- discards `<SIC>`, `<DEL>` and editorial `<NOTE>` material;
- resolves `<CHOICE>` using `<CORR>` only, without falling back to `<SIC>`;
- applies inherited XML `LANG` annotations to the relevant text and descendants, with a more specific descendant annotation overriding an inherited one.

The `<HEADNOTE>` rule is a conservative structural exclusion. It removes a recognised class of editorial material without attempting to classify every heading or every untagged passage as either medieval or modern.

The current extraction-policy identifier is `corrected_reading_language_filtered_v3`. The language-policy identifier is `inherited_lang_exclude_foreign_and_eng_retain_enm_v1`.

### Language policy

Language filtering is based on XML annotations at every element level, not only on `<SEG>`. A `LANG` annotation on an enclosing element is inherited by descendants; a more specific annotation on a descendant overrides it. Text following a removed inline annotation (the XML element's tail) is retained according to the parent language.

The policy is:

- retain `enm` (Middle English);
- exclude `eng` (English translation; confirmed in `CME00045`);
- exclude annotated Latin (`l`, `la`, `lat`, `latin`, including `lat-*`);
- exclude annotated French (`f`, `fr`, `fre`, `fra`, `french`);
- exclude annotated Greek (`gre`, `grc`, `greek`);
- exclude annotated Hebrew/transliterated Hebrew (`h`, `he`, `heb`, `hebrew`);
- exclude explicitly annotated Old English (`oe`);
- match codes case-insensitively.

These mappings are based on the language codes and text samples inspected in `block_audit.csv`. Unannotated material is retained: absence of a language tag is not evidence that a block is Middle English. Unrecognised `LANG` values are also retained and listed in `unrecognised_language_codes` in the manifest and summary, rather than silently discarded. German editorial prose and other untagged modern-English material remain potential sources of contamination. No automatic language detector is used by the extraction script to classify such blocks.

Combined document-level language annotations may describe an edition containing several languages; they are not, by themselves, grounds for excluding an entire document. Filtering is based on the annotations applying to the individual text being rendered.

A block-level `langdetect` experiment was evaluated and rejected for distinguishing Middle English from modern English. It classified genuine Middle English as English with high confidence; for example, `'Waylaway' was evere her songe.` was returned as `en:1.000`. The detector therefore does not reliably distinguish Middle English from modern English. The separate document-level language detection in the training-data audit is advisory only and does not automatically exclude documents.

### Extraction results and limitations

The complete CME preparation run processed all 297 XML files successfully:

| Measure | Result |
|---|---:|
| XML files | 297 |
| Processed | 297 |
| Failed | 0 |
| Retained words (extraction summary count) | 17,022,415 |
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

The block-level XML language-annotation audit covered 297 documents, 1,278,087 blocks and 17,315,449 pre-filter words. These are audit-input figures from the earlier audit, not counts from the latest extraction or post-filter corpus totals. The extraction summary is the authoritative record of the extraction output totals.

The resulting corpus is a conservatively filtered historical-text collection, not a perfectly purified Middle English corpus. Some modern editorial English may remain where it is not structurally identified or distinguished by the available XML annotations. Unannotated German editorial material and other untagged modern-English material are also possible sources of contamination. The filtering policy reduces known contamination but cannot eliminate material that the source XML does not identify.

The preparation outputs are:

```text
out/
└── cme_processed/
    ├── texts/
    ├── manifest.jsonl
    ├── summary.json
    └── errors.jsonl
```

The per-document `manifest.jsonl` records retained word and block counts, source block count, partially filtered and fully excluded block counts, excluded word counts by language code, unrecognised language codes, and the extraction/filter policy versions. `summary.json` aggregates retained words, excluded words by language, and unrecognised language-code occurrences across the run. A document whose selected text is entirely excluded is recorded with status `no_retained_target_language` and no text file; it is not treated as a malformed XML failure. Errors remain in `errors.jsonl`.

The earlier `macberth_diagnostics/texts` output belongs to the development and diagnostic workflow. It is not the default training corpus. The default training input is `out/cme_processed/texts` and its matching extraction manifest.

### Text normalisation

A separate normalisation stage creates the model-input corpus without modifying the original extracted texts. The current policy is:

| Character | Treatment | Rationale |
|---|---|---|
| `ƚ` (U+019A) | Replaced with `l` | Transcriptional representation |
| `ł` (U+0142) | Replaced with `l` | Normalisation of an alternative l-form |
| `ℏ` (U+210F) | Replaced with `h` | Transcriptional representation |
| `ƀ` (U+0180) | Replaced with `b` | Normalisation of a b-form |
| `̛` (U+031B) | Removed | OCR representation of a manuscript mark, not a lexical character |
| `̄` (U+0304) | Retained | Potential abbreviation/macron notation |
| `̘` (U+0318) | Retained | Function not yet established |

Substitutions and removals are recorded in the normalisation report. Original source texts remain available for provenance and comparison. The normalised model-input corpus is distinct from the original extracted texts; its exact counts should be taken from the relevant normalisation report rather than inferred from earlier diagnostic runs.

## Original tokenizer diagnostics

The local MacBERTh tokenizer is a 30,000-entry BERT WordPiece tokenizer with lower-casing enabled. It recognises thorn (`þ`) and yogh (`ȝ`) as characters, but frequently fragments words containing them.

An initial sequential sample of one million whitespace-delimited words found a mean of 1.658 subword pieces per word, 45.08% of words split into multiple pieces, and one word containing an unknown token. This sample was useful for identifying the problem but was not considered sufficiently representative for final corpus-wide conclusions.

### Earlier full-corpus diagnostic

An earlier analysis examined 298 documents and approximately 17.67 million whitespace-delimited tokens. Punctuation-only tokens were excluded from the lexical fragmentation calculations:

| Measure | Result |
|---|---:|
| Whitespace-delimited tokens | 17,666,794 |
| Punctuation-only tokens | 555,602 |
| Lexical tokens | 17,111,192 |
| Distinct lexical forms | 506,042 |
| Total WordPiece tokens | 25,628,551 |
| Mean WordPiece pieces per lexical word | 1.498 |
| Fragmented lexical occurrences | 6,376,528 |
| Fragmented lexical occurrences (%) | 37.27% |
| Distinct fragmented forms (minimum frequency 5) | 95,210 |
| Unknown-word occurrences | 31,017 |
| Distinct forms containing unknown tokens | 3,462 |

The unknown-word rate was approximately 0.18% of lexical occurrences. These figures describe an earlier diagnostic corpus and tokenizer-counting procedure. They are not counts for the subsequently filtered and frozen training corpus.

### Thorn and yogh

The earlier diagnostic showed particularly substantial coverage problems for historically significant Middle English characters:

| Measure | Thorn (`þ`) | Yogh (`ȝ`) |
|---|---:|---:|
| Distinct forms | 20,112 | 16,376 |
| Total occurrences | 1,302,705 | 277,264 |
| Fragmented occurrences | 1,301,920 | 249,010 |
| Fragmented occurrences (%) | 99.94% | 89.81% |

Examples of frequent fragmented forms included:

| Form | Corpus frequency | Existing tokenisation |
|---|---:|---|
| `þe` | 329,816 | `þ ##e` |
| `þat` | 247,656 | `þ ##at` |
| `þis` | 59,302 | `þ ##is` |
| `þou` | 41,094 | `þ ##ou` |
| `wiþ` | 27,663 | `wi ##þ` |
| `þei` | 26,030 | `þ ##e ##i` |
| `ȝif` | 9,930 | `ȝ ##if` |
| `ȝoure` | 7,868 | `ȝ ##oure` |
| `nouȝt` | 6,928 | `nou ##ȝ ##t` |
| `riȝt` | 4,063 | `ri ##ȝ ##t` |

The problem is not confined to thorn and yogh. Frequent Middle English forms without these characters are also fragmented, including `grete`, `schal`, `sone`, `ffor`, `crist`, `seide`, `sche` and `herte`.

Some splits may be linguistically useful, particularly those corresponding to stems and inflectional endings. Fragmentation alone is therefore not evidence that every split should be replaced by a whole-word token. The objective is to distinguish inefficient character-level or historically inappropriate segmentation from potentially useful morphological decomposition.

## Vocabulary-extension analysis and tokenizer tests

A candidate-generation script identified frequent Middle English forms fragmented by the original tokenizer. It counts lexical forms across the corpus, removes punctuation at word boundaries for diagnostic purposes, records existing WordPiece segmentation, identifies forms containing thorn and yogh, and estimates the reduction in WordPiece tokens if a candidate were added as a single vocabulary entry.

The estimates assume that each selected candidate would be represented by one token instead of its current segmentation. They measure potential token savings, not semantic improvement.

An earlier candidate-budget analysis estimated:

| Additional vocabulary entries | Estimated WordPiece tokens saved | Estimated mean pieces per word |
|---:|---:|---:|
| 100 | 1,618,790 | 1.403 |
| 250 | 2,113,340 | 1.374 |
| 500 | 2,590,471 | 1.346 |
| 1,000 | 3,148,721 | 1.314 |
| 2,000 | 3,759,823 | 1.278 |
| 5,000 | 4,645,816 | 1.226 |

These estimates were preliminary and used a different counting procedure from the subsequent measured tokenizer comparison.

### Candidate sets

Three 500-entry candidate sets were constructed:

| Set | Selection | Status |
|---|---|---|
| A | 500 most frequent eligible candidates overall | Selected for training |
| B | 500 most frequent eligible thorn/yogh candidates | Tokenizer-tested; not selected for initial training |
| C | 250 thorn/yogh candidates and 250 other frequent candidates | Selected for training |

Candidates were selected using frequency and existing tokenizer fragmentation, while distinguishing historically significant characters from other frequent forms. Punctuation-bearing candidates were excluded from the current selections. The selection process does not assume that every multi-piece segmentation is undesirable; some may represent useful morphology. Forms such as `þe`, `þat`, `ȝif` and `riȝt` are strong candidates because they are frequent and their existing segmentation is relatively inefficient.

### Measured tokenizer comparison

The three candidate sets were tested against the original MacBERTh tokenizer using the complete normalised corpus available for those tests. The same whitespace-pretokenised counting procedure was used for the original and extended tokenizers:

| Measure | Original | A: Overall | B: Thorn/yogh | C: Combined |
|---|---:|---:|---:|---:|
| Vocabulary size | 30,000 | 30,500 | 30,500 | 30,500 |
| Whitespace-delimited words | 17,666,794 | 17,666,794 | 17,666,794 | 17,666,794 |
| WordPiece tokens | 29,027,999 | 26,392,703 | 27,377,028 | 26,457,558 |
| Mean pieces per word | 1.6431 | 1.4939 | 1.5496 | 1.4976 |
| Tokens saved | — | 2,635,296 | 1,650,971 | 2,570,441 |
| Reduction in tokens | — | 9.08% | 5.69% | 8.86% |
| Candidates represented by one token | — | 500/500 | 500/500 | 500/500 |

The measured savings are close to the candidate-generation estimates, although the two sets of figures are not identical because they use different counting procedures. Set A produces the largest reduction in token count. Set C achieves approximately 97.5% of A's measured savings while reserving half its entries for thorn/yogh forms. Set B saves approximately 984,000 fewer tokens than A.

These results demonstrate improved tokenisation efficiency, not improved semantic performance. The word and token counts above belong to the corpus and counting procedure used for these tokenizer tests. They must not be assumed to describe the final annotation-filtered CME training corpus.

### Tokenizer verification

The tests confirmed that:

- all 500 entries in each candidate set were added successfully;
- every candidate was represented by exactly one token in ordinary and pre-tokenised encoding;
- all entries remained single tokens after saving and reloading the tokenizer;
- the original 30,000 vocabulary entries retained their original token IDs;
- each variant was saved to a separate tokenizer directory; and
- the original tokenizer was not modified.

Set B remains a completed tokenizer-level comparison, but only A and C proceed to the initial MLM training experiments.

## Embedding initialisation and model checkpoints

New vocabulary entries are initialised from their existing WordPiece components, using the mean of the constituent token embeddings as a starting point. For example:

\[
E(\text{þe}) = \frac{E(\text{þ}) + E(\text{##e})}{2}
\]

The model embedding matrix is resized to accommodate the additional entries. The initialised embeddings are then updated during continued MLM pre-training. The implementation also verifies that the MLM output embeddings and tied weights are handled correctly when resizing the vocabulary.

Initialisation for A and C has completed successfully. The reports verify that:

- the original 30,000 vocabulary entries were preserved;
- 500 entries were added, giving a vocabulary size of 30,500;
- input and output embedding dimensions are `[30500, 768]`;
- the output bias has shape `[30500]`;
- tied input/output weights are present;
- tokenizer and model configuration reload with vocabulary size 30,500;
- all candidate entries remain single tokens; and
- checkpoint reload verification passed.

The initialised checkpoints are stored separately:

```text
out/macberth_vocab_initialised/
├── model_A/
├── model_C/
├── initialisation_A.json
├── initialisation_C.json
└── initialisation_summary.json
```

The original MacBERTh model is held separately at `backend/src/lib/macberth-huggingface`. Neither the original checkpoint nor its tokenizer has been modified. Set B has no initialised training checkpoint because it is not part of the initial training design.

## Frozen training corpus and document-level split

The training-data preparation script, `src/train-model/macberth_prepare_training_data.py`, audits the prepared CME documents and creates reproducible document-level training and validation manifests.

Its default paths are:

```python
DEFAULT_CORPUS_DIR = OUT_DIR / "cme_processed" / "texts"
DEFAULT_SOURCE_MANIFEST = OUT_DIR / "cme_processed" / "manifest.jsonl"
DEFAULT_OUTPUT_DIR = OUT_DIR / "macberth_training_data"
```

The script reads the prepared text files, records document-level character and whitespace-word counts, matches documents to the extraction manifest for source metadata, performs advisory document-level language detection, applies explicit document-ID exclusions, and creates a reproducible document-level split. Language detection does not automatically exclude documents.

### Explicit document exclusions

Three discovered documents were excluded from the training selection:

| Document ID | Decision |
|---|---|
| `CME00034` | Explicitly excluded |
| `aca1723` | Mixed Middle English, modern English, French, Latin and German; excluded |
| `CME00046` | Unmarked modern English and Latin; excluded |

The literal string `CME00046–48` is not a range expression and must not be relied on to exclude multiple IDs. The actual exclusion is `CME00046` only; no `CME00047` or `CME00048` source file was present in the discovered set.

Other document-level decisions were made conservatively. Examples retained include `afy7793` and `ajt2514` (Middle English with German title material), `CME00014` (German title/headnotes but Middle English body), `CME00060` (largely Middle English with some German), `CME00049`, `afw1383`, `aha2702`, `aha2705`, `aha6129`, `aha2688` provisionally, `afw5744` (Ormulum) and `aha2708`. `CME00051`, whose source blocks were all annotated `eng` and contained modern English, yielded no retained target text. These decisions reflect the policy of excluding confidently identifiable contamination while accepting and documenting uncertainty; they do not establish that every retained document is linguistically homogeneous.

### Frozen split and counts

The final training-data preparation run discovered 291 text files, explicitly excluded three, and included 288 documents. The document-level split used seed 42 and a requested validation fraction of 0.1:

| Measure | Result |
|---|---:|
| Discovered documents | 291 |
| Explicitly excluded | 3 |
| Included documents | 288 |
| Training documents | 259 |
| Validation documents | 29 |
| Requested validation fraction | 0.1 |
| Actual validation fraction by document count | 0.1006944444 |
| Included whitespace-counted words | 17,106,576 |
| Training words | 15,104,702 |
| Validation words | 2,001,874 |
| Source metadata matched | 291 |

The actual validation share by word count is approximately 11.7%, rather than 10%. This is a consequence of splitting at document level: the documents differ in length. The split is intentionally document-based so that passages from the same document do not appear in both training and validation. Related editions or versions of the same work may nevertheless occur on opposite sides of the split; this remains a limitation when interpreting validation results.

The document-level language detection was advisory only. Its classifications were:

| Classification | Documents |
|---|---:|
| Likely English | 274 |
| Uncertain | 10 |
| Possible German | 6 |
| Other | 1 |

These labels do not establish whether a document is Middle English or modern English. No document was automatically excluded on this basis.

The training-data preparation outputs are:

```text
out/
└── macberth_training_data/
    ├── document_audit.csv
    ├── training_manifest.jsonl
    ├── validation_manifest.jsonl
    └── split_summary.json
```

The training and validation manifests, document audit, split summary, extraction manifest, text files and explicit exclusion decisions together define the frozen CME MLM corpus selection (v1). The same manifests and corpus must be used for Control, A and C; the split must not be independently regenerated for each condition. The training manifests refer to the prepared text files and should be resolved against the frozen `cme_processed/texts` directory.

The preparation summary reports `source_metadata_matched: 291`, meaning all 291 discovered source documents were matched to source metadata before the three explicit exclusions. This is not a count of the 288 included documents alone.

The training script's word counts use `len(text.split())` (whitespace-delimited words). These counts should not be conflated with the extraction pipeline's regex-based word counts. The two procedures count at different stages and may produce different totals. The training-data summary is authoritative for the frozen split's whitespace-word counts; the extraction summary is authoritative for extraction output counts.

The frozen corpus selection and split are treated as final for the initial experiment. Any later change to extraction, document inclusion, exclusions or split requires a new corpus/split version and must not silently replace v1.

## Continued MLM training plan

### Training conditions and controls

The three runs are:

1. **Control:** original MacBERTh checkpoint and original tokenizer, continued MLM pre-training on the frozen CME training corpus.
2. **A:** initialised `model_A` checkpoint and its 30,500-entry tokenizer, trained on the same corpus.
3. **C:** initialised `model_C` checkpoint and its 30,500-entry tokenizer, trained on the same corpus.

All three conditions will use the same training implementation and the same frozen training and validation manifests. The same document order, number of complete corpus passes (epochs), masking probability, maximum sequence length, optimiser family, learning-rate schedule and other configured hyperparameters will be used. The planned masking probability is 15% and the planned maximum sequence length is 128 tokens. Proposed values for learning rate (2e-5), weight decay (0.01) and approximately 10 epochs are working settings, not yet a finalised or executed training configuration.

Training will use dynamic masking: training masks are resampled rather than permanently fixed in the corpus files. Validation masking must be deterministic across epochs and across repeat evaluations, either by using a fixed validation masking seed or by preparing fixed masked validation examples. The selected method and seed will be recorded in the run configuration.

The same number of epochs means that each condition receives the same number of document-level corpus passes. It does not guarantee the same number of sequences, masked prediction targets or optimiser updates. Vocabulary extension changes tokenisation and therefore changes the number and composition of 128-token sequences. These differences will be measured and reported rather than concealed by assuming equal computational exposure. The trainer must record, for each epoch and condition, at least:

- documents processed;
- sequences/chunks produced;
- input tokens and non-padding tokens;
- masked prediction targets;
- optimiser steps and learning rate;
- training loss and validation loss.

The trainer implementation now makes these choices explicit. It uses the fast tokenizer's pre-tokenised-word route (`is_split_into_words=True`), matching the existing tokenizer tests. With a maximum sequence length of 128, it reserves space for the tokenizer's sequence-level special tokens (two for the current MacBERTh tokenizer), giving 126 WordPiece positions for lexical content. Each document is tokenised independently and split into blocks; no block crosses a document boundary. A final short block is retained and padded rather than discarded. The cache records per-document sequence ranges, wordpiece counts and sequence counts. These settings are part of the run configuration and cache fingerprint.

Training documents are shuffled in a deterministic order each epoch using the common seed; the within-document sequence order is preserved. The same document ordering policy and seed are used for Control, A and C, although different tokenisation can produce different sequence counts and batch compositions.

Checkpoint selection will use validation MLM loss, with the selected checkpoint and selection rule recorded. Validation loss is a training diagnostic, not a substitute for downstream retrieval evaluation. No model will replace the production encoder solely because it has lower MLM loss or tokenisation fragmentation.

### Resumability and checkpoint contents

Training will run on Google Colab because the workstation has no usable GPU. Colab sessions can disconnect, so each run must be resumable. A checkpoint must contain enough state to continue the same run rather than merely restart from model weights. At minimum this includes:

- model weights and model configuration;
- optimiser state;
- learning-rate scheduler state;
- epoch and batch/document position;
- random-number-generator states needed for reproducibility;
- tokenizer files;
- run configuration and seed;
- training progress and validation metadata.

An epoch checkpoint will be saved for each condition. Additional periodic checkpoints may be synchronised during an epoch to reduce lost work after a Colab interruption. The trainer must distinguish a complete epoch checkpoint from an in-progress recovery checkpoint. It must not overwrite the original MacBERTh checkpoint or the initialised A/C checkpoints.

### Storage-independent trainer implementation

The first trainer implementation is `macberth_mlm_train.py`. It is invoked once per condition and accepts local paths for the starting model, corpus, manifests and run output directory. It does not import or call the passage-storage module, Hugging Face Hub APIs or Colab-specific code. The same implementation is used for Control, A and C; only the starting model/tokenizer and output directory differ.

Current implementation defaults (not yet confirmed by a full MacBERTh/Colab smoke run) are:

| Setting | Default |
|---|---:|
| Epochs | 10 |
| Maximum sequence length | 128 |
| MLM masking probability | 15% |
| Batch size | 8 sequences |
| Gradient accumulation | 4 batches (nominal effective batch: 32 sequences) |
| Optimiser | AdamW |
| Learning rate | 2e-5 |
| Weight decay | 0.01 |
| Linear warm-up | 6% of estimated optimiser steps |
| Gradient clipping | 1.0 |
| Periodic recovery checkpoint | Every 500 successful optimiser steps |
| Precision | FP16 on CUDA; full precision on CPU |

Training masks are generated dynamically and deterministically from the run seed, epoch and batch index. Validation uses a fixed deterministic masking seed, so the same validation examples are masked in the same way at each epoch. The trainer records actual masked-target counts rather than assuming that 15% produces an identical count in every batch.

The trainer writes a tokenizer-specific token cache, `run_config.json`, `input_hashes.json`, per-epoch `metrics.jsonl`, periodic and epoch checkpoints, `latest_checkpoint.json`, `best_checkpoint.json` and `run_summary.json`. The cache is fingerprinted from the tokenizer, sequence length, manifests and SHA-256 hashes of the source text files. Checkpoints include model/tokenizer files, optimiser and scheduler state, mixed-precision scaler state where applicable, RNG state, epoch and next-batch position. Every epoch checkpoint is retained; only the newest periodic step checkpoint is retained to limit storage growth. The best checkpoint is selected by the lowest fixed-mask validation MLM loss.

The implementation has passed Python syntax compilation and a mocked end-to-end training test, including simulated interruption and mid-epoch resume. The current workstation environment does not have `transformers` installed, so the script has not yet been run against the actual MacBERTh checkpoints. A small Colab smoke run with the real model/tokenizer is still required before full training. Transfer to and from Hugging Face storage remains a separate orchestration task.

### Run artefacts and provenance

Each run should retain:

- complete run configuration, including all hyperparameters and seeds;
- model and tokenizer identifiers and starting-checkpoint hashes;
- training and validation manifest hashes;
- corpus/text-file hashes or a corpus-level hash manifest;
- Python and relevant package versions;
- per-epoch and periodic training logs;
- validation results and checkpoint-selection record;
- optimiser/scheduler and RNG state in resumable checkpoints;
- sequence, token, masking and optimiser-step counts;
- checkpoint hashes and completion metadata.

The three runs must be independently identifiable as `control`, `A` and `C`. Outputs must be stored in separate directories. The frozen inputs should be verified after transfer to Colab, and checkpoint/output hashes should be checked when results are transferred back.

## Colab and Hugging Face storage plan

The existing passage-embedding pipeline provides a useful pattern for workstation-to-Colab transfer, but its storage module and cleanup commands are specific to that pipeline and must not be reused indiscriminately for MLM.

### Existing passage-pipeline mechanism

The supplied `corpus_storage.py` selects Drive or Hugging Face storage using `PASSAGES_STORAGE=drive|hf` (default `drive`). Its Hugging Face configuration uses `PASSAGES_HF_REPO` and `PASSAGES_STAGING_DIR`, with authentication through `HF_TOKEN` or `hf auth login`. The passage repository layout includes `source_tokens/` for workstation-to-Colab inputs and `output-passages/` for Colab-to-workstation results.

The existing `20_colab_embed_ensemble.py` job uses a Colab-local work directory when `STORAGE="hf"`, downloads source parquet shards and resumable document checkpoints from the Hugging Face dataset repository, periodically uploads checkpoints, publishes completed output shards and removes completed-shard checkpoints. It uses Colab Secrets for `HF_TOKEN` and runs the active workload on Colab-local storage.

This mechanism is for the passage-embedding pipeline. In particular, `reset_outputs()` removes passage output shards and checkpoint files, and must not be used for MLM storage. The existing passage pipeline also does not provide the full optimiser, scheduler, batch-position and RNG-state checkpointing required for resumable MLM training.

### Separate MLM storage area and orchestration

The MLM workflow uses a dedicated `macberth-mlm/` namespace in the existing Hugging Face dataset repository `leegee23/albinism-passages`. This is a separate path from the passage pipeline's `source_tokens/` and `output-passages/` trees. The MLM scripts do not import or call `corpus_storage.py`, `reset_outputs()` or any passage-specific cleanup operation.

The local/Colab working layout is:

```text
<root>/
├── input/
│   ├── corpus/texts/
│   ├── training_manifest.jsonl
│   ├── validation_manifest.jsonl
│   ├── models/
│   │   ├── control/
│   │   ├── A/
│   │   └── C/
│   └── input_sha256.json
└── runs/
    ├── control/
    ├── A/
    └── C/
```

The corresponding repository paths are:

```text
macberth-mlm/
├── input/**
└── runs/
    ├── control/**
    ├── A/**
    └── C/**
```

The starting model directories must contain the original MacBERTh checkpoint for `control`, and the separately initialised A and C checkpoints. They are uploaded as input artefacts and are not overwritten by training. Each trainer run writes to its own `runs/<condition>/` directory.

Two scripts now divide the work:

- `macberth_mlm_train.py` is storage-independent. It reads the frozen manifests and corpus, tokenises, trains, validates and writes resumable checkpoints.
- `macberth_mlm_colab.py` handles Hugging Face input upload/download, SHA-256 inventory creation and verification, sequential Control/A/C orchestration, and periodic synchronisation of run artefacts.

The Colab runner expects `huggingface_hub` and a token supplied as `HF_TOKEN` or as a Colab Secret named `HF_TOKEN`. It uses Colab-local working storage by default (`/content/work/macberth-mlm`); override this with `--root` when running elsewhere. The default repository is `leegee23/albinism-passages`, but it can be changed with `--repo-id`.

On the workstation, after arranging the input tree above, publish the inputs with:

```bash
python macberth_mlm_colab.py --root <local-root> --upload-inputs
```

This creates `input_sha256.json` over the corpus files, manifests and starting model files, then uploads the input tree to `macberth-mlm/input/`. Alternatively, `--inventory-only` creates the inventory without uploading. On Colab, run all three conditions with:

```bash
python macberth_mlm_colab.py --conditions control A C --epochs 10
```

The runner downloads the selected inputs and any existing run state, verifies the input inventory when present, then invokes the trainer once per condition. Use `--require-input-inventory` to make the transfer check mandatory. To continue an interrupted run in a fresh Colab session, use the same condition and configuration with `--resume`; the runner downloads its saved run directory and the trainer resumes from `latest_checkpoint.json`. It refuses to overwrite a non-empty run directory unless `--resume` is specified.

During training, the runner periodically uploads each condition's run directory. Tokenised caches and temporary `.building`/`.tmp` files are excluded; completed checkpoints and run metadata are retained. A failed periodic upload is retried after a shorter delay, and a final sync is attempted when the trainer exits or is interrupted. The trainer's checkpoints contain the model/tokenizer, optimiser, scheduler, scaler where applicable, RNG state and training position. The runner does not delete remote checkpoints or passage-pipeline files.

After training, retrieve run artefacts on the workstation with, for example:

```bash
python macberth_mlm_colab.py --root <local-root> --download-results --conditions control A C
```

This downloads the selected `runs/<condition>/` directories without starting training. The Hugging Face client verifies transfers using its repository mechanisms; the input SHA-256 inventory independently verifies the corpus, manifests and starting checkpoints before training.

The first real Colab test should use a temporary small manifest subset and a short run, not the full corpus. It must confirm that the original, A and C models load; that a finite MLM loss is produced; that a checkpoint can be saved and reloaded; and that an interrupted run resumes correctly. The workstation syntax and helper tests do not substitute for this real-model/GPU smoke test.

## Evaluation

The primary objective is improved semantic retrieval, rather than tokenisation efficiency in isolation. Evaluation will distinguish:

1. **Tokenisation efficiency:** fragmentation, mean pieces per word, unknown-token frequency and sequence-length effects.
2. **MLM training behaviour:** training and validation loss, including evidence of overfitting and differences in sequence/target/update counts.
3. **Semantic retrieval:** performance on the same judged queries and relevant passages used for the existing baseline evaluation.

Retrieval measures will include Recall@10 and Recall@30, alongside existing ranking measures where appropriate (including MRR, MAP and nDCG where already used in the retrieval evaluation). All variants must be evaluated using the same query set, relevance judgements, candidate corpus and retrieval procedure. Evaluation should compare each continued-pretraining model with the unchanged original MacBERTh baseline.

The experiments should establish whether vocabulary extension improves retrieval beyond what can be achieved by continued MLM pre-training with the original vocabulary. Lower fragmentation or improved MLM loss alone is insufficient evidence of improved semantic retrieval.

## Reproducibility and research reporting

The following artefacts should be retained for methodological reporting:

- CME source collection and extraction code;
- corpus extraction manifest, summary, errors and document texts;
- text-normalisation policy and character substitution/removal statistics;
- language-audit data, annotation mappings, filtering policy and unresolved-code reports;
- training-data document audit and explicit exclusion decisions;
- frozen training and validation manifests and split summary;
- corpus and manifest hashes;
- original MacBERTh model and tokenizer configuration;
- full-corpus tokenizer diagnostic outputs;
- candidate-generation script and candidate CSV files;
- exact vocabulary additions for A, B and C;
- tokenizer-extension test reports and saved tokenizers;
- embedding-initialisation code, reports and A/C initialised checkpoints;
- training configuration, package versions, seeds, logs and resumable checkpoints;
- validation results and checkpoint-selection records;
- evaluation queries, relevance judgements and retrieval results.

This documentation is intended to support a transparent account of the adaptation process, its motivation, and the empirical effects of vocabulary extension on Middle English semantic retrieval.

## Current status

### Completed

- CME corpus download and initial extraction.
- Separate text normalisation for model input.
- Inspection of the original MacBERTh tokenizer.
- Initial and full-corpus tokenizer diagnostics on the earlier diagnostic corpus.
- Candidate vocabulary generation and preliminary budget estimates.
- Construction and tokenizer testing of the A, B and C 500-entry candidate sets.
- Verification that all candidate entries are single tokens before and after tokenizer save/reload.
- Measurement of corpus-wide token savings for A, B and C using the tokenizer-test corpus and counting procedure.
- Embedding initialisation and vocabulary resizing for A and C.
- Verification of embedding dimensions, output bias, tied weights, tokenizer/config reload and checkpoint reload for A and C.
- Block-level CME language audit and identification of principal annotated language codes.
- Synthetic tests and full run of the annotation-based language-filtering implementation.
- Complete CME preparation run: 297/297 XML files processed successfully, with zero failures and 17,022,415 retained extraction-summary words.
- Structural exclusion of `<HEADNOTE>` containers, including descendant blocks.
- Evaluation and rejection of block-level `langdetect` as a means of distinguishing Middle English from modern English.
- Regeneration of the training-data audit and document-level split against the latest prepared corpus.
- Explicit review and application of three document exclusions.
- Freeze of CME MLM corpus selection v1: 288 included documents, 259 training documents and 29 validation documents, with 17,106,576 whitespace-counted words.
- Preparation and verification of initialised A and C model checkpoints.
- Review of the existing workstation/Colab/Hugging Face passage-transfer code as a reference for a separate MLM transfer workflow.
- First storage-independent MLM trainer implementation in `macberth_mlm_train.py`.
- Colab/Hugging Face orchestration implementation in `macberth_mlm_colab.py`.
- Python syntax compilation and mocked trainer tests, including simulated mid-epoch interruption and resume.
- Colab-runner helper tests for input inventory creation, hash-mismatch detection and repository-layout download/copy handling.

### Decisions

- Retain A (500 most frequent eligible candidates overall) and C (250 thorn/yogh plus 250 other candidates) for the initial continued-pretraining experiments.
- Retain B as a completed tokenizer comparison, but do not include it in the first training runs.
- Use the original-vocabulary continued-pretraining model as the control.
- Initialise new vocabulary embeddings from the mean of their original WordPiece embeddings.
- Preserve the original MacBERTh checkpoint and tokenizer as an unchanged baseline.
- Retain `enm` and exclude annotated `eng` and identified foreign-language passages/sections during CME preparation.
- Exclude explicitly annotated Old English (`oe`) from the target Middle English training corpus.
- Keep unannotated material for separate review rather than treating it automatically as Middle English or modern English.
- Exclude recognised `<HEADNOTE>` containers from the extracted BODY content.
- Use `out/cme_processed/texts` and its matching manifest as the prepared source corpus.
- Use the frozen 288-document selection and one fixed document-level split for Control, A and C.
- Run CPU/GPU-heavy continued MLM training on Colab, not on the workstation.
- Keep the trainer independent of transfer/storage code and use the `macberth-mlm/` namespace in `leegee23/albinism-passages`, separate from passage-pipeline paths.
- Use the same number of corpus epochs and principal training settings across conditions, while recording differences in sequences, masked targets and optimiser steps caused by tokenisation.

## In Progress

Colab initial run:

Measure	| Training	| Validation
--|--|--
Documents	| 259	| 29
Sequences	| 197,129	| 25,847
WordPieces	| 24,820,549	| 3,255,492

### Training Progress

Runs: https://huggingface.co/datasets/leegee23/albinism-passages/tree/main/macberth-mlm/runs/

    python macberth_mlm_colab.py --conditions control --epochs 10 --resume

{"timestamp": "2026-12-15T11:09:30.449740+00:00", "epoch": 1, "training_loss": 2.6269721313283436, "training_masked_tokens": 3724740, "validation_loss": 2.289981823154706, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 6158, "learning_rate": 1.9150104467045398e-05, "epoch_seconds": 2338.33, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6158, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 2.289981823154706}
{"timestamp": "2026-12-15T11:48:40.668553+00:00", "epoch": 2, "training_loss": 2.231078111573206, "training_masked_tokens": 3722211, "validation_loss": 2.070887404377529, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 12318, "learning_rate": 1.7022775542624282e-05, "epoch_seconds": 2334.29, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6160, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 2.070887404377529}
{"timestamp": "2026-12-15T12:28:33.959406+00:00", "epoch": 3, "training_loss": 2.069255561761552, "training_masked_tokens": 3721768, "validation_loss": 2.0084000678249403, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 18477, "learning_rate": 1.4895791963807782e-05, "epoch_seconds": 2381.07, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6159, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 2.0084000678249403}
{"timestamp": "2026-12-15T13:16:34.953472+00:00", "epoch": 4, "training_loss": 1.9790876461498343, "training_masked_tokens": 3725494, "validation_loss": 1.980673115312027, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 24636, "learning_rate": 1.276880838499128e-05, "epoch_seconds": 2847.68, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6159, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.980673115312027}
{"timestamp": "2026-12-15T14:02:03.679636+00:00", "epoch": 5, "training_loss": 1.913919718476831, "training_masked_tokens": 3725103, "validation_loss": 1.9266538263112316, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 30794, "learning_rate": 1.0642170151779394e-05, "epoch_seconds": 2668.3, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6158, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.9266538263112316}
{"timestamp": "2026-12-16T11:50:47.142662+00:00", "epoch": 6, "training_loss": 1.8621535967111569, "training_masked_tokens": 3722100, "validation_loss": 1.8717402047307048, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 36953, "learning_rate": 8.515186572962894e-06, "epoch_seconds": 2492.54, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 5953, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.8717402047307048}
{"timestamp": "2026-12-16T12:38:32.089034+00:00", "epoch": 7, "training_loss": 1.824063567097008, "training_masked_tokens": 3723269, "validation_loss": 1.8425415619297318, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 43112, "learning_rate": 6.388202994146393e-06, "epoch_seconds": 2807.22, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6159, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.8425415619297318}
{"timestamp": "2026-12-18T09:01:36.600446+00:00", "epoch": 8, "training_loss": 1.7918055834244428, "training_masked_tokens": 3724785, "validation_loss": 1.8113905492817244, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 49269, "learning_rate": 4.261910106539119e-06, "epoch_seconds": 1519.56, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 3269, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.8113905492817244}
{"timestamp": "2026-12-18T09:46:22.900702+00:00", "epoch": 9, "training_loss": 1.7730750867383882, "training_masked_tokens": 3724861, "validation_loss": 1.7906647623199696, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 55430, "learning_rate": 2.1342358365133907e-06, "epoch_seconds": 2649.98, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6161, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.7906647623199696}
{"timestamp": "2026-12-18T13:09:49.659611+00:00", "epoch": 10, "training_loss": 1.762295267208144, "training_masked_tokens": 3724775, "validation_loss": 1.7842406534631843, "validation_masked_tokens": 489914, "validation_is_fixed_masking": true, "global_step": 61589, "learning_rate": 7.252257696890164e-09, "epoch_seconds": 2652.58, "training_sequences": 197129, "validation_sequences": 25847, "optimizer_steps_this_epoch": 6089, "estimated_optimizer_steps_this_epoch": 6161, "best_validation_so_far": 1.7842406534631843}


### Next steps

1. Run the three continued-MLM conditions on Colab, retaining resumable checkpoints, logs and validation results.
1. Download and verify the completed run artefacts, then evaluate tokenisation, MLM behaviour and semantic retrieval against the unchanged original MacBERTh baseline.

