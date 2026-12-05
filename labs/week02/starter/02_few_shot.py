"""Block 3. The few-shot variant, and the honest comparison.

    python 02_few_shot.py --replay
    python 02_few_shot.py

Same schema, same scorer, same ten documents. One variable changes, which is
the presence of examples. That is the whole experimental design, and it is
the part most student comparisons get wrong.

Two ways to break it, both easy and both fatal:

  * editing the schema or the scorer between the two runs, which makes the
    two numbers incomparable
  * taking examples from DOCS, which turns the second measurement into a
    memory test. Examples come from EXAMPLE_POOL, which is held out for
    exactly this reason.

Two TODO markers.
"""

from __future__ import annotations

import argparse
from datetime import datetime

from documents import DOCS, GOLD
from extractor import SYSTEM_ZERO_SHOT, get_client, run_variant
from few_shot import SYSTEM_FEW_SHOT, few_shot_block
from scoring import compare

from project.trace import write_json


# --------------------------------------------------------------------------
# TODO 5 is implemented in few_shot.py so the sensitivity runs use the same
# examples and prompt builder.
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    client = get_client(args.replay)

    zero_board, _, zero_metas = run_variant(client, SYSTEM_ZERO_SHOT,
                                            "zero-shot", DOCS, GOLD)
    few_board, _, few_metas = run_variant(
        client, SYSTEM_FEW_SHOT, "few-shot",
        DOCS, GOLD)

    print(compare(zero_board, few_board, "zero-shot", "few-shot"))

    replayed = args.replay
    per_call = None
    if replayed:
        print("\nexample-block input tokens: not measured by fixture replay; "
              "the fixture does not execute this prompt")
    else:
        zero_tok = sum(m["prompt_tokens"] for m in zero_metas)
        few_tok = sum(m["prompt_tokens"] for m in few_metas)
        per_call = (few_tok - zero_tok) / len(DOCS)
        print(f"\nexample block costs {per_call:.0f} input tokens per call, "
              f"{per_call * 1000:.0f} per thousand calls")

    report = {
        "zero_shot": {"hits": zero_board.hits, "invalid": zero_board.invalid},
        "few_shot": {"hits": few_board.hits, "invalid": few_board.invalid},
        "zero_shot_failures": [
            {"case_id": case_id, "field": field, "note": note}
            for case_id, field, note in zero_board.failures
        ],
        "few_shot_failures": [
            {"case_id": case_id, "field": field, "note": note}
            for case_id, field, note in few_board.failures
        ],
        "extra_input_tokens_per_call": (round(per_call, 1)
                                        if per_call is not None else None),
        "source": "course fixture replay" if replayed else "local model run",
        "token_cost_measured": not replayed,
        "model": "qwen3:4b-instruct",
        "temperature": 0.0,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    write_json("artifacts/week02_comparison.json", report)
    write_json(f"artifacts/week02_comparison_{'replay' if replayed else 'live'}.json", report)

    # TODO 6. Read the comparison table and answer four questions in
    # DECISIONS.md. The table is the deliverable, not the two runs.
    #
    #   a. Which fields moved, and which did not move at all? Do not report
    #      one overall number. The interesting content is that they do not
    #      move together.
    #
    #   b. Did any field get WORSE? If one did, say which and diagnose it.
    #      This is the most valuable observation available today and it is
    #      the one students skip past looking for a win.
    #
    #   c. Did an error disappear, or did it change shape? A wrong label that
    #      became a different wrong label is not a fix. Look at the failure
    #      lines, not just the counts.
    #
    #   d. Would you ship the few-shot variant? Give the evidence, the token
    #      cost per thousand calls, and one sentence saying what would change
    #      your mind. "It scored higher" is not sufficient on ten records,
    #      and saying so is worth more marks than claiming a win.

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
