"""Cấu hình ứng dụng (pydantic-settings, đọc từ biến môi trường)."""
import secrets
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./collectflow_dev.db"
    # Rỗng ⇒ sinh ngẫu nhiên mỗi lần chạy (token cũ mất hiệu lực khi khởi động lại). Đặt JWT_SECRET khi triển khai.
    jwt_secret: str = ""
    jwt_expires_min: int = 480
    bcrypt_rounds: int = 12
    cors_origins: str = "http://localhost:5173"
    # Ngày "hôm nay" của nghiệp vụ; demo đặt AS_OF_DATE=2026-11-30
    as_of_date: date | None = None
    # Dùng ở lớp agent (H03), khai báo sẵn theo hợp đồng §0
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    # Trần lượt gọi Gemini mỗi phút (gói miễn phí: 15). 0 ⇒ tắt giới hạn.
    gemini_rpm: int = 15
    # Embedding cho Graph RAG (D11): model, số chiều (vector index Neo4j theo số này), trần CHUỖI/phút riêng
    # (gói miễn phí tính mỗi chuỗi trong lô là một request — đo ở M7)
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    gemini_embed_rpm: int = 90
    # P4 demo công khai: trần lượt gọi Gemini (generate + embed) mỗi ngày UTC, đếm từ llm_task_logs. 0 ⇒ tắt.
    gemini_daily_cap: int = 0
    # Knowledge Graph (D11–D13): Neo4j là bản chiếu; rỗng ⇒ không dùng đồ thị. GRAPH_SYNC=on bật worker nền.
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    graph_sync: bool = False
    agent_mode: str = "rules"
    agent_max_steps: int = 12


settings = Settings()
if not settings.jwt_secret:
    settings.jwt_secret = secrets.token_urlsafe(48)


def get_as_of() -> date:
    return settings.as_of_date or date.today()
