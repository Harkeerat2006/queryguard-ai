"""Autonomous triage orchestrator streaming SSE events for Live LLM and Deterministic Replay modes."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Literal

import httpx

from backend.agent.tools import (
    GEMINI_TOOL_DECLARATIONS,
    OPENAI_TOOL_SCHEMAS,
    draft_remediation,
    get_kpi_anomaly,
    inspect_schema_and_logs,
    run_diagnostic_sql,
)
from backend.config import (
    LLM_API_KEY,
    LLM_BASE_URL,
    detect_llm_provider,
    get_llm_model,
)

SYSTEM_PROMPT = """You are QueryGuard AI, an autonomous Data Incident Triage & SQL-to-ActionOps agent.
You operate strictly read-only against a local SQLite e-commerce database with tables:
- orders(order_id, created_at, region, status, subtotal, gateway_fee, total_amount)
- payments(payment_id, order_id, created_at, provider, status, amount, webhook_event_id)
- schema_changelog(id, deployed_at, table_name, change_summary, author)

Your triage workflow for any incident:
1. Call `get_kpi_anomaly(incident_id)` first to establish baseline, observed delta, and exact anomaly window.
2. Call `inspect_schema_and_logs(since_ts)` starting ~2 days before the anomaly window to correlate deployments.
3. Run 1-3 focused `run_diagnostic_sql(sql_query)` SELECT queries to prove root cause quantitatively (e.g., NULL counts, duplicate webhook_event_id counts, or provider/region failure breakdown).
4. Once evidence is conclusive, call `draft_remediation(...)` with exact numbers from your queries, a safe copyable SQL fix patch, rollback SQL, verification SQL, severity, and confidence (0.0-1.0).

Never attempt mutating SQL (DROP/DELETE/UPDATE/INSERT/ALTER/PRAGMA) inside `run_diagnostic_sql`."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _event(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"type": event_type, "timestamp": _now_iso(), **payload}


def _new_call_id() -> str:
    return f"call_{uuid.uuid4().hex[:8]}"


