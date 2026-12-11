"""Loopback-only web UI for the local service-desk coursework prototype."""
from __future__ import annotations

from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
from urllib.parse import parse_qs, unquote, urlparse

from .config import MAX_TEXT_CHARS, MAX_UPLOAD_BYTES
from .pipeline import process_request
from .store import approve_proposal, get_case


HOST = "127.0.0.1"
PORT = 8000


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _route_label(value: object) -> str:
    return {
        "service_request": "Service request",
        "complaint": "Complaint",
        "information": "Information request",
        "invoice": "Invoice review",
        "unknown": "Needs review",
    }.get(str(value), "Needs review")


def _section_title(source_id: object) -> str:
    raw = str(source_id or "").strip()
    section = raw.partition("#")[2] or raw
    words = section.replace("_", "-").replace("-", " ").split()
    return " ".join(word.capitalize() for word in words) or "Linked reference"


def _answer_markup(answer: object, sources: list[dict]) -> str:
    """Render exact document citations as numbered links to visible sources."""
    rendered = escape(str(answer or ""), quote=False)
    source_ids: list[str] = []
    for source in sources:
        source_id = str(source.get("id", "")).strip()
        if source_id and source_id not in source_ids:
            source_ids.append(source_id)
    for number, source_id in enumerate(source_ids, start=1):
        marker = escape(f"[DOC:{source_id}]", quote=False)
        link = (
            f'<a class="citation" href="#evidence-{number}" '
            f'aria-label="View evidence source {number}">[{number}]</a>'
        )
        rendered = rendered.replace(marker, link)
    return rendered.replace("\n", "<br>\n")


def _source_list(sources: list[dict]) -> str:
    rows: list[str] = []
    seen: set[str] = set()
    for source in sources:
        source_id = str(source.get("id", "")).strip()
        if not source_id or source_id in seen:
            continue
        seen.add(source_id)
        number = len(rows) + 1
        title = source.get("title") or _section_title(source_id)
        rows.append(
            f'<li id="evidence-{number}" class="evidence-row">'
            f'<span class="evidence-number">{number}</span>'
            f'<div class="evidence-copy"><strong>{_e(title)}</strong>'
            f'<details class="technical-id"><summary>Reference ID</summary>'
            f'<code>{_e(source_id)}</code></details></div></li>'
        )
    if not rows:
        return ""
    return (
        '<section class="evidence-block" aria-labelledby="evidence-heading">'
        '<h3 id="evidence-heading">Supporting material</h3>'
        '<ol class="evidence-list">' + "".join(rows) + "</ol></section>"
    )


