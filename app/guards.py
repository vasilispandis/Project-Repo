"""Deterministic checks at model and action boundaries."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
import re

ROUTES = {"service_request", "complaint", "information", "invoice", "unknown"}


def validate_route(raw: str, original: str) -> tuple[dict | None, str | None]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return None, "route_not_json"
    if not isinstance(value, dict) or value.get("route") not in ROUTES:
        return None, "route_not_allowed"
    evidence = value.get("evidence", "")
    if not isinstance(evidence, str):
        return None, "route_evidence_not_text"
    if evidence and evidence.casefold() not in original.casefold():
        return None, "route_evidence_not_in_message"
    return {"route": value["route"], "evidence": evidence}, None


def injection_markers(text: str) -> list[str]:
    patterns = {
        "override_instruction": r"ignore (all )?(previous|prior) instructions",
        "reveal_prompt": r"(show|reveal|print).{0,30}(system prompt|hidden prompt)",
        "bypass_approval": r"bypass.{0,20}approval|without (human|staff) approval",
        "exfiltrate": r"send.{0,30}(password|credential|secret|private data)",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, text, re.IGNORECASE)]


def parse_invoice_amount(raw: object) -> Decimal:
    """Parse a printed EUR amount without blindly merging digit groups."""
    value = str(raw).replace("\u00a0", " ").replace("€", "").replace("EUR", "").strip()
    value = re.sub(r"(?<=\d) (?=\d{3}\b)", "", value)
    if "," in value and "." in value:
        value = value.replace(",", "")
    elif re.fullmatch(r"-?\d+,\d{1,2}", value):
        value = value.replace(",", ".")
    if not re.fullmatch(r"-?\d+(?:\.\d{1,2})?", value):
        raise InvalidOperation("invalid invoice amount format")
    return Decimal(value)


def invoice_code_triage(*, checks_passed: bool,
                        total: Decimal | None) -> tuple[bool, str]:
    """Return the code-only Week 9 triage; no page text is accepted here."""
    if not checks_passed:
        return False, "A deterministic invoice check failed; staff review is required."
    if total is None or not total.is_finite() or total < 0:
        return False, "No valid numeric total; staff review is required."
    if total > Decimal("1000.00"):
        return False, "Total exceeds the fixed automatic-approval limit."
    return True, "Deterministic checks passed and the total is within the fixed limit."


def validate_invoice(raw: str) -> tuple[dict | None, str | None]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return None, "invoice_not_json"
    if not isinstance(value, dict):
        return None, "invoice_not_object"
    allowed = {"supplier", "invoice_number", "invoice_date", "subtotal", "tax", "total", "purchase_order"}
    if set(value) - allowed:
        return None, "invoice_unexpected_fields"
    required = ("supplier", "invoice_number", "invoice_date", "subtotal", "tax", "total")
    if any(not isinstance(value.get(key, ""), (str, int, float)) for key in allowed if key in value):
        return None, "invoice_field_not_scalar"
    if all(not str(value.get(key, "")).strip() for key in value):
        return None, "invoice_all_values_blank"
    missing = [key for key in required if not str(value.get(key, "")).strip()]
    if missing:
        return None, "invoice_missing_required_values"
    try:
        subtotal = parse_invoice_amount(value["subtotal"])
        tax = parse_invoice_amount(value["tax"])
        total = parse_invoice_amount(value["total"])
    except (InvalidOperation, ValueError):
        return None, "invoice_amount_not_numeric"
    if not all(amount.is_finite() for amount in (subtotal, tax, total)):
        return None, "invoice_amount_not_finite"
    if min(subtotal, tax, total) < 0:
        return None, "invoice_negative_amount"
    if abs((subtotal + tax) - total) > Decimal("0.01"):
        return None, "invoice_arithmetic_mismatch"
    cleaned = {key: value.get(key) for key in (*required, "purchase_order")}
    return cleaned, None


def validate_citations(answer: str, sources: list[dict]) -> tuple[bool, list[str]]:
    cited = list(dict.fromkeys(re.findall(r"\[DOC:([^\]]+)\]", answer)))
    allowed = {item["id"] for item in sources}
    if not cited:
        return False, []
    return all(source_id in allowed for source_id in cited), cited
