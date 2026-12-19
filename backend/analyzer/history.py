"""Saved audits in SQLite — only when the user opts in (save=true)."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get(
    "ANALYZER_DB",
    Path(__file__).resolve().parents[2] / "data" / "history.db"))


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS audits(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT, kind TEXT, label TEXT, summary TEXT, payload TEXT)""")
    return conn


def save_audit(kind: str, label: str, payload: dict) -> int:
    summary = ""
    if kind == "public_audit":
        s = payload.get("analysis", {}).get("scores", {})
        summary = f"score {s.get('overall')}/100 grade {s.get('grade')}"
    elif kind == "csv_audit":
        m = payload.get("metrics", {})
        summary = f"{m.get('video_rows')} videos, CTR {m.get('weighted_ctr_percent')}%"
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO audits(created_at,kind,label,summary,payload) VALUES(?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), kind, label, summary,
             json.dumps(payload, ensure_ascii=False, default=str)))
        return int(cur.lastrowid)


def list_audits(limit: int = 50) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id,created_at,kind,label,summary FROM audits "
            "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"id": r[0], "created_at": r[1], "kind": r[2],
             "label": r[3], "summary": r[4]} for r in rows]


def get_audit(audit_id: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT payload FROM audits WHERE id=?",
                           (audit_id,)).fetchone()
    return json.loads(row[0]) if row else None