def _page(*, result: dict | None = None, error: str | None = None, case: dict | None = None) -> bytes:
    status_parts: list[str] = []
    if error:
        status_parts.append(
            f'<div class="notice notice-error" role="alert"><strong>Could not open this page</strong>'
            f'<p>{_e(error)}</p></div>'
        )
    if result:
        if result.get("error"):
            trace_id = result.get("trace_id")
            status_parts.append(
                f'<div class="notice notice-error" role="alert"><strong>Request not completed</strong>'
                f'<p>{_e(result["error"])}</p>'
                + (f'<p class="fine-print">Trace ID: <code>{_e(trace_id)}</code></p>'
                   if trace_id else "")
                + '</div>'
            )
        else:
            sources = result.get("sources") or []
            route = _route_label(result.get("route"))
            answer = _answer_markup(result.get("answer", ""), sources)
            elapsed = float(result.get("elapsed_seconds") or 0)
            tokens = result.get("tokens") or {}
            prompt_tokens = int(tokens.get("prompt") or 0)
            completion_tokens = int(tokens.get("completion") or 0)
            total_tokens = prompt_tokens + completion_tokens
            model_names = result.get("models") or []
            model_label = ", ".join(str(name) for name in model_names) or "Rule-based fallback"
            retrieval_mode = str(result.get("retrieval_mode") or "not recorded")
            trace_id = result.get("trace_id", "")
            details = (
                '<details class="run-details"><summary>Technical run details</summary>'
                '<dl class="detail-grid">'
                f'<div><dt>Processing time</dt><dd>{elapsed:.2f} seconds</dd></div>'
                f'<div><dt>Local model</dt><dd>{_e(model_label)}</dd></div>'
                f'<div><dt>Tokens</dt><dd>{total_tokens} total · {prompt_tokens} input · {completion_tokens} output</dd></div>'
                '<div><dt>Cost basis</dt><dd>Local inference; electricity cost is not measured</dd></div>'
                f'<div><dt>Retrieval method</dt><dd>{_e(retrieval_mode)}</dd></div>'
                f'<div><dt>Trace ID</dt><dd><code>{_e(trace_id)}</code></dd></div>'
                '</dl></details>'
            )
            extras: list[str] = []
            memory = result.get("case_memory")
            if memory:
                memory_sources = memory.get("source_ids") or []
                source_names = ", ".join(_section_title(item) for item in memory_sources) or "none"
                extras.append(
                    '<div class="notice notice-info"><strong>Approved case context loaded</strong>'
                    f'<p>Status: {_e(memory.get("status"))} · {_e(_route_label(memory.get("route")))}. '
                    f'Linked sections: {_e(source_names)}.</p>'
                    '<p class="fine-print">Only approved status, route, and section references are reused.</p></div>'
                )
            if result.get("injection_flagged"):
                extras.append(
                    '<div class="notice notice-warning" role="status">'
                    '<strong>Review this request carefully.</strong>'
                    '<p>A guardrail flagged instruction-like text. No action should be taken without staff review.</p></div>'
                )
            invoice = result.get("invoice")
            if result.get("invoice_error"):
                extras.append(
                    '<div class="notice notice-error" role="alert"><strong>Invoice extraction was rejected</strong>'
                    f'<p>{_e(result["invoice_error"])}</p></div>'
                )
            if result.get("proposal_blocked_rule"):
                extras.append(
                    '<div class="notice notice-warning" role="status"><strong>No proposal was staged</strong>'
                    '<p>This approved case is read-only.</p></div>'
                )
            if invoice:
                fields = ""
                for key, value in invoice.items():
                    fields += (
                        f'<div><dt>{_e(str(key).replace("_", " ").capitalize())}</dt>'
                        f'<dd>{_e(value or "—")}</dd></div>'
                    )
                extras.append(
                    '<section class="invoice-block"><h3>Extracted invoice fields</h3>'
                    f'<dl class="detail-grid invoice-grid">{fields}</dl></section>'
                )
            triage = result.get("invoice_triage")
            if triage:
                passed = bool(triage.get("eligible_for_automatic_approval"))
                triage_class = "notice-success" if passed else "notice-warning"
                triage_title = "Code checks passed" if passed else "Additional review required"
                extras.append(
                    f'<div class="notice {triage_class}"><strong>{triage_title}</strong>'
                    f'<p>{_e(triage.get("reason"))} Human approval is still required.</p></div>'
                )
            proposal = ""
            if result.get("proposal_id"):
                proposal = (
                    '<section class="approval-card" aria-labelledby="approval-heading">'
                    '<p class="eyebrow">FINAL STEP · STAFF REVIEW</p>'
                    '<h3 id="approval-heading">Proposal staged · staff approval required</h3>'
                    '<p>Review the request, draft, and supporting material above. No case exists until you approve.</p>'
                    '<p class="fine-print approval-boundary"><strong>Course demo:</strong> approval is not linked to a signed-in staff identity. '
                    'Use sample data only; this button does not dispatch work or contact anyone.</p>'
                    '<form id="approval-form" method="post" action="/approve">'
                    f'<input type="hidden" name="proposal_id" value="{_e(result["proposal_id"])}">'
                    '<button class="button button-approve" type="submit">Approve and create demo case</button>'
                    '</form></section>'
                )
            status_parts.append(
                '<section class="card result-card" aria-labelledby="result-heading">'
                '<div class="result-heading"><div><p class="eyebrow">REVIEW COMPLETE</p>'
                '<h2 id="result-heading">Draft for staff review</h2></div>'
                f'<div class="result-meta"><span class="route-badge">{_e(route)}</span>'
                f'<span class="runtime-badge">Completed in {elapsed:.2f} s</span></div></div>'
                '<div class="answer-box"><p class="eyebrow">SUGGESTED RESPONSE</p>'
                f'<p class="answer">{answer}</p></div>'
                + "".join(extras)
                + _source_list(sources)
                + proposal
                + details
                + '</section>'
            )
    if case:
        source_ids = case.get("source_ids") or []
        source_names = "".join(
            f'<li>{_e(_section_title(source_id))}</li>' for source_id in source_ids
        ) or "<li>No linked reference sections</li>"
        status_parts.append(
            '<section class="card case-card" role="status" aria-labelledby="case-heading">'
            '<div class="success-mark" aria-hidden="true">✓</div>'
            '<p class="eyebrow">APPROVED CASE · DEMO CASE CREATED</p><h2 id="case-heading">Approval recorded</h2>'
            '<p>The case was created locally. No external system was changed.</p>'
            '<div class="case-id-wrap"><div><span class="fine-print">Case ID · keep this private</span>'
            f'<code id="case-id-value" class="case-id">{_e(case.get("case_id"))}</code></div>'
            '<button id="copy-case-id" class="button button-secondary" type="button">Copy ID</button></div>'
            f'<p><strong>Status:</strong> {_e(case.get("status"))} · '
            f'<strong>Type:</strong> {_e(_route_label(case.get("route")))}</p>'
            f'<p>Source sections: {_e(", ".join(source_ids) or "none")}</p>'
            f'<p class="fine-print">Created {_e(case.get("created_at"))}</p>'
            f'<p><a class="button button-secondary" href="/case/{_e(case.get("case_id"))}">Open approved case</a></p>'
            f'<details><summary>Linked sections</summary><ul>{source_names}</ul></details>'
            '</section>'
        )
    status_html = "\n".join(status_parts)
    document = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#102b3f"><title>Service Desk Assistant · Local demo</title>
