"""Environment-driven configuration for QueryGuard AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

raw_db_path = os.getenv("DB_PATH", "queryguard.db")
DB_PATH: Path = Path(raw_db_path) if Path(raw_db_path).is_absolute() else (PROJECT_ROOT / raw_db_path)

LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "auto").strip().lower()
LLM_MODEL: str = os.getenv("LLM_MODEL", "").strip()
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")


def detect_llm_provider() -> str | None:
    """Resolve active LLM provider if an API key is configured."""
    if not LLM_API_KEY:
        return None
    if LLM_PROVIDER in ("gemini", "openai"):
        return LLM_PROVIDER
    # Auto-detect by base URL or key prefix
    if LLM_BASE_URL:
        return "openai"
    if LLM_API_KEY.startswith("AIza"):
        return "gemini"
    return "openai"


def get_llm_model(provider: str) -> str:
    """Return configured model or sensible default per provider."""
    if LLM_MODEL:
        return LLM_MODEL
    if provider == "gemini":
        return "gemini-2.5-flash"
    return "gpt-4o-mini"


def has_live_llm() -> bool:
    return detect_llm_provider() is not None
