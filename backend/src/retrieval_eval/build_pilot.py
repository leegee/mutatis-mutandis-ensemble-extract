from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR
from mutatis_mutandis.fast_api.service import PassageSearchService

from retrieval_eval import BM25Index
from retrieval_eval.adapters import BM25Retriever
from retrieval_eval.lance_corpus import iter_canonical_passages

START_YEAR = 1400
END_YEAR = 1600

service = PassageSearchService(LANCE_INDEXES_DIR)

indexes = {}

for scale in ("local", "medium", "broad"):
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

    print("Documents:", index.n)
    print("Average document length:", round(index.avgdl, 2))
    print("Vocabulary size:", len(index.doc_freqs))
    print("Corpus fingerprint:", index.corpus_fingerprint)
    print("Index fingerprint:", index.fingerprint)

    print("\nSample search:")
    retriever = BM25Retriever(index)

    for hit in retriever.search(
        "white hair",
        limit=5,
        start_year=START_YEAR,
        end_year=END_YEAR,
        scale=scale,
    ):
        print(
            hit["rank"],
            hit["passage_id"][:16],
            hit["pub_year"],
            round(hit["score"], 4),
            repr(hit["text"][:100]),
        )

print("\nAll three indexes built successfully.")