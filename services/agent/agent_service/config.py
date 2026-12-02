"""Cấu hình agent-service (D15, docs/09 M5)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./agent_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    case_url: str = ""              # API công cụ (/api/tools/*) — case-service (D15 M4)
    kgrag_url: str = ""
    document_url: str = ""
    approval_url: str = ""
    llm_gateway_url: str = ""       # lối ra DUY NHẤT tới Gemini (B6)
    gateway_url: str = ""           # api-gateway — eval gọi như người dùng thật (B9)
    svc_client_id: str = "agent"
    svc_client_secret: str = ""
    agent_mode: str = "rules"
    agent_max_steps: int = 12
    agent_parallel_tools: bool = True   # K10: tool CHỈ ĐỌC trong cùng một bước chạy đồng thời (False ⇒ tuần tự như cũ)
    agent_tool_workers: int = 4         # K10: số luồng tối đa cho một đợt tool đọc song song
    as_of_date: date | None = None
    xac_minh_url: str = "/xac-minh"   # trang công khai kiểm mã xác minh yêu cầu thanh toán (dẫn trong thư giải trình)
    # K11: điều tra HÀNG LOẠT (docs/07 §10) — hàng đợi nền trong agent-service
    agent_batch_worker: bool = True          # False ⇒ replica này không chạy lô (chỉ nhận API)
    agent_batch_worker_id: str = ""          # rỗng ⇒ hostname (container khởi động lại giữ hostname ⇒ tự nhận lại lô dở)
    agent_batch_max_items: int = 50          # số hồ sơ tối đa / lô
    agent_batch_calls_per_case: int = 7      # chế độ llm: max_calls mặc định = số này × số hồ sơ
    agent_batch_max_calls: int = 350         # trần cứng max_calls của một lô (llm)
    agent_batch_lease_s: int = 600           # khoá thuê lô (replica chết ⇒ replica khác nhận sau chừng này giây)
    agent_batch_token_margin_s: int = 120    # JWT còn ít hơn chừng này ⇒ coi như hết hạn, không bắt đầu mục mới
    agent_batch_poll_s: float = 2.0


settings = Settings()
