"""Application configuration. All secrets come from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{BASE_DIR / 'storage' / 'riskshield.db'}"
        )
    )
    model_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("MODEL_PATH", str(BASE_DIR / "storage" / "iforest.joblib"))
        )
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _split(
            os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            )
        )
    )
    seed: int = field(default_factory=lambda: int(os.getenv("DEMO_SEED", "42")))
    n_customers: int = field(default_factory=lambda: int(os.getenv("DEMO_CUSTOMERS", "120")))
    n_days: int = field(default_factory=lambda: int(os.getenv("DEMO_DAYS", "90")))
    auto_seed: bool = field(default_factory=lambda: os.getenv("AUTO_SEED", "true").lower() == "true")
    frontend_dist: Path = field(
        default_factory=lambda: Path(os.getenv("FRONTEND_DIST", str(REPO_ROOT / "frontend" / "dist")))
    )
    # Optional LLM integration (never required). Keys are read from the environment only.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.0-flash"))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    llm_timeout_s: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_S", "20")))

    @property
    def llm_provider(self) -> str:
        """'gemini', 'openai' or 'none'. Explicit LLM_PROVIDER wins, otherwise first key found."""
        explicit = os.getenv("LLM_PROVIDER", "").lower()
        if explicit == "none":
            return "none"
        if explicit == "gemini" and self.gemini_api_key:
            return "gemini"
        if explicit == "openai" and self.openai_api_key:
            return "openai"
        if explicit:
            return "none"
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "none"


settings = Settings()
(BASE_DIR / "storage").mkdir(parents=True, exist_ok=True)
