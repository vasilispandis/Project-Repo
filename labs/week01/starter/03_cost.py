"""Block 4. What one call costs, in the three currencies that matter here.

    python 03_cost.py

You are running locally, so nothing you do today costs money. That is
convenient and it is also a distortion, because in any job you take,
somebody watches the bill. So this block measures the two costs that are
real on your machine, and estimates the one that is not.

  seconds   measured, and it is dominated by how much the model writes
  memory    measured, and it decides which model you can run at all
  euros     estimated from a dated price list, and labeled as an estimate

Two TODO markers.
"""

from __future__ import annotations

import subprocess
import os
import shutil
import time
from pathlib import Path

from openai import OpenAI

from project.models import (BASE_URL, OLLAMA_URL, API_KEY, LARGE, SMALL,
                            loaded_models)
from project.prices import PRICE_DATE, estimate, local_cost_note
from project.trace import write_json

SHORT = "What is the capital of Luxembourg? Answer in one word."
LONG = ("A resident asks whether they need a parking vignette if they park "
        "in a visitor bay. Explain what information you would need before "
        "answering, and why.")


def timed(client, prompt: str, model: str, max_tokens: int = 200):
    t0 = time.perf_counter()
    reply = client.chat.completions.create(
        model=model, temperature=0.0, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}])
    return reply, time.perf_counter() - t0


def main() -> int:
    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    rows = []

    # Cost one, seconds. Two prompts, same model, same settings, and the
    # only thing that changes is how much the model has to write.
    for label, prompt in (("short", SHORT), ("long", LONG)):
        reply, secs = timed(client, prompt, SMALL.name)
        rows.append({
            "case": label, "model": SMALL.name, "seconds": round(secs, 3),
            "prompt_tokens": reply.usage.prompt_tokens,
            "completion_tokens": reply.usage.completion_tokens,
        })
        print(f"{label:<6} {secs:>6.2f}s  "
              f"in {reply.usage.prompt_tokens:>4} "
              f"out {reply.usage.completion_tokens:>4}")

    ratio = rows[1]["seconds"] / max(rows[0]["seconds"], 1e-9)
    print(f"\nThe long answer took {ratio:.0f} times as long as the short "
          f"one.\nCompare that with the ratio of their output tokens.\n")

    cli = shutil.which("ollama")
    if cli is None:
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        cli = str(candidate) if candidate.exists() else "ollama"
    env = os.environ.copy()
    env["OLLAMA_HOST"] = OLLAMA_URL
    stopped = subprocess.run([cli, "stop", SMALL.name], env=env,
                             capture_output=True, text=True, timeout=60)
    if stopped.returncode != 0:
        raise RuntimeError("Could not unload the small model before the cold "
                           f"measurement: {stopped.stderr.strip()}")

    cold_reply, cold_secs = timed(client, LONG, SMALL.name)
    warm_reply, warm_secs = timed(client, LONG, SMALL.name)
    cold_warm = {
        "model": SMALL.name,
        "cold_seconds": round(cold_secs, 3),
        "cold_prompt_tokens": cold_reply.usage.prompt_tokens,
        "cold_completion_tokens": cold_reply.usage.completion_tokens,
        "warm_seconds": round(warm_secs, 3),
        "warm_prompt_tokens": warm_reply.usage.prompt_tokens,
        "warm_completion_tokens": warm_reply.usage.completion_tokens,
        "stop_command_returncode": stopped.returncode,
    }
    print(f"cold start {cold_secs:.2f}s; warm repeat {warm_secs:.2f}s")

    from project.prices import estimate as estimate_price
    long_row = rows[1]
    nightly_calls = 200
    nights = 14
    hosted_estimates = {}
    print(f"\nHosted estimates for {nightly_calls} cases nightly over "
          f"{nights} weeks (estimate, not measurement; price list "
          f"{PRICE_DATE}):")
    for tier in ("small", "large"):
        one = estimate_price(long_row["prompt_tokens"],
                             long_row["completion_tokens"], tier=tier)
        whole_run = estimate_price(
            long_row["prompt_tokens"] * nightly_calls * nights,
            long_row["completion_tokens"] * nightly_calls * nights,
            tier=tier,
        )
        hosted_estimates[tier] = {
            "one_case_eur": round(one.total, 6),
            "per_1000_cases_eur": round(one.per_thousand, 4),
            "course_total_eur": round(whole_run.total, 4),
            "cases_per_night": nightly_calls,
            "nights": nights,
            "price_list_date": PRICE_DATE,
        }
        print(f"  {tier}: {one.per_thousand:.2f} EUR / 1,000 cases; "
              f"{whole_run.total:.2f} EUR across {nightly_calls * nights} "
              "cases")

    write_json("artifacts/week01_cost.json", {
        "source": "local model run",
        "model": SMALL.name,
        "temperature": 0.0,
        "endpoint": OLLAMA_URL,
        "resident_memory_probe": {
            "source": "Ollama /api/ps after the warm measurement",
            "models": loaded_models(),
        },
        "rows": rows,
        "cold_warm": cold_warm,
        "hosted_estimates": hosted_estimates,
        "price_list_date": PRICE_DATE,
        "hosted_estimates_are_not_measurements": True,
    })
    print(local_cost_note())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
