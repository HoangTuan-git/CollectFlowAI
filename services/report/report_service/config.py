"""Cấu hình audit-report-service."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./report_dev.db"
    redis_url: str = ""
    identity_jwks_url: str = ""


settings = Settings()
