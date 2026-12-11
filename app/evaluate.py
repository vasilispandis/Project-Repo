"""Offline retrieval evaluation against the editable gold set."""
from __future__ import annotations

from datetime import date
from collections.abc import Callable
from typing import Any

from .config import ARTIFACTS_DIR
from .retrieval import search
from project.contracts import GoldSet


def _rank_labeled_cases(
    cases: list[Any],
    retrieve: Callable[[str, int], tuple[list[dict], str]],
) -> tuple[list[tuple[str, str, int | None, str]], int]:
    """Rank only cases with an explicit expected source label.

    The gold set also contains routing, privacy, and red-team cases. Those are
    useful for the app, but without an expected source they are not retrieval
    misses and must not dilute Recall@k or MRR.
    """
    ranked_cases: list[tuple[str, str, int | None, str]] = []
    skipped = 0
    for case in cases:
        expected = case.expected if isinstance(case.expected, dict) else {}
        expected_source = expected.get("source_id")
        if not isinstance(expected_source, str) or not expected_source.strip():
            skipped += 1
            continue

        results, mode = retrieve(case.question, 3)
        ranks = [index for index, result in enumerate(results, start=1)
                 if result["id"] == expected_source]
        ranked_cases.append((case.case_id, expected_source,
                             ranks[0] if ranks else None, mode))
    return ranked_cases, skipped


def _summarize_ranks(ranks: list[int | None]) -> tuple[int, float, float]:
    hits = sum(rank is not None for rank in ranks)
    count = len(ranks)
    recall = hits / count if count else 0.0
    mrr = (sum(1 / rank if rank else 0.0 for rank in ranks) / count
           if count else 0.0)
    return hits, recall, mrr


def main() -> None:
    gold_path = ARTIFACTS_DIR / "goldset.json"
    gold = GoldSet.model_validate_json(gold_path.read_text(encoding="utf-8"))
    cases = gold.cases
    ranked_cases, skipped = _rank_labeled_cases(cases, search)
    modes = {mode for _, _, _, mode in ranked_cases}
    print(
        f"Gold set: {len(cases)} cases | {len(ranked_cases)} retrieval-labeled | "
        f"{skipped} without an expected source (excluded) | "
        f"date: {date.today().isoformat()} | model calls for judging: 0"
    )
    for case_id, expected_source, rank, _ in ranked_cases:
        print(f"{case_id}: expected={expected_source} rank={rank}")
    ranks = [rank for _, _, rank, _ in ranked_cases]
    hits, recall, mrr = _summarize_ranks(ranks)
    print(f"Recall@3: {hits}/{len(ranked_cases)} ({recall:.3f})")
    print(f"MRR@3: {mrr:.3f}")
    print(f"retrieval_mode(s): {', '.join(sorted(modes)) or 'none'}")
    print("These are retrieval-only measurements; they do not measure answer quality.")


if __name__ == "__main__":
    main()
