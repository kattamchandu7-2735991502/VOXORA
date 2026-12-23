from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = "VOXORA"
    TAGLINE: str = "Every Voice Deserves to Be Heard."
    SECRET_KEY: str = os.getenv("SECRET_KEY", "voxora-dev-secret-key-change-in-production-9f8e7d6c5b4a")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"))

    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'voxora.db').as_posix()}")
    UPLOAD_DIR: Path = BASE_DIR / "uploads"

    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
        if o.strip()
    ]

    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini").lower().strip()
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gemini-2.0-flash").strip()
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

    SMTP_HOST: str = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM: str = os.getenv("SMTP_FROM", "no-reply@voxora.local").strip()

    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "twilio").lower().strip()
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_FROM_NUMBER: str = os.getenv("TWILIO_FROM_NUMBER", "").strip()
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "").strip()

    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    DEMO_MODE: bool = os.getenv("DEMO_MODE", "true").lower() in {"1", "true", "yes"}

    MAX_IMAGE_BYTES: int = 5 * 1024 * 1024
    MAX_AUDIO_BYTES: int = 10 * 1024 * 1024
    MAX_VIDEO_BYTES: int = 20 * 1024 * 1024
    MAX_ATTACHMENTS: int = 4

    @property
    def has_live_llm(self) -> bool:
        return bool(self.LLM_API_KEY)

    @property
    def has_smtp(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_USER and self.SMTP_PASSWORD)

    @property
    def has_sms(self) -> bool:
        return bool(self.TWILIO_ACCOUNT_SID and self.TWILIO_AUTH_TOKEN and self.TWILIO_FROM_NUMBER)

    @property
    def has_firebase_phone(self) -> bool:
        return bool(self.FIREBASE_PROJECT_ID)


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
