from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from .config import settings

_LOCK = threading.Lock()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.DATABASE_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with _LOCK:
        conn = get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS claims (
                    claim_id TEXT PRIMARY KEY,
                    policy_number TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress INTEGER NOT NULL DEFAULT 0,
                    stage TEXT NOT NULL DEFAULT 'queued',
                    network INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL DEFAULT 'upload',
                    files_json TEXT NOT NULL DEFAULT '[]',
                    pages_json TEXT,
                    policy_json TEXT,
                    result_json TEXT,
                    final_decision TEXT,
                    final_payable_amount REAL,
                    override_reason TEXT,
                    reviewed_by TEXT,
                    reviewed_at TEXT,
                    soap_reference_number TEXT,
                    soap_status TEXT,
                    soap_request_id TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    cost_inr_estimate REAL NOT NULL DEFAULT 0,
                    tokens_in INTEGER NOT NULL DEFAULT 0,
                    tokens_out INTEGER NOT NULL DEFAULT 0,
                    processing_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bill_fingerprints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    page_index INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT,
                    dhash TEXT,
                    bill_number TEXT,
                    hospital_name TEXT,
                    bill_date TEXT,
                    declared_total REAL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_bill_fp_sha ON bill_fingerprints(sha256);
                CREATE INDEX IF NOT EXISTS idx_bill_fp_bill_no ON bill_fingerprints(bill_number);
                CREATE INDEX IF NOT EXISTS idx_bill_fp_claim ON bill_fingerprints(claim_id);

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id TEXT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_audit_claim ON audit_logs(claim_id);

                CREATE TABLE IF NOT EXISTS soap_submissions (
                    request_id TEXT PRIMARY KEY,
                    claim_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    payable_amount REAL NOT NULL,
                    remarks TEXT,
                    reference_number TEXT,
                    status TEXT,
                    response_json TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


def log_audit(claim_id: Optional[str], actor: str, action: str, details: dict[str, Any]) -> None:
    with _LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO audit_logs (claim_id, actor, action, details_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (claim_id, actor, action, json.dumps(details, default=str), utc_now()),
            )
            conn.commit()
        finally:
            conn.close()


def upsert_claim(
    claim_id: str,
    policy_number: str,
    files: list[str],
    network: bool = True,
    source: str = "upload",
    status: str = "queued",
) -> None:
    now = utc_now()
    with _LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO claims (claim_id, policy_number, status, progress, stage, network, source, files_json, created_at, updated_at)
                VALUES (?, ?, ?, 0, 'queued', ?, ?, ?, ?, ?)
                ON CONFLICT(claim_id) DO UPDATE SET
                    policy_number = excluded.policy_number,
                    status = excluded.status,
                    progress = 0,
                    stage = 'queued',
                    network = excluded.network,
                    source = excluded.source,
                    files_json = excluded.files_json,
                    error = NULL,
                    updated_at = excluded.updated_at
                """,
                (claim_id, policy_number, status, int(network), source, json.dumps(files), now, now),
            )
            conn.commit()
        finally:
            conn.close()


def update_claim(claim_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utc_now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values()) + [claim_id]
    with _LOCK:
        conn = get_conn()
        try:
            conn.execute(f"UPDATE claims SET {cols} WHERE claim_id = ?", vals)
            conn.commit()
        finally:
            conn.close()


def get_claim(claim_id: str) -> Optional[dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
        return _row_to_claim(row) if row else None
    finally:
        conn.close()


def list_claims(limit: int = 200) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM claims ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_row_to_claim(r) for r in rows]
    finally:
        conn.close()


def list_unfinished_claims() -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM claims WHERE status IN ('queued', 'processing') ORDER BY created_at ASC"
        ).fetchall()
        return [_row_to_claim(r) for r in rows]
    finally:
        conn.close()


def replace_bill_fingerprints(claim_id: str, fps: list[dict[str, Any]]) -> None:
    now = utc_now()
    with _LOCK:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM bill_fingerprints WHERE claim_id = ?", (claim_id,))
            for fp in fps:
                conn.execute(
                    """
                    INSERT INTO bill_fingerprints
                    (claim_id, file_name, page_index, sha256, dhash, bill_number, hospital_name, bill_date, declared_total, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        claim_id,
                        fp.get("file_name", ""),
                        int(fp.get("page_index", 0)),
                        fp.get("sha256"),
                        fp.get("dhash"),
                        fp.get("bill_number"),
                        fp.get("hospital_name"),
                        fp.get("bill_date"),
                        fp.get("declared_total"),
                        now,
                    ),
                )
            conn.commit()
        finally:
            conn.close()


def find_other_bill_fingerprints(claim_id: str) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM bill_fingerprints WHERE claim_id != ?", (claim_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_soap_submission(request_id: str) -> Optional[dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM soap_submissions WHERE request_id = ?", (request_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["response"] = json.loads(d.pop("response_json") or "{}")
        return d
    finally:
        conn.close()


def save_soap_submission(
    request_id: str,
    claim_id: str,
    decision: str,
    payable_amount: float,
    remarks: str,
    reference_number: str,
    status: str,
    response: dict[str, Any],
) -> None:
    with _LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO soap_submissions
                (request_id, claim_id, decision, payable_amount, remarks, reference_number, status, response_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_id,
                    claim_id,
                    decision,
                    float(payable_amount),
                    remarks,
                    reference_number,
                    status,
                    json.dumps(response, default=str),
                    utc_now(),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def list_audit_logs(claim_id: Optional[str] = None, limit: int = 300) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        if claim_id:
            rows = conn.execute(
                "SELECT * FROM audit_logs WHERE claim_id = ? ORDER BY id DESC LIMIT ?",
                (claim_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["details"] = json.loads(d.pop("details_json") or "{}")
            out.append(d)
        return out
    finally:
        conn.close()


def _row_to_claim(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["files"] = json.loads(d.pop("files_json") or "[]")
    d["pages"] = json.loads(d.pop("pages_json")) if d.get("pages_json") else []
    d.pop("pages_json", None)
    d["policy"] = json.loads(d.pop("policy_json")) if d.get("policy_json") else None
    d.pop("policy_json", None)
    d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
    d.pop("result_json", None)
    d["network"] = bool(d.get("network", 1))
    return d
