"""Application configuration settings loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings(BaseSettings):
    APP_NAME: str = "QTransit — AI & Quantum Public Transport Platform"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = os.getenv("QTRANSIT_ENV", "development")
    DEMO_MODE: bool = os.getenv("QTRANSIT_DEMO_MODE", "true").lower() in ("1", "true", "yes")
    DATABASE_URL: str = os.getenv(
        "QTRANSIT_DATABASE_URL", f"sqlite:///{BASE_DIR / 'qtransit.db'}"
    )
    JWT_SECRET_KEY: str = os.getenv(
        "QTRANSIT_JWT_SECRET", "qtransit-dev-jwt-secret-override-via-env"
    )
    OTP_SECRET_KEY: str = os.getenv(
        "QTRANSIT_OTP_SECRET", "qtransit-dev-otp-secret-override-via-env"
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("QTRANSIT_ACCESS_TOKEN_EXPIRE_MINUTES", "720")
    )
    OTP_EXPIRE_MINUTES: int = int(os.getenv("QTRANSIT_OTP_EXPIRE_MINUTES", "5"))
    CORS_ORIGINS: str = os.getenv(
        "QTRANSIT_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8000",
    )
    MODEL_ARTIFACT_PATH: str = str(BASE_DIR / "backend" / "xgb_demand_model.json")

    model_config = {"extra": "ignore"}


settings = Settings()
