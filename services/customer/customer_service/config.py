"""Cấu hình customer-service (D15, docs/09 M4)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./customer_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""              # owners của nút đồ thị (B8: phạm vi theo hồ sơ — case-service quyết)
    svc_client_id: str = "customer"
    svc_client_secret: str = ""
    graph_sync: bool = True         # luồng nền chiếu nút Customer/Contract thành sự kiện graph.*


settings = Settings()
