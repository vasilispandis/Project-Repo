"""Report zero-model-call outcomes by week and provenance."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from dimensions import report  # noqa: E402
from loader import load_traces, source_of  # noqa: E402

from project.trace import utc_now, write_json  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--week", type=int, help="Inspect one week without overwriting the full report.")
    args = parser.parse_args()
    traces = load_traces(args.week)
    slices = defaultdict(list)
    for trace in traces:
        slices[(trace["week"], source_of(trace))].append(trace)
    print(f"{len(traces)} trace rows | model calls: 0")
    print("Trace accuracy counts successful outcomes. It does not grade answer quality.")

    summary = {}
    for (week, source), items in sorted(slices.items()):
        if args.week is None and week not in {5, 8, 9} and source != "app":
            continue
        dimensions = report(items)
        label = f"week-{week} / {source}"
        print(f"\n{label}, {len(items)} traces")
        for dimension in dimensions:
            print("  " + dimension.line())
        summary[label] = {
            "runs": len(items),
            "models": sorted({item["conditions"]["model"] for item in items}),
            "source_run_dates": sorted({item["conditions"]["run_date"][:10] for item in items}),
            "outcomes": dict(Counter(item["outcome"] for item in items)),
            "dimensions": {dimension.name: dimension.value for dimension in dimensions},
        }
        verdicts = Counter(item["notes"]["verdict"] for item in items
                           if (item.get("notes") or {}).get("verdict"))
        if verdicts:
            print(f"  recorded verdicts: {dict(verdicts)}")
            summary[label]["recorded_verdicts"] = dict(verdicts)
    if args.week is not None:
        return 0

    run_date = utc_now()
    source_counts = dict(Counter(source_of(trace) for trace in traces))
    write_json("artifacts/week10_free.json", {
        "run_date": run_date,
        "judge_model_calls": 0,
        "by_week_and_source": summary,
        "source_counts": source_counts,
        "mixed_scope_aggregate_omitted": True,
    })
    write_json("artifacts/trace_provenance.json", {
        "run_date": run_date,
        "trace_rows": len(traces),
        "counts_by_source": source_counts,
        "counts_by_week_and_source": {
            f"week-{week} / {source}": len(items) for (week, source), items in sorted(slices.items())
        },
        "classification_notes": [
            "Explicit source labels take precedence. Untagged Week 2 to 4 rows and explicitly replayed rows are course fixtures.",
            "The Week 8 lab rows were deterministic fault simulations.",
            "Tagged app rows contain live local requests and deterministic fallbacks or blocks.",
            "Untagged app traces are the two historical llama3.2:3b requests.",
        ],
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
