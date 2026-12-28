"""Application configuration loaded securely from backend/.env."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"

# Load backend/.env if present (override=True ensures updated .env takes precedence locally;
# in Cloud Run, backend/.env is excluded via .dockerignore so Secret Manager env vars apply).
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    gcp_project_id: str
    gcp_project_number: str
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    )


def get_settings() -> Settings:
    """Return validated application settings without exposing credentials."""
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-helium").strip() or "gemini-helium"
    project_id = os.getenv("GCP_PROJECT_ID", "gemini-sprints26hyd-1344").strip()
    project_number = os.getenv("GCP_PROJECT_NUMBER", "444538962032").strip()
    return Settings(
        gemini_api_key=api_key,
        gemini_model=model,
        gcp_project_id=project_id,
        gcp_project_number=project_number,
    )
