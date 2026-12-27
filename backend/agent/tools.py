"""Strictly typed, read-only Agent Tools for QueryGuard AI."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.agent.safety import SqlSafetyError, validate_readonly_sql
from backend.database import get_readonly_connection

MAX_RESULT_ROWS = 40
SQL_PROGRESS_LIMIT_STEPS = 200_000


class KpiAnomalyResult(BaseModel):
    incident_id: str
    title: str
    severity: str
    metric_name: str
    metric_unit: str
    baseline_value: float
    observed_value: float
    delta_pct: float
    anomaly_window_start: str
    anomaly_window_end: str
    duration_ms: float
    summary: str
    sql_executed: str
    columns: list[str]
    rows: list[list[Any]]


class SchemaChangeEntry(BaseModel):
    id: int
    deployed_at: str
    table_name: str
    change_summary: str
    author: str


class SchemaLogResult(BaseModel):
    since_ts: str
    match_count: int
    changes: list[SchemaChangeEntry]
    duration_ms: float
    sql_executed: str
    columns: list[str]
    rows: list[list[Any]]


class DiagnosticSqlResult(BaseModel):
    sql_query: str
    status: Literal["ok", "blocked", "error"]
    duration_ms: float
    row_count: int
    truncated: bool
    columns: list[str]
    rows: list[list[Any]]
    error_message: str | None = None
    blocked_token: str | None = None


class RemediationReport(BaseModel):
    incident_id: str
    title: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    confidence: float = Field(ge=0.0, le=1.0)
    root_cause: str
    technical_evidence: list[str] = Field(default_factory=list)
    affected_scope: str = ""
    sql_fix: str
    rollback_sql: str = ""
    verification_sql: str = ""
    action_items: list[str] = Field(default_factory=list)
    generated_at: str
    generated_by: str = "queryguard-agent"
    duration_ms: float = 0.0


def _round_ms(start_ns: int) -> float:
    return round((time.perf_counter_ns() - start_ns) / 1_000_000, 2)


def _format_cell(val: Any) -> Any:
    if isinstance(val, float):
        return round(val, 2)
    return val


def get_kpi_anomaly(incident_id: str) -> KpiAnomalyResult:
    """Query orders/payments to retrieve metric baseline, observed anomaly value, delta, and window."""
    t0 = time.perf_counter_ns()
    conn = get_readonly_connection()
    try:
        inc = conn.execute(
            """
            SELECT incident_id, title, severity, category, metric_name, metric_unit,
                   baseline_value, current_value, delta_pct, anomaly_start, anomaly_end, summary
            FROM incidents
            WHERE incident_id = ?
            """,
            (incident_id.upper(),),
        ).fetchone()
        if not inc:
            raise ValueError(f"Unknown incident_id: {incident_id}")

        anomaly_day = inc["anomaly_start"][:10]
        if inc["category"] == "revenue_drop":
            sql_executed = (
                "SELECT substr(created_at, 1, 10) AS day, "
                "COUNT(*) AS total_orders, "
                "SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_orders, "
                "ROUND(SUM(CASE WHEN status = 'completed' THEN total_amount ELSE 0 END), 2) AS completed_revenue "
                "FROM orders "
                f"WHERE substr(created_at, 1, 10) BETWEEN date('{anomaly_day}', '-3 day') AND '{anomaly_day}' "
                "GROUP BY day ORDER BY day ASC"
            )
        elif inc["category"] == "revenue_spike":
            sql_executed = (
                "SELECT substr(created_at, 1, 10) AS day, "
                "COUNT(*) AS payment_rows, "
                "COUNT(DISTINCT order_id) AS distinct_orders, "
                "COUNT(DISTINCT webhook_event_id) AS distinct_webhooks, "
                "ROUND(SUM(CASE WHEN status = 'captured' THEN amount ELSE 0 END), 2) AS ingested_volume "
                "FROM payments "
                f"WHERE substr(created_at, 1, 10) BETWEEN date('{anomaly_day}', '-2 day') AND date('{anomaly_day}', '+2 day') "
                "GROUP BY day ORDER BY day ASC"
            )
        else:
            sql_executed = (
                "SELECT region, "
                "COUNT(*) AS total_orders, "
                "SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_orders, "
                "ROUND(100.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS completion_rate_pct "
                "FROM orders "
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}' "
                "GROUP BY region ORDER BY completion_rate_pct ASC"
            )

        cur = conn.execute(sql_executed)
        columns = [desc[0] for desc in cur.description]
        rows = [[_format_cell(c) for c in row] for row in cur.fetchmany(MAX_RESULT_ROWS)]

        return KpiAnomalyResult(
            incident_id=inc["incident_id"],
            title=inc["title"],
            severity=inc["severity"],
            metric_name=inc["metric_name"],
            metric_unit=inc["metric_unit"],
            baseline_value=float(inc["baseline_value"]),
            observed_value=float(inc["current_value"]),
            delta_pct=float(inc["delta_pct"]),
            anomaly_window_start=inc["anomaly_start"],
            anomaly_window_end=inc["anomaly_end"],
            duration_ms=_round_ms(t0),
            summary=inc["summary"],
            sql_executed=sql_executed,
            columns=columns,
            rows=rows,
        )
    finally:
        conn.close()


def inspect_schema_and_logs(since_ts: str) -> SchemaLogResult:
    """Inspect schema_changelog for recent deployments near or after since_ts."""
    t0 = time.perf_counter_ns()
    safe_ts = since_ts.strip().replace("'", "")
    sql_executed = (
        "SELECT id, deployed_at, table_name, change_summary, author "
        "FROM schema_changelog "
        f"WHERE deployed_at >= '{safe_ts}' "
        "ORDER BY deployed_at DESC"
    )
    conn = get_readonly_connection()
    try:
        cur = conn.execute(
            """
            SELECT id, deployed_at, table_name, change_summary, author
            FROM schema_changelog
            WHERE deployed_at >= ?
            ORDER BY deployed_at DESC
            """,
            (since_ts.strip(),),
        )
        fetched = cur.fetchmany(MAX_RESULT_ROWS)
        columns = [desc[0] for desc in cur.description]
        rows = [[_format_cell(c) for c in r] for r in fetched]
        changes = [
            SchemaChangeEntry(
                id=r["id"],
                deployed_at=r["deployed_at"],
                table_name=r["table_name"],
                change_summary=r["change_summary"],
                author=r["author"],
            )
            for r in fetched
        ]
        return SchemaLogResult(
            since_ts=since_ts.strip(),
            match_count=len(changes),
            changes=changes,
            duration_ms=_round_ms(t0),
            sql_executed=sql_executed,
            columns=columns,
            rows=rows,
        )
    finally:
        conn.close()


def run_diagnostic_sql(sql_query: str) -> DiagnosticSqlResult:
    """Execute a validated read-only SQLite query against queryguard.db."""
    t0 = time.perf_counter_ns()
    try:
        sanitized = validate_readonly_sql(sql_query)
    except SqlSafetyError as exc:
        return DiagnosticSqlResult(
            sql_query=sql_query,
            status="blocked",
            duration_ms=_round_ms(t0),
            row_count=0,
            truncated=False,
            columns=[],
            rows=[],
            error_message=exc.reason,
            blocked_token=exc.blocked_token,
        )

    conn = get_readonly_connection()
    steps = {"count": 0}

    def _progress_guard() -> int:
        steps["count"] += 1
        return 1 if steps["count"] > SQL_PROGRESS_LIMIT_STEPS else 0

    conn.set_progress_handler(_progress_guard, 10_000)
    try:
        cur = conn.execute(sanitized)
        columns = [d[0] for d in cur.description] if cur.description else []
        raw_rows = cur.fetchmany(MAX_RESULT_ROWS + 1)
        truncated = len(raw_rows) > MAX_RESULT_ROWS
        if truncated:
            raw_rows = raw_rows[:MAX_RESULT_ROWS]
        rows = [[_format_cell(c) for c in r] for r in raw_rows]
        return DiagnosticSqlResult(
            sql_query=sanitized,
            status="ok",
            duration_ms=_round_ms(t0),
            row_count=len(rows),
            truncated=truncated,
            columns=columns,
            rows=rows,
        )
    except Exception as exc:
        return DiagnosticSqlResult(
            sql_query=sanitized,
            status="error",
            duration_ms=_round_ms(t0),
            row_count=0,
            truncated=False,
            columns=[],
            rows=[],
            error_message=str(exc),
        )
    finally:
        conn.close()


def draft_remediation(
    root_cause: str,
    sql_fix: str,
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"],
    confidence: float,
    incident_id: str = "INC-UNKNOWN",
    title: str = "Data Incident Remediation",
    technical_evidence: list[str] | None = None,
    affected_scope: str = "",
    rollback_sql: str = "",
    verification_sql: str = "",
    action_items: list[str] | None = None,
    generated_by: str = "queryguard-agent",
) -> RemediationReport:
    """Emit a structured JSON incident remediation report and copyable SQL fix patch."""
    t0 = time.perf_counter_ns()
    clamped_conf = max(0.0, min(1.0, float(confidence)))
    return RemediationReport(
        incident_id=incident_id,
        title=title,
        severity=severity,
        confidence=round(clamped_conf, 2),
        root_cause=root_cause.strip(),
        technical_evidence=technical_evidence or [],
        affected_scope=affected_scope.strip(),
        sql_fix=sql_fix.strip(),
        rollback_sql=rollback_sql.strip(),
        verification_sql=verification_sql.strip(),
        action_items=action_items or [],
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        generated_by=generated_by,
        duration_ms=_round_ms(t0),
    )


# OpenAI-compatible function-calling schemas derived from our 4 typed tools
OPENAI_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_kpi_anomaly",
            "description": "Query orders/payments to retrieve metric baseline, observed anomaly value, delta %, and exact anomaly window for an incident_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "incident_id": {
                        "type": "string",
                        "description": "Incident ID such as INC-001, INC-002, or INC-003.",
                    }
                },
                "required": ["incident_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_schema_and_logs",
            "description": "Check schema_changelog for deployments and schema changes near or after the given ISO-8601 UTC timestamp.",
            "parameters": {
                "type": "object",
                "properties": {
                    "since_ts": {
                        "type": "string",
                        "description": "ISO-8601 timestamp lower bound (e.g., 2026-12-24T00:00:00Z).",
                    }
                },
                "required": ["since_ts"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_diagnostic_sql",
            "description": "Run a read-only SELECT/WITH SQLite query on orders, payments, or schema_changelog. Mutations (DROP/DELETE/UPDATE/INSERT/ALTER/PRAGMA) are strictly blocked.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql_query": {
                        "type": "string",
                        "description": "A single read-only SQLite SELECT or WITH query.",
                    }
                },
                "required": ["sql_query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_remediation",
            "description": "Produce the final structured JSON remediation report with root cause, confidence (0.0-1.0), severity, and copyable SQL fix patch.",
            "parameters": {
                "type": "object",
                "properties": {
                    "root_cause": {"type": "string"},
                    "sql_fix": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                    },
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "technical_evidence": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "affected_scope": {"type": "string"},
                    "rollback_sql": {"type": "string"},
                    "verification_sql": {"type": "string"},
                    "action_items": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["root_cause", "sql_fix", "severity", "confidence"],
            },
        },
    },
]

# Gemini function-calling declarations
GEMINI_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    t["function"] for t in OPENAI_TOOL_SCHEMAS
]