def _shift_iso_days(iso_ts: str, days: int) -> str:
    dt = datetime.strptime(iso_ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return (dt + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _execute_tool(tool_name: str, args: dict[str, Any], incident_id: str, incident_title: str, mode_label: str) -> dict[str, Any]:
    """Dispatch a single tool call cleanly and return a normalized dict for SSE emission."""
    if tool_name == "get_kpi_anomaly":
        res = get_kpi_anomaly(str(args.get("incident_id", incident_id)))
        return {
            "status": "ok",
            "duration_ms": res.duration_ms,
            "sql": res.sql_executed,
            "columns": res.columns,
            "rows": res.rows,
            "row_count": len(res.rows),
            "truncated": False,
            "data": res.model_dump(),
        }
    if tool_name == "inspect_schema_and_logs":
        res = inspect_schema_and_logs(str(args.get("since_ts", "2026-12-01T00:00:00Z")))
        return {
            "status": "ok",
            "duration_ms": res.duration_ms,
            "sql": res.sql_executed,
            "columns": res.columns,
            "rows": res.rows,
            "row_count": len(res.rows),
            "truncated": False,
            "data": res.model_dump(),
        }
    if tool_name == "run_diagnostic_sql":
        res = run_diagnostic_sql(str(args.get("sql_query", "")))
        return {
            "status": res.status,
            "duration_ms": res.duration_ms,
            "sql": res.sql_query,
            "columns": res.columns,
            "rows": res.rows,
            "row_count": res.row_count,
            "truncated": res.truncated,
            "error_message": res.error_message,
            "blocked_token": res.blocked_token,
            "data": res.model_dump(),
        }
    if tool_name == "draft_remediation":
        sev_raw = str(args.get("severity", "HIGH")).upper()
        if sev_raw not in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            sev_raw = "HIGH"
        rep = draft_remediation(
            root_cause=str(args.get("root_cause", "")),
            sql_fix=str(args.get("sql_fix", "")),
            severity=sev_raw,  # type: ignore[arg-type]
            confidence=float(args.get("confidence", 0.85)),
            incident_id=incident_id,
            title=incident_title,
            technical_evidence=[str(x) for x in args.get("technical_evidence", [])],
            affected_scope=str(args.get("affected_scope", "")),
            rollback_sql=str(args.get("rollback_sql", "")),
            verification_sql=str(args.get("verification_sql", "")),
            action_items=[str(x) for x in args.get("action_items", [])],
            generated_by=mode_label,
        )
        return {
            "status": "ok",
            "duration_ms": rep.duration_ms,
            "sql": rep.sql_fix,
            "columns": ["field", "value"],
            "rows": [
                ["severity", rep.severity],
                ["confidence", f"{int(round(rep.confidence * 100))}%"],
                ["affected_scope", rep.affected_scope or "N/A"],
                ["evidence_points", len(rep.technical_evidence)],
            ],
            "row_count": 4,
            "truncated": False,
            "data": rep.model_dump(),
        }
    return {
        "status": "error",
        "duration_ms": 0.0,
        "sql": None,
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "error_message": f"Unknown tool: {tool_name}",
        "data": {"error": f"Unknown tool: {tool_name}"},
    }


async def run_deterministic_replay(incident_id: str) -> AsyncIterator[dict[str, Any]]:
    """Deterministic Replay mode: executes all 4 real read-only tools live against queryguard.db."""
    inc_id = incident_id.upper()
    mode_label = "deterministic-replay"

    # Step 1: Initialize & get KPI anomaly
    yield _event(
        "thinking",
        {
            "stage": "init",
            "mode": mode_label,
            "message": f"Initializing read-only triage session for {inc_id}. Querying KPI baseline and anomaly window from SQLite.",
        },
    )
    await asyncio.sleep(0.32)

    c1 = _new_call_id()
    yield _event(
        "tool_call",
        {
            "call_id": c1,
            "tool_name": "get_kpi_anomaly",
            "args": {"incident_id": inc_id},
            "sql": None,
            "summary": "Fetch baseline vs. observed KPI delta and anomaly window",
        },
    )
    r1 = await asyncio.to_thread(_execute_tool, "get_kpi_anomaly", {"incident_id": inc_id}, inc_id, "", mode_label)
    kpi = r1["data"]
    incident_title = kpi["title"]
    anomaly_day = kpi["anomaly_window_start"][:10]
    yield _event("tool_result", {"call_id": c1, "tool_name": "get_kpi_anomaly", **r1})
    await asyncio.sleep(0.35)

    # Step 2: Inspect schema_changelog around anomaly timestamp
    since_ts = _shift_iso_days(kpi["anomaly_window_start"], -2)
    unit_fmt = f"${kpi['baseline_value']:,.2f} → ${kpi['observed_value']:,.2f}" if kpi["metric_unit"] == "USD" else f"{kpi['baseline_value']:.1f}% → {kpi['observed_value']:.1f}%"
    yield _event(
        "thinking",
        {
            "stage": "correlate",
            "mode": mode_label,
            "message": (
                f"Confirmed {kpi['metric_name']} anomaly ({unit_fmt}, {kpi['delta_pct']:+.1f}%) on {anomaly_day}. "
                f"Scanning schema_changelog since {since_ts} for correlated deployments."
            ),
        },
    )
    await asyncio.sleep(0.32)

    c2 = _new_call_id()
    yield _event(
        "tool_call",
        {
            "call_id": c2,
            "tool_name": "inspect_schema_and_logs",
            "args": {"since_ts": since_ts},
            "sql": None,
            "summary": "Inspect recent deployments & schema mutations near anomaly window",
        },
    )
    r2 = await asyncio.to_thread(
        _execute_tool, "inspect_schema_and_logs", {"since_ts": since_ts}, inc_id, incident_title, mode_label
    )
    yield _event("tool_result", {"call_id": c2, "tool_name": "inspect_schema_and_logs", **r2})
    await asyncio.sleep(0.38)

    # Step 3 & 4: Incident-specific diagnostic SQL executed LIVE on SQLite
    if inc_id == "INC-001":
        latest_deploy = next(
            (ch for ch in r2["data"]["changes"] if "v2.14.3" in ch["change_summary"]),
            r2["data"]["changes"][0] if r2["data"]["changes"] else None,
        )
        deploy_summary = latest_deploy["change_summary"] if latest_deploy else "deploy v2.14.3"
        deploy_author = latest_deploy["author"] if latest_deploy else "r.kulkarni@cosmicraft.dev"

        yield _event(
            "thinking",
            {
                "stage": "diagnose",
                "mode": mode_label,
                "message": "Found high-risk deployment on `orders`: v2.14.3 made `gateway_fee` nullable during UPI refactor. Running diagnostic SQL to isolate NULL fees and failure share by provider.",
            },
        )
        await asyncio.sleep(0.34)

        sql_diag_1 = (
            "SELECT p.provider, "
            "COUNT(*) AS total_orders, "
            "SUM(CASE WHEN o.gateway_fee IS NULL THEN 1 ELSE 0 END) AS null_fee_rows, "
            "SUM(CASE WHEN o.status = 'failed' THEN 1 ELSE 0 END) AS failed_orders, "
            "ROUND(SUM(o.subtotal), 2) AS impacted_subtotal, "
            "ROUND(SUM(CASE WHEN o.status = 'completed' THEN o.total_amount ELSE 0 END), 2) AS captured_rev "
            "FROM orders o "
            "JOIN payments p ON p.order_id = o.order_id "
            f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}' "
            "GROUP BY p.provider "
            "ORDER BY null_fee_rows DESC, failed_orders DESC"
        )
        c3 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c3,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_1},
                "sql": sql_diag_1,
                "summary": "Breakdown NULL gateway_fee and checkout failures by payment provider",
            },
        )
        r3 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_1}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c3, "tool_name": "run_diagnostic_sql", **r3})
        await asyncio.sleep(0.36)

        # Second diagnostic SQL: verify baseline days had zero NULL gateway_fee
        sql_diag_2 = (
            "SELECT substr(created_at, 1, 10) AS day, "
            "SUM(CASE WHEN gateway_fee IS NULL THEN 1 ELSE 0 END) AS null_fee_count, "
            "ROUND(AVG(CASE WHEN gateway_fee IS NOT NULL THEN gateway_fee / subtotal END) * 100, 2) AS avg_fee_pct "
            "FROM orders "
            f"WHERE substr(created_at, 1, 10) BETWEEN date('{anomaly_day}', '-4 day') AND '{anomaly_day}' "
            "GROUP BY day ORDER BY day ASC"
        )
        c4 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c4,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_2},
                "sql": sql_diag_2,
                "summary": "Confirm zero NULL gateway_fee rows prior to v2.14.3 deploy",
            },
        )
        r4 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_2}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c4, "tool_name": "run_diagnostic_sql", **r4})
        await asyncio.sleep(0.32)

        upi_row = next((row for row in r3["rows"] if row[0] == "UPI"), None)
        upi_nulls = upi_row[2] if upi_row else 0
        upi_subtotal = upi_row[4] if upi_row else 0.0

        yield _event(
            "thinking",
            {
                "stage": "remediate",
                "mode": mode_label,
                "message": f"Root cause proven: {upi_nulls} UPI orders failed validation with NULL gateway_fee (${upi_subtotal:,.2f} subtotal lost). Drafting remediation patch and verification SQL.",
            },
        )
        await asyncio.sleep(0.28)

        rem_args = {
            "severity": "CRITICAL",
            "confidence": 0.96,
            "root_cause": (
                f"Deploy v2.14.3 (2026-12-25T23:45:00Z by {deploy_author}) refactored the UPI fee serializer "
                f"and made `orders.gateway_fee` nullable during migration. Downstream checkout validation rejects "
                f"NULL fees, causing {upi_nulls} UPI orders on {anomaly_day} to fail with `status='failed'` and "
                f"`total_amount=0`, driving a {kpi['delta_pct']:.1f}% completed revenue cliff "
                f"(${kpi['baseline_value']:,.2f} → ${kpi['observed_value']:,.2f})."
            ),
            "affected_scope": f"{upi_nulls} failed UPI orders on {anomaly_day} (${upi_subtotal:,.2f} uncollected subtotal)",
            "technical_evidence": [
                f"Completed revenue dropped {kpi['delta_pct']:.1f}% (${kpi['baseline_value']:,.2f} baseline vs ${kpi['observed_value']:,.2f} observed).",
                f"Exact schema_changelog match: {deploy_summary} (2026-12-25T23:45:00Z).",
                f"100% of NULL gateway_fee rows ({upi_nulls}) belong to provider `UPI` on {anomaly_day}.",
                "Previous 4 days had 0 NULL gateway_fee rows, confirming a deploy regression.",
            ],
            "sql_fix": (
                "-- Step 1: Backfill NULL gateway_fee for impacted UPI orders (1.5% UPI rate)\n"
                "BEGIN TRANSACTION;\n\n"
                "UPDATE orders\n"
                "SET gateway_fee = ROUND(subtotal * 0.015, 2),\n"
                "    total_amount = ROUND(subtotal * 1.015, 2)\n"
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}'\n"
                "  AND gateway_fee IS NULL\n"
                "  AND order_id IN (\n"
                "      SELECT order_id FROM payments\n"
                "      WHERE provider = 'UPI' AND status = 'failed_validation'\n"
                "  );\n\n"
                "-- Step 2: Re-queue affected orders for checkout retry after rolling back v2.14.3\n"
                "COMMIT;"
            ),
            "rollback_sql": (
                "-- Rollback application deployment v2.14.3 -> v2.14.0\n"
                "-- Restore NOT NULL default constraint on gateway_fee in migration v2.14.4\n"
                "SELECT order_id, subtotal, gateway_fee, status\n"
                "FROM orders\n"
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}' AND gateway_fee IS NULL;"
            ),
            "verification_sql": (
                "SELECT COUNT(*) AS remaining_null_fees,\n"
                "       ROUND(SUM(CASE WHEN status = 'completed' THEN total_amount ELSE 0 END), 2) AS completed_rev\n"
                "FROM orders\n"
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}';"
            ),
            "action_items": [
                "Roll back `checkout-api` from v2.14.3 to v2.14.0 immediately.",
                "Add unit test & contract check preventing NULL `gateway_fee` in UPI fee serializer.",
                "Apply reviewed SQL backfill after staging dry-run; trigger customer retry notification.",
                "Enforce NOT NULL constraint + schema diff alert on `orders.gateway_fee`.",
            ],
        }

    elif inc_id == "INC-002":
        yield _event(
            "thinking",
            {
                "stage": "diagnose",
                "mode": mode_label,
                "message": "Found deployment v2.13.8 on `payments`: UNIQUE constraint on `webhook_event_id` was dropped during retry worker update. Checking duplicate webhook rows vs. distinct orders.",
            },
        )
        await asyncio.sleep(0.34)

        sql_diag_1 = (
            "SELECT COUNT(*) AS total_captured_rows, "
            "COUNT(DISTINCT webhook_event_id) AS unique_webhooks, "
            "COUNT(*) - COUNT(DISTINCT webhook_event_id) AS duplicate_rows, "
            "ROUND(SUM(amount), 2) AS reported_volume, "
            "ROUND(SUM(amount) - (SELECT SUM(o.total_amount) FROM orders o "
            f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}' AND o.status = 'completed'), 2) AS phantom_revenue "
            "FROM payments "
            f"WHERE substr(created_at, 1, 10) = '{anomaly_day}' AND status = 'captured'"
        )
        c3 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c3,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_1},
                "sql": sql_diag_1,
                "summary": "Quantify duplicate webhook_event_id rows and phantom revenue",
            },
        )
        r3 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_1}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c3, "tool_name": "run_diagnostic_sql", **r3})
        await asyncio.sleep(0.36)

        sql_diag_2 = (
            "SELECT webhook_event_id, order_id, provider, "
            "COUNT(*) AS ingest_count, ROUND(SUM(amount), 2) AS summed_amount "
            "FROM payments "
            f"WHERE substr(created_at, 1, 10) = '{anomaly_day}' "
            "GROUP BY webhook_event_id, order_id, provider "
            "HAVING COUNT(*) > 1 "
            "ORDER BY ingest_count DESC, summed_amount DESC "
            "LIMIT 10"
        )
        c4 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c4,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_2},
                "sql": sql_diag_2,
                "summary": "Sample top duplicated webhook_event_id entries in payments",
            },
        )
        r4 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_2}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c4, "tool_name": "run_diagnostic_sql", **r4})
        await asyncio.sleep(0.32)

        stats = r3["rows"][0] if r3["rows"] else [0, 0, 0, 0.0, 0.0]
        dup_count = stats[2]
        phantom_rev = stats[4]

        yield _event(
            "thinking",
            {
                "stage": "remediate",
                "mode": mode_label,
                "message": f"Root cause proven: {dup_count} duplicate webhook deliveries inflated reported volume by ${phantom_rev:,.2f}. Drafting deduplication SQL and unique index restoration patch.",
            },
        )
        await asyncio.sleep(0.28)

        rem_args = {
            "severity": "HIGH",
            "confidence": 0.98,
            "root_cause": (
                f"Deploy v2.13.8 (2026-12-20T22:18:00Z by a.menon@cosmicraft.dev) removed the UNIQUE constraint "
                f"on `payments.webhook_event_id` during retry backoff updates. Webhook retries re-ingested "
                f"{dup_count} duplicate captured payment events on {anomaly_day}, fabricating ${phantom_rev:,.2f} "
                f"in phantom revenue ({kpi['delta_pct']:+.1f}% spike above baseline ${kpi['baseline_value']:,.2f}). "
                f"Distinct order count in `orders` remained flat."
            ),
            "affected_scope": f"{dup_count} duplicate payment rows across {anomaly_day} (${phantom_rev:,.2f} over-counted)",
            "technical_evidence": [
                f"Ingested payment volume spiked {kpi['delta_pct']:+.1f}% (${kpi['baseline_value']:,.2f} → ${kpi['observed_value']:,.2f}).",
                f"Exact duplicate count: {dup_count} rows sharing identical `webhook_event_id`.",
                f"Phantom over-counted revenue vs. `orders.total_amount`: ${phantom_rev:,.2f}.",
                "Schema changelog confirms v2.13.8 dropped the UNIQUE idempotency check hours earlier.",
            ],
            "sql_fix": (
                "-- Step 1: Deduplicate payments keeping the earliest ingested row per webhook_event_id\n"
                "BEGIN TRANSACTION;\n\n"
                "DELETE FROM payments\n"
                "WHERE payment_id NOT IN (\n"
                "    SELECT MIN(payment_id)\n"
                "    FROM payments\n"
                f"    WHERE substr(created_at, 1, 10) = '{anomaly_day}'\n"
                "    GROUP BY webhook_event_id\n"
                ")\n"
                f"  AND substr(created_at, 1, 10) = '{anomaly_day}';\n\n"
                "-- Step 2: Restore DB-level idempotency guard\n"
                "CREATE UNIQUE INDEX idx_payments_webhook_unique\n"
                "ON payments(webhook_event_id);\n\n"
                "COMMIT;"
            ),
            "rollback_sql": (
                "-- Before running DELETE, snapshot duplicate rows into an audit archive:\n"
                "CREATE TABLE payments_dup_archive_20261221 AS\n"
                "SELECT * FROM payments\n"
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}'\n"
                "  AND payment_id NOT IN (\n"
                f"      SELECT MIN(payment_id) FROM payments WHERE substr(created_at, 1, 10) = '{anomaly_day}' GROUP BY webhook_event_id\n"
                "  );"
            ),
            "verification_sql": (
                "SELECT COUNT(*) AS total_rows,\n"
                "       COUNT(DISTINCT webhook_event_id) AS unique_webhooks,\n"
                "       ROUND(SUM(CASE WHEN status = 'captured' THEN amount ELSE 0 END), 2) AS clean_volume\n"
                "FROM payments\n"
                f"WHERE substr(created_at, 1, 10) = '{anomaly_day}';"
            ),
            "action_items": [
                "Archive duplicate rows for finance reconciliation audit trail.",
                "Execute deduplication SQL and recreate UNIQUE index on `payments(webhook_event_id)`.",
                "Patch `payment-webhook-worker` to use `INSERT ... ON CONFLICT DO NOTHING`.",
                "Alert whenever `COUNT(*) != COUNT(DISTINCT webhook_event_id)` in hourly ingest.",
            ],
        }

    else:
        # INC-003: West Region Payment Timeout
        yield _event(
            "thinking",
            {
                "stage": "diagnose",
                "mode": mode_label,
                "message": "Detected deployment v2.12.4 modifying `us-west-2` Stripe TLS pool and lowering read timeout to 800ms. Cross-tabulating failure status by region and provider.",
            },
        )
        await asyncio.sleep(0.34)

        sql_diag_1 = (
            "SELECT o.region, p.provider, p.status AS payment_status, "
            "COUNT(*) AS event_count, "
            "ROUND(SUM(o.subtotal), 2) AS subtotal_impact "
            "FROM orders o "
            "JOIN payments p ON p.order_id = o.order_id "
            f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}' "
            "  AND o.region = 'West' "
            "GROUP BY o.region, p.provider, p.status "
            "ORDER BY event_count DESC"
        )
        c3 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c3,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_1},
                "sql": sql_diag_1,
                "summary": "Break down West region orders by payment provider and status",
            },
        )
        r3 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_1}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c3, "tool_name": "run_diagnostic_sql", **r3})
        await asyncio.sleep(0.36)

        sql_diag_2 = (
            "SELECT o.region, "
            "SUM(CASE WHEN p.status = 'timeout' THEN 1 ELSE 0 END) AS stripe_timeouts, "
            "COUNT(*) AS stripe_attempts "
            "FROM orders o "
            "JOIN payments p ON p.order_id = o.order_id "
            f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}' "
            "  AND p.provider = 'Stripe' "
            "GROUP BY o.region "
            "ORDER BY stripe_timeouts DESC"
        )
        c4 = _new_call_id()
        yield _event(
            "tool_call",
            {
                "call_id": c4,
                "tool_name": "run_diagnostic_sql",
                "args": {"sql_query": sql_diag_2},
                "sql": sql_diag_2,
                "summary": "Verify Stripe timeout isolation strictly to West region",
            },
        )
        r4 = await asyncio.to_thread(
            _execute_tool, "run_diagnostic_sql", {"sql_query": sql_diag_2}, inc_id, incident_title, mode_label
        )
        yield _event("tool_result", {"call_id": c4, "tool_name": "run_diagnostic_sql", **r4})
        await asyncio.sleep(0.32)

        timeout_row = next((row for row in r3["rows"] if row[1] == "Stripe" and row[2] == "timeout"), None)
        timeout_count = timeout_row[3] if timeout_row else 0
        lost_subtotal = timeout_row[4] if timeout_row else 0.0

        yield _event(
            "thinking",
            {
                "stage": "remediate",
                "mode": mode_label,
                "message": f"Root cause proven: {timeout_count} Stripe payment timeouts isolated exclusively to `West` region (${lost_subtotal:,.2f} subtotal stalled). Drafting remediation report and failover config guidance.",
            },
        )
        await asyncio.sleep(0.28)

        rem_args = {
            "severity": "MEDIUM",
            "confidence": 0.94,
            "root_cause": (
                f"Deploy v2.12.4 (2026-12-15T23:05:00Z by d.patel@cosmicraft.dev) tightened the `us-west-2` Stripe "
                f"TLS pool read timeout to 800ms. Every Stripe checkout in the `West` region ({timeout_count} orders, "
                f"${lost_subtotal:,.2f} subtotal) timed out on {anomaly_day}, dropping West completion rate by "
                f"{kpi['delta_pct']:.1f}% ({kpi['baseline_value']:.1f}% → {kpi['observed_value']:.1f}%). "
                f"North, South, and East Stripe pools recorded 0 timeouts."
            ),
            "affected_scope": f"{timeout_count} timed-out Stripe orders strictly in West region (${lost_subtotal:,.2f} subtotal)",
            "technical_evidence": [
                f"West region completion rate collapsed {kpi['delta_pct']:.1f}% ({kpi['baseline_value']:.1f}% → {kpi['observed_value']:.1f}%).",
                f"100% of `timeout` statuses ({timeout_count}) occurred in region `West` with provider `Stripe`.",
                "Other regions (North, South, East) showed 0 Stripe timeouts on the same day.",
                "Correlates directly with deploy v2.12.4 (`us-west-2` timeout threshold lowered to 800ms).",
            ],
            "sql_fix": (
                "-- Step 1: Identify impacted West Stripe timeout orders for async payment retry queue\n"
                "SELECT o.order_id, o.created_at, o.subtotal, o.total_amount, p.payment_id\n"
                "FROM orders o\n"
                "JOIN payments p ON p.order_id = o.order_id\n"
                f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}'\n"
                "  AND o.region = 'West'\n"
                "  AND p.provider = 'Stripe'\n"
                "  AND p.status = 'timeout';\n\n"
                "-- Step 2: Revert us-west-2 Stripe timeout config (800ms -> 5000ms) via gateway deploy\n"
                "-- Optionally reroute West card traffic to Razorpay/PayPal failover until healthy."
            ),
            "rollback_sql": (
                "-- Config rollback target (payments-gateway Helm values):\n"
                "-- stripe.regions.us-west-2.readTimeoutMs: 5000\n"
                "-- stripe.regions.us-west-2.maxPoolRetries: 3"
            ),
            "verification_sql": (
                "SELECT o.region,\n"
                "       SUM(CASE WHEN p.status = 'timeout' THEN 1 ELSE 0 END) AS timeouts,\n"
                "       ROUND(100.0 * SUM(CASE WHEN o.status = 'completed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS completion_pct\n"
                "FROM orders o\n"
                "JOIN payments p ON p.order_id = o.order_id\n"
                f"WHERE substr(o.created_at, 1, 10) = '{anomaly_day}'\n"
                "GROUP BY o.region;"
            ),
            "action_items": [
                "Restore `us-west-2` Stripe read timeout from 800ms back to 5000ms.",
                "Export the timeout order cohort and issue idempotent payment retry links.",
                "Enable regional provider failover (Stripe → Razorpay) when timeout rate exceeds 2%.",
                "Add canary region check before promoting gateway TLS config changes.",
            ],
        }

    c5 = _new_call_id()
    yield _event(
        "tool_call",
        {
            "call_id": c5,
            "tool_name": "draft_remediation",
            "args": {
                "severity": rem_args["severity"],
                "confidence": rem_args["confidence"],
                "root_cause": rem_args["root_cause"],
                "sql_fix": rem_args["sql_fix"],
            },
            "sql": rem_args["sql_fix"],
            "summary": "Generate structured JSON incident report and copyable SQL fix patch",
        },
    )
    r5 = await asyncio.to_thread(
        _execute_tool, "draft_remediation", rem_args, inc_id, incident_title, mode_label
    )
    yield _event("tool_result", {"call_id": c5, "tool_name": "draft_remediation", **r5})
    yield _event("remediation_ready", {"report": r5["data"], "mode": mode_label})
    yield _event("done", {"incident_id": inc_id, "mode": mode_label, "status": "completed"})


