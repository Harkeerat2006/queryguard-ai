"""Deterministic SQLite seed script for QueryGuard AI.

Creates and populates `queryguard.db` with 30 days of realistic e-commerce telemetry
and 3 distinct, precisely planted incidents:
  - INC-001 (CRITICAL): Revenue Drop (~-38%) — Null gateway_fee on UPI after deploy v2.14.3
  - INC-002 (HIGH):     Revenue Spike (~+64%) — Duplicate webhook_event_id ingestion in payments
  - INC-003 (MEDIUM):   Regional Checkout Drop (~-29%) — West region Stripe timeout outage
"""

from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.config import DB_PATH
from backend.database import get_readwrite_connection

SCHEMA_SQL = """
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS schema_changelog;
DROP TABLE IF EXISTS incidents;

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    region TEXT NOT NULL,
    status TEXT NOT NULL,
    subtotal REAL NOT NULL,
    gateway_fee REAL,
    total_amount REAL NOT NULL
);

CREATE TABLE payments (
    payment_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    provider TEXT NOT NULL,
    status TEXT NOT NULL,
    amount REAL NOT NULL,
    webhook_event_id TEXT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE schema_changelog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deployed_at TEXT NOT NULL,
    table_name TEXT NOT NULL,
    change_summary TEXT NOT NULL,
    author TEXT NOT NULL
);

CREATE TABLE incidents (
    incident_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    category TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_unit TEXT NOT NULL,
    baseline_value REAL NOT NULL,
    current_value REAL NOT NULL,
    delta_pct REAL NOT NULL,
    anomaly_start TEXT NOT NULL,
    anomaly_end TEXT NOT NULL,
    status TEXT NOT NULL,
    summary TEXT NOT NULL,
    resolved_at TEXT,
    ticket_json TEXT
);

CREATE INDEX idx_orders_created_at ON orders(created_at);
CREATE INDEX idx_orders_region_status ON orders(region, status);
CREATE INDEX idx_payments_created_at ON payments(created_at);
CREATE INDEX idx_payments_order_id ON payments(order_id);
CREATE INDEX idx_payments_webhook_event_id ON payments(webhook_event_id);
CREATE INDEX idx_payments_provider_status ON payments(provider, status);
CREATE INDEX idx_schema_changelog_deployed_at ON schema_changelog(deployed_at);
"""

# 30 full days: 2026-11-27 through 2026-12-26
END_DAY = datetime(2026, 12, 26, tzinfo=timezone.utc)
NUM_DAYS = 30
START_DAY = END_DAY - timedelta(days=NUM_DAYS - 1)

INC1_DAY = "2026-12-26"  # Null gateway_fee on UPI after deploy v2.14.3
INC2_DAY = "2026-12-21"  # Duplicate webhook ingestion in payments
INC3_DAY = "2026-12-16"  # West region Stripe payment timeouts

REGIONS = ["North", "South", "East", "West"]
PROVIDERS = ["UPI", "Stripe", "Razorpay", "PayPal"]
PROVIDER_WEIGHTS = [0.34, 0.30, 0.21, 0.15]
# Diurnal traffic multiplier across UTC hours (00..23)
HOURLY_WEIGHTS = [
    0.45, 0.35, 0.30, 0.30, 0.35, 0.50,
    0.75, 1.00, 1.25, 1.40, 1.45, 1.35,
    1.25, 1.30, 1.40, 1.45, 1.35, 1.25,
    1.15, 1.05, 0.90, 0.75, 0.65, 0.55,
]


def _webhook_id(rng: random.Random, order_id: str, salt: str = "") -> str:
    digest = hashlib.sha256(f"{order_id}:{salt}:{rng.random()}".encode()).hexdigest()[:14]
    return f"wh_evt_{digest}"


def _sample_hour(rng: random.Random) -> int:
    return rng.choices(range(24), weights=HOURLY_WEIGHTS, k=1)[0]


