"""Cấu hình ứng dụng (pydantic-settings, đọc từ biến môi trường)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./collectflow_dev.db"
    # D15 (docs/09 M1): đăng nhập/JWT do identity-service lo; monolith CHỈ kiểm JWT RS256 qua JWKS.
    identity_url: str = ""                     # vd http://identity:8000
    identity_jwks_url: str = ""                # vd http://identity:8000/.well-known/jwks.json
    llm_gateway_url: str = ""                  # vd http://llm-gateway:8000 — lối ra DUY NHẤT tới Gemini (B6)
    svc_client_id: str = "monolith"
    svc_client_secret: str = ""                # bí mật client dịch vụ (khớp SVC_SECRET_MONOLITH của identity)
    redis_url: str = ""                        # rỗng ⇒ không nhận sự kiện (test)
    cors_origins: str = "http://localhost:5173"
    # Ngày "hôm nay" của nghiệp vụ; demo đặt AS_OF_DATE=2026-11-30
    as_of_date: date | None = None
    # D15: khoá Gemini, nhịp, trần ngày nằm ở llm-gateway-service. Monolith chỉ cần biết model embedding + số chiều
    # (vector index Neo4j theo số này) — PHẢI khớp cấu hình của llm-gateway.
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    # Knowledge Graph (D11–D13): Neo4j là bản chiếu; rỗng ⇒ không dùng đồ thị. GRAPH_SYNC=on bật worker nền.
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    graph_sync: bool = False
    agent_mode: str = "rules"
    agent_max_steps: int = 12


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
