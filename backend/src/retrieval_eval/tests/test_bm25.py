from retrieval_eval.bm25 import BM25Index, PassageDocument


def test_bm25_ranks_exact_term_and_filters_scale_year():
    docs = [
        PassageDocument("p1", "white hair and pale skin", pub_year=1200, scale="local"),
        PassageDocument("p2", "the white horse", pub_year=1300, scale="local"),
        PassageDocument("p3", "white hair", pub_year=1500, scale="broad"),
    ]
    index = BM25Index(docs)
    hits = index.search("white hair", scale="local", start_year=1100, end_year=1400)
    assert hits[0]["passage_id"] == "p1"
    assert {h["passage_id"] for h in hits} == {"p1", "p2"}
