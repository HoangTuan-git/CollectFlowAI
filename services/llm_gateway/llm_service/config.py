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


settings = Settings()
