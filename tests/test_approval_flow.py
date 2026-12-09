import json
import re
import sqlite3
from contextlib import closing
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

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

        def request(path, fields=None):
            data = None if fields is None else urlencode(fields).encode()
            try:
                response = urlopen(origin + path, data=data, timeout=5)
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
    assert status == 200 and "Proposal staged" in page
    assert "60 input · 16 output" in page
    proposal = re.search(r'name="proposal_id" value="([^"]+)"', page)[1]
    with closing(sqlite3.connect(store.DB_PATH)) as db:
        assert db.execute("SELECT status FROM proposals").fetchall() == [("pending",)]
        assert db.execute("SELECT count(*) FROM cases").fetchone() == (0,)
    assert request(f"/case/{proposal}")[0] == 404

    status, page = request("/approve", {"proposal_id": proposal})
    assert status == 200 and "APPROVED CASE" in page
    assert f"Source sections: {source}</p>" in page
    case_url = re.search(r'href="(/case/[^"]+)"', page)[1]
    assert case_url in request("/approve", {"proposal_id": proposal})[1]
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
