from retrieval_eval.metrics import *


def test_metrics_known_ranking():
    ranked = ["a", "x", "b", "c"]
    qrels = {"a": 3, "b": 1, "c": 0, "d": 2}
    assert precision_at_k(ranked, qrels, 3) == 2 / 3
    assert recall_at_k(ranked, qrels, 3) == 2 / 3
    assert reciprocal_rank(ranked, qrels) == 1.0
    assert abs(average_precision(ranked, qrels) - ((1 + 2/3) / 3)) < 1e-12
    assert 0 < ndcg_at_k(ranked, qrels, 3) < 1


def test_duplicate_hits_are_counted_once():
    assert precision_at_k(["a", "a", "b"], {"a": 1, "b": 1}, 3) == 2 / 3


def test_empty_relevance_is_zero():
    assert recall_at_k(["a"], {}, 5) == 0
    assert ndcg_at_k(["a"], {}, 5) == 0
