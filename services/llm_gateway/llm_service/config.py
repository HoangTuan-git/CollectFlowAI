"""Cấu hình llm-gateway-service. ĐÂY LÀ NƠI DUY NHẤT đọc GEMINI_API_KEY trong cả hệ thống (B6, docs/08 §1)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./llm_dev.db"
    identity_jwks_url: str = "http://identity:8000/.well-known/jwks.json"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_rpm: int = 15
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    gemini_embed_rpm: int = 90
    gemini_daily_cap: int = 0
    # K19: khoá DỰ PHÒNG (tuỳ chọn, cùng model ⇒ embedding cùng không gian vector). Chỉ dùng khi khoá 1 gặp lỗi THUỘC NHÀ
    # CUNG CẤP; mọi trần của hệ thống (GEMINI_DAILY_CAP, max_calls, hạn mức AI tháng) áp cho TỔNG cả hai khoá.
    gemini_api_key_2: str = ""
    # Khoá lỗi TẠM THỜI (5xx/quá tải, 429 tốc độ kéo dài) nghỉ bấy nhiêu giây trước khi được thử lại. Hết quota ngày /
    # khoá bị từ chối ⇒ nghỉ theo thời gian nhà cung cấp báo, không có thì tới hết ngày UTC.
    gemini_key_cooldown_s: int = 300


settings = Settings()
