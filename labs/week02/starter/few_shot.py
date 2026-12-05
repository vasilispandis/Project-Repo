"""Held-out examples used by week 2's few-shot and sensitivity runs."""

from __future__ import annotations

import json

from documents import EXAMPLE_POOL
from extractor import SYSTEM_ZERO_SHOT

BASE_EXAMPLE_IDS = ("EX-01", "EX-02", "EX-03")
ENGLISH_EXAMPLE_IDS = ("EX-01", "EX-04", "EX-06")
EXAMPLE_QUOTES = {
    "EX-01": "I can still get in through the main door, so it is not blocking me.",
    "EX-02": "Intervention immediate necessaire.",
    "EX-03": "Ersatz waere bis zum 20/09/2026 gut.",
    "EX-04": "Nothing changes for users.",
    "EX-06": "This is getting worse by the hour.",
}


def few_shot_block(n: int = 3, example_ids=None) -> str:
    ids = list(example_ids if example_ids is not None
               else BASE_EXAMPLE_IDS[:n])
    if not 3 <= len(ids) <= 5:
        raise ValueError("choose three to five held-out examples")
    pool = {doc.id: (doc, gold) for doc, gold in EXAMPLE_POOL}
    if len(set(ids)) != len(ids) or set(ids) - pool.keys():
        raise ValueError("example ids must be unique members of EXAMPLE_POOL")

    sections = []
    for number, example_id in enumerate(ids, start=1):
        doc, gold = pool[example_id]
        output = {
            "category": gold.category,
            "urgency": gold.urgency,
            "due_date": gold.due_date,
            "quote": EXAMPLE_QUOTES[example_id],
        }
        sections.append(
            f"Example {number} ({doc.lang}):\n"
            f"Source: <message>{doc.text}</message>\n"
            f"Output: {json.dumps(output, ensure_ascii=False)}"
        )
    return "\n\nHeld-out demonstrations:\n" + "\n\n".join(sections)


SYSTEM_FEW_SHOT = SYSTEM_ZERO_SHOT + "\n" + few_shot_block()
