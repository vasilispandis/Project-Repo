"""Offline retrieval evaluation against the editable gold set."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .config import ARTIFACTS_DIR
from .retrieval import search
from project.contracts import GoldSet


def main() -> None:
    gold_path = ARTIFACTS_DIR / "goldset.json"
    gold = GoldSet.model_validate_json(gold_path.read_text(encoding="utf-8"))
    cases = gold.cases
    reciprocal_ranks = []
    hits = 0
    modes = set()
    print(f"Gold set: {len(cases)} cases | date: {date.today().isoformat()} | model calls for judging: 0")
    for case in cases:
        results, mode = search(case.question, top_k=3)
        modes.add(mode)
        expected = case.expected if isinstance(case.expected, dict) else {}
        expected_source = expected.get("source_id")
        ranks = [index for index, result in enumerate(results, start=1)
                 if result["id"] == expected_source]
        rank = ranks[0] if ranks else None
        hits += rank is not None
        reciprocal_ranks.append(1 / rank if rank else 0.0)
        print(f"{case.case_id}: expected={expected_source} rank={rank}")
    count = len(cases) or 1
    print(f"Recall@3: {hits}/{len(cases)} ({hits / count:.3f})")
    print(f"MRR@3: {sum(reciprocal_ranks) / count:.3f}")
    print(f"retrieval_mode(s): {', '.join(sorted(modes)) or 'none'}")
    print("These are retrieval-only measurements; they do not measure answer quality.")


if __name__ == "__main__":
    main()