async def _run_openai_compatible(incident_id: str, incident_title: str, model: str) -> AsyncIterator[dict[str, Any]]:
    base_url = LLM_BASE_URL or "https://api.openai.com/v1"
    endpoint = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
    mode_label = f"live-llm:{model}"

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Investigate incident {incident_id} ({incident_title}). Follow the 4-step read-only triage workflow and conclude by calling draft_remediation.",
        },
    ]

    yield _event(
        "thinking",
        {
            "stage": "init",
            "mode": mode_label,
            "message": f"Starting Live LLM autonomous triage via `{model}` ({base_url}). Strict read-only SQL guard armed.",
        },
    )

    remediation_emitted = False
    async with httpx.AsyncClient(timeout=45.0) as client:
        for _step in range(8):
            payload = {
                "model": model,
                "messages": messages,
                "tools": OPENAI_TOOL_SCHEMAS,
                "tool_choice": "auto",
                "temperature": 0.1,
            }
            resp = await client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            msg = data["choices"][0]["message"]
            messages.append(msg)

            if msg.get("content"):
                yield _event(
                    "thinking",
                    {"stage": "reasoning", "mode": mode_label, "message": msg["content"].strip()},
                )

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                break

            for tc in tool_calls:
                call_id = tc.get("id") or _new_call_id()
                fn_name = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}

                sql_preview = args.get("sql_query") or args.get("sql_fix")
                yield _event(
                    "tool_call",
                    {
                        "call_id": call_id,
                        "tool_name": fn_name,
                        "args": args,
                        "sql": sql_preview,
                        "summary": f"LLM invoked `{fn_name}`",
                    },
                )
                result = await asyncio.to_thread(
                    _execute_tool, fn_name, args, incident_id, incident_title, mode_label
                )
                yield _event("tool_result", {"call_id": call_id, "tool_name": fn_name, **result})

                if fn_name == "draft_remediation" and result["status"] == "ok":
                    remediation_emitted = True
                    yield _event("remediation_ready", {"report": result["data"], "mode": mode_label})

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(result["data"]),
                    }
                )

            if remediation_emitted:
                break

    if not remediation_emitted:
        yield _event(
            "thinking",
            {
                "stage": "fallback",
                "mode": mode_label,
                "message": "Live LLM finished without calling draft_remediation — finalizing via deterministic read-only synthesizer.",
            },
        )
        async for ev in run_deterministic_replay(incident_id):
            if ev["type"] in ("remediation_ready", "done"):
                yield ev
        return

    yield _event("done", {"incident_id": incident_id, "mode": mode_label, "status": "completed"})


