"""Calibrate a second-family local judge on the fixed Week 10 labels."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import OLLAMA_URL, TEMPERATURE
from app.llm import ModelUnavailable, chat
from project.trace import utc_now

from .judge import CRITERIA, LABELS


JUDGE_INSTRUCTIONS = (
    CRITERIA + " Return pass if the answer addresses the question and all its claims "
    "are supported. Correct, incomplete answers may pass. Return fail for "
    "irrelevant replies, nonanswers, or any unsupported addition, including "
    'speculation. Return one JSON object with the key "verdict" and value '
    '"pass" or "fail".'
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="llama3.1:8b")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "source": "live local Ollama calibration on fixed course-provided labels",
        "run_date": utc_now(),
        "endpoint": OLLAMA_URL,
        "model": args.model,
        "temperature": TEMPERATURE,
        "instructions": JUDGE_INSTRUCTIONS,
        "input_set": "labs/week10/starter/judge.py:LABELS",
        "rows": [],
    }
    for case in LABELS:
        inputs = {"question": case.question, "reference": case.expected, "answer": case.actual}
        row = {"case_id": case.case_id, "human": case.human}
        try:
            result = chat(JUDGE_INSTRUCTIONS, json.dumps(inputs), model=args.model, json_mode=True)
            verdict = json.loads(result["text"])
            if not isinstance(verdict, dict) or verdict.get("verdict") not in ("pass", "fail"):
                raise ValueError("Invalid verdict")
            row.update(judge=verdict["verdict"], seconds=round(result["elapsed_seconds"], 3))
        except (ModelUnavailable, ValueError) as exc:
            row.update(judge=None, error=str(exc))
        report["rows"].append(row)
        print(f"{case.case_id}: human={case.human}, judge={row['judge']}", flush=True)

    rows = report["rows"]
    report.update(
        agreement=sum(row["judge"] == row["human"] for row in rows),
        false_passes=sum(row["judge"] == "pass" and row["human"] == "fail" for row in rows),
        false_fails=sum(row["judge"] == "fail" and row["human"] == "pass" for row in rows),
        invalid=sum(row["judge"] is None for row in rows),
    )
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["invalid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
