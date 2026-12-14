import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from app import pipeline, retrieval, server, store
from project.contracts import GuardEvent, Trace


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "ARTIFACTS_DIR", tmp_path / "artifacts")
    monkeypatch.setenv("PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "cases.sqlite3")
    monkeypatch.setattr(pipeline, "search", lambda query, top_k: retrieval.search(
        query, top_k, keyword_only=True,
    ))

    with server.ThreadingHTTPServer((server.HOST, 0), server.Handler) as httpd:
        origin = f"http://{server.HOST}:{httpd.server_port}"
        worker = Thread(target=httpd.serve_forever)
        worker.start()

        def request(path, fields=None, *, body=None, headers=None):
            headers = dict(headers or {})
            if body is not None or (fields is not None and path == "/request"):
                form_path = "/invoice" if fields and fields.get("_mode") == "invoice" else "/"
                with urlopen(origin + form_path, timeout=5) as form_response:
                    form_page = form_response.read().decode("utf-8")
                csrf_token = re.search(
                    r'name="_csrf_token" value="([^"]+)"', form_page
                )[1]
                if fields is not None:
                    fields = {**fields, "_csrf_token": csrf_token}
                    data = urlencode(fields).encode()
                else:
                    content_type = headers.get("Content-Type", "")
                    boundary_match = re.search(r"boundary=([^;]+)", content_type)
                    assert boundary_match, "multipart test form needs its boundary"
                    separator = b"--" + boundary_match[1].encode() + b"\r\n"
                    assert body.startswith(separator)
                    token_part = (
                        separator + b'Content-Disposition: form-data; name="_csrf_token"\r\n\r\n'
                        + csrf_token.encode() + b"\r\n" + separator
                    )
                    data = token_part + body[len(separator):]
            elif fields is not None:
                data = urlencode(fields).encode()
            else:
                data = None
            try:
                response = urlopen(Request(origin + path, data=data, headers=headers), timeout=5)
            except HTTPError as exc:
                response = exc
            with response:
                return response.status, response.read().decode("utf-8")

        try:
            yield request, tmp_path / "artifacts"
        finally:
            httpd.shutdown()
            worker.join()


def test_http_stage_approve_and_retrieve(desk, monkeypatch):
    request, artifacts = desk
    source = "commune-handbook#address-changes"

    def recorded_model(_system, _user, *, json_mode=False):
        text = (json.dumps({"route": "information", "evidence": "register a new address"})
                if json_mode else f"Ask staff to confirm [DOC:{source}]. [DOC:{source}]")
        return {"text": text, "model": "stub", "prompt_tokens": 30, "completion_tokens": 8}

    monkeypatch.setattr(pipeline, "chat", recorded_model)
    question = "How do I register a new address?"
    status, page = request("/request", {"message": question, "stage": "yes"})
    assert status == 200 and "Review the proposed case" in page
    assert "30 input · 8 output" in page
    proposal = re.search(r'name="proposal_id" value="([^"]+)"', page)[1]
    with closing(sqlite3.connect(store.DB_PATH)) as db:
        assert db.execute("SELECT status FROM proposals").fetchall() == [("pending",)]
        assert db.execute("SELECT count(*) FROM cases").fetchone() == (0,)
    assert request(f"/case/{proposal}")[0] == 404

    approval_form = page.partition('id="approval-form"')[2]
    approval_token = re.search(r'name="_csrf_token" value="([^"]+)"', approval_form)[1]
    status, page = request("/approve", {
        "proposal_id": proposal,
        "_csrf_token": approval_token,
    })
    assert status == 200 and "Approval recorded" in page
    assert f"Source sections: {source}</p>" in page
    case_url = re.search(r'href="(/case/[^"]+)"', page)[1]
    status, lookup = request(case_url)
    assert status == 200 and f"Source sections: {source}</p>" in lookup
    with closing(sqlite3.connect(store.DB_PATH)) as db:
        assert db.execute("SELECT count(*) FROM cases").fetchone() == (1,)

    trace = Trace.model_validate_json((artifacts / "traces.jsonl").read_text(encoding="utf-8"))
    assert question not in trace.model_dump_json()
    assert trace.notes["cited_source_ids"] == [source]
    assert trace.notes["proposal_staged"] is True


def test_http_empty_request_rejected_without_staging(desk, monkeypatch):
    request, artifacts = desk
    monkeypatch.setattr(pipeline, "chat", lambda *a, **k: pytest.fail("Unexpected model call"))
    status, page = request("/request", {"message": "", "stage": "yes"})
    assert status == 200 and "Enter a message or attach an invoice image" in page
    assert "Proposal staged" not in page
    assert not store.DB_PATH.exists()
    guard = GuardEvent.model_validate_json((artifacts / "guard_events.jsonl").read_text(encoding="utf-8"))
    trace = Trace.model_validate_json((artifacts / "traces.jsonl").read_text(encoding="utf-8"))
    assert guard.trace_id == trace.trace_id
    assert trace.trace_id in page
    assert guard.fired and guard.action == "block" and guard.rule == "empty_input"
    assert trace.outcome == "blocked"


@pytest.mark.parametrize("total, can_stage", [("140.40", True), ("150.40", False)])
def test_http_photographed_invoice_checks_gate_case_staging(desk, monkeypatch, total, can_stage):
    request, artifacts = desk
    photo = Path(__file__).resolve().parents[1] / "labs/week09/images/team/INV-015-LU-photo.png"
    image_data = photo.read_bytes()

    def recorded_model(_system, _user, *, image=None, json_mode=False):
        answer = "Staff should review the invoice. [DOC:commune-handbook#invoice-intake]"
        if image is not None:
            assert json_mode and image == image_data
            answer = json.dumps({"supplier": "Demo Office Supplies", "invoice_number": "INV-015-LU",
                                 "invoice_date": "2026-12-11", "subtotal": "120.00", "tax": "20.40",
                                 "total": total, "purchase_order": ""})
        return {"text": answer, "model": "stub", "prompt_tokens": 30, "completion_tokens": 8}

    monkeypatch.setattr(pipeline, "chat", recorded_model)
    boundary = b"validation-form"
    body = b"\r\n".join((
        b"--" + boundary, b'Content-Disposition: form-data; name="stage"', b"", b"yes",
        b"--" + boundary, b'Content-Disposition: form-data; name="invoice"; filename="invoice.png"',
        b"Content-Type: image/png", b"", image_data, b"--" + boundary + b"--", b"",
    ))
    status, page = request("/request", body=body,
                           headers={"Content-Type": "multipart/form-data; boundary=validation-form"})
    assert status == 200
    assert ("Review the proposed case" in page) is can_stage
    trace = Trace.model_validate_json((artifacts / "traces.jsonl").read_text(encoding="utf-8"))
    assert trace.notes["proposal_staged"] is can_stage
    if can_stage:
        with closing(sqlite3.connect(store.DB_PATH)) as db:
            assert db.execute("SELECT status FROM proposals").fetchall() == [("pending",)]
            assert db.execute("SELECT count(*) FROM cases").fetchone() == (0,)
    else:
        assert "Invoice extraction was rejected" in page
        assert not store.DB_PATH.exists()
        events = [GuardEvent.model_validate_json(line) for line in
                  (artifacts / "guard_events.jsonl").read_text(encoding="utf-8").splitlines()]
        assert any(event.rule == "invalid_invoice_before_action" and event.action == "block"
                   for event in events)
