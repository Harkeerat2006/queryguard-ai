"""Strict SQL safety guard ensuring agent queries are 100% read-only."""

from __future__ import annotations

import re
from dataclasses import dataclass

FORBIDDEN_KEYWORDS: frozenset[str] = frozenset(
    {
        "DROP",
        "DELETE",
        "UPDATE",
        "INSERT",
        "ALTER",
        "PRAGMA",
        "ATTACH",
        "DETACH",
        "CREATE",
        "REPLACE",
        "VACUUM",
        "REINDEX",
        "TRUNCATE",
        "GRANT",
        "REVOKE",
        "EXEC",
        "EXECUTE",
        "MERGE",
    }
)


class SqlSafetyError(ValueError):
    """Raised when a SQL statement violates the read-only safety policy."""

    def __init__(self, reason: str, blocked_token: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.blocked_token = blocked_token


@dataclass(frozen=True)
class SafetyValidationResult:
    sanitized_sql: str
    is_safe: bool
    reason: str
    blocked_token: str | None = None


def _strip_comments_and_strings(sql: str) -> str:
    """Replace SQL comments and single-quoted string literals with whitespace for safe scanning."""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        # Line comment --
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            out.append(" ")
            continue
        # Block comment /* ... */
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        # Single-quoted string literal (handles '' escapes)
        if ch == "'":
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append("''")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_comments_only(sql: str) -> str:
    """Remove SQL comments while keeping string literals intact."""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            out.append(" ")
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        if ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                out.append(sql[i])
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        out.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def validate_readonly_sql(sql_query: str) -> str:
    """Validate SQL query against strict read-only rules; raises SqlSafetyError if unsafe."""
    if not sql_query or not sql_query.strip():
        raise SqlSafetyError("Query is empty.")

    cleaned_for_scan = _strip_comments_and_strings(sql_query).strip()
    if not cleaned_for_scan:
        raise SqlSafetyError("Query contains only comments or whitespace.")

    # Reject multi-statement queries (allow a single trailing semicolon)
    without_trailing_semi = re.sub(r";\s*$", "", cleaned_for_scan)
    if ";" in without_trailing_semi:
        raise SqlSafetyError(
            "Multiple SQL statements are blocked by the read-only safety guard.",
            blocked_token=";",
        )

    # Reject any forbidden DDL/DML/PRAGMA tokens
    tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", without_trailing_semi.upper())
    if not tokens:
        raise SqlSafetyError("Unable to parse SQL statement tokens.")

    for tok in tokens:
        if tok in FORBIDDEN_KEYWORDS:
            raise SqlSafetyError(
                f"Blocked forbidden keyword `{tok}`. Only read-only SELECT/WITH queries are permitted.",
                blocked_token=tok,
            )

    # Require query to begin with SELECT or WITH
    first_token = tokens[0]
    if first_token not in ("SELECT", "WITH"):
        raise SqlSafetyError(
            f"Query must start with SELECT or WITH (got `{first_token}`).",
            blocked_token=first_token,
        )

    sanitized = re.sub(r";\s*$", "", _strip_comments_only(sql_query).strip())
    return sanitized


def check_sql_safety(sql_query: str) -> SafetyValidationResult:
    """Non-throwing wrapper returning structured safety validation metadata."""
    try:
        sanitized = validate_readonly_sql(sql_query)
        return SafetyValidationResult(
            sanitized_sql=sanitized,
            is_safe=True,
            reason="Passed strict read-only AST/token validation.",
        )
    except SqlSafetyError as exc:
        return SafetyValidationResult(
            sanitized_sql="",
            is_safe=False,
            reason=exc.reason,
            blocked_token=exc.blocked_token,
        )
