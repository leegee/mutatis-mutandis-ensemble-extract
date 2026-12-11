
"""diagnose_pilot.py - Diagnose BM25 term matching across the three canonical passage scales."""

import math

from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR
from mutatis_mutandis.fast_api.service import PassageSearchService

from retrieval_eval import BM25Index
from retrieval_eval.bm25 import default_tokenize
from retrieval_eval.lance_corpus import iter_canonical_passages


START_YEAR = 1400
END_YEAR = 1600
SCALES = ("local", "medium", "broad")
QUERIES = ("white", "hair", "white hair")


def term_contribution(index, passage_id, term):
    """Return this term's contribution to a document's BM25 score."""
    tf = index.term_freqs[passage_id].get(term, 0)
    if not tf:
        return 0.0

    df = index.doc_freqs[term]
    idf = math.log1p(
        (index.n - df + 0.5) / (df + 0.5)
    )

    dl = index.lengths[passage_id]
    denominator = (
        tf
        + index.k1 * (
            1 - index.b
            + index.b * dl / (index.avgdl or 1.0)
        )
    )

    return idf * tf * (index.k1 + 1) / denominator


def main():
    service = PassageSearchService(LANCE_INDEXES_DIR)
    indexes = {}

    for scale in SCALES:
        print(f"\nBuilding {scale} index...")

        documents = list(iter_canonical_passages(
            service,
            representation="l8",
            scale=scale,
            start_year=START_YEAR,
            end_year=END_YEAR,
            batch_size=256,
        ))

        index = BM25Index(
            documents,
            k1=1.5,
            b=0.75,
            tokenizer_id="unicode-casefold-no-stemming-v1",
        )
        indexes[scale] = index

        print(
            f"Documents: {index.n:,}; "
            f"average length: {index.avgdl:.2f}; "
            f"vocabulary: {len(index.doc_freqs):,}"
        )

        for term in ("white", "hair"):
            print(
                f"  df({term!r}) = "
                f"{index.doc_freqs.get(term, 0):,}"
            )

        # Count passages containing either or both terms.
        white_ids = {
            pid for pid, tf in index.term_freqs.items()
            if tf.get("white", 0)
        }
        hair_ids = {
            pid for pid, tf in index.term_freqs.items()
            if tf.get("hair", 0)
        }

        print(
            f"  white only: {len(white_ids - hair_ids):,}; "
            f"hair only: {len(hair_ids - white_ids):,}; "
            f"both: {len(white_ids & hair_ids):,}; "
            f"neither: {index.n - len(white_ids | hair_ids):,}"
        )

    # Check whether the vocabularies are actually identical.
    print("\nVocabulary comparison:")
    vocabularies = {
        scale: set(index.doc_freqs)
        for scale, index in indexes.items()
    }

    for scale in SCALES:
        others = set.union(*(
            vocabularies[other]
            for other in SCALES if other != scale
        ))
        print(
            f"  {scale}: "
            f"{len(vocabularies[scale] - others)} unique terms"
        )

    print(
        "  All three vocabularies identical:",
        all(
            vocabularies[a] == vocabularies[b]
            for a in SCALES
            for b in SCALES
        ),
    )

    # Run the same queries independently against each index.
    for scale, index in indexes.items():
        print(f"\n{'=' * 72}")
        print(f"SCALE: {scale.upper()}")
        print(f"{'=' * 72}")

        for query in QUERIES:
            terms = list(dict.fromkeys(default_tokenize(query)))

            print(f"\nQuery: {query!r}  Terms: {terms}")

            hits = index.search(
                query,
                limit=5,
                start_year=START_YEAR,
                end_year=END_YEAR,
                scale=scale,
            )

            if not hits:
                print("  No results.")
                continue

            for hit in hits:
                pid = hit["passage_id"]
                contributions = {
                    term: term_contribution(index, pid, term)
                    for term in terms
                    if index.term_freqs[pid].get(term, 0)
                }

                breakdown = ", ".join(
                    f"{term}={score:.4f}"
                    for term, score in contributions.items()
                )

                print(
                    f"  {hit['rank']}. "
                    f"{hit['pub_year']} "
                    f"{pid[:16]} "
                    f"score={hit['score']:.4f} "
                    f"[{breakdown}]"
                )
                print(f"     {hit['text']!r}")

    # Exploratory historical spelling check.
    # These are candidates to investigate, not an established equivalence list.

    CANDIDATES = ("hair", "heer", "heir", "haire", "heare", "hayre", "hare")

    print("\nHistorical hair-form investigation:")

    for scale, index in indexes.items():
        print(f"\n{scale.upper()}")

        for form in CANDIDATES:
            df = index.doc_freqs.get(form, 0)
            if not df:
                continue

            white_ids = {
                pid for pid, tf in index.term_freqs.items()
                if tf.get("white", 0)
            }
            form_ids = {
                pid for pid, tf in index.term_freqs.items()
                if tf.get(form, 0)
            }

            shared = white_ids & form_ids

            print(
                f"\n  {form!r}: df={df}, "
                f"passages containing both white and {form}={len(shared)}"
            )

            for pid in list(sorted(shared))[:3]:
                doc = index.documents[pid]
                print(
                    f"    {doc.pub_year} {pid[:16]}: "
                    f"{doc.text!r}"
                )

    # Exploratory historical spelling check.
    # These are candidates to investigate, not an established equivalence list.

    CANDIDATES = ("hair", "heer", "heir", "haire", "heare", "hayre", "hare")

    print("\nHistorical hair-form investigation:")

    for scale, index in indexes.items():
        print(f"\n{scale.upper()}")

        for form in CANDIDATES:
            df = index.doc_freqs.get(form, 0)
            if not df:
                continue

            white_ids = {
                pid for pid, tf in index.term_freqs.items()
                if tf.get("white", 0)
            }
            form_ids = {
                pid for pid, tf in index.term_freqs.items()
                if tf.get(form, 0)
            }

            shared = white_ids & form_ids

            print(
                f"\n  {form!r}: df={df}, "
                f"passages containing both white and {form}={len(shared)}"
            )

            for pid in list(sorted(shared))[:3]:
                doc = index.documents[pid]
                print(
                    f"    {doc.pub_year} {pid[:16]}: "
                    f"{doc.text!r}"
                )


if __name__ == "__main__":
    main()
