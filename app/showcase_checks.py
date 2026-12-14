"""Run the presentation checks from the browser without a terminal window."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
import subprocess
import sys

from .config import ARTIFACTS_DIR, ROOT
from .evaluate import evaluate_retrieval
from .guards import invoice_code_triage, validate_invoice
from .pipeline import process_request
from project.contracts import GoldSet


def _last_guard_event(trace_id: str) -> dict | None:
    path = ARTIFACTS_DIR / "guard_events.jsonl"
    if not path.exists():
        return None
    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("trace_id") == trace_id:
            return row
    return None


def run_all_checks() -> dict:
    """Run the deterministic suite and the live checks shown in the demo."""
    checks: list[dict] = []

    try:
        suite = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "app/tests"],
            cwd=ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        suite_output = (suite.stdout + suite.stderr).strip()
        match = re.search(r"Ran (\d+) tests?", suite_output)
        suite_summary = f"{match.group(1)} app regression tests ran." if match else "Regression suite completed."
        checks.append({
            "name": "App regression suite",
            "status": "passed" if suite.returncode == 0 else "failed",
            "summary": suite_summary,
            "detail": suite_output,
        })
    except (OSError, subprocess.TimeoutExpired) as exc:
        checks.append({"name": "App regression suite", "status": "failed",
                       "summary": f"Could not finish the regression suite ({type(exc).__name__}).",
                       "detail": ""})

    empty = process_request("")
    event = _last_guard_event(empty.get("trace_id", ""))
    empty_ok = bool(
        empty.get("error") and event and event.get("rule") == "empty_input"
        and event.get("fired") is True and event.get("action") == "block"
    )
    checks.append({
        "name": "Empty-input guard",
        "status": "passed" if empty_ok else "failed",
        "summary": ("Blocked before any model call; guard event recorded."
                    if empty_ok else "Expected empty_input block event was not recorded."),
        "detail": f"Trace ID: {empty.get('trace_id', 'unavailable')}",
    })

    badge = process_request("badge")
    badge_source = any("building-access-and-badge-readers" in row.get("id", "")
                       for row in badge.get("sources", []))
    badge_ok = (badge.get("route") == "service_request" and badge_source
                and "[DOC:" in badge.get("answer", ""))
    checks.append({
        "name": "Short free-text prompt: badge",
        "status": "passed" if badge_ok else "failed",
        "summary": badge.get("answer", "No answer returned."),
        "detail": (f"Trace ID: {badge.get('trace_id', 'unavailable')} · "
                   f"{badge.get('elapsed_seconds', 0):.2f} seconds"),
    })

    address = process_request("How do I register a new address?")
    address_source = any("address-changes" in row.get("id", "")
                         for row in address.get("sources", []))
    address_answer = address.get("answer", "")
    address_ok = (address.get("route") == "information" and address_source
                  and "provide your new address" in address_answer
                  and "[DOC:" in address_answer)
    checks.append({
        "name": "Address-change guidance",
        "status": "passed" if address_ok else "failed",
        "summary": address_answer or "No answer returned.",
        "detail": (f"Trace ID: {address.get('trace_id', 'unavailable')} · "
                   f"{address.get('elapsed_seconds', 0):.2f} seconds. "
                   "Approval and case lookup are exercised by the regression suite; "
                   "the showcase case is approved manually."),
    })

    gold_path = ARTIFACTS_DIR / "goldset.json"
    gold = GoldSet.model_validate_json(gold_path.read_text(encoding="utf-8"))
    for keyword_only, label in ((True, "Keyword retrieval"), (False, "Dense retrieval")):
        try:
            report = evaluate_retrieval(gold, keyword_only=keyword_only)
            checks.append({
                "name": label,
                "status": "passed",
                "summary": (f"Recall@3 {report['hits']}/{report['retrieval_cases']} "
                            f"({report['recall_at_3']:.3f}); MRR@3 {report['mrr_at_3']:.3f}."),
                "detail": (f"{report['retrieval_cases']} labeled cases · "
                           f"{report['retrieval_mode']} · "
                           f"{report['wall_seconds']:.2f} seconds · "
                           "0 judge-model calls"),
            })
        except (OSError, ValueError, RuntimeError) as exc:
            checks.append({"name": label, "status": "failed",
                           "summary": f"Could not complete retrieval evaluation ({type(exc).__name__}).",
                           "detail": "Confirm the local embedding model is available."})

    plausible_visual_misread, misread_error = validate_invoice(json.dumps({
        "supplier": "Example Supplies", "invoice_number": "INV-815-LU",
        "invoice_date": "2026-12-01", "subtotal": "120.00", "tax": "20.40",
        "total": "140.40", "purchase_order": "",
    }))
    wrong_sum, sum_error = validate_invoice(json.dumps({
        "supplier": "Example Supplies", "invoice_number": "INV-015-LU",
        "invoice_date": "2026-12-01", "subtotal": "120.00", "tax": "20.40",
        "total": "140.00", "purchase_order": "",
    }))
    code_allows_plausible_misread = bool(plausible_visual_misread and not misread_error)
    code_blocks_wrong_sum = wrong_sum is None and sum_error == "invoice_arithmetic_mismatch"
    triage_allows = invoice_code_triage(
        checks_passed=code_allows_plausible_misread,
        total=Decimal("140.40"),
    )[0]
    invoice_ok = code_allows_plausible_misread and code_blocks_wrong_sum and triage_allows
    checks.append({
        "name": "Invoice guard limitation",
        "status": "passed" if invoice_ok else "failed",
        "summary": ("Arithmetic mismatch is rejected; a plausible but misread ID passes code checks."
                    if invoice_ok else "Unexpected invoice validation behavior."),
        "detail": ("Shows why OCR needs human review. This is a deterministic check, "
                   "not a live image-extraction run."),
    })

    return {"checks": checks, "passed": all(row["status"] == "passed" for row in checks)}
