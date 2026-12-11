"""Block 1: everything you can measure for zero model calls.

Your project has been writing traces since week 2. This reads them back and
computes five numbers per week, none of which costs a token. Run it before
you write a single judge, because most of what people reach for a judge to
measure is already sitting in their own logs.

    python 01_free.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from dimensions import report  # noqa: E402
from loader import condition_of, load_traces  # noqa: E402

from project.trace import write_json  # noqa: E402

WEEKS = [5, 8, 9]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=int, default=None)
    args = ap.parse_args()

    if args.week:
        traces = load_traces(args.week)
        print(f"WEEK {args.week}, {len(traces)} traces\n")
        for d in report(traces):
            print("  " + d.line())
        return 0

    everything = load_traces()
    from collections import Counter
    from loader import source_of
    source_counts = dict(Counter(source_of(t) for t in everything))
    by_week_source = dict(Counter(
        f"week-{t['week']} / {source_of(t)}" for t in everything))
    names = ["accuracy", "consistency", "robustness", "predictability",
             "safety"]
    print(f"THE FREE LAYER, {len(everything)} recorded rows, zero model calls")
    print(f"provenance: {source_counts}")
    print("Mixed or unknown sources are not one system-quality score.\n")
    print(f"{'week':<7}{'runs':>6}" + "".join(f"{n[:9]:>12}" for n in names))
    print("-" * 74)
    rows = {}
    for week in WEEKS:
        traces = load_traces(week, source="lab")
        dims = report(traces)
        rows[week] = {d.name: d.value for d in dims}
        cells = "".join(
            f"{'n/a':>12}" if d.value is None else f"{d.value:>12.2f}"
            for d in dims)
        print(f"{week:<7}{len(traces):>6}{cells}")
    fixture_9 = load_traces(9, source="course fixture replay")
    if fixture_9:
        dims = report(fixture_9)
        rows["week9_fixture_replay"] = {d.name: d.value for d in dims}
        print(f"{'9 fixture':<7}{len(fixture_9):>6}" + "".join(
            f"{'n/a':>12}" if d.value is None else f"{d.value:>12.2f}"
            for d in dims))
    # Your application's own runs, from `python -m app.run`, as one row.
    # They are the system you submit, so this is the row the rest of the
    # semester is about. It is empty until you have run the batch.
    app_traces = load_traces(source="app")
    if app_traces:
        dims = report(app_traces)
        rows["app"] = {d.name: d.value for d in dims}
        print(f"{'app':<7}{len(app_traces):>6}" + "".join(
            f"{'n/a':>12}" if d.value is None else f"{d.value:>12.2f}"
            for d in dims))
    print("\n  Week 9's five clean course-fixture replays have no failures or")
    print("  repeated/varied-condition cases, so most reliability dimensions")
    print("  are n/a. That is a limit of the evidence, not proof of reliability.")
    print("  Week 8 is a deterministic fault simulation: its failures were")
    print("  injected on purpose, and its code records the degradation.")
    print("  The Week 8, Week 9, and app rows are different systems and")
    print("  evidence sources; do not rank them as one benchmark.")

    print("\n  Missing rows and n/a dimensions have different meanings:")
    print("   week 5 case ids include architecture and run number, so the")
    print("   same task cannot be grouped across architectures/conditions;")
    print("   the application row has only a few traces, and the week 9 clean")
    print("   sets have no repeated or varied conditions.")
    print("   None of these is evidence of a perfect reliability score.")
    for week in WEEKS:
        traces = load_traces(week, source="lab")
        conds = {(t["case_id"], condition_of(t)) for t in traces}
        cases = {c for c, _ in conds}
        if rows[week].get("robustness") is None and cases:
            example = sorted(cases)[0]
            print(f"   week {week}: no case ran under two conditions. Look at")
            print(f"   the case ids, for example {example!r}, and say what")
            print(f"   went wrong when they were named.")

    write_json("artifacts/week10_free.json", {
        "by_week": rows,
        "source_counts": source_counts,
        "mixed_scope_aggregate_omitted": True,
    })
    write_json("artifacts/trace_provenance.json", {
        "trace_rows": len(everything),
        "counts_by_source": source_counts,
        "counts_by_week_and_source": by_week_source,
        "classification_notes": [
            "Untagged Week 2, 3, 4, and 9 rows are course fixture replays; replay latency is not this machine's model latency.",
            "Tagged Week 5 rows are local model runs; Week 9 local vision rows are live extraction runs.",
            "Week 8 rows are deterministic local fault simulations, not model calls.",
            "APP-prefixed Week 12 rows are live local application calls; older runs used llama3.2:3b and newer runs used qwen3:4b-instruct.",
            "The JSONL history is append-only. Pre-tagging rows are classified here without rewriting them.",
        ],
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