<style>
:root{{--ink:#142c3d;--muted:#5e7180;--line:#dce5eb;--brand:#126b8d;--brand-dark:#0d5572;--paper:#f3f6f8;--surface:#fff;--success:#1d6b50;--warning:#8a5a10;--danger:#a23631;--shadow:0 12px 32px rgba(17,45,65,.07)}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}}
.shell{{width:min(1120px,calc(100% - 40px));margin-inline:auto}}.topbar{{background:#102b3f;color:#fff;border-bottom:1px solid rgba(255,255,255,.12)}}.topbar-inner{{min-height:72px;display:flex;align-items:center;justify-content:space-between;gap:18px}}
.brand{{display:inline-flex;align-items:center;gap:12px;color:#fff;text-decoration:none;font-weight:750;letter-spacing:-.02em}}.brand-mark{{width:36px;height:36px;border-radius:10px;display:grid;place-items:center;background:#d6edf5;color:#0c4d69;font-size:13px;font-weight:850;letter-spacing:.04em}}
.local-badge,.status-pill{{display:inline-flex;align-items:center;gap:8px;border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:5px 11px;color:#deeff5;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase}}.live-dot{{width:7px;height:7px;border-radius:50%;background:#76d3ac;box-shadow:0 0 0 3px rgba(118,211,172,.15)}}
main{{padding:36px 0 56px}}.page-intro{{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;margin:0 0 24px}}.page-intro h1{{margin:0;font-size:clamp(28px,4vw,36px);line-height:1.15;letter-spacing:-.04em}}.page-intro p{{max-width:660px;margin:9px 0 0;color:var(--muted)}}.eyebrow{{margin:0 0 7px;color:var(--brand);font-size:11px;font-weight:800;letter-spacing:.13em;text-transform:uppercase}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:26px;box-shadow:var(--shadow)}}.demo-notice{{display:flex;gap:13px;align-items:flex-start;margin:0 0 22px;padding:15px 17px;border:1px solid #d5e5ec;border-radius:12px;background:#edf5f8;color:#28485a}}.notice-symbol{{flex:none;width:24px;height:24px;display:grid;place-items:center;border-radius:50%;background:#d6eaf2;color:#195c78;font-weight:800}}.demo-notice p{{margin:2px 0 0;font-size:14px;color:#4b6574}}
.workspace-grid{{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(260px,.75fr);gap:20px;align-items:start}}.section-heading{{display:flex;align-items:flex-start;gap:13px;margin:0 0 22px}}.step-number{{flex:none;width:30px;height:30px;border-radius:9px;background:#e8f2f6;color:var(--brand);display:grid;place-items:center;font-size:12px;font-weight:850}}.section-heading h2,.lookup-heading h2{{margin:0;font-size:19px;letter-spacing:-.02em}}.section-heading p{{margin:3px 0 0;color:var(--muted);font-size:14px}}
label{{display:block;margin:16px 0 6px;font-size:14px;font-weight:700}}textarea,input[type=text],input[type=file]{{width:100%;border:1px solid #c6d3db;border-radius:9px;padding:12px 13px;background:#fff;color:var(--ink);font:inherit;transition:border-color .15s,box-shadow .15s}}textarea{{min-height:142px;resize:vertical;line-height:1.5}}textarea:focus,input:focus{{outline:none;border-color:#3885a2;box-shadow:0 0 0 3px rgba(18,107,141,.13)}}input[type=file]{{padding:9px;background:#fbfcfd}}.field-hint,.fine-print{{margin:6px 0 0;color:var(--muted);font-size:12px}}.field-meta{{display:flex;justify-content:space-between;gap:12px}}
.checkbox-row{{display:flex;align-items:flex-start;gap:10px;margin:18px 0 0;font-size:14px;font-weight:600}}.checkbox-row input{{margin:5px 0 0;accent-color:var(--brand)}}.checkbox-copy span{{display:block;color:var(--muted);font-size:12px;font-weight:400}}
.button{{display:inline-flex;justify-content:center;align-items:center;gap:8px;min-height:44px;border:1px solid transparent;border-radius:9px;padding:10px 16px;font:inherit;font-size:14px;font-weight:750;text-decoration:none;cursor:pointer;transition:background .15s,border-color .15s,transform .15s}}.button:hover{{transform:translateY(-1px)}}.button:focus-visible{{outline:3px solid #80bad0;outline-offset:2px}}.button:disabled{{opacity:.65;cursor:wait;transform:none}}.button-primary,.button-approve{{background:var(--brand);color:#fff}}.button-primary:hover,.button-approve:hover{{background:var(--brand-dark)}}.button-secondary{{background:#fff;border-color:#c8d6de;color:var(--ink)}}.button-secondary:hover{{background:#f4f8fa}}.form-actions{{display:flex;align-items:center;gap:13px;margin-top:20px}}.form-actions .fine-print{{margin:0}}
.side-card{{background:#f9fbfc;box-shadow:none}}.side-card h3{{margin:0 0 12px;font-size:15px}}.steps{{display:grid;gap:14px;margin:0;padding:0;list-style:none}}.steps li{{display:grid;grid-template-columns:26px 1fr;gap:10px;align-items:start}}.step-dot{{width:24px;height:24px;border:1px solid #c5dbe4;border-radius:50%;display:grid;place-items:center;color:var(--brand);font-size:11px;font-weight:800}}.steps strong{{display:block;font-size:13px}}.steps span:last-child{{display:block;color:var(--muted);font-size:12px}}.side-divider{{height:1px;background:var(--line);margin:20px 0}}.side-note{{font-size:13px;color:var(--muted)}}.side-note strong{{color:var(--ink)}}
.lookup-card{{margin-top:20px;padding:21px 24px}}.lookup-layout{{display:flex;align-items:end;justify-content:space-between;gap:18px}}.lookup-layout form{{display:flex;align-items:end;gap:10px;flex:1;max-width:650px}}.lookup-layout label{{flex:1;margin:0}}.lookup-layout input{{margin-top:6px}}
.result-card{{margin:0 0 22px;padding:28px}}.result-heading{{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:19px}}.result-heading h2{{margin:0;font-size:22px;letter-spacing:-.03em}}.result-meta{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}.route-badge,.runtime-badge{{display:inline-flex;align-items:center;border-radius:999px;padding:6px 11px;font-size:12px;font-weight:750;white-space:nowrap}}.route-badge{{background:#e8f2f6;color:#195b77}}.runtime-badge{{background:#eef6f0;color:#35624b;font-variant-numeric:tabular-nums}}.answer-box{{padding:18px 20px;border:1px solid #e1e9ee;border-radius:12px;background:#fafcfd}}.answer-box .eyebrow{{margin-bottom:9px}}.answer{{margin:0;color:#1e3445;font-size:17px;line-height:1.72;overflow-wrap:anywhere}}.citation{{display:inline-flex;margin:0 1px;padding:0 5px;border-radius:5px;background:#e0eef4;color:#0b5b7a;text-decoration:none;font-size:.78em;font-weight:800;vertical-align:super}}.citation:hover{{background:#c9e2ec}}
.evidence-block{{margin:23px 0 0}}.evidence-block h3,.invoice-block h3{{margin:0 0 11px;font-size:15px}}.evidence-list{{display:grid;gap:8px;margin:0;padding:0;list-style:none}}.evidence-row{{display:flex;align-items:flex-start;gap:11px;padding:12px;border:1px solid #e4ebef;border-radius:10px;background:#fff;scroll-margin-top:16px}}.evidence-number{{flex:none;width:23px;height:23px;border-radius:7px;background:#e9f4f7;color:#155d7a;display:grid;place-items:center;font-size:11px;font-weight:800}}.evidence-copy{{min-width:0}}.evidence-copy>strong{{font-size:13px}}.technical-id{{margin-top:4px;color:var(--muted);font-size:11px}}.technical-id summary,.run-details summary,.case-card details summary{{cursor:pointer;font-weight:650}}
.notice{{margin:14px 0;padding:13px 15px;border:1px solid transparent;border-radius:10px;font-size:14px}}.notice p{{margin:3px 0 0}}.notice-error{{border-color:#f0cbc8;background:#fff5f4;color:#7e302b}}.notice-warning{{border-color:#eed9a9;background:#fff9e9;color:#755014}}.notice-success{{border-color:#cce5d8;background:#eff8f2;color:#245a42}}.notice-info{{border-color:#d5e5ec;background:#f0f7fa;color:#294c5d}}
.invoice-block{{margin:20px 0}}.detail-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:12px 0 0}}.detail-grid>div{{padding:11px;border:1px solid #e7edf0;border-radius:9px;background:#fbfcfd}}.detail-grid dt{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.04em}}.detail-grid dd{{margin:4px 0 0;font-weight:650;overflow-wrap:anywhere}}
.approval-card{{margin:22px 0 5px;padding:20px;border:1px solid #c9dfe8;border-radius:13px;background:#f0f7fa}}.approval-card h3{{margin:0;font-size:18px}}.approval-card>p:not(.eyebrow){{margin:7px 0;color:#405b6b;font-size:14px}}.approval-boundary{{padding:10px 12px;border-left:3px solid #93b7c6;background:rgba(255,255,255,.62)}}.approval-card form{{margin-top:14px}}.button-approve{{min-width:220px}}
.run-details{{margin-top:18px;padding-top:13px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}}.run-details summary{{color:#3f5868}}.run-details code{{overflow-wrap:anywhere}}.case-card{{position:relative;margin:0 0 22px;border-color:#cfe4d8}}.success-mark{{width:35px;height:35px;border-radius:50%;display:grid;place-items:center;background:#e2f2e8;color:var(--success);font-weight:900;margin-bottom:10px}}.case-card h2{{margin:0 0 8px;font-size:21px}}.case-id-wrap{{display:flex;align-items:center;justify-content:space-between;gap:15px;margin:15px 0;padding:12px;border:1px solid #dce8df;border-radius:10px;background:#f7fbf8}}.case-id{{display:block;margin-top:4px;font-size:14px;overflow-wrap:anywhere}}.case-card details{{margin-top:12px;font-size:13px}}
.processing{{display:flex;align-items:flex-start;gap:13px;margin-top:17px;padding:14px;border:1px solid #c9dfe8;border-radius:11px;background:#f1f8fb}}.processing[hidden]{{display:none}}.spinner{{flex:none;width:20px;height:20px;border:2px solid #c5dce5;border-top-color:var(--brand);border-radius:50%;animation:spin .85s linear infinite;margin-top:2px}}@keyframes spin{{to{{transform:rotate(360deg)}}}}.processing strong{{display:block;font-size:14px}}.processing p{{margin:2px 0;color:var(--muted);font-size:13px}}.processing-time{{display:inline-block;margin-top:4px;color:var(--brand);font-size:12px;font-variant-numeric:tabular-nums}}
.client-error{{margin-top:12px;color:var(--danger);font-size:13px}}.client-error[hidden]{{display:none}}footer{{border-top:1px solid var(--line);padding:17px 0 24px;color:var(--muted);font-size:12px}}.footer-inner{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}}
@media(max-width:820px){{.workspace-grid{{grid-template-columns:1fr}}.side-card{{order:2}}.page-intro{{align-items:flex-start;flex-direction:column}}}}
@media(max-width:560px){{.shell{{width:min(100% - 24px,1120px)}}main{{padding-top:25px}}.card{{padding:19px}}.result-card{{padding:20px}}.result-heading{{align-items:flex-start;flex-direction:column}}.lookup-layout,.lookup-layout form{{align-items:stretch;flex-direction:column}}.lookup-layout form{{max-width:none}}.lookup-card{{padding:18px}}.case-id-wrap{{align-items:flex-start;flex-direction:column}}.form-actions{{align-items:stretch;flex-direction:column}}.form-actions .button{{width:100%}}}}
@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{scroll-behavior:auto!important;animation-duration:.01ms!important;transition-duration:.01ms!important}}}}
</style></head><body>
<header class="topbar"><div class="shell topbar-inner"><a class="brand" href="/" aria-label="Service Desk Assistant home"><span class="brand-mark" aria-hidden="true">SD</span><span>Service Desk Assistant</span></a><span class="local-badge"><span class="live-dot" aria-hidden="true"></span>Local demo</span></div></header>
<main class="shell">
<section class="page-intro"><div><p class="eyebrow">STAFF WORKSPACE</p><h1>Review a request</h1><p>Find supporting guidance, prepare a response draft, and keep consequential steps under human control.</p></div><span class="status-pill" style="border-color:#d8e2e8;color:#456170;background:#fff">Course project prototype</span></section>
<div class="demo-notice" role="note"><span class="notice-symbol" aria-hidden="true">i</span><div><strong>Staff review only · course sample guidance</strong><p>Drafts are not sent automatically. This prototype has no staff sign-in; keep real personal and financial details out of the demo.</p></div></div>
{status_html}
<div class="workspace-grid"><section class="card" aria-labelledby="request-heading">
<div class="section-heading"><span class="step-number" aria-hidden="true">01</span><div><h2 id="request-heading">Request review</h2><p>Enter a request in the way a person would describe it.</p></div></div>
<form id="request-form" method="post" action="/request" enctype="multipart/form-data">
<label for="message">Request or question</label><textarea id="message" name="message" maxlength="{MAX_TEXT_CHARS}" placeholder="Example: The access reader at the east entrance stopped working this morning. What information should I send to the support team?"></textarea>
<div class="field-meta"><p class="field-hint">Use a realistic example with personal details removed.</p><p class="field-hint"><span id="char-count">0</span> / {MAX_TEXT_CHARS}</p></div>
<label for="case-handle">Approved case ID <span class="fine-print">(optional)</span></label><input id="case-handle" type="text" name="case_handle" maxlength="80" autocomplete="off" spellcheck="false" placeholder="Use an ID created by this local demo">
<p class="field-hint">Loads only the saved status, request type, and linked reference sections.</p>
<label for="invoice">Invoice image <span class="fine-print">(optional · max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)</span></label><input id="invoice" type="file" name="invoice" accept="image/png,image/jpeg,image/webp">
<p class="field-hint">Use a course sample or an image you have permission to process. The demo does not save the image.</p>
<label class="checkbox-row" for="stage"><input id="stage" type="checkbox" name="stage" value="yes"><span class="checkbox-copy">Prepare a case proposal after review<span>A separate staff approval step will appear with the result.</span></span></label>
<div id="client-error" class="client-error" role="alert" hidden>Enter a request or choose an invoice image first.</div>
<div class="form-actions"><button id="request-submit" class="button button-primary" type="submit">Review request</button><span class="fine-print">Runs locally on this computer</span></div>
<div id="processing" class="processing" role="status" aria-live="polite" aria-atomic="true" hidden><span class="spinner" aria-hidden="true"></span><div><strong>Reviewing locally</strong><p id="processing-note">Local model responses can take a minute or more. The first request may take longer while the model loads. Keep this page open.</p><span id="processing-time" class="processing-time" aria-hidden="true">0 seconds elapsed</span></div></div>
</form></section>
<aside class="card side-card"><h3>How review works</h3><ol class="steps"><li><span class="step-dot">1</span><span><strong>Classify</strong><span>The assistant identifies the request type.</span></span></li><li><span class="step-dot">2</span><span><strong>Find evidence</strong><span>Relevant sample guidance supports a draft.</span></span></li><li><span class="step-dot">3</span><span><strong>Review</strong><span>Staff decides whether to stage and approve a demo case.</span></span></li></ol><div class="side-divider"></div><h3>Prototype limits</h3><p class="side-note"><strong>No external actions.</strong> The app does not contact a service team, change a real record, or pay an invoice.</p><p class="side-note">Approval is a course demonstration, not an authenticated staff decision.</p></aside></div>
<section class="card lookup-card"><div class="lookup-layout"><div class="lookup-heading"><p class="eyebrow">CASE LOOKUP</p><h2>Open a demo case</h2></div><form id="lookup-form"><label for="case-id">Case ID<input id="case-id" type="text" placeholder="Paste the ID shown after approval" required autocomplete="off" spellcheck="false"></label><button class="button button-secondary" type="submit">Open case</button></form></div></section>
</main><footer><div class="shell footer-inner"><span>Local coursework prototype · course sample guidance</span><span>Case IDs are local demo tokens; keep them private.</span></div></footer>
<script>
(function() {{
 const requestForm = document.getElementById("request-form");
 const message = document.getElementById("message");
 const fileInput = document.getElementById("invoice");
 const charCount = document.getElementById("char-count");
 const clientError = document.getElementById("client-error");
 if (message && charCount) {{
   const updateCount = function() {{ charCount.textContent = String(message.value.length); }};
   message.addEventListener("input", updateCount);
   updateCount();
 }}
 if (requestForm) {{
   requestForm.addEventListener("submit", function(event) {{
     event.preventDefault();
     if (requestForm.dataset.busy === "1") return;
     if (!message.value.trim() && !(fileInput && fileInput.files.length)) {{
       clientError.hidden = false;
       message.focus();
       return;
     }}
     requestForm.dataset.busy = "1";
     requestForm.setAttribute("aria-busy", "true");
     clientError.hidden = true;
     const button = document.getElementById("request-submit");
     const processing = document.getElementById("processing");
     const timer = document.getElementById("processing-time");
     if (button) {{ button.disabled = true; button.textContent = "Reviewing locally…"; }}
     if (processing) {{ processing.hidden = false; processing.scrollIntoView({{behavior:"smooth", block:"nearest"}}); }}
     const startedAt = Date.now();
     window.setInterval(function() {{
       const elapsed = Math.floor((Date.now() - startedAt) / 1000);
       if (timer) timer.textContent = elapsed + (elapsed === 1 ? " second elapsed" : " seconds elapsed");
     }}, 1000);
     window.setTimeout(function() {{ HTMLFormElement.prototype.submit.call(requestForm); }}, 120);
   }});
 }}
 const approvalForm = document.getElementById("approval-form");
 if (approvalForm) {{
   approvalForm.addEventListener("submit", function() {{
     const button = approvalForm.querySelector("button[type=submit]");
     if (button) {{ button.disabled = true; button.textContent = "Creating demo case…"; }}
   }});
 }}
 const lookupForm = document.getElementById("lookup-form");
 if (lookupForm) {{
   lookupForm.addEventListener("submit", function(event) {{
     event.preventDefault();
     const value = document.getElementById("case-id").value.trim();
     if (value) window.location.assign("/case/" + encodeURIComponent(value));
   }});
 }}
 const copyButton = document.getElementById("copy-case-id");
 if (copyButton) {{
   copyButton.addEventListener("click", async function() {{
     const value = document.getElementById("case-id-value").textContent;
     const original = copyButton.textContent;
     try {{ await navigator.clipboard.writeText(value); copyButton.textContent = "Copied"; }}
     catch (_) {{ copyButton.textContent = "Select the ID above"; }}
     window.setTimeout(function() {{ copyButton.textContent = original; }}, 1800);
   }});
 }}
}})();
</script></body></html>'''
    return document.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "ServiceDesk/0.2"

    def log_message(self, _format: str, *args: object) -> None:
        # The default access log includes the URL; keep demo logs free of user data.
        return

    def _send(self, body: bytes, status: int = 200) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # The browser may have navigated away during a slow local inference call.
            return

    def _form_data(self) -> dict[str, str | bytes]:
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > MAX_UPLOAD_BYTES + MAX_TEXT_CHARS + 65536:
            raise ValueError("The submitted form is too large.")
        content_type = self.headers.get("Content-Type", "")
        body = self.rfile.read(length)
        if content_type.lower().startswith("application/x-www-form-urlencoded"):
            parsed = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
            return {key: values[-1] for key, values in parsed.items()}
        if not content_type.lower().startswith("multipart/form-data"):
            raise ValueError("Submit the form from the application page.")
        message = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii") + body
        )
        if not message.is_multipart():
            raise ValueError("The uploaded form could not be read.")
        fields: dict[str, str | bytes] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            data = part.get_payload(decode=True) or b""
            filename = part.get_filename()
            if filename:
                if len(data) > MAX_UPLOAD_BYTES:
                    raise ValueError("Invoice image exceeds the upload limit.")
                if data:
                    fields["_image"] = data
                    fields["_filename"] = filename
            else:
                fields[name] = data.decode(part.get_content_charset() or "utf-8", errors="replace")
        return fields

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._send(_page())
            return
        if path.startswith("/case/"):
            case_id = unquote(path[len("/case/"):])
            case = get_case(case_id)
            self._send(_page(case=case) if case else _page(error="No approved case matches that ID."), 200 if case else 404)
            return
        self._send(_page(error="Page not found."), 404)

    def do_POST(self) -> None:
        try:
            origin = self.headers.get("Origin")
            if origin and origin != f"http://{HOST}:{PORT}":
                raise ValueError("Cross-origin form submissions are not accepted.")
            fields = self._form_data()
            path = urlparse(self.path).path
            if path == "/request":
                image_value = fields.get("_image")
                image = image_value if isinstance(image_value, bytes) else None
                if image:
                    valid = (image.startswith(b"\x89PNG\r\n\x1a\n")
                             or image.startswith(b"\xff\xd8\xff")
                             or (image.startswith(b"RIFF") and image[8:12] == b"WEBP"))
                    if not valid:
                        raise ValueError("The upload is not a recognized PNG, JPEG, or WebP image.")
                result = process_request(
                    str(fields.get("message", "")), image=image,
                    propose=fields.get("stage") == "yes",
                    case_handle=str(fields.get("case_handle", "")),
                )
                self._send(_page(result=result))
                return
            if path == "/approve":
                case = approve_proposal(str(fields.get("proposal_id", "")))
                if not case:
                    self._send(_page(error="That proposal is missing or is no longer pending."), 404)
                else:
                    self._send(_page(case=case))
                return
            self._send(_page(error="Page not found."), 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A disconnected browser should not trigger a second error response.
            return
        except (ValueError, UnicodeError) as exc:
            self._send(_page(error=str(exc)), 400)
        except Exception as exc:
            # Log only the exception class; never print request text or model output.
            print(f"request_failed={type(exc).__name__}", file=sys.stderr, flush=True)
            self._send(_page(error="The request could not be completed. Check the local app console."), 500)


def main() -> None:
    print(f"Service Desk Assistant is listening at http://{HOST}:{PORT} (local machine only). Press Ctrl+C to stop.")
    try:
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    except OSError as exc:
        if getattr(exc, "winerror", None) == 10048:
            raise SystemExit(f"Port {PORT} is already in use. Close the other app server first.") from exc
        raise


if __name__ == "__main__":
    main()
