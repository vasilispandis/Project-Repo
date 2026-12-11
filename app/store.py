"""Tiny SQLite case store with random handles and idempotent approval."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import secrets
import sqlite3
from typing import Iterator

from .config import DB_PATH


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def _session() -> Iterator[sqlite3.Connection]:
    """Commit successful work and always release the SQLite file handle."""
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize() -> None:
    with _session() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS proposals (
            proposal_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            route TEXT NOT NULL,
            source_ids TEXT NOT NULL,
            status TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS cases (
            case_id TEXT PRIMARY KEY,
            proposal_id TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            route TEXT NOT NULL,
            source_ids TEXT NOT NULL,
            status TEXT NOT NULL
        )""")


def propose_case(route: str, source_ids: list[str]) -> str:
    initialize()
    proposal_id = secrets.token_urlsafe(18)
    created_at = datetime.now(timezone.utc).isoformat()
    # Model citations can repeat the same source; case memory should retain
    # each linked handbook section once, in first-cited order.
    unique_source_ids = list(dict.fromkeys(source_ids))
    with _session() as db:
        db.execute(
            "INSERT INTO proposals(proposal_id, created_at, route, source_ids, status) VALUES(?,?,?,?,?)",
            (proposal_id, created_at, route, json.dumps(unique_source_ids), "pending"),
        )
    return proposal_id


def approve_proposal(proposal_id: str) -> dict | None:
    """Approving twice returns the same case instead of duplicating the action."""
    initialize()
    with _session() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT * FROM cases WHERE proposal_id=?", (proposal_id,)).fetchone()
        if existing:
            return dict(existing)
        proposal = db.execute("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
        if not proposal or proposal["status"] != "pending":
            return None
        case_id = secrets.token_urlsafe(18)
        created_at = datetime.now(timezone.utc).isoformat()
        db.execute(
            "INSERT INTO cases(case_id, proposal_id, created_at, route, source_ids, status) VALUES(?,?,?,?,?,?)",
            (case_id, proposal_id, created_at, proposal["route"], proposal["source_ids"], "approved"),
        )
        db.execute("UPDATE proposals SET status='approved' WHERE proposal_id=?", (proposal_id,))
        result = db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
        return dict(result) if result else None


def get_case(case_id: str) -> dict | None:
    initialize()
    with _session() as db:
        row = db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["source_ids"] = json.loads(result["source_ids"])
    return result
