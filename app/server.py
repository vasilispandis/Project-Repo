"""Loopback-only standard-library web UI for the CommuneDesk prototype."""
from __future__ import annotations

from email import policy
from email.parser import BytesParser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .config import MAX_TEXT_CHARS, MAX_UPLOAD_BYTES
from .pipeline import process_request
from .store import approve_proposal, get_case


HOST = "127.0.0.1"
PORT = 8000


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _page(*, result: dict | None = None, error: str | None = None, case: dict | None = None) -> bytes:
    status = ""
    if error:
        status = f'<div class="notice error">{_e(error)}</div>'
    if result:
        if result.get("error"):
            status += f'<div class="notice error">{_e(result["error"])}</div>'
        else:
            memory = result.get("case_memory")
            if memory:
                status += (
                    '<div class="notice"><b>Case memory loaded:</b> '
                    f'{_e(memory.get("status"))} · route '
                    f'<code>{_e(memory.get("route"))}</code> · '
                    f'linked sections: {_e(", ".join(memory.get("source_ids") or []) or "none")}. '
                    'Only approved case metadata is reused.</div>'
                )
            status += (
                '<section class="card"><p class="eyebrow">REQUEST RESULT</p>'
                f'<p><b>Route:</b> <code>{_e(result.get("route"))}</code> '
                f'<span class="muted">· {float(result.get("elapsed_seconds", 0)):.2f}s · '
                f'{_e(result.get("retrieval_mode"))}</span></p>'
                f'<p class="answer">{_e(result.get("answer", "")).replace(chr(10), "<br>")}</p>'
            )
            if result.get("injection_flagged"):
                status += '<p class="notice">A suspicious instruction was detected; actions require staff review.</p>'
            sources = result.get("sources") or []
            if sources:
                status += '<h3>Retrieved handbook sections</h3><ul>'
                for source in sources:
                    status += f'<li><code>{_e(source.get("id"))}</code> — {_e(source.get("title"))}</li>'
                status += '</ul>'
            invoice = result.get("invoice")
            if invoice:
                status += '<h3>Invoice fields checked</h3><dl class="fields">'
                for key, value in invoice.items():
                    status += f'<dt>{_e(key.replace("_", " "))}</dt><dd>{_e(value or "—")}</dd>'
                status += '</dl>'
            if result.get("invoice_error"):
                status += f'<div class="notice error">{_e(result["invoice_error"])}</div>'
            if result.get("proposal_blocked_rule"):
                status += (
                    '<div class="notice error">The existing approved case is read-only; '
                    'no second proposal was staged.</div>'
                )
            triage = result.get("invoice_triage")
            if triage:
                triage_class = "notice" if triage.get("eligible_for_automatic_approval") else "notice error"
                status += (
                    f'<div class="{triage_class}"><b>Invoice triage:</b> '
                    f'{_e(triage.get("reason"))} '
                    'A staff approval click is still required before creating a case.</div>'
                )
            if result.get("proposal_id"):
                proposal_id = _e(result["proposal_id"])
                status += (
                    '<div class="approval"><h3>Proposal staged · staff approval required</h3>'
                    '<p>No case was created yet. Approve only after reviewing the request.</p>'
                    '<form method="post" action="/approve">'
                    f'<input type="hidden" name="proposal_id" value="{proposal_id}">'
                    '<button type="submit">Approve and create case</button></form></div>'
                )
            status += f'<p class="muted">Trace: <code>{_e(result.get("trace_id"))}</code></p></section>'
    if case:
        source_ids = case.get("source_ids") or []
        status += (
            '<section class="card"><p class="eyebrow">APPROVED CASE</p>'
            f'<h2><code>{_e(case.get("case_id"))}</code></h2>'
            f'<p>Route: <code>{_e(case.get("route"))}</code> · Status: {_e(case.get("status"))}</p>'
            f'<p>Created: {_e(case.get("created_at"))}</p>'
            f'<p>Source sections: {_e(", ".join(source_ids) or "none")}</p></section>'
        )
    document = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CommuneDesk · local prototype</title>
