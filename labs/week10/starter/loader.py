"""Reload what weeks 2 to 9 wrote. Given: this is plumbing, not the exercise.

Week 10 is the first session that consumes rather than produces. Everything
it reads was written by your own earlier sessions through the same `Trace`
contract, which is the reason this file is forty lines instead of a parser.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "project_spine"))

from project.contracts import GOLDSET_PATH, TRACES_PATH  # noqa: E402

ARTIFACTS = REPO / "artifacts"

# The course's own 62 traces (weeks 5, 8, and 9), shipped with the starter
# for a repository that has none yet. Used only when your own file is
# missing or empty, and announced when it is: an evaluation of the
# reference is a measurement of the reference, not of your system.
REFERENCE_TRACES = (Path(__file__).resolve().parents[1] / "fixtures"
                    / "reference_traces.jsonl")
_announced = False
LAB_SOURCES = {"lab", "local lab run", "local vision run", "local model run"}


def traces_path() -> tuple[Path, bool]:
    """Where the traces come from, and whether that is the reference."""
    own = Path(TRACES_PATH)
    if not own.is_absolute():
        own = REPO / own
    if own.exists() and own.read_text(encoding="utf-8").strip():
        return own, False
    return REFERENCE_TRACES, True


def source_of(trace: dict) -> str:
    """Classify provenance without treating old untagged rows as live runs.

    Current writers carry an explicit source. This also handles older
    pre-tagging rows: Week 2/3/4 and Week 9 fixture records are replays, Week 8
    is a deterministic local fault simulation, and APP-prefixed Week 12 rows
    were live calls through the integrated app. Anything else stays unknown.
    """
    notes = trace.get("notes") or {}
    if notes.get("source"):
        return notes["source"]
    if str(trace.get("case_id", "")).startswith("APP-"):
        return "app"
    settings = (trace.get("conditions") or {}).get("settings") or {}
    if settings.get("replay") is True or trace.get("week") in {2, 3, 4}:
        return "course fixture replay"
    if trace.get("week") == 8:
        return "lab"
    return "legacy source unknown"


def matches_source(trace: dict, wanted: str | None) -> bool:
    actual = source_of(trace)
    if wanted is None or actual == wanted:
        return True
    # Older deterministic lab rows use "lab" while live weekly writers use
    # source-specific names. Keep the report's lab filter inclusive without
    # erasing useful distinctions in its provenance totals.
    return wanted == "lab" and actual in LAB_SOURCES


def load_traces(week: int | None = None,
                source: str | None = None) -> list[dict]:
    """Every recorded run, optionally for one week or one source."""
    global _announced
    path, reference = traces_path()
    if reference and not _announced:
        _announced = True
        print("NOTE: your artifacts/traces.jsonl is missing or empty, so this "
              "reads the course's\n      reference traces "
              "(fixtures/reference_traces.jsonl). Run your own system\n"
              "      and these numbers become yours.\n", file=sys.stderr)
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return [r for r in rows if (week is None or r["week"] == week)
            and matches_source(r, source)]


def load_goldset() -> list[dict]:
    path = Path(GOLDSET_PATH)
    if not path.is_absolute():
        path = REPO / path
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def load_artifact(name: str) -> dict:
    return json.loads((ARTIFACTS / name).read_text(encoding="utf-8"))


def by_case(traces: list[dict]) -> dict[tuple[int, str], list[dict]]:
    """Group runs of the SAME case, which is what consistency needs."""
    out: dict[tuple[int, str], list[dict]] = defaultdict(list)
    for t in traces:
        out[(t["week"], t["case_id"])].append(t)
    return dict(out)


def condition_of(trace: dict) -> str:
    """A stable, printable name for the run conditions.

    Sorted, so two traces with the same settings written in a different
    order produce the same string. That sounds pedantic until you group by
    it and get two groups where there is one.
    """
    settings = trace.get("conditions", {}).get("settings") or {}
    interesting = {k: v for k, v in settings.items() if k != "replay"}
    if not interesting:
        return "default"
    return ",".join(f"{k}={interesting[k]}" for k in sorted(interesting))
