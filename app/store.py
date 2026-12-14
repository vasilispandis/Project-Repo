"""Tiny SQLite case store with random handles and idempotent approval."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import secrets
import sqlite3

from .config import DB_PATH


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize() -> None:
    with closing(_connect()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS proposals (
            proposal_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            route TEXT NOT NULL,
            source_ids TEXT NOT NULL,
            status TEXT NOT NULL,
            request_summary TEXT NOT NULL DEFAULT '',
            suggested_answer TEXT NOT NULL DEFAULT ''
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS cases (
            case_id TEXT PRIMARY KEY,
            proposal_id TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            route TEXT NOT NULL,
            source_ids TEXT NOT NULL,
            status TEXT NOT NULL,
            request_summary TEXT NOT NULL DEFAULT '',
            suggested_answer TEXT NOT NULL DEFAULT ''
        )""")
        # Add the human-readable case fields to databases created by earlier app versions.
        for table in ("proposals", "cases"):
            columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            if "request_summary" not in columns:
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN request_summary TEXT NOT NULL DEFAULT ''"
                )
            if "suggested_answer" not in columns:
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN suggested_answer TEXT NOT NULL DEFAULT ''"
                )


def propose_case(route: str, source_ids: list[str], *, request_summary: str = "",
                 suggested_answer: str = "") -> str:
    initialize()
    proposal_id = secrets.token_urlsafe(18)
    created_at = datetime.now(timezone.utc).isoformat()
    # Keep one link per handbook section, in first-cited order.
    unique_source_ids = list(dict.fromkeys(source_ids))
    with closing(_connect()) as db, db:
        db.execute(
            "INSERT INTO proposals(proposal_id, created_at, route, source_ids, status, "
            "request_summary, suggested_answer) VALUES(?,?,?,?,?,?,?)",
            (proposal_id, created_at, route, json.dumps(unique_source_ids), "pending",
             request_summary.strip(), suggested_answer.strip()),
        )
    return proposal_id


def _case_record(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["source_ids"] = json.loads(result["source_ids"])
    return result


def approve_proposal(proposal_id: str) -> dict | None:
    """Approving twice returns the same case instead of duplicating the action."""
    initialize()
    with closing(_connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT * FROM cases WHERE proposal_id=?", (proposal_id,)).fetchone()
        if existing:
            db.commit()
            return _case_record(existing)
        proposal = db.execute("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
        if not proposal or proposal["status"] != "pending":
            db.rollback()
            return None
        case_id = secrets.token_urlsafe(18)
        created_at = datetime.now(timezone.utc).isoformat()
        db.execute(
            "INSERT INTO cases(case_id, proposal_id, created_at, route, source_ids, status, "
            "request_summary, suggested_answer) VALUES(?,?,?,?,?,?,?,?)",
            (case_id, proposal_id, created_at, proposal["route"], proposal["source_ids"],
             "approved", proposal["request_summary"], proposal["suggested_answer"]),
        )
        db.execute("UPDATE proposals SET status='approved' WHERE proposal_id=?", (proposal_id,))
        result = db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
        db.commit()
        return _case_record(result) if result else None


def get_case(case_id: str) -> dict | None:
    initialize()
    with closing(_connect()) as db, db:
        row = db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
    if not row:
        return None
    return _case_record(row)