<style>
:root{{--ink:#162b3c;--muted:#607285;--line:#dce5eb;--blue:#146c94;--paper:#f5f8fa}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,Segoe UI,sans-serif}}
header{{background:#102d42;color:white;padding:25px max(22px,calc((100% - 900px)/2))}}header p{{margin:2px 0;color:#d4e5ef}}
main{{max-width:900px;margin:30px auto;padding:0 20px}}h1{{margin:0;font-size:26px}}h2{{font-size:19px;overflow-wrap:anywhere}}
.card{{background:white;border:1px solid var(--line);border-radius:14px;padding:22px;margin:18px 0;box-shadow:0 4px 16px #16334a0a}}
label{{display:block;font-weight:650;margin:14px 0 6px}}textarea,input[type=file],input[type=text]{{width:100%;border:1px solid #bdccd5;border-radius:8px;padding:11px;font:inherit;background:#fff}}
textarea{{min-height:130px;resize:vertical}}button{{border:0;border-radius:8px;background:var(--blue);color:white;padding:11px 17px;font:inherit;font-weight:700;cursor:pointer;margin-top:12px}}
button:hover{{background:#0d5374}}.check{{display:flex;align-items:flex-start;gap:10px;font-weight:500}}.check input{{margin-top:7px}}
.notice{{background:#fff7dc;border-left:4px solid #d59d19;padding:12px;margin:14px 0;border-radius:5px}}.error{{background:#fff0ee;border-color:#c54535}}
.muted{{color:var(--muted);font-size:14px}}.eyebrow{{font-size:12px;font-weight:800;letter-spacing:.11em;color:var(--blue)}}.answer{{white-space:normal}}
code{{overflow-wrap:anywhere;background:#eef3f6;padding:2px 5px;border-radius:4px}}li{{margin:6px 0}}.fields{{display:grid;grid-template-columns:180px 1fr;gap:6px 12px}}dt{{font-weight:700}}dd{{margin:0;overflow-wrap:anywhere}}
.approval{{background:#edf7fb;border:1px solid #b9dbe9;border-radius:10px;padding:14px;margin-top:15px}}footer{{max-width:900px;margin:22px auto;padding:0 20px 30px;color:var(--muted);font-size:13px}}
</style></head><body><header><h1>CommuneDesk</h1><p>Fictional town-hall service desk · local prototype</p></header>
<main><section class="card"><h2>Review a resident request</h2><p class="muted">Use synthetic coursework data only. This app does not contact a real commune or pay invoices.</p>
<form method="post" action="/request" enctype="multipart/form-data">
<label for="message">Request or question</label><textarea id="message" name="message" maxlength="{MAX_TEXT_CHARS}" placeholder="Describe the request or ask a question about the fictional handbook."></textarea>
<label for="case-handle">Existing approved case handle (optional)</label><input id="case-handle" type="text" name="case_handle" maxlength="80" placeholder="Reuse status and handbook-section context from an approved case">
<p class="muted">The case memory stores only status, route, and linked handbook sections; it does not retain the original message or invoice image.</p>
<label for="invoice">Invoice image (optional, PNG/JPEG/WebP, max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)</label><input id="invoice" type="file" name="invoice" accept="image/png,image/jpeg,image/webp">
<label class="check"><input type="checkbox" name="stage" value="yes"><span>After review, stage a case proposal that will still need a separate approval click.</span></label>
<button type="submit">Review request</button></form></section>
<section class="card"><h2>Look up an approved case</h2><form id="lookup"><label for="case-id">Random case handle</label><input id="case-id" type="text" placeholder="Paste the handle shown after approval" required><button type="submit">Open case</button></form></section>
{status}</main><footer>Fictional coursework system. Logs omit request text and image contents. Case handles act as local demo access tokens.</footer>
<script>document.getElementById('lookup').addEventListener('submit',function(e){{e.preventDefault();location.href='/case/'+encodeURIComponent(document.getElementById('case-id').value.trim())}})</script>
</body></html>'''
    return document.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "CommuneDesk/0.1"

    def log_message(self, _format: str, *args: object) -> None:
        # The default access log includes the URL; keep demo logs free of user data.
        return

    def _send(self, body: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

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
            raise ValueError("Submit the form from the CommuneDesk page.")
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
            self._send(_page(case=case) if case else _page(error="No approved case matches that handle."), 200 if case else 404)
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
        except (ValueError, UnicodeError) as exc:
            self._send(_page(error=str(exc)), 400)
        except Exception:
            # Avoid echoing model, request, or database internals into the browser.
            self._send(_page(error="The request could not be completed. Check the local app console."), 500)


def main() -> None:
    print(f"CommuneDesk is listening at http://{HOST}:{PORT} (local machine only). Press Ctrl+C to stop.")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
