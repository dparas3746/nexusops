from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NexusOps – AI-Powered Enterprise Business Intelligence & Predictive Decision Platform"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"

    # Auth & Storage mode: "local" | "supabase"
    AUTH_MODE: str = "local"
    STORAGE_MODE: str = "local"

    # Database
    DATABASE_URL: str = "sqlite:///./nexusops.db"

    # Security
    JWT_SECRET: str = "nexusops-dev-secret-key-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_DATASET_BUCKET: str = "nexusops-datasets"
    SUPABASE_ARTIFACT_BUCKET: str = "nexusops-artifacts"

    # Storage & MLOps
    STORAGE_ROOT: str = "./storage"
    MLFLOW_TRACKING_URI: str = "file:./mlruns"

    # CORS & Upload limits
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    MAX_UPLOAD_MB: int = 50

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def storage_root_path(self) -> Path:
        p = Path(self.STORAGE_ROOT).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()

