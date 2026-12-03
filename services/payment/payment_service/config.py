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
    agent_url: str = ""             # K12/P4: thư giải trình ĐÃ DUYỆT cho cổng tầng 2 (chỉ đọc); trống ⇒ thư luôn null
    svc_client_id: str = "payment"
    svc_client_secret: str = ""
    as_of_date: date | None = None
    # Cổng xác minh công khai: đường dẫn trang `/xac-minh/{mã}` cho khách (dev: Vite; prod: https://${DOMAIN})
    public_base_url: str = "http://localhost:5173"
    business_name: str = "GlauxFlow Demo (doanh nghiệp giả lập)"
    # Đặc tả bản nộp P1: khoá HMAC băm mã xác minh (DB chỉ lưu hash). Trống ⇒ khoá dev mặc định + cảnh báo (codes.py).
    verify_secret: str = ""
    verify_rate_limit: int = 10             # số lần tra mã tối đa mỗi IP trong một cửa sổ (đặc tả: 10 lần/phút)
    verify_rate_window_s: float = 60.0
    payment_window_days: int = 7            # hạn thanh toán của một yêu cầu tính từ lúc phát hành
    verify_grace_days: int = 7              # mã xác minh còn tra được tới hạn thanh toán + 7 ngày (đặc tả)
    # Đặc tả P2 — tầng 2 (mã + OTP). DEMO_SHOW_OTP=true: không gửi SMS thật, trả OTP để trang hiện khung "Mô phỏng SMS".
    demo_show_otp: bool = True
    otp_ttl_s: int = 300                    # OTP hết hạn sau 5 phút
    otp_max_failed: int = 5                 # sai 5 lần ⇒ khoá mã (không xin OTP được nữa; tầng 1 vẫn tra được)
    portal_token_ttl_s: int = 900           # token tầng 2: 15 phút, gắn với ĐÚNG MỘT yêu cầu thanh toán
    # Trang thanh toán MOCK công khai (POST /public/pay/{mã}) để demo "khách quét mã ⇒ thanh toán". Mặc định BẬT vì đây là
    # MoMo MOCK (không có tiền thật). Với nhà cung cấp THẬT, route này bị thay bằng trang của cổng thanh toán + IPN đã ký
    # của nhà cung cấp — tắt (off) ⇒ 404.
    public_mock_pay_enabled: bool = True
    # MoMo SANDBOX (môi trường test CÔNG KHAI của MoMo, captureWallet API v2 — momo.py). MOMO_MODE=sandbox + đủ 3 khoá ⇒ nút
    # "Thanh toán qua MoMo" chuyển khách sang trang test của MoMo; thiếu ⇒ trang dùng MoMo MOCK như cũ. Khoá CHỈ đặt trong .env.
    momo_mode: str = "off"                  # off | sandbox
    momo_endpoint: str = "https://test-payment.momo.vn/v2/gateway/api"
    momo_partner_code: str = ""
    momo_access_key: str = ""
    momo_secret_key: str = ""
    momo_ipn_url: str = ""                  # trống ⇒ {PUBLIC_BASE_URL}/api/public/momo/ipn (máy dev: MoMo không gọi tới được)
    momo_timeout_s: float = 30.0
    # payWithMethod: trang MoMo cho khách CHỌN ví (QR, app MoMo Test) hoặc thẻ ATM/thẻ quốc tế test — tiện demo nhất.
    # captureWallet: chỉ ví (QR). payWithATM: chỉ thẻ ATM nội địa (Napas test). Cả ba đã thử với sandbox 03/12 ⇒ resultCode 0.
    momo_request_type: str = "payWithMethod"


settings = Settings()


def get_as_of() -> date:
    return settings.as_of_date or date.today()
