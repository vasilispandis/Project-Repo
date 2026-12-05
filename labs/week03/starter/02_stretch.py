"""Block 4, completed. TODO 8. One variant per group.

    python 02_stretch.py --variant model --replay
    python 02_stretch.py --variant voting --replay

The written answers are at the bottom.
"""

from __future__ import annotations

import argparse
import collections
import statistics

from queries import QUERIES
from router import Decision, apply_policy, classify
from scoring import report, score_routes

from project.models import LARGE, SMALL
from project.trace import write_json

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "compare_mod", Path(__file__).with_name("01_compare.py"))
_cmp = importlib.util.module_from_spec(_spec)
sys.modules["compare_mod"] = _cmp
_spec.loader.exec_module(_cmp)


# --------------------------------------------------------------------------
# TODO 8. One variant. Your instructor assigns you one.
# --------------------------------------------------------------------------

def variant_model(client) -> None:
    """Variant A. Same prompt, same queries, same policy. Only the model.

    Run the classifier over the twenty four queries on SMALL and on LARGE,
    score both, and report per route as counts.

    Report four things per model, not one:
      * route accuracy, and route accuracy excluding the ambiguous four
      * how often the evidence span came back verbatim
      * the minimum and maximum confidence, and how many distinct values
      * the resident memory, which is in project/models.py

    Predict which model wins before you run it, and write the prediction
    down. Then read the confidence range carefully. One of the two models
    tells you something about your threshold from TODO 3a that you cannot
    unsee.
    """
    measurements = {}
    for spec in (SMALL, LARGE):
        results, metas = [], []
        for query in QUERIES:
            decision, meta = classify(client, query.text, spec.name, 0.0)
            results.append(apply_policy(decision, query.text))
            metas.append(meta)
        score = score_routes(results, QUERIES)
        print(report(score, spec.name))
        tokens = sum(m["prompt_tokens"] + m["completion_tokens"]
                     for m in metas)
        seconds = sum(m["seconds"] for m in metas)
        confidences = score.confidences
        summary = {
            "hits": score.hits,
            "total": score.total,
            "unambiguous": [score.unambiguous_hits,
                            score.unambiguous_total],
            "evidence_ok": score.evidence_ok,
            "confidence_min": min(confidences) if confidences else None,
            "confidence_max": max(confidences) if confidences else None,
            "confidence_distinct": len(set(confidences)),
            "policy_fired": dict(score.policy_fired),
            "tokens": tokens,
            "seconds": round(seconds, 3),
            "resident_gb_from_course_spec": spec.resident_gb,
            "source": "replay" if client.__class__.__name__ == "ReplayClient" else "live",
        }
        if confidences:
            print(f"  confidence min/max/distinct: "
                  f"{min(confidences):.2f}/{max(confidences):.2f}/"
                  f"{len(set(confidences))}")
        print(f"  evidence {score.evidence_ok}/{score.total}; "
              f"{tokens} tokens; {seconds:.1f}s; resident estimate "
              f"{spec.resident_gb:.1f} GB from project.models\n")
        measurements[spec.name] = summary
    write_json("artifacts/week03_model_comparison.json", {
        "temperature": 0.0,
        "policy_confidence_floor": 0.55,
        "safe_default": "complaint",
        "models": measurements,
    })


def variant_voting(client, k: int = 3) -> None:
    """Variant B. Classify k times at temperature 0.7, majority wins.

    Run sequentially rather than in threads. Your endpoint answers one
    request at a time, so a thread pool buys you nothing here, and finding
    that out is worth more than the speedup you expected.

    Score the majority result, but the number to report is not the accuracy.
    It is the set of queries where the k votes disagreed. Print it, and put
    it next to the list of ambiguous query ids.

    Then ask what that set is worth. Voting costs k times as much for a step
    that was already the cheap one, so as a way to decide it is a poor buy.
    As a way to detect something, it may be a very good one.
    """
    results, vote_rows, metas = [], [], []
    disagreements = []
    for query in QUERIES:
        votes = []
        for _ in range(k):
            decision, meta = classify(client, query.text, SMALL.name, 0.7)
            votes.append(decision)
            metas.append(meta)
        valid = [vote for vote in votes if vote is not None]
        counts = collections.Counter(v.route for v in valid)
        distinct = sorted(counts)
        if len(distinct) > 1:
            disagreements.append(query.id)
        if not counts:
            winner = None
        else:
            best_count = max(counts.values())
            winners = [route for route, n in counts.items()
                       if n == best_count]
            if len(winners) != 1:
                winner = None
            else:
                winning_votes = [v for v in valid if v.route == winners[0]]
                evidence_vote = winning_votes[0]
                winner = Decision(
                    route=winners[0],
                    confidence=statistics.median(v.confidence
                                                 for v in winning_votes),
                    evidence=evidence_vote.evidence,
                )
        results.append(apply_policy(winner, query.text))
        vote_rows.append({
            "case_id": query.id,
            "votes": [v.route if v is not None else None for v in votes],
            "winner": winner.route if winner else None,
            "disagreed": len(distinct) > 1,
            "ambiguous_gold": query.ambiguous,
        })

    score = score_routes(results, QUERIES)
    print(report(score, f"{k}-vote majority"))
    ambiguous_ids = [q.id for q in QUERIES if q.ambiguous]
    print("\nSplit-vote cases: " + (", ".join(disagreements) or "none"))
    print("Ambiguous gold cases: " + ", ".join(ambiguous_ids))
    tokens = sum(m["prompt_tokens"] + m["completion_tokens"] for m in metas)
    seconds = sum(m["seconds"] for m in metas)
    print(f"Vote calls: {len(metas)}; {tokens} tokens; {seconds:.1f}s")
    write_json("artifacts/week03_voting.json", {
        "model": SMALL.name,
        "temperature": 0.7,
        "k": k,
        "score": {
            "hits": score.hits,
            "total": score.total,
            "unambiguous": [score.unambiguous_hits,
                            score.unambiguous_total],
            "policy_fired": dict(score.policy_fired),
        },
        "split_vote_cases": disagreements,
        "ambiguous_gold_cases": ambiguous_ids,
        "tokens": tokens,
        "seconds": round(seconds, 3),
        "votes": vote_rows,
    })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("model", "voting"), required=True)
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    client = _cmp.get_client(args.replay)
    if args.variant == "model":
        variant_model(client)
    else:
        variant_voting(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
