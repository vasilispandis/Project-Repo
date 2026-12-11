"""Evaluate handbook retrieval on gold cases with a labeled source ID."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import datetime
import json
from pathlib import Path
from time import perf_counter
from typing import Any

from .config import ARTIFACTS_DIR, EMBED_MODEL
from .retrieval import search
from project.contracts import GoldSet


def _rank_labeled_cases(
    cases: list[Any],
    retrieve: Callable[[str, int], tuple[list[dict], str]],
) -> tuple[list[tuple[str, str, int | None, str]], int]:
    """Rank only cases carrying a source label; keep old lab callers working."""
    ranked: list[tuple[str, str, int | None, str]] = []
    skipped = 0
    for case in cases:
        expected = case.expected if isinstance(case.expected, dict) else {}
        source_id = expected.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            skipped += 1
            continue
        results, mode = retrieve(case.question, 3)
        ranks = [i for i, row in enumerate(results, start=1)
                 if row.get("id") == source_id]
        ranked.append((case.case_id, source_id, ranks[0] if ranks else None, mode))
    return ranked, skipped


def _summarize_ranks(ranks: list[int | None]) -> tuple[int, float, float]:
    hits = sum(rank is not None for rank in ranks)
    count = len(ranks)
    recall = hits / count if count else 0.0
    mrr = sum(1 / rank if rank else 0.0 for rank in ranks) / count if count else 0.0
    return hits, recall, mrr


def evaluate_retrieval(gold: GoldSet, *, keyword_only: bool = True) -> dict:
    started = perf_counter()
    rows = []
    for case in gold.cases:
        expected = case.expected if isinstance(case.expected, dict) else {}
        expected_source = expected.get("source_id")
        if not isinstance(expected_source, str) or not expected_source.strip():
            continue
        results, mode = search(case.question, top_k=3, keyword_only=keyword_only)
        if not keyword_only and mode != "ollama-embeddings":
            raise ValueError(f"Embeddings unavailable for {case.case_id} ({mode}).")
        retrieved = [result["id"] for result in results if result["score"] > 0]
        rank = retrieved.index(expected_source) + 1 if expected_source in retrieved else None
        rows.append({"case_id": case.case_id, "expected_source": expected_source,
                     "retrieved_sources": retrieved, "rank": rank, "slice_tags": case.slice_tags})
    if not rows:
        raise ValueError("The gold set has no cases labeled with expected.source_id.")
    hits = sum(row["rank"] is not None for row in rows)
    return {
        "run_date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "corpus": "data/corpus/*.md",
        "retrieval_mode": "keyword" if keyword_only else "ollama-embeddings",
        "embedding_model": None if keyword_only else EMBED_MODEL,
        "judge_model_calls": 0,
        "k": 3,
        "total_gold_cases": len(gold.cases),
        "retrieval_cases": len(rows),
        "hits": hits,
        "recall_at_3": hits / len(rows),
        "mrr_at_3": sum(1 / row["rank"] for row in rows if row["rank"]) / len(rows),
        "wall_seconds": round(perf_counter() - started, 6),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embeddings", action="store_true", help="Require local Ollama embeddings.")
    parser.add_argument("--json", type=Path, help="Write the run conditions and per-case results to a file.")
    args = parser.parse_args()
    gold_path = ARTIFACTS_DIR / "goldset.json"
    gold = GoldSet.model_validate_json(gold_path.read_text(encoding="utf-8"))
    try:
        report = evaluate_retrieval(gold, keyword_only=not args.embeddings)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{report['retrieval_cases']} labeled retrieval cases out of {report['total_gold_cases']} gold cases")
    print(f"Run: {report['run_date']} | mode: {report['retrieval_mode']} | judge model calls: 0")
    for row in report["rows"]:
        print(f"{row['case_id']}: expected={row['expected_source']} rank={row['rank']}")
    print(f"Recall@3: {report['hits']}/{report['retrieval_cases']} ({report['recall_at_3']:.3f})")
    print(f"MRR@3: {report['mrr_at_3']:.3f}")
    print(f"Total retrieval wall time: {report['wall_seconds']:.3f}s")
    print("Scope: source ranking only. Answer correctness and refusal behavior need separate checks.")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
