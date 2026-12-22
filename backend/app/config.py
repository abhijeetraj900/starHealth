from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    BASE_DIR: Path = BASE_DIR
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    EXTRACTOR_PROVIDER: str = os.getenv("EXTRACTOR_PROVIDER", "gemini").strip().lower()

    SOAP_ENDPOINT: str = os.getenv(
        "SOAP_ENDPOINT", "https://d1zpa9eaxy19y4.cloudfront.net/core"
    ).strip()
    SOAP_NAMESPACE: str = os.getenv(
        "SOAP_NAMESPACE", "http://starrhealth.example/core/v1"
    ).strip()
    SOAP_USERNAME: str = os.getenv("SOAP_USERNAME", "sandbox").strip()
    SOAP_PASSWORD: str = os.getenv("SOAP_PASSWORD", "starr-sandbox").strip()
    SOAP_TIMEOUT_SECONDS: float = float(os.getenv("SOAP_TIMEOUT_SECONDS", "20"))
    SOAP_MAX_RETRIES: int = int(os.getenv("SOAP_MAX_RETRIES", "3"))
    SOAP_SESSION_MAX_AGE_SECONDS: int = int(os.getenv("SOAP_SESSION_MAX_AGE_SECONDS", "240"))
    SOAP_SESSION_MAX_CALLS: int = int(os.getenv("SOAP_SESSION_MAX_CALLS", "20"))

    ENABLE_EVAL_HOOK: bool = os.getenv("ENABLE_EVAL_HOOK", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    DATABASE_PATH: Path = Path(
        os.getenv("DATABASE_URL", "sqlite:///./starr_copilot.db").replace("sqlite:///", "")
    )
    if not DATABASE_PATH.is_absolute():
        DATABASE_PATH = BASE_DIR / DATABASE_PATH

    STORAGE_DIR: Path = Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "uploads")))
    if not STORAGE_DIR.is_absolute():
        STORAGE_DIR = BASE_DIR / STORAGE_DIR

    CACHE_DIR: Path = Path(os.getenv("CACHE_DIR", str(BASE_DIR / "cache")))
    if not CACHE_DIR.is_absolute():
        CACHE_DIR = BASE_DIR / CACHE_DIR

    DATASET_DIR: Path = BASE_DIR / "data" / "starr_claims"
    DEFAULT_OFFICER_NAME: str = os.getenv("DEFAULT_OFFICER_NAME", "Priya Nair")
    POLICIES_PATH: Path = Path(__file__).resolve().parent / "policies.json"
    FRONTEND_DIST_DIR: Path = BASE_DIR / "frontend" / "dist"


settings = Settings()
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
settings.CACHE_DIR.mkdir(parents=True, exist_ok=True)
(settings.CACHE_DIR / "extractions").mkdir(parents=True, exist_ok=True)
(settings.CACHE_DIR / "renders").mkdir(parents=True, exist_ok=True)
