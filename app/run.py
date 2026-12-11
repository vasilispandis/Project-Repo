"""Command-line entry point for local app smoke runs and gold-set batches."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys
import time

from .config import ARTIFACTS_DIR, CHAT_MODEL, OLLAMA_URL, TEMPERATURE
from .pipeline import process_request
from project.contracts import GoldSet


def _stages() -> int:
    print("Service Desk Assistant pipeline stages (local prototype)")
    for name, state in (
        ("Input size / empty check", "implemented; blocks invalid input"),
        ("Instruction marker scan", "implemented; flags, does not prove safety"),
        ("Route classification", "local model with deterministic fallback"),
        ("Handbook retrieval", "local embeddings or keyword fallback"),
        ("Grounded answer", "local model; citation guard rewrites unsupported output"),
        ("Case-memory tool", "explicit handle; reads approved status/route/sections only"),
        ("Invoice image extraction", "schema, amount, code triage, then human approval"),
        ("Proposal gate", "optional; stages a pending proposal, never posts externally"),
        ("Human review", "required before a local proposal becomes an approved case"),
    ):
        print(f"  {name:<31} {state}")
    print(f"\nConfigured model: {CHAT_MODEL}")
    print(f"Local endpoint:   {OLLAMA_URL}")
    print(f"Temperature:      {TEMPERATURE}")
    return 0


def _batch(repeat: int, limit: int | None) -> int:
    path = ARTIFACTS_DIR / "goldset.json"
    gold = GoldSet.model_validate_json(path.read_text(encoding="utf-8"))
    cases = gold.cases
    if limit is not None:
        cases = cases[:limit]
    if not cases:
        raise SystemExit("the gold set has no cases to run")

    started = time.perf_counter()
    routes: Counter[str] = Counter()
    errors = 0
    completed = 0
    for repetition in range(1, repeat + 1):
        for case in cases:
            result = process_request(case.question, case_id=case.case_id)
            completed += 1
            if result.get("error"):
                errors += 1
            else:
                routes[result["route"]] += 1
            print(f"  {repetition}/{repeat} {case.case_id:<16}"
                  f"{'ERROR' if result.get('error') else result['route']:<18}"
                  f"{result.get('elapsed_seconds', 0):>7.2f}s")

    elapsed = time.perf_counter() - started
    print(f"\nBatch complete: {completed} runs from {len(cases)} cases x {repeat} repeat(s)")
    print(f"Errors: {errors} | routes: {dict(routes)} | wall time: {elapsed:.2f}s")
    print("These traces record app behavior; this summary is not a quality score.")
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--batch", action="store_true",
                      help="run the local gold set and write app traces")
    mode.add_argument("--route", choices=("request",),
                      help="run one request through the pipeline")
    parser.add_argument("--repeat", type=int, default=1,
                        help="number of gold-set passes in batch mode")
    parser.add_argument("--limit", type=int, default=None,
                        help="run only the first N gold cases (for a smoke run)")
    parser.add_argument("--propose", action="store_true",
                        help="stage an eligible action for local human review")
    parser.add_argument("--case-handle", default=None,
                        help="reuse approved case status and section context by handle")
    parser.add_argument("--stages", action="store_true",
                        help="print implemented stages without calling a model")
    parser.add_argument("message", nargs="*",
                        help="request text for --route request")
    args = parser.parse_args(argv)

    if args.stages:
        return _stages()
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.batch:
        if args.message:
            parser.error("do not pass request text with --batch")
        if args.propose:
            parser.error("--propose is for a single --route request")
        return _batch(args.repeat, args.limit)
    if args.route:
        if not args.message:
            parser.error("--route request needs a message")
        if args.limit is not None or args.repeat != 1:
            parser.error("--limit and --repeat apply only to --batch")
        result = process_request(" ".join(args.message), propose=args.propose,
                                 case_handle=args.case_handle)
        if result.get("error"):
            print(result["error"])
            return 1
        print(f"route:   {result['route']}")
        print(f"answer:  {result['answer']}")
        print(f"sources: {[source['id'] for source in result['sources']]}")
        print(f"trace:   {result['trace_id']}")
        if result.get("proposal_id"):
            print(f"pending proposal: {result['proposal_id']}")
        if result.get("case_memory"):
            print(f"case memory:      {result['case_memory']}")
        return 0
    parser.error("choose --stages, --batch, or --route request MESSAGE")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
