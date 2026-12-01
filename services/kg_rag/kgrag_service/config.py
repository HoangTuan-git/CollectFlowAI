"""Cấu hình kg-rag-service (D15, docs/09 M2)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./kgrag_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    llm_gateway_url: str = ""                  # embedding đi qua llm-gateway (B6)
    case_url: str = ""                         # kiểm quyền hồ sơ (B8) + phép chiếu hồ sơ khi dựng lại
    ledger_url: str = ""                       # phép chiếu hoá đơn/giao dịch/thoả thuận/tranh chấp
    customer_url: str = ""                     # phép chiếu khách/hợp đồng
    document_url: str = ""
    approval_url: str = ""
    payment_url: str = ""
    agent_url: str = ""
    svc_client_id: str = "kg-rag"
    svc_client_secret: str = ""
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
