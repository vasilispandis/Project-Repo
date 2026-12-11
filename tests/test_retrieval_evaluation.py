import pytest

from app import evaluate, retrieval
from project.contracts import GoldCase, GoldSet


def test_retrieval_scores_only_labeled_cases_and_ignores_zero_scores(monkeypatch):
    def search(question, *, top_k, keyword_only):
        assert top_k == 3 and keyword_only
        assert question in {"hit", "miss"}
        return [
            {"id": "first", "score": 1},
            {"id": "second", "score": 0.5},
            {"id": "unrelated", "score": 0},
        ], "keyword-fallback"

    monkeypatch.setattr(evaluate, "search", search)
    gold = GoldSet(cases=[
        GoldCase(case_id=case_id, week_added=12, question=case_id,
                 expected=expected, expected_behavior="Synthetic test label.")
        for case_id, expected in (
            ("hit", {"source_id": "second"}),
            ("miss", {"source_id": "unrelated"}),
            ("other task", {"invoice_image": "invoice.png"}),
            ("missing label", {"source_id": ""}),
        )
    ])
    report = evaluate.evaluate_retrieval(gold)
    assert report["total_gold_cases"] == 4
    assert report["retrieval_cases"] == 2
    assert report["recall_at_3"] == 0.5
    assert report["mrr_at_3"] == 0.25
    assert [row["rank"] for row in report["rows"]] == [2, None]
    with pytest.raises(ValueError, match="no cases labeled"):
        evaluate.evaluate_retrieval(GoldSet(cases=gold.cases[2:]))


def test_keyword_mode_never_calls_embeddings(monkeypatch):
    monkeypatch.setattr(retrieval, "_load_vectors", lambda _: pytest.fail("Unexpected embedding lookup"))
    monkeypatch.setattr(retrieval, "embed_many", lambda _: pytest.fail("Unexpected embedding request"))
    rows, mode = retrieval.search("register an address", keyword_only=True)
    assert mode == "keyword-fallback"
    assert rows[0]["id"] == "commune-handbook#address-changes"


def test_embedding_cache_is_invalidated_by_a_model_change(tmp_path, monkeypatch):
    index = tmp_path / "vectors.json"
    chunks = [{"id": "example", "title": "Example", "text": "Synthetic handbook."}]
    calls = []

    def embed(texts):
        calls.append(texts)
        return [[0.5, 0.5]]

    monkeypatch.setattr(retrieval, "INDEX_PATH", index)
    monkeypatch.setattr(retrieval, "embed_many", embed)
    monkeypatch.setattr(retrieval, "_vectors", None)
    monkeypatch.setattr(retrieval, "_mode", "not-loaded")
    monkeypatch.setattr(retrieval, "EMBED_MODEL", "first")
    assert retrieval._load_vectors(chunks)
    assert retrieval._load_vectors(chunks)
    assert len(calls) == 1
    monkeypatch.setattr(retrieval, "EMBED_MODEL", "second")
    assert retrieval._load_vectors(chunks)
    assert len(calls) == 2
    with pytest.raises(ValueError, match="dimensions differ"):
        retrieval._cosine([1], [1, 0])
