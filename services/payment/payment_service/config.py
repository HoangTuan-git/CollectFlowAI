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
    # Cổng xác minh công khai: đường dẫn trang `/xac-minh/{mã}` cho khách (dev: Vite; prod: https://${DOMAIN})
    public_base_url: str = "http://localhost:5173"
    business_name: str = "CollectFlow Demo (doanh nghiệp giả lập)"
    verify_rate_limit: int = 20             # số lần tra mã tối đa mỗi IP trong một cửa sổ
    verify_rate_window_s: float = 600.0     # 10 phút
    # Trang thanh toán MOCK công khai (POST /public/pay/{mã}) để demo "khách quét mã ⇒ thanh toán". Mặc định BẬT vì đây là
    # MoMo MOCK (không có tiền thật). Với nhà cung cấp THẬT, route này bị thay bằng trang của cổng thanh toán + IPN đã ký
    # của nhà cung cấp — tắt (off) ⇒ 404.
    public_mock_pay_enabled: bool = True


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