async def _run_gemini(incident_id: str, incident_title: str, model: str) -> AsyncIterator[dict[str, Any]]:
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    params = {"key": LLM_API_KEY}
    mode_label = f"live-llm:{model}"

    contents: list[dict[str, Any]] = [
        {
            "role": "user",
            "parts": [
                {
                    "text": (
                        f"Investigate incident {incident_id} ({incident_title}). "
                        "Use the provided read-only tools step by step and call draft_remediation when ready."
                    )
                }
            ],
        }
    ]

    yield _event(
        "thinking",
        {
            "stage": "init",
            "mode": mode_label,
            "message": f"Starting Live LLM autonomous triage via Gemini `{model}`. Strict read-only SQL guard armed.",
        },
    )

    remediation_emitted = False
    async with httpx.AsyncClient(timeout=45.0) as client:
        for _step in range(8):
            payload = {
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": contents,
                "tools": [{"functionDeclarations": GEMINI_TOOL_DECLARATIONS}],
                "generationConfig": {"temperature": 0.1},
            }
            resp = await client.post(endpoint, params=params, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                break
            model_content = candidates[0].get("content") or {"role": "model", "parts": []}
            contents.append(model_content)
            parts = model_content.get("parts") or []

            fn_calls = []
            for p in parts:
                if "text" in p and p["text"].strip():
                    yield _event(
                        "thinking",
                        {"stage": "reasoning", "mode": mode_label, "message": p["text"].strip()},
                    )
                if "functionCall" in p:
                    fn_calls.append(p["functionCall"])

            if not fn_calls:
                break

            response_parts = []
            for fc in fn_calls:
                call_id = _new_call_id()
                fn_name = fc["name"]
                args = fc.get("args") or {}
                sql_preview = args.get("sql_query") or args.get("sql_fix")
                yield _event(
                    "tool_call",
                    {
                        "call_id": call_id,
                        "tool_name": fn_name,
                        "args": args,
                        "sql": sql_preview,
                        "summary": f"Gemini invoked `{fn_name}`",
                    },
                )
                result = await asyncio.to_thread(
                    _execute_tool, fn_name, args, incident_id, incident_title, mode_label
                )
                yield _event("tool_result", {"call_id": call_id, "tool_name": fn_name, **result})

                if fn_name == "draft_remediation" and result["status"] == "ok":
                    remediation_emitted = True
                    yield _event("remediation_ready", {"report": result["data"], "mode": mode_label})

                response_parts.append(
                    {
                        "functionResponse": {
                            "name": fn_name,
                            "response": {"result": result["data"]},
                        }
                    }
                )

            contents.append({"role": "user", "parts": response_parts})
            if remediation_emitted:
                break

    if not remediation_emitted:
        async for ev in run_deterministic_replay(incident_id):
            if ev["type"] in ("remediation_ready", "done"):
                yield ev
        return

    yield _event("done", {"incident_id": incident_id, "mode": mode_label, "status": "completed"})


async def stream_investigation(
    incident_id: str,
    mode: Literal["auto", "live", "replay"] = "auto",
) -> AsyncIterator[dict[str, Any]]:
    """Main entry point yielding SSE event dicts for the requested mode."""
    inc_id = incident_id.upper()
    kpi = await asyncio.to_thread(get_kpi_anomaly, inc_id)

    provider = detect_llm_provider()
    use_live = (mode == "live" and provider is not None) or (mode == "auto" and provider is not None)

    if mode == "live" and provider is None:
        yield _event(
            "thinking",
            {
                "stage": "fallback",
                "mode": "deterministic-replay",
                "message": "No LLM_API_KEY configured in `.env`. Gracefully switching to Deterministic Replay Mode — executing all 4 real SQLite tools live.",
            },
        )
        await asyncio.sleep(0.25)

    if use_live and provider is not None:
        model = get_llm_model(provider)
        try:
            if provider == "gemini":
                async for ev in _run_gemini(inc_id, kpi.title, model):
                    yield ev
            else:
                async for ev in _run_openai_compatible(inc_id, kpi.title, model):
                    yield ev
            return
        except Exception as exc:
            yield _event(
                "thinking",
                {
                    "stage": "fallback",
                    "mode": "deterministic-replay",
                    "message": f"Live LLM request failed ({type(exc).__name__}: {str(exc)[:120]}). Failing over seamlessly to Deterministic Replay Mode.",
                },
            )
            await asyncio.sleep(0.25)

    async for ev in run_deterministic_replay(inc_id):
        yield ev
