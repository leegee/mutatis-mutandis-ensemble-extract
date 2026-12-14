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

New vocabulary entries will initially be assigned embeddings derived from their existing WordPiece components, using the mean of the constituent token embeddings as a starting point.

For example:

\[
E(\text{þe}) =
\frac{E(\text{þ}) + E(\text{##e})}{2}
\]

The same principle will be applied to the constituent pieces of other candidate forms.

The model's embedding matrix will be resized to accommodate the new entries. The initialised embeddings will then be updated during continued MLM pre-training.

This provides a reproducible initialisation strategy, although it does not guarantee that the resulting embeddings will be optimal. The implementation must also verify that the masked-language-model output embeddings and any tied weights are handled correctly when resizing the vocabulary.

The original MacBERTh checkpoint and tokenizer will remain unchanged. Separate model checkpoints and tokenizers will be maintained for A and C.

### Experimental controls

To make the comparisons meaningful:

- All variants will start from the same original MacBERTh checkpoint.
- The same training corpus and document-level training/validation split will be used.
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
- Corpus manifest, document counts and word counts.
- Text-normalisation policy and character substitution/removal statistics.
- Original MacBERTh model and tokenizer configuration.
- Full-corpus tokenizer diagnostic outputs.
- Candidate-generation script and candidate CSV files.
- Exact vocabulary additions for each experimental variant.
- Tokenizer-extension test reports and saved tokenizers.
- Embedding-initialisation method.
- Training configuration, corpus split, checkpoints and training logs.
- Evaluation queries, relevance judgements and retrieval results.

This documentation is intended to support a transparent account of the adaptation process, its motivation, and the empirical effects of vocabulary extension on Middle English semantic retrieval.

## Current status

**Completed:**

- CME corpus download and extraction.
- Corpus normalisation for model input.
- Inspection of the existing MacBERTh tokenizer.
- Initial tokenizer diagnostics.
- Full-corpus fragmentation and unknown-token analysis.
- Candidate vocabulary generation and preliminary budget estimates.
- Construction of three 500-entry candidate sets.
- Successful tokenizer-extension tests for A, B and C.
- Verification that all candidate entries are recognised as single tokens before and after saving and reloading.
- Measurement of actual corpus-wide token savings for all three variants.

**Decisions:**

- Retain A (500 most frequent eligible candidates overall) and C (250 thorn/yogh plus 250 other candidates) for the initial continued-pretraining experiments.
- Retain B as a completed comparison, but do not include it in the first training runs.
- Use the original-vocabulary continued-pretraining model as a control.
- Initialise new vocabulary embeddings from the mean of their original WordPiece embeddings.
- Preserve the original MacBERTh checkpoint and tokenizer as an unchanged baseline.

**Next:**

1. Implement and test embedding initialisation and model vocabulary resizing for A and C.
2. Prepare the controlled continued-MLM experiments, including the original-vocabulary training control.
3. Establish the document-level training/validation split and training configuration.
4. Train the three continued-pretraining variants.
5. Evaluate their language-modelling behaviour and semantic retrieval performance against the unchanged original MacBERTh baseline.

No vocabulary changes have been made to the original model, and no adapted model has yet been trained.
