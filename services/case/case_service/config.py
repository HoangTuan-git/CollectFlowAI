"""Cấu hình case-service (D15, docs/09 M4)."""
from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./case_dev.db"
    redis_url: str = ""
    identity_url: str = ""
    identity_jwks_url: str = ""
    ledger_url: str = ""            # sổ công nợ + Rule Engine (B2, B3) — số dư/khuyến nghị CHỈ hỏi ở đây
    customer_url: str = ""          # khách + hợp đồng + người phụ trách
    approval_url: str = ""          # đề xuất của hồ sơ (chi tiết, dashboard)
    payment_url: str = ""           # yêu cầu thanh toán của hồ sơ (chi tiết)
    kgrag_url: str = ""             # trạng thái đồ thị/chỉ mục (UC04)
    llm_gateway_url: str = ""       # trạng thái LLM (UC04) — không giữ khoá (B6)
    cors_origins: str = "http://localhost:5173"
    svc_client_id: str = "case"
    svc_client_secret: str = ""
    graph_sync: bool = True
    agent_mode: str = "rules"       # chỉ để hiển thị ở /admin/status (agent-service quyết thật)
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768
    as_of_date: date | None = None
    # Gửi thư cho khách (chủ dự án 03/12). smtp_host rỗng ⇒ tắt (route trả 409, không xếp hàng thư không gửi được).
    # Dev/demo: Mailpit — hộp thư sandbox giữ MỌI thư, KHÔNG chuyển ra ngoài (dữ liệu khách là giả lập).
    smtp_host: str = ""
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    # Gmail: SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, SMTP_STARTTLS=true, SMTP_USER/SMTP_PASSWORD = Gmail + App Password,
    # MAIL_FROM = cùng Gmail (Gmail không cho gửi dưới địa chỉ khác; tên hiển thị = "Tên nhân viên - GlauxFlow").
    mail_from: str = ""                    # rỗng ⇒ DEFAULT_FROM (letters.py)
    mail_domain: str = "glauxflow.local"   # phần sau @ của Message-ID
    # "nguoi_duyet" ⇒ CHẾ ĐỘ THỬ: thư không tới khách mà chuyển về email của người duyệt (khách demo là địa chỉ giả).
    mail_demo_redirect: str = ""
    # Demo: tài khoản nhân viên có email GIẢ (@demo.local) ⇒ CC / Reply-To / thư chế độ thử về địa chỉ này (chỉ đặt trong .env;
    # KHÔNG đổi email đăng nhập — nó duy nhất và dữ liệu demo/reset gắn theo nó).
    mail_demo_staff_email: str = ""
    # Demo cho người xem: MỌI thư gửi khách tới hộp thư này thay cho liên hệ (giả) của khách; liên hệ gốc ghi ở header + audit.
    # Chỉ đặt trong .env — KHÔNG ghi email thật vào dữ liệu demo (CSV commit lên git, reset demo ghi đè).
    mail_demo_customer_email: str = ""
    mail_sender_interval_s: float = 3.0


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
