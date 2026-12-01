"""Cấu hình ledger-service (D15, docs/09 M4) — sổ công nợ + Rule Engine."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./ledger_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""              # phản hồi gần nhất (snapshot, D14) + owners của nút đồ thị (B8)
    payment_url: str = ""           # số request đang mở (snapshot, B4)
    customer_url: str = ""          # mã hợp đồng ⇒ id khi nhập hoá đơn
    svc_client_id: str = "ledger"
    svc_client_secret: str = ""
    graph_sync: bool = True
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