def seed_database(db_path: Path | None = None) -> dict[str, int]:
    """Create and seed queryguard.db deterministically."""
    target = db_path or DB_PATH
    rng = random.Random(42)

    orders_rows: list[tuple] = []
    payments_rows: list[tuple] = []
    order_seq = 10000
    payment_seq = 50000

    # Keep track of INC-002 candidates so duplicate webhooks hit ~+64% daily revenue precisely
    inc2_captured_payments: list[tuple] = []

    for day_offset in range(NUM_DAYS):
        day = START_DAY + timedelta(days=day_offset)
        day_str = day.strftime("%Y-%m-%d")

        # Gentle realistic day-to-day variance around 192 orders/day (all 4 regions balanced)
        daily_orders = 192 + rng.randint(-6, 6)
        # Mild weekend bump except on incident days so baseline deltas remain razor-sharp
        if day_str not in (INC1_DAY, INC2_DAY, INC3_DAY) and day.weekday() in (5, 6):
            daily_orders += 8

        for i in range(daily_orders):
            order_seq += 1
            order_id = f"ORD-{order_seq}"
            hour = _sample_hour(rng)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            created_at = day.replace(hour=hour, minute=minute, second=second).strftime("%Y-%m-%dT%H:%M:%SZ")

            # Round-robin + slight jitter for region balance
            region = REGIONS[i % 4]
            provider = rng.choices(PROVIDERS, weights=PROVIDER_WEIGHTS, k=1)[0]

            # Realistic e-commerce order subtotal (~$120 avg)
            subtotal = round(rng.uniform(55.0, 185.0), 2)
            fee_rate = 0.015 if provider == "UPI" else (0.029 if provider == "Stripe" else 0.022)
            gateway_fee: float | None = round(subtotal * fee_rate, 2)
            total_amount = round(subtotal + gateway_fee, 2)

            # Default healthy status (~95% completed)
            is_healthy_success = rng.random() < 0.95
            order_status = "completed" if is_healthy_success else "failed"
            pay_status = "captured" if is_healthy_success else "declined"
            pay_amount = total_amount if is_healthy_success else 0.0

            # --- PLANT INC-001: 2026-12-26 Null gateway_fee on UPI after deploy v2.14.3 ---
            if day_str == INC1_DAY and provider == "UPI":
                gateway_fee = None
                order_status = "failed"
                total_amount = 0.0
                pay_status = "failed_validation"
                pay_amount = 0.0

            # --- PLANT INC-003: 2026-12-16 West region Stripe timeout outage ---
            if day_str == INC3_DAY and region == "West" and provider == "Stripe":
                order_status = "failed"
                pay_status = "timeout"
                pay_amount = 0.0

            orders_rows.append(
                (order_id, created_at, region, order_status, subtotal, gateway_fee, total_amount)
            )

            payment_seq += 1
            payment_id = f"PAY-{payment_seq}"
            wh_id = _webhook_id(rng, order_id, "primary")
            pay_created = (
                day.replace(hour=hour, minute=minute, second=second) + timedelta(seconds=rng.randint(2, 18))
            ).strftime("%Y-%m-%dT%H:%M:%SZ")

            row = (payment_id, order_id, pay_created, provider, pay_status, pay_amount, wh_id)
            payments_rows.append(row)

            if day_str == INC2_DAY and pay_status == "captured":
                inc2_captured_payments.append(row)

    # Inject duplicate webhook deliveries on INC2_DAY to reach ~+64% ingested payments volume
    inc2_legit_sum = sum(r[5] for r in inc2_captured_payments)
    target_extra_amount = inc2_legit_sum * 0.68
    extra_sum = 0.0
    rng.shuffle(inc2_captured_payments)
    dup_idx = 0
    while extra_sum < target_extra_amount and inc2_captured_payments:
        src = inc2_captured_payments[dup_idx % len(inc2_captured_payments)]
        dup_idx += 1
        payment_seq += 1
        orig_ts = datetime.strptime(src[2], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        retry_ts = orig_ts + timedelta(seconds=rng.randint(12, 95))
        # Clamp within INC2_DAY so daily aggregation stays cleanly inside the anomaly window
        if retry_ts.strftime("%Y-%m-%d") != INC2_DAY:
            retry_ts = orig_ts
        dup_row = (
            f"PAY-{payment_seq}",
            src[1],  # same order_id
            retry_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            src[3],  # same provider
            "captured",
            src[5],  # duplicate captured amount
            src[6],  # EXACT SAME webhook_event_id
        )
        payments_rows.append(dup_row)
        extra_sum += src[5]

    changelog_rows = [
        (
            "2026-12-01T18:20:00Z",
            "orders",
            "deploy v2.10.1: added composite index on (region, status) for analytics queries",
            "s.nair@cosmicraft.dev",
        ),
        (
            "2026-12-08T14:10:00Z",
            "payments",
            "deploy v2.11.0: onboarded Razorpay webhook v3 event metadata fields",
            "m.chen@cosmicraft.dev",
        ),
        (
            "2026-12-12T09:42:00Z",
            "orders",
            "deploy v2.11.6: patched currency rounding helper for subtotal calculation",
            "s.nair@cosmicraft.dev",
        ),
        (
            "2026-12-15T23:05:00Z",
            "payments",
            "deploy v2.12.4: updated us-west-2 Stripe gateway TLS pool config; lowered read timeout to 800ms",
            "d.patel@cosmicraft.dev",
        ),
        (
            "2026-12-19T16:30:00Z",
            "orders",
            "deploy v2.13.2: backfilled historical subtotal decimals on archived receipts",
            "m.chen@cosmicraft.dev",
        ),
        (
            "2026-12-20T22:18:00Z",
            "payments",
            "deploy v2.13.8: payment-webhook-worker retry backoff change — dropped UNIQUE constraint on webhook_event_id",
            "a.menon@cosmicraft.dev",
        ),
        (
            "2026-12-23T11:15:00Z",
            "orders",
            "deploy v2.14.0: regional tax calculation optimization for East/North zones",
            "r.kulkarni@cosmicraft.dev",
        ),
        (
            "2026-12-25T23:45:00Z",
            "orders",
            "deploy v2.14.3: refactored UPI fee serializer — gateway_fee nullable during migration (breaking checkout guard)",
            "r.kulkarni@cosmicraft.dev",
        ),
    ]

    conn = get_readwrite_connection(target)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.executemany(
            """
            INSERT INTO orders (order_id, created_at, region, status, subtotal, gateway_fee, total_amount)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            orders_rows,
        )
        conn.executemany(
            """
            INSERT INTO payments (payment_id, order_id, created_at, provider, status, amount, webhook_event_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            payments_rows,
        )
        conn.executemany(
            """
            INSERT INTO schema_changelog (deployed_at, table_name, change_summary, author)
            VALUES (?, ?, ?, ?)
            """,
            changelog_rows,
        )

        # Compute exact observed metrics directly from the seeded tables so UI badges are 100% truthful
        inc1_base = conn.execute(
            """
            SELECT AVG(daily_rev) FROM (
                SELECT substr(created_at, 1, 10) AS day, SUM(total_amount) AS daily_rev
                FROM orders
                WHERE status = 'completed' AND substr(created_at, 1, 10) NOT IN (?, ?, ?)
                GROUP BY day
            )
            """,
            (INC1_DAY, INC2_DAY, INC3_DAY),
        ).fetchone()[0]
        inc1_curr = conn.execute(
            "SELECT SUM(total_amount) FROM orders WHERE status = 'completed' AND substr(created_at, 1, 10) = ?",
            (INC1_DAY,),
        ).fetchone()[0]
        inc1_delta = round(((inc1_curr - inc1_base) / inc1_base) * 100, 1)

        inc2_base = conn.execute(
            """
            SELECT AVG(daily_pay) FROM (
                SELECT substr(created_at, 1, 10) AS day, SUM(amount) AS daily_pay
                FROM payments
                WHERE status = 'captured' AND substr(created_at, 1, 10) NOT IN (?, ?, ?)
                GROUP BY day
            )
            """,
            (INC1_DAY, INC2_DAY, INC3_DAY),
        ).fetchone()[0]
        inc2_curr = conn.execute(
            "SELECT SUM(amount) FROM payments WHERE status = 'captured' AND substr(created_at, 1, 10) = ?",
            (INC2_DAY,),
        ).fetchone()[0]
        inc2_delta = round(((inc2_curr - inc2_base) / inc2_base) * 100, 1)

        inc3_base = conn.execute(
            """
            SELECT AVG(rate) FROM (
                SELECT substr(created_at, 1, 10) AS day,
                       100.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) / COUNT(*) AS rate
                FROM orders
                WHERE region = 'West' AND substr(created_at, 1, 10) NOT IN (?, ?, ?)
                GROUP BY day
            )
            """,
            (INC1_DAY, INC2_DAY, INC3_DAY),
        ).fetchone()[0]
        inc3_curr = conn.execute(
            """
            SELECT 100.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) / COUNT(*)
            FROM orders
            WHERE region = 'West' AND substr(created_at, 1, 10) = ?
            """,
            (INC3_DAY,),
        ).fetchone()[0]
        inc3_delta = round(((inc3_curr - inc3_base) / inc3_base) * 100, 1)

        incidents_rows = [
            (
                "INC-001",
                "Revenue Drop — Null Gateway Fee / Broken Deploy",
                "CRITICAL",
                "revenue_drop",
                "Daily Completed Revenue",
                "USD",
                round(inc1_base, 2),
                round(inc1_curr, 2),
                inc1_delta,
                f"{INC1_DAY}T00:00:00Z",
                f"{INC1_DAY}T23:59:59Z",
                "OPEN",
                "Sharp completed revenue cliff detected immediately following deploy v2.14.3 on the orders table.",
                None,
                None,
            ),
            (
                "INC-002",
                "Revenue Spike — Duplicate Webhook Ingestion",
                "HIGH",
                "revenue_spike",
                "Daily Ingested Payment Volume",
                "USD",
                round(inc2_base, 2),
                round(inc2_curr, 2),
                inc2_delta,
                f"{INC2_DAY}T00:00:00Z",
                f"{INC2_DAY}T23:59:59Z",
                "OPEN",
                "Captured payment ingestion volume spiked far above order subtotal volume with no matching order surge.",
                None,
                None,
            ),
            (
                "INC-003",
                "Regional Checkout Drop — West Payment Timeout",
                "MEDIUM",
                "regional_drop",
                "West Region Completion Rate",
                "%",
                round(inc3_base, 1),
                round(inc3_curr, 1),
                inc3_delta,
                f"{INC3_DAY}T00:00:00Z",
                f"{INC3_DAY}T23:59:59Z",
                "OPEN",
                "Isolated completion rate collapse strictly affecting West region checkouts while other regions hold steady.",
                None,
                None,
            ),
        ]

        conn.executemany(
            """
            INSERT INTO incidents (
                incident_id, title, severity, category, metric_name, metric_unit,
                baseline_value, current_value, delta_pct, anomaly_start, anomaly_end,
                status, summary, resolved_at, ticket_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            incidents_rows,
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "orders": len(orders_rows),
        "payments": len(payments_rows),
        "schema_changelog": len(changelog_rows),
        "incidents": 3,
    }


if __name__ == "__main__":
    counts = seed_database()
    print(f"Seeded {DB_PATH} successfully: {counts}")
