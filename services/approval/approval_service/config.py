"""Cấu hình approval-service (D15, docs/09 M3)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./approval_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""              # hồ sơ (phạm vi B8) + chuyển trạng thái hồ sơ (D15 M4)
    ledger_url: str = ""            # Rule Engine (B3) — gọi ĐỒNG BỘ lúc thực thi
    document_url: str = ""          # chính sách hiệu lực lúc duyệt (B5)
    svc_client_id: str = "approval"
    svc_client_secret: str = ""
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
