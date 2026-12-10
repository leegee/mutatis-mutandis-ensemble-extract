from mutatis_mutandis.fast_api.service import PassageSearchService
from retrieval_eval import BM25Index
from retrieval_eval.adapters import MacBERThRetriever, BM25Retriever
from retrieval_eval.lance_corpus import iter_canonical_passages

from mutatis_mutandis.lib.corpus_config import LANCE_INDEXES_DIR
from mutatis_mutandis.fast_api.service import PassageSearchService

service = PassageSearchService(
    LANCE_INDEXES_DIR,
    application_name="retrieval-eval",
)

documents = iter_canonical_passages(
    service,
    representation="l8",
    scale="local",
    start_year=1200,
    end_year=1500,
    batch_size=256,
)

bm25_index = BM25Index(
    documents,
    tokenizer_id="unicode-casefold-no-stemming-v1",
)

bm25 = BM25Retriever(bm25_index)
macberth = MacBERThRetriever(service, representation="l8")
