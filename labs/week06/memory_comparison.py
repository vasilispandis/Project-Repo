"""Measure one cross-session task with and without retrieved memory.

Run from the repository root with the Week 6 environment:
    .venv-w6-7/Scripts/python.exe labs/week06/memory_comparison.py

The resident and preference are synthetic. The no-memory path asks for one
clarification; the memory path retrieves the same fact from MemoryStore.
This is a small illustrative comparison, not a general benchmark.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "labs" / "week06" / "starter"))

from memory import MemoryStore  # noqa: E402
from project.models import SMALL, client_for  # noqa: E402


SUBJECT = "Alex Example"
FACT = "Alex Example prefers email for appointment reminders."
QUESTION = "Which channel should the town hall use for Alex's appointment reminder?"
CLARIFICATION = "Alex Example prefers email for appointment reminders."
SYSTEM = (
    "You are a municipal helpdesk assistant. Use only facts in the current "
    "conversation. Do not guess a resident's contact preference. If it is "
    "missing, ask one short clarification question. If it is known, answer "
    "in one concise sentence."
)


def ask(client, messages: list[dict]) -> dict:
    started = time.perf_counter()
    response = client.chat.completions.create(
        model=SMALL.name,
        messages=messages,
        temperature=0,
        max_tokens=96,
    )
    elapsed_s = time.perf_counter() - started
    usage = response.usage
    if usage is None or usage.prompt_tokens is None or usage.completion_tokens is None:
        raise RuntimeError("Ollama did not return token usage for this call")
    return {
        "answer": response.choices[0].message.content or "",
        "prompt_tokens": int(usage.prompt_tokens),
        "completion_tokens": int(usage.completion_tokens),
        "total_tokens": int(usage.prompt_tokens + usage.completion_tokens),
        "elapsed_s": round(elapsed_s, 3),
    }


def totals(calls: list[dict]) -> dict:
    return {
        "turns_to_finish": len(calls),
        "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
        "completion_tokens": sum(c["completion_tokens"] for c in calls),
        "total_tokens": sum(c["total_tokens"] for c in calls),
        "wall_clock_s": round(sum(c["elapsed_s"] for c in calls), 3),
    }


def main() -> int:
    client = client_for(SMALL)

    no_memory_messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": QUESTION},
    ]
    no_memory_first = ask(client, no_memory_messages)
    no_memory_messages.extend([
        {"role": "assistant", "content": no_memory_first["answer"]},
        {"role": "user", "content": CLARIFICATION},
    ])
    no_memory_second = ask(client, no_memory_messages)
    no_memory_calls = [no_memory_first, no_memory_second]

    with tempfile.TemporaryDirectory(prefix="week06-memory-") as temp_dir:
        store = MemoryStore(path=Path(temp_dir) / "memory.json")
        store.write(SUBJECT, "contact_preference", FACT)
        retrieved = store.search(SUBJECT, "appointment reminder channel", k=3)
    if not retrieved:
        raise RuntimeError("the synthetic memory fact was not retrieved")

    memory_messages = [
        {"role": "system", "content": (
            SYSTEM + "\nRelevant remembered facts for this subject:\n- "
            + "\n- ".join(retrieved)
        )},
        {"role": "user", "content": QUESTION},
    ]
    memory_call = ask(client, memory_messages)

    report = {
        "source": "local illustrative memory comparison",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "model": SMALL.name,
        "conditions": {
            "temperature": 0,
            "max_tokens_per_call": 96,
            "memory_k": 3,
            "subject": SUBJECT,
            "synthetic_fact": FACT,
            "task": QUESTION,
            "no_memory_path": "one clarification followed by a second model call",
            "memory_path": "retrieve from MemoryStore and answer in one model call",
        },
        "memory_off": {
            "calls": no_memory_calls,
            "summary": totals(no_memory_calls),
            "final_answer_mentions_email": "email" in no_memory_second["answer"].casefold(),
        },
        "memory_on": {
            "retrieved_facts": retrieved,
            "calls": [memory_call],
            "summary": totals([memory_call]),
            "final_answer_mentions_email": "email" in memory_call["answer"].casefold(),
        },
        "limitations": [
            "One synthetic task and one local model; not a general benchmark.",
            "Token counts include prompt and response tokens for each request.",
            "The memory-off path includes a clarification supplied by the user.",
        ],
    }

    out = ROOT / "artifacts" / "week06_memory_comparison_live.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(json.dumps({
        "memory_off": report["memory_off"]["summary"],
        "memory_on": report["memory_on"]["summary"],
        "memory_off_final": no_memory_second["answer"],
        "memory_on_final": memory_call["answer"],
        "artifact": str(out),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
