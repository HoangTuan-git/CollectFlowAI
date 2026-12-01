"""Cấu hình agent-service (D15, docs/09 M5)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./agent_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    monolith_url: str = ""          # API công cụ (/api/tools/*) — sau M4: case-service/ledger, đường dẫn giữ nguyên
    kgrag_url: str = ""
    document_url: str = ""
    approval_url: str = ""
    llm_gateway_url: str = ""       # lối ra DUY NHẤT tới Gemini (B6)
    gateway_url: str = ""           # api-gateway — eval gọi như người dùng thật (B9)
    svc_client_id: str = "agent"
    svc_client_secret: str = ""
    agent_mode: str = "rules"
    agent_max_steps: int = 12
    as_of_date: date | None = None


settings = Settings()
