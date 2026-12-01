"""Cấu hình case-service (D15, docs/09 M4)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./case_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    ledger_url: str = ""            # sổ công nợ + Rule Engine (B2, B3) — số dư/khuyến nghị CHỈ hỏi ở đây
    customer_url: str = ""          # khách + hợp đồng + người phụ trách
    approval_url: str = ""          # đề xuất của hồ sơ (chi tiết, dashboard)
    payment_url: str = ""           # yêu cầu thanh toán của hồ sơ (chi tiết)
    kgrag_url: str = ""             # trạng thái đồ thị/chỉ mục (UC04)
    llm_gateway_url: str = ""       # trạng thái LLM (UC04) — không giữ khoá (B6)
    cors_origins: str = "http://localhost:5173"
    svc_client_id: str = "case"
    svc_client_secret: str = ""
    graph_sync: bool = True
    agent_mode: str = "rules"       # chỉ để hiển thị ở /admin/status (agent-service quyết thật)
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
