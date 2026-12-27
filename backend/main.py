"""FastAPI backend for QueryGuard AI — Autonomous Data Incident Triage & SQL-to-ActionOps Agent."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.agent.runner import stream_investigation
from backend.agent.tools import run_diagnostic_sql
from backend.config import DB_PATH, detect_llm_provider, get_llm_model, has_live_llm
from backend.database import get_readonly_connection, get_readwrite_connection
from backend.seed import seed_database


def _ensure_database_seeded() -> None:
    """Create and seed queryguard.db if missing or missing required tables."""
    if not DB_PATH.exists():
        seed_database(DB_PATH)
        return
    try:
        conn = sqlite3.connect(str(DB_PATH))
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        conn.close()
        required = {"orders", "payments", "schema_changelog", "incidents"}
        if not required.issubset(tables):
            seed_database(DB_PATH)
    except sqlite3.Error:
        seed_database(DB_PATH)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_database_seeded()
    yield


app = FastAPI(
    title="QueryGuard AI API",
    version="1.0.0",
    description="Autonomous Data Incident Triage & SQL-to-ActionOps Agent (Cosmicraft Labs Hackathon 2026)",
    lifespan=lifespan,
)

# Explicit CORS origins for local Vite dev + optional FRONTEND_URL + any *.vercel.app preview/prod URL
_allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
_frontend_env = os.getenv("FRONTEND_URL", "").strip()
if _frontend_env:
    for origin in _frontend_env.split(","):
        cleaned = origin.strip().rstrip("/")
        if cleaned and cleaned not in _allowed_origins:
            _allowed_origins.append(cleaned)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=r"^https://.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def root_health() -> dict[str, str]:
    """Lightweight liveness check for Render / container orchestrators."""
    return {"status": "ok"}


class InvestigateRequest(BaseModel):
    mode: Literal["auto", "live", "replay"] = "auto"


class ResolveIncidentRequest(BaseModel):
    report: dict[str, Any]
    approver: str = "oncall-lead@cosmicraft.dev"
    notes: str = ""


class SqlProbeRequest(BaseModel):
    sql_query: str = Field(..., min_length=1, max_length=4000)


def _row_to_incident(row: Any) -> dict[str, Any]:
    ticket = None
    if row["ticket_json"]:
        try:
            ticket = json.loads(row["ticket_json"])
        except json.JSONDecodeError:
            ticket = None
    return {
        "incident_id": row["incident_id"],
        "title": row["title"],
        "severity": row["severity"],
        "category": row["category"],
        "metric_name": row["metric_name"],
        "metric_unit": row["metric_unit"],
        "baseline_value": row["baseline_value"],
        "current_value": row["current_value"],
        "delta_pct": row["delta_pct"],
        "anomaly_start": row["anomaly_start"],
        "anomaly_end": row["anomaly_end"],
        "status": row["status"],
        "summary": row["summary"],
        "resolved_at": row["resolved_at"],
        "ticket": ticket,
    }


def _build_timeseries(incident: dict[str, Any]) -> list[dict[str, Any]]:
    """Build crisp 30-day KPI time series directly from SQLite for Recharts rendering."""
    anomaly_day = incident["anomaly_start"][:10]
    category = incident["category"]
    conn = get_readonly_connection()
    try:
        if category == "revenue_drop":
            rows = conn.execute(
                """
                SELECT substr(created_at, 1, 10) AS day,
                       ROUND(SUM(CASE WHEN status = 'completed' THEN total_amount ELSE 0 END), 2) AS value,
                       COUNT(*) AS total_orders,
                       SUM(CASE WHEN gateway_fee IS NULL THEN 1 ELSE 0 END) AS null_fee_count
                FROM orders
                GROUP BY day
                ORDER BY day ASC
                """
            ).fetchall()
            return [
                {
                    "day": r["day"],
                    "label": r["day"][5:],
                    "value": float(r["value"]),
                    "baseline": float(incident["baseline_value"]),
                    "total_orders": int(r["total_orders"]),
                    "null_fee_count": int(r["null_fee_count"]),
                    "is_anomaly": r["day"] == anomaly_day,
                }
                for r in rows
            ]

        if category == "revenue_spike":
            pay_rows = conn.execute(
                """
                SELECT substr(created_at, 1, 10) AS day,
                       ROUND(SUM(CASE WHEN status = 'captured' THEN amount ELSE 0 END), 2) AS value,
                       COUNT(*) - COUNT(DISTINCT webhook_event_id) AS dup_webhooks
                FROM payments
                GROUP BY day
                ORDER BY day ASC
                """
            ).fetchall()
            ord_rows = conn.execute(
                """
                SELECT substr(created_at, 1, 10) AS day,
                       ROUND(SUM(CASE WHEN status = 'completed' THEN total_amount ELSE 0 END), 2) AS dedup_rev
                FROM orders
                GROUP BY day
                """
            ).fetchall()
            ord_map = {r["day"]: float(r["dedup_rev"]) for r in ord_rows}
            return [
                {
                    "day": r["day"],
                    "label": r["day"][5:],
                    "value": float(r["value"]),
                    "secondary_value": ord_map.get(r["day"], 0.0),
                    "baseline": float(incident["baseline_value"]),
                    "dup_webhooks": int(r["dup_webhooks"]),
                    "is_anomaly": r["day"] == anomaly_day,
                }
                for r in pay_rows
            ]

        # regional_drop: West vs other regions completion rate (%)
        west_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS day,
                   ROUND(100.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) / COUNT(*), 1) AS value,
                   COUNT(*) AS west_orders
            FROM orders
            WHERE region = 'West'
            GROUP BY day
            ORDER BY day ASC
            """
        ).fetchall()
        other_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS day,
                   ROUND(100.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) / COUNT(*), 1) AS other_rate
            FROM orders
            WHERE region != 'West'
            GROUP BY day
            """
        ).fetchall()
        other_map = {r["day"]: float(r["other_rate"]) for r in other_rows}
        return [
            {
                "day": r["day"],
                "label": r["day"][5:],
                "value": float(r["value"]),
                "secondary_value": other_map.get(r["day"], 95.0),
                "baseline": float(incident["baseline_value"]),
                "west_orders": int(r["west_orders"]),
                "is_anomaly": r["day"] == anomaly_day,
            }
            for r in west_rows
        ]
    finally:
        conn.close()


def _format_ticket_markdown(ticket: dict[str, Any]) -> str:
    rep = ticket["report"]
    ev_lines = "\n".join(f"- {item}" for item in rep.get("technical_evidence", []))
    act_lines = "\n".join(f"- [ ] {item}" for item in rep.get("action_items", []))
    return (
        f"# [{ticket['ticket_id']}] {rep.get('title', ticket['incident_id'])}\n\n"
        f"- **Incident ID:** `{ticket['incident_id']}`\n"
        f"- **Status:** `RESOLVED`\n"
        f"- **Severity:** `{rep.get('severity')}`\n"
        f"- **Confidence:** `{int(round(float(rep.get('confidence', 0)) * 100))}%`\n"
        f"- **Approved By:** `{ticket['approved_by']}`\n"
        f"- **Resolved At:** `{ticket['resolved_at']}`\n"
        f"- **Affected Scope:** {rep.get('affected_scope', 'N/A')}\n\n"
        f"## Root Cause Summary\n\n{rep.get('root_cause', '')}\n\n"
        f"## Technical Evidence\n\n{ev_lines}\n\n"
        f"## Remediation SQL Patch\n\n```sql\n{rep.get('sql_fix', '')}\n```\n\n"
        f"## Verification Query\n\n```sql\n{rep.get('verification_sql', '')}\n```\n\n"
        f"## Action Items\n\n{act_lines}\n"
    )


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    conn = get_readonly_connection()
    try:
        tables = {
            "orders": conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
            "payments": conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0],
            "schema_changelog": conn.execute("SELECT COUNT(*) FROM schema_changelog").fetchone()[0],
            "incidents": conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0],
        }
    finally:
        conn.close()
    provider = detect_llm_provider()
    return {
        "status": "ok",
        "db_engine": "SQLite",
        "db_path": str(DB_PATH.name),
        "safety_guard": "read-only",
        "tables": tables,
        "live_llm_available": has_live_llm(),
        "llm_provider": provider,
        "llm_model": get_llm_model(provider) if provider else None,
        "default_mode": "live" if has_live_llm() else "replay",
    }


@app.get("/api/incidents")
def list_incidents() -> dict[str, Any]:
    conn = get_readonly_connection()
    try:
        rows = conn.execute(
            """
            SELECT * FROM incidents
            ORDER BY CASE severity
                WHEN 'CRITICAL' THEN 1
                WHEN 'HIGH' THEN 2
                WHEN 'MEDIUM' THEN 3
                ELSE 4
            END, incident_id ASC
            """
        ).fetchall()
        return {"incidents": [_row_to_incident(r) for r in rows]}
    finally:
        conn.close()


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: str) -> dict[str, Any]:
    inc_id = incident_id.upper()
    conn = get_readonly_connection()
    try:
        row = conn.execute("SELECT * FROM incidents WHERE incident_id = ?", (inc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Incident {inc_id} not found.")
        incident = _row_to_incident(row)
        timeseries = _build_timeseries(incident)
        return {
            "incident": incident,
            "timeseries": timeseries,
        }
    finally:
        conn.close()


@app.post("/api/investigate/{incident_id}")
async def investigate_incident(incident_id: str, body: InvestigateRequest | None = None):
    inc_id = incident_id.upper()
    req_mode = body.mode if body else "auto"

    # Verify incident exists and update status to INVESTIGATING
    conn = get_readwrite_connection()
    try:
        row = conn.execute("SELECT status FROM incidents WHERE incident_id = ?", (inc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Incident {inc_id} not found.")
        if row["status"] != "RESOLVED":
            conn.execute(
                "UPDATE incidents SET status = 'INVESTIGATING' WHERE incident_id = ?",
                (inc_id,),
            )
            conn.commit()
    finally:
        conn.close()

    async def event_generator():
        try:
            async for ev in stream_investigation(inc_id, mode=req_mode):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_payload = {
                "type": "error",
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "message": f"Investigation stream error: {exc}",
            }
            yield f"data: {json.dumps(err_payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/incidents/{incident_id}/resolve")
def resolve_incident(incident_id: str, body: ResolveIncidentRequest) -> dict[str, Any]:
    inc_id = incident_id.upper()
    resolved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ticket_id = f"QG-{inc_id}-TICKET"

    ticket = {
        "ticket_id": ticket_id,
        "incident_id": inc_id,
        "status": "RESOLVED",
        "approved_by": body.approver,
        "notes": body.notes,
        "resolved_at": resolved_at,
        "report": body.report,
    }
    markdown = _format_ticket_markdown(ticket)
    ticket["markdown"] = markdown

    conn = get_readwrite_connection()
    try:
        row = conn.execute("SELECT incident_id FROM incidents WHERE incident_id = ?", (inc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Incident {inc_id} not found.")
        conn.execute(
            """
            UPDATE incidents
            SET status = 'RESOLVED', resolved_at = ?, ticket_json = ?
            WHERE incident_id = ?
            """,
            (resolved_at, json.dumps(ticket), inc_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {"status": "RESOLVED", "ticket": ticket, "markdown": markdown}


@app.post("/api/incidents/{incident_id}/reset")
def reset_incident(incident_id: str) -> dict[str, Any]:
    inc_id = incident_id.upper()
    conn = get_readwrite_connection()
    try:
        cur = conn.execute(
            "UPDATE incidents SET status = 'OPEN', resolved_at = NULL, ticket_json = NULL WHERE incident_id = ?",
            (inc_id,),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Incident {inc_id} not found.")
        conn.commit()
    finally:
        conn.close()
    return {"incident_id": inc_id, "status": "OPEN"}


@app.post("/api/sql/execute")
def execute_readonly_sql(body: SqlProbeRequest) -> dict[str, Any]:
    """Read-only SQL Guard probe endpoint (useful for testing blocked mutations live)."""
    res = run_diagnostic_sql(body.sql_query)
    return res.model_dump()
