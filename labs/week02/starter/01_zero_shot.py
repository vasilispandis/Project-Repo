"""Block 2. The zero-shot baseline, scored per field.

    python 01_zero_shot.py --replay     # the shipped recording, instant
    python 01_zero_shot.py              # your own model, about 45 seconds

Develop your scorer against `--replay`. The recording holds every model
answer for both variants, so your scorer runs in well under a second and you
can iterate on it properly instead of waiting forty-five seconds to find out
you compared the wrong field.

The recording contains real failures, because the model really does make
them. If your scorer reports forty out of forty, your scorer does nothing.

One TODO marker here. TODO 1 to 4 live in extractor.py and scoring.py, and
this file will not run until they are done.
"""

from __future__ import annotations

import argparse
from datetime import datetime

from documents import DOCS, GOLD
from extractor import (PROMPT_VERSION, SYSTEM_ZERO_SHOT, get_client,
                       run_variant)

from project.contracts import GOLDSET_PATH, GoldCase, GoldSet
from project.trace import repo_root, write_json


def add_extraction_cases_to_goldset() -> None:
    """Merge the ten labeled extraction cases without deleting prior cases."""
    target = repo_root() / GOLDSET_PATH
    current = (GoldSet.model_validate_json(target.read_text(encoding="utf-8"))
               if target.exists() else GoldSet())
    merged = {case.case_id: case for case in current.cases}
    for doc in DOCS:
        gold = GOLD[doc.id]
        due = gold.due_date or "null (no explicit calendar date)"
        case = GoldCase(
            case_id=doc.id,
            week_added=2,
            question=doc.text,
            expected={
                "category": gold.category,
                "urgency": gold.urgency,
                "due_date": gold.due_date,
            },
            expected_behavior=(
                f"Extracts category {gold.category}, urgency {gold.urgency}, "
                f"and due_date {due}; quote is an exact source span that "
                "supports the urgency label."),
            slice_tags=[f"lang:{doc.lang}",
                        f"category:{gold.category}",
                        f"urgency:{gold.urgency}", "type:extraction"],
        )
        merged[case.case_id] = case
    write_json(target, GoldSet(cases=list(merged.values())))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    client = get_client(args.replay)
    board, records, metas = run_variant(client, SYSTEM_ZERO_SHOT,
                                        "zero-shot", DOCS, GOLD)

    if board.failures:
        print("failures worth reading:")
        for doc_id, fieldname, note in board.failures[:10]:
            print(f"  {doc_id}  {fieldname:<9} {note}")

    write_json("artifacts/week02_zero_shot.json", {
        "variant": "zero-shot",
        "prompt_version": PROMPT_VERSION,
        "hits": board.hits, "total": board.total, "invalid": board.invalid,
        "source": "course fixture replay" if args.replay else "local model run",
        "model": "qwen3:4b-instruct",
        "temperature": 0.0,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    write_json(f"artifacts/week02_zero_shot_{'replay' if args.replay else 'live'}.json", {
        "variant": "zero-shot",
        "prompt_version": PROMPT_VERSION,
        "hits": board.hits, "total": board.total, "invalid": board.invalid,
        "source": "course fixture replay" if args.replay else "local model run",
        "model": "qwen3:4b-instruct",
        "temperature": 0.0,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    })

    add_extraction_cases_to_goldset()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
