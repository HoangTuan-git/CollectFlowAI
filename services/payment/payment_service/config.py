"""Cấu hình payment-service (D15, docs/09 M3)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./payment_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""              # hồ sơ (phạm vi B8) + chuyển trạng thái hồ sơ (D15 M4)
    ledger_url: str = ""            # Rule Engine (B3) + ghi giao dịch vào sổ (B4)
    approval_url: str = ""          # đề xuất đã duyệt + người duyệt
    svc_client_id: str = "payment"
    svc_client_secret: str = ""
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
