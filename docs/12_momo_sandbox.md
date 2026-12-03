# 12 — Thanh toán qua MoMo Sandbox (môi trường test công khai)

Từ 03/12/2026, nút **"Thanh toán qua MoMo"** trên trang `/verify` chuyển khách sang **trang test thật của MoMo**
(`test-payment.momo.vn`, không có tiền thật) khi payment-service bật `MOMO_MODE=sandbox`. Nếu chưa bật, trang dùng
MoMo MOCK như trước (khung xác nhận ngay trong trang). Q11 ở docs/06 đổi từ "mock xuyên suốt" sang "sandbox khi có khoá".

## Luồng

1. Khách tra mã xác minh → kết quả HỢP LỆ (ISSUED) → bấm **Thanh toán qua MoMo**.
2. `POST /api/public/momo/create {code}`: máy chủ tạo đơn MoMo `captureWallet` với **số tiền của yêu cầu**. Client không gửi số tiền.
   `orderId = {provider_ref}-{ms}`, nên mỗi lần thử có một orderId mới. Trang nhớ `{mã, orderId}` trong `sessionStorage` của tab rồi chuyển sang `payUrl`.
3. Khách trả trên trang MoMo (app MoMo Test / thẻ test). MoMo trả khách về `{PUBLIC_BASE_URL}/verify?…&orderId=…`.
4. Trang gọi `POST /api/public/momo/confirm {code, order_id}`. Máy chủ **tự hỏi MoMo** qua `/query` có ký HMAC; kết quả
   trên URL trả về không được tin. Nếu `resultCode 0`, đúng partner và đúng số tiền, máy chủ chạy `service.apply_result(SUCCESS)` (cùng đường với callback).
5. Song song, MoMo gọi `POST /api/public/momo/ipn` (kiểm chữ ký HMAC, trả 204). IPN chỉ tới được khi có địa chỉ công khai
   (VPS). Trên máy dev, bước 4 là đủ.

## Bất biến (đã có test: `services/payment/tests/test_momo.py`, 8 ca)

- Confirm và IPN lặp lại hoặc chạy đua thì ledger vẫn nhận **đúng 1** giao dịch (idempotent theo provider_ref).
- Khách huỷ hoặc thanh toán lỗi: **chỉ ghi audit**, request vẫn ISSUED và khách thử lại được. Khác với MOCK "fail" (FAILED hẳn).
- Số tiền MoMo báo lệch request, orderId thuộc request khác, hoặc chữ ký IPN sai thì **không ghi tiền**.
- Mã xác minh **không bao giờ** gửi sang MoMo (orderInfo chỉ có 2 ký tự gợi ý).
- `MOMO_MODE=off` thì cả 3 route trả 404 và trang tự quay về MOCK.

## Cấu hình (`infrastructure/.env`, `.env.prod`; KHÔNG commit)

| Biến | Ý nghĩa |
| :-- | :-- |
| `MOMO_MODE` | `sandbox` để bật, `off` (mặc định) để dùng MOCK |
| `MOMO_PARTNER_CODE` / `MOMO_ACCESS_KEY` / `MOMO_SECRET_KEY` | khoá test công khai trong mẫu chính thức `github.com/momo-wallet/payment` (python/MoMo.py) |
| `MOMO_IPN_URL` | trống thì dùng `{PUBLIC_BASE_URL}/api/public/momo/ipn` |

Gateway (`infrastructure/gateway/Caddyfile.dev`) mở thêm `/api/public/momo/*`. Caddyfile được mount vào container, nên sau khi sửa phải
`docker compose restart gateway` (admin API của Caddy đang tắt, không `caddy reload` được).

## Kiểm chứng 03/12

- `pytest services/payment`: 58 passed (gồm 8 ca MoMo, MoMo được giả lập).
- `MOMO_REQUEST_TYPE` (mặc định `payWithMethod`: khách chọn ví QR hoặc thẻ ATM test). `captureWallet`, `payWithATM` cũng được sandbox nhận.
- Từ container payment gọi sandbox thật: create `resultCode 0` + payUrl, query `1000` (chờ khách xác nhận).
- `POST /api/public/momo/create` qua gateway với mã đã trả (`CFDM-K9QX`) trả 409 "đã được thanh toán".
- **Chưa kiểm:** trả trọn vòng trên trang MoMo (cần một request ISSUED mới), chữ ký IPN với MoMo thật (cần VPS).
  Thứ tự trường của chữ ký IPN lấy theo tài liệu MoMo v2; developers.momo.vn chặn truy cập tự động nên chưa đối chiếu trực tiếp.

## Lưu ý

- Ledger vẫn ghi `provider = "momo_mock"` cho mọi giao dịch (events.settled). Kênh thật nằm trong audit
  (`kenh = momo_sandbox_confirm | momo_sandbox_ipn`).
- VPS: thêm 4 biến `MOMO_*` vào `.env.prod` (hoặc GitHub Secrets nếu `set_env_keys.py` nhận), rồi deploy bản mới.
