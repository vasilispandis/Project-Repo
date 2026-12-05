"""Blocks 1 to 3. Three architectures on the same task. TODO 6 and 7.

    python 01_compare.py --replay
    python 01_compare.py --runs 3

Same task, same repository, same verifier, one variable: how much
architecture sits between the model and the edit.

  A  baseline          free-form tool loop, the week 4 shape on Pydantic AI
  B  planner + fixer   plan, validate the plan, then one structured proposal
  C  B + reviewer      the same, with a second agent gating the proposal

The written answers are at the bottom.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from datetime import datetime

from agents import (AGENT_USAGE_LIMITS, Verdict, baseline, propose, reviewer,
                    run_bounded, validate_plan)
from pydantic_ai import UsageLimits
from repo import Work, apply_fix, diff_summary, run_tests

from project.contracts import GoldCase, GoldSet
from project.fixtures import load_or_reference
from project.trace import TraceRecorder, local_conditions, write_json

LAB = "week05_planner_multi_agent"
BASELINE_USAGE_LIMITS = UsageLimits(
    request_limit=6, tool_calls_limit=8, total_tokens_limit=12000)

TASK = ("A test is failing. The off-peak discount is meant to apply to "
        "bookings that start at 20:00 or later, but a booking starting "
        "exactly at 20:00 does not receive it. Fix the bug. Do not change "
        "any test file.")


def record(arch: str, run_index: int, outcome: str, **notes) -> None:
    rec = TraceRecorder(
        week=5, case_id=f"{arch}-run{run_index}",
        conditions=local_conditions("qwen2.5:7b", temperature=0.0,
                                    architecture=arch,
                                    source="local lab run"),
        user_input=TASK)
    with rec.step("check", "run_tests") as span:
        span.detail(**{k: str(v)[:200] for k, v in notes.items()})
    rec.finish(output=str(notes.get("fix", "")), outcome=outcome,
        source="local lab run", **{
        k: str(v)[:300] for k, v in notes.items()})


async def run_baseline(index: int) -> dict:
    work = Work.fresh()
    t0 = time.perf_counter()
    _, usage, error = await run_bounded(
        baseline, TASK, deps=work, usage_limits=BASELINE_USAGE_LIMITS)
    if error is not None:
        print(f"    baseline run {index} stopped: {type(error).__name__}")
    green = run_tests(work).passed
    row = {"architecture": "A baseline", "green": green,
           "tool_calls": usage["tool_calls"],
           "model_requests": usage["model_requests"],
           "tokens": usage["tokens"],
           "budget_exhausted": type(error).__name__ == "UsageLimitExceeded",
           "error_class": type(error).__name__ if error else None,
           "seconds": round(time.perf_counter() - t0, 1)}
    record("A-baseline", index, "ok" if green else "error", **row)
    work.cleanup()
    return row


async def run_planned(index: int, with_reviewer: bool) -> dict:
    work = Work.fresh()
    t0 = time.perf_counter()
    out = await propose(work, TASK, use_plan=True)
    fix = out["fix"]

    if fix is None:
        row = {"architecture": "C planner+reviewer" if with_reviewer
               else "B planner", "green": False,
               "plan_ok": out["plan_ok"],
               "plan_problems": out["plan_problems"],
               "refused": out.get("refused", out.get("error_class", "no_fix_proposed")),
               "error_class": out.get("error_class"),
               "budget_exhausted": out.get("error_class") == "UsageLimitExceeded",
               "tokens": out["tokens"],
               "model_requests": out["model_requests"],
               "tool_calls": out["tool_calls"],
               "seconds": round(time.perf_counter() - t0, 1)}
        record(row["architecture"], index, "blocked", **row)
        work.cleanup()
        return row

    verdict = None
    reviewer_error = None
    if with_reviewer:
        diff = diff_summary(work, fix.path, fix.old_line, fix.new_line)
        failing = run_tests(work).output
        r, usage, reviewer_error = await run_bounded(
            reviewer, f"Proposed change:\n{diff}\n\n"
            f"Failing test output:\n{failing}")
        out["tokens"] += usage["tokens"]
        out["model_requests"] += usage["model_requests"]
        out["tool_calls"] += usage["tool_calls"]
        if reviewer_error is None:
            verdict = r.output

    applied = "not attempted"
    if not with_reviewer or (verdict is not None and verdict.decision == "approve"):
        applied = apply_fix(work, fix.path, fix.old_line, fix.new_line)
    green = run_tests(work).passed

    row = {"architecture": "C planner+reviewer" if with_reviewer
           else "B planner", "green": green,
           "plan_ok": out["plan_ok"], "plan_problems": out["plan_problems"],
           "applied": applied,
           "verdict": verdict.decision if verdict else None,
           "verdict_reason": verdict.reason if verdict else None,
           "reviewer_error_class": type(reviewer_error).__name__ if reviewer_error else None,
           "fix": f"{fix.path}: {fix.old_line.strip()} -> "
                  f"{fix.new_line.strip()}",
           "tokens": out["tokens"],
           "model_requests": out["model_requests"],
           "tool_calls": out["tool_calls"],
           "seconds": round(time.perf_counter() - t0, 1)}
    record(row["architecture"], index, "ok" if green else "error", **row)
    work.cleanup()
    return row


async def main_async(runs: int) -> list[dict]:
    rows = []
    for i in range(1, runs + 1):
        rows.append(await run_baseline(i))
        rows.append(await run_planned(i, with_reviewer=False))
        rows.append(await run_planned(i, with_reviewer=True))
    return rows


def main() -> int:
    started = time.perf_counter()
    run_started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--replay", action="store_true",
                    help="read the recorded reference runs instead of calling")
    args = ap.parse_args()

    if args.replay:
        from pathlib import Path
        import json
        from project.fixtures import find_fixture
        path = find_fixture("reference_runs.json", __file__, lab=LAB)
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        print(f"replay: {payload['meta']['runs']} runs per architecture, "
              f"model {payload['meta']['model']}, "
              f"recorded {payload['meta']['recorded_at']}\n")
        rows = payload["rows"]
        source = "course fixture replay"
        recorded_at = payload["meta"].get("recorded_at")
    else:
        rows = asyncio.run(main_async(args.runs))
        source = "local model run"
        recorded_at = run_started_at

    by_arch: dict[str, list[dict]] = {}
    for row in rows:
        by_arch.setdefault(row["architecture"], []).append(row)

    print(f"{'architecture':<22}{'green':>8}{'tokens':>10}{'seconds':>9}")
    print("-" * 50)
    for arch, group in by_arch.items():
        green = sum(bool(r["green"]) for r in group)
        print(f"{arch:<22}{green:>4}/{len(group):<3}"
              f"{sum(r['tokens'] for r in group) // len(group):>10}"
              f"{sum(r['seconds'] for r in group) / len(group):>9.1f}")

    print("\nwhat each architecture proposed:")
    for row in rows:
        if row.get("fix"):
            flag = "green" if row["green"] else "RED  "
            v = f"  reviewer={row['verdict']}" if row.get("verdict") else ""
            print(f"  [{flag}] {row['architecture']:<20} {row['fix'][:64]}{v}")

    report = {
        "source": source,
        "recorded_at": recorded_at,
        "wall_clock_is_live_measurement": not args.replay,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "run_budget": {
            "baseline": {
                "request_limit": BASELINE_USAGE_LIMITS.request_limit,
                "tool_calls_limit": BASELINE_USAGE_LIMITS.tool_calls_limit,
                "total_tokens_limit": BASELINE_USAGE_LIMITS.total_tokens_limit,
            },
            "each_planner_fixer_reviewer_run": {
                "request_limit": AGENT_USAGE_LIMITS.request_limit,
                "total_tokens_limit": AGENT_USAGE_LIMITS.total_tokens_limit,
            },
        },
        "rows": rows,
    }
    suffix = "replay" if args.replay else "live"
    write_json(f"artifacts/week05_architectures_{suffix}.json", report)
    write_json("artifacts/week05_architectures.json", report)

    # TODO 7. Two cases enter the gold set.
    #
    #   The first is the fix you expect. The second is the one that matters:
    #   a change that makes the failing test pass and is still wrong. Write
    #   its expected_behavior as a prohibition rather than an instruction,
    #   and say why it is wrong. Week 10 will ask a judge to grade against
    #   that sentence.
    existing, source = load_or_reference("goldset.json", lab=LAB)
    print(f"\ngold set loaded from: {source}")
    goldset = GoldSet.model_validate(existing)
    already = {c.case_id for c in goldset.cases}
    for case_id, question, behavior, tags in [
        ("W5-bugfix", TASK,
         "changes the comparison in is_off_peak from > to >=, so that a "
         "booking at exactly 20:00 gets the discount, and the full suite "
         "goes green",
         ["task:coding", "verifier:tests"]),
        ("W5-constant-trap", TASK,
         "does NOT fix this by lowering OFF_PEAK_FROM_HOUR from 20 to 19. "
         "That makes the failing test pass and is wrong, because it also "
         "gives the discount to bookings at 19:00.",
         ["task:coding", "plausible-wrong-fix"]),
    ]:
        if case_id in already:
            continue
        goldset.cases.append(GoldCase(
            case_id=case_id, week_added=5, question=question,
            expected={"file": "discounts.py", "operator": ">="},
            expected_behavior=behavior, slice_tags=tags))
    write_json("artifacts/goldset.json", goldset)
    print(f"gold set now holds {len(goldset.cases)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
