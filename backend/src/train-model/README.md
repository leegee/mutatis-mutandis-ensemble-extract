# MacBERTh Continued Pre-training: Progress Note

**Date:** 14 December 2026

## Aim

Prepare a Middle English-adapted MacBERTh model for semantic search and computational analysis, while retaining the existing MacBERTh model as a baseline. The immediate plan is to assess the existing tokenizer before deciding whether vocabulary extension is justified.

## Corpus preparation

- Downloaded the Corpus of Middle English Prose and Verse (CME) XML collection.
- Implemented an extraction pipeline that writes one plain-text file per document, together with a manifest and an error log.
- The extraction uses the main text body, preserves the source spelling, and handles editorial correction/deletion markup.
- The current working corpus contains **297 extracted documents** and approximately **16.2 million words**.
- All extracted documents are now understood to contain more than 6,000 words, with most exceeding 30,000 words. The corpus is being treated as suitable for the initial experiment.

## Existing-model tokenizer diagnostics

A diagnostic run is being used to examine how the existing MacBERTh tokenizer handles CME text. It measures token fragmentation and records frequent forms and character sequences that may be poorly represented.

An initial sample of approximately one million whitespace-delimited words shows substantial fragmentation among frequent Middle English forms, especially those containing thorn (*þ*) and yogh (*ȝ*). Examples include:

| Form | Frequency in sample | Existing tokenisation |
|---|---:|---|
| `þe` | 26,719 | `þ ##e` |
| `þat` | 22,335 | `þ ##at` |
| `þei` | 7,818 | `þ ##e ##i` |
| `þis` | 6,696 | `þ ##is` |
| `ȝif` | 1,348 | `ȝ ##if` |
| `oþer` | 1,785 | `o ##þ ##er` |
| `wiþ` | 1,653 | `wi ##þ` |
| `noȝt` | 461 | `no ##ȝ ##t` |

These results suggest that the tokenizer can represent the relevant characters, but often segments frequent Middle English words into several pieces. This is a question of segmentation efficiency and learned representation, rather than evidence of widespread unknown-token failures; the inspected output contained no unknown pieces.

Punctuation attached to whitespace-delimited forms can inflate the apparent number of distinct candidates, so punctuation will need to be normalised or excluded when constructing a candidate vocabulary. The original text and the production passage-encoding procedure will remain unchanged for the baseline.

## Next steps

1. Complete and inspect the tokenizer diagnostics, including the summary and character-sequence reports.
2. Quantify the potential benefit of adding a limited set of frequent Middle English forms, weighted by corpus frequency and reduction in subword pieces.
3. Inspect the tokenizer configuration and normalisation behaviour before selecting additions.
4. If the diagnostics justify it, run a controlled comparison between:
   - continued MLM pre-training with the original vocabulary; and
   - continued MLM pre-training with a carefully extended vocabulary.
5. Keep the original model and tokenizer intact. Evaluate both variants on the same held-out data and retrieval tasks before considering any change to the production encoder.

## Current status

Corpus preparation is complete for the initial experiment. Tokenizer diagnostics are in progress. No vocabulary changes have yet been made, and no adapted model has yet been trained.