import json

import pytest

from retrieval_eval import BM25Index, PassageDocument, evaluate_retriever
from retrieval_eval.adapters import BM25Retriever
from retrieval_eval.io import load_queries, load_qrels, write_trec_run


def test_load_header_tsv_queries_and_qrels(tmp_path):
    queries_path = tmp_path / "queries.tsv"
    queries_path.write_text(
        "query_id\tquery_text\tcategory\nq1\twhite hair\tliteral\n",
        encoding="utf-8",
    )
    qrels_path = tmp_path / "qrels.tsv"
    qrels_path.write_text(
        "query_id\titeration\tpassage_id\trelevance\tjudgement_note\n"
        "q1\t0\tp1\t2\tdirect evidence\n",
        encoding="utf-8",
    )
    queries = load_queries(queries_path)
    qrels = load_qrels(qrels_path)
    assert queries["q1"]["query"] == "white hair"
    assert queries["q1"]["category"] == "literal"
    assert qrels == {"q1": {"p1": 2}}


def test_load_queries_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "queries.tsv"
    path.write_text("query_id\tquery_text\nq1\tone\nq1\ttwo\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate query_id"):
        load_queries(path)


def test_load_qrels_rejects_duplicate_pairs_and_bad_grades(tmp_path):
    path = tmp_path / "qrels.tsv"
    path.write_text(
        "query_id\tpassage_id\trelevance\nq1\tp1\t2\nq1\tp1\t1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate qrel"):
        load_qrels(path)
    path.write_text("query_id\tpassage_id\trelevance\nq1\tp1\t4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="0-3 scale"):
        load_qrels(path)


def test_evaluation_writes_trec_run_with_distance_converted_to_score(tmp_path):
    class DistanceRetriever:
        def describe(self):
            return {"name": "test-distance"}

        def search(self, query, *, limit, start_year, end_year, scale):
            return [
                {"passage_id": "p1", "distance": 0.1, "rank": 1},
                {"passage_id": "p2", "distance": 0.3, "rank": 2},
            ]

    queries = {"q1": {"query_id": "q1", "query": "white hair"}}
    qrels = {"q1": {"p1": 2}}
    report = evaluate_retriever(
        DistanceRetriever(), queries, qrels, scale="local", ks=(1, 2), limit=2
    )
    out = tmp_path / "runs" / "macberth.tsv"
    assert write_trec_run(report, out, run_name="macberth_l8") == 2
    rows = out.read_text(encoding="utf-8").splitlines()
    assert rows[0].split("\t") == ["q1", "Q0", "p1", "1", "-0.1000000000", "macberth_l8"]
    assert rows[1].split("\t")[2] == "p2"


def test_jsonl_input_remains_supported(tmp_path):
    path = tmp_path / "queries.jsonl"
    path.write_text(json.dumps({"query_id": "q1", "query": "white hair"}) + "\n", encoding="utf-8")
    assert load_queries(path)["q1"]["query"] == "white hair"
