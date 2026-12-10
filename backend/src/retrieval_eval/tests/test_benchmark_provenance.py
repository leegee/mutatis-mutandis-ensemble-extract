import pytest

from retrieval_eval import Benchmark, BM25Index, PassageDocument, evaluate_benchmark
from retrieval_eval.adapters import BM25Retriever


def test_benchmark_hash_is_stable_and_content_addressed():
    a = Benchmark(
        name="pilot", version="1",
        queries={"q1": {"query_id": "q1", "query": "white hair"}},
        qrels={"q1": {"p2": 2, "p1": 1}},
        metadata={"scale": "local", "years": [700, 1650]},
    )
    b = Benchmark(
        name="renamed", version="9",
        queries={"q1": {"query": "white hair", "query_id": "q1"}},
        qrels={"q1": {"p1": 1, "p2": 2}},
        metadata={"years": [700, 1650], "scale": "local"},
    )
    assert a.content_hash == b.content_hash
    assert a.snapshot()["content_hash"] == a.content_hash


def test_benchmark_rejects_unknown_query_and_bad_grade():
    with pytest.raises(ValueError, match="unknown query"):
        Benchmark("x", "1", {"q": {"query": "term"}}, {"other": {"p": 1}})
    with pytest.raises(ValueError, match="integer 0..3"):
        Benchmark("x", "1", {"q": {"query": "term"}}, {"q": {"p": True}})


def test_bm25_fingerprint_captures_corpus_and_parameters():
    docs = [PassageDocument("p1", "white hair", pub_year=1200, scale="local")]
    a = BM25Index(docs, k1=1.5, b=0.75)
    b = BM25Index(docs, k1=1.8, b=0.75)
    c = BM25Index([PassageDocument("p1", "white hair altered", pub_year=1200, scale="local")])
    assert a.corpus_fingerprint == b.corpus_fingerprint
    assert a.fingerprint != b.fingerprint
    assert a.corpus_fingerprint != c.corpus_fingerprint


def test_evaluation_report_contains_reproducibility_record():
    benchmark = Benchmark(
        "tiny", "1", {"q1": {"query": "white"}},
        {"q1": {"p1": 3}}, {"scale": "local"},
    )
    index = BM25Index([PassageDocument("p1", "white hair", pub_year=1200, scale="local")])
    report = evaluate_benchmark(
        BM25Retriever(index), benchmark, scale="local", limit=5, ks=(1,)
    )
    provenance = report["provenance"]
    assert provenance["benchmark"]["content_hash"] == benchmark.content_hash
    assert provenance["corpus_fingerprint"] == index.corpus_fingerprint
    assert len(provenance["run_fingerprint"]) == 64
    assert report["mean"]["ndcg@1"] == 1.0


def test_benchmark_is_immutable_after_hashing():
    queries = {"q1": {"query": "white hair", "filters": {"year": [700, 1650]}}}
    benchmark = Benchmark("immutable", "1", queries, {"q1": {"p1": 1}})
    before = benchmark.content_hash
    queries["q1"]["query"] = "changed outside"
    with pytest.raises(TypeError):
        benchmark.queries["q1"]["query"] = "changed inside"
    assert benchmark.content_hash == before
