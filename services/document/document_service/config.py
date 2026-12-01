"""Cấu hình document-service (D15, docs/09 M2)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./document_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""                         # tra liên kết hồ sơ/hợp đồng/khách + phạm vi staff (B8) — case-service
    kgrag_url: str = ""                        # đọc đoạn đã tách để hiển thị chi tiết tài liệu
    svc_client_id: str = "document"
    svc_client_secret: str = ""
    as_of_date: date | None = None


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
