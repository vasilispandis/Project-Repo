from types import SimpleNamespace
import unittest

from app.evaluate import _rank_labeled_cases, _summarize_ranks


class RetrievalEvaluationTests(unittest.TestCase):
    def test_unlabeled_cases_do_not_dilute_retrieval_metrics(self) -> None:
        cases = [
            SimpleNamespace(case_id="hit", question="one",
                            expected={"source_id": "doc-a"}),
            SimpleNamespace(case_id="miss", question="two",
                            expected={"source_id": "doc-c"}),
            SimpleNamespace(case_id="unlabeled", question="three",
                            expected={"route": "service_request"}),
        ]
        queried: list[str] = []

        def retrieve(question: str, top_k: int):
            queried.append(question)
            if question == "one":
                return ([{"id": "doc-b"}, {"id": "doc-a"}][:top_k], "fixture")
            return ([{"id": "doc-b"}][:top_k], "fixture")

        ranked, skipped = _rank_labeled_cases(cases, retrieve)
        ranks = [rank for _, _, rank, _ in ranked]
        hits, recall, mrr = _summarize_ranks(ranks)

        self.assertEqual(queried, ["one", "two"])
        self.assertEqual(skipped, 1)
        self.assertEqual(hits, 1)
        self.assertEqual(recall, 0.5)
        self.assertEqual(mrr, 0.25)

    def test_empty_retrieval_labeled_set_has_zero_metrics(self) -> None:
        self.assertEqual(_summarize_ranks([]), (0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
