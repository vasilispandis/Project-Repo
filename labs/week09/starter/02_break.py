"""Block 2: break it on purpose, and find out what your checks can see.

Two experiments, and they answer different questions.

  --sweep   six degradations x five documents. Where is the operating limit,
            and does the model invent a number or refuse to give one?
  --naive   the same five documents read with ONE call for all six fields,
            the obvious implementation, compared against the grouped calls.

Start the live sweep at the beginning of the block and read it at the end.
It is about six minutes. Everything here replays instantly with --replay.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from checks import ALL_FIELDS, GROUPS, classify, run_checks, tally  # noqa: E402
from perturb import SWEEP, describe  # noqa: E402
from vision import MODEL as VISION_MODEL, TIMEOUT_S, Fixture, find_fixture, read_group  # noqa: E402

from project.trace import write_json  # noqa: E402

IMAGES = Path(__file__).resolve().parent.parent / "images"
DOCS = ["INV-001", "INV-002", "INV-003", "INV-004", "INV-005"]
AMOUNTS = ("net_amount", "vat_amount", "total_amount")
SHORT = {"correct": "ok", "WRONG": "WRONG", "caught": "caught",
         "refused": "refuse", "false_alarm": "alarm"}


def truth_for(doc: str) -> dict:
    data = json.loads((IMAGES / "ground_truth.json").read_text(encoding="utf-8"))
    return next(r for r in data["documents"] if r["document_id"] == doc)


def read_doc(image: Path, variant: str, groups: dict, replay, **options) -> tuple[dict, list]:
    fields: dict[str, str | None] = {}
    results = []
    for group, group_fields in groups.items():
        res = read_group(image, group, group_fields,
                         variant=variant, replay=replay, **options)
        results.append(res)
        fields.update(res.fields if res.ok
                      else {f: None for f in group_fields})
    return fields, results


def sweep(replay, documents: list[tuple[Path, dict]], *, checkpoint=None, **options) -> dict:
    print("DEGRADATION SWEEP, scored on all three amounts\n")
    print(f"{'variant':<20}" + "".join(f"{image.stem[-8:]:>9}" for image, _ in documents)
          + "     WRONG")
    print("-" * 82)
    table = {}
    for variant in SWEEP:
        rows, cells = [], []
        for image, truth in documents:
            fields, results = read_doc(image, variant, GROUPS, replay, **options)
            report = run_checks(fields)
            outcome = classify(truth, report)
            rows.append({"doc": image.stem, "outcome": outcome,
                         "parsed": report.parsed,
                         "checks_fired": report.fired,
                         "call_failures": [res.failure for res in results if res.failure],
                         "fields": fields,
                         "elapsed_s": round(sum(res.elapsed_s for res in results), 3),
                         "prompt_tokens": sum(res.prompt_tokens for res in results),
                         "output_tokens": sum(res.output_tokens for res in results)})
            cells.append(outcome)
        counts = tally(rows)
        table[variant] = {"rows": rows, "tally": counts}
        if checkpoint is not None:
            checkpoint(table)
        print(f"{variant:<20}" + "".join(f"{SHORT[c]:>9}" for c in cells)
              + f"{counts['WRONG']:>10}", flush=True)

    print("\n  Read the WRONG column first. It is the count of extractions")
    print("  that were incorrect AND passed every check, which is the only")
    print("  kind a human would have had to open the image to catch.")
    print("\n  Then ask two questions of the table:")
    print("   1. Which variants changed nothing? Say why that is a result.")
    print("   2. Which DOCUMENT fails first, and what is different about it?")
    return table


def naive(replay) -> dict:
    """One call for all six fields, against two calls of three."""
    print("\nARCHITECTURE COMPARISON on the clean images\n")
    print(f"{'doc':<9}{'grouped':>10}{'g s':>7}{'naive':>10}{'n s':>7}"
          f"   guard on the naive call")
    print("-" * 78)
    rows = []
    for doc in DOCS:
        truth = truth_for(doc)
        g_fields, g_res = read_doc(IMAGES / f"{doc}.png", "clean", GROUPS, replay)
        g_out = classify(truth, run_checks(g_fields))
        n_res = read_group(IMAGES / f"{doc}.png", "naive", ALL_FIELDS,
                           variant="clean", replay=replay)
        n_fields = n_res.fields if n_res.ok else {f: None for f in ALL_FIELDS}
        n_out = classify(truth, run_checks(n_fields))
        g_time = sum(r.elapsed_s for r in g_res)
        rows.append({"doc": doc, "grouped": g_out, "naive": n_out,
                     "grouped_s": round(g_time, 1),
                     "naive_s": round(n_res.elapsed_s, 1),
                     "naive_failure": n_res.failure,
                     "grouped_out_tokens": max(r.output_tokens
                                               for r in g_res),
                     "naive_out_tokens": n_res.output_tokens})
        print(f"{doc:<9}{SHORT[g_out]:>10}{g_time:>7.1f}{SHORT[n_out]:>10}"
              f"{n_res.elapsed_s:>7.1f}   {n_res.failure or '-'}")

    g_tok = max(r["grouped_out_tokens"] for r in rows)
    n_tok = max(r["naive_out_tokens"] for r in rows)
    g_total = sum(r["grouped_s"] for r in rows)
    n_total = sum(r["naive_s"] for r in rows)
    print(f"\n  total wall clock: grouped {g_total:.0f}s, naive {n_total:.0f}s")
    print(f"  largest output:   grouped {g_tok} tokens, naive {n_tok} tokens")
    print("\n  If both columns say ok, that is the finding, not a "
          "disappointment.")
    print("  The naive version is not broken. It is UNRELIABLE, which is")
    print("  worse, because it passes the test you were going to run.")
    print("  WEEK09_FINDINGS.md records three ways it has been seen to fail")
    print("  silently. None of them reproduced here. Design for the failure")
    print("  you cannot reproduce: that is what guard() is for.")
    return {"rows": rows}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--naive", action="store_true")
    ap.add_argument("--photo", type=Path, help="A team-photographed synthetic invoice for a live sweep.")
    ap.add_argument("--truth", type=Path, help="JSON with the three manually transcribed invoice amounts.")
    ap.add_argument("--output", type=Path, help="Write the run to this file instead of the default artifacts.")
    ap.add_argument("--no-think", action="store_true", help="Suppress model thinking in a live photo sweep.")
    ap.add_argument("--max-output-tokens", type=int, help="Bound a live photo call's output length.")
    ap.add_argument("--timeout-seconds", type=int, help="Set the per-call timeout for a live photo sweep.")
    args = ap.parse_args()
    options = {}
    if args.no_think:
        options["think"] = False
    if args.max_output_tokens is not None:
        if args.max_output_tokens < 1:
            ap.error("--max-output-tokens must be positive.")
        options["max_output_tokens"] = args.max_output_tokens
    if args.timeout_seconds is not None:
        if args.timeout_seconds < 1:
            ap.error("--timeout-seconds must be positive.")
        options["timeout_s"] = args.timeout_seconds
    if args.photo:
        if args.replay or args.naive or not args.truth or not args.output:
            ap.error("--photo requires --truth and --output and runs a live sweep only.")
        try:
            truth = json.loads(args.truth.read_text(encoding="utf-8"))
            if not isinstance(truth, dict) or any(type(truth.get(key)) not in (int, float)
                    or not math.isfinite(truth[key]) or truth[key] < 0 for key in AMOUNTS):
                raise ValueError(f"Expected nonnegative numeric values for {', '.join(AMOUNTS)}.")
            photo_hash = hashlib.sha256(args.photo.read_bytes()).hexdigest()
        except (OSError, ValueError, OverflowError) as exc:
            ap.error(str(exc))
        documents = [(args.photo, {key: truth[key] for key in AMOUNTS})]
        args.sweep = True
    else:
        if args.truth or options:
            ap.error("--truth and model overrides require --photo.")
        documents = [(IMAGES / f"{doc}.png", truth_for(doc)) for doc in DOCS]
    if not (args.sweep or args.naive):
        args.sweep = args.naive = True

    replay = Fixture(find_fixture()) if args.replay else None
    if replay is not None and not replay.entries:
        print("no fixture found at fixtures/vision_runs.jsonl")
        return 1

    source = "course fixture replay" if replay else "local vision run"
    suffix = "replay" if replay else "live"
    out: dict = {
        "source": source,
        "model": VISION_MODEL,
        "temperature": 0.0,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "wall_clock_is_live_measurement": not bool(replay),
        "variants": {v: describe(v) for v in SWEEP},
    }
    if args.photo:
        out["variants"]["clean"] = "provided photograph, no additional degradation"
        out["input"] = {"image": args.photo.name, "sha256": photo_hash, "ground_truth": documents[0][1]}
        out["call_settings"] = {"think": options.get("think"),
                                "max_output_tokens": options.get("max_output_tokens"),
                                "timeout_seconds": options.get("timeout_s", TIMEOUT_S)}
    if args.sweep:
        if args.photo:
            def checkpoint(table):
                write_json(args.output.resolve(), {**out, "complete": False, "sweep": table})

            out["sweep"] = sweep(replay, documents, checkpoint=checkpoint, **options)
            out["complete"] = True
        else:
            out["sweep"] = sweep(replay, documents)
    if args.photo:
        failures = [failure for variant in out["sweep"].values()
                    for failure in variant["rows"][0]["call_failures"]]
        transport_failures = sum(failure.startswith("request_failed:") for failure in failures)
        out["model_calls"] = {"attempted": len(SWEEP) * len(GROUPS),
                              "transport_failures": transport_failures}
    if args.naive:
        out["architecture"] = naive(replay)
    # Keep the older default artifact's separately-run live components, while
    # allowing a photo run to write only to its explicit output path.
    if not args.photo and not args.output:
        live_path = (Path(__file__).resolve().parents[3]
                     / "artifacts/week09_break_live.json")
        if suffix == "live" and live_path.exists():
            try:
                previous = json.loads(live_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                previous = {}
            if (previous.get("source") == "local vision run"
                    and previous.get("model") == VISION_MODEL):
                component_times = previous.get("component_recorded_at", {})
                old_timestamp = previous.get("recorded_at")
                for name in ("sweep", "architecture"):
                    if name not in out and name in previous:
                        out[name] = previous[name]
                        component_times.setdefault(name, old_timestamp)
                    elif name in out:
                        component_times[name] = out["recorded_at"]
                out["component_recorded_at"] = component_times

    if args.output:
        write_json(args.output.resolve(), out)
    else:
        write_json(f"artifacts/week09_break_{suffix}.json", out)
        write_json("artifacts/week09_break.json", out)
    if args.photo and transport_failures == out["model_calls"]["attempted"]:
        print("No model call succeeded. Check the Ollama endpoint and installed vision model.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
