# 11 — Gửi thư giải trình cho khách qua email (03/12/2026)

Chủ dự án yêu cầu: nhân viên chỉ **đọc lại và duyệt**, hệ thống gửi thư. Trước đây thư giải trình chỉ là bản nháp để chép tay.

## Luồng

1. Lượt điều tra (agent, cả hai chế độ) soạn **bản nháp** `thu_giai_trinh` bằng code từ dữ liệu đã xác minh — như cũ.
2. Trang Điều tra, khung **Thư giải trình gửi khách**: tiêu đề + nội dung **sửa được** → **Duyệt và gửi email** → **Xác nhận gửi**.
3. `POST /api/cases/{id}/emails` `{subject, body, idempotency_key, agent_run_id?}` (case-service) → thư `QUEUED` + audit
   `letter_approved` (outbox, cùng giao dịch).
4. Luồng nền `LetterSender` (case-service) gửi SMTP → `SENT` (+ audit `letter_sent`) hoặc thử lại (30 s, 60 s, …); quá 5 lần ⇒
   `FAILED` (+ audit `letter_failed`). Thư kẹt `SENDING` quá 10 phút ⇒ gửi lại.
5. Trang theo dõi trạng thái; thư hiện ở **Dòng thời gian** của hồ sơ (`kind = letter`). `GET /api/cases/{id}/emails`.

## Bất biến (đừng phá)

- **Chỉ NGƯỜI gửi được** (JWT người dùng, phạm vi hồ sơ: staff không phải chủ ⇒ 404 + audit). Agent **không có tool gửi thư**;
  `thu_giai_trinh.tu_dong_gui` luôn `false`.
- **Người nhận = liên hệ ĐÃ LƯU** của khách (`Customer.contact_ref`, customer-service). API **không nhận** địa chỉ người nhận
  (trường `to` gửi lên bị bỏ qua) — chống gửi nhầm/mạo danh tới người ngoài. Giống OTP cổng khách.
- **Không gửi trong giao dịch ghi, không gửi trong request**: route hỏi customer-service trước, giao dịch chỉ ghi thư + audit.
- **Chống gửi trùng**: `idempotency_key` (trình duyệt sinh một lần cho mỗi bản nháp) duy nhất; luồng nền giành thư bằng
  `UPDATE … WHERE status = QUEUED` nên hai luồng không gửi trùng.
- **Thư không đổi tiền / số dư / trạng thái hồ sơ** (B1/B2) — có test.
- **CC nhân viên duyệt** (chủ dự án 03/12: thư "do hệ thống gửi" mà không có người thật thì lạ): To = khách, **Cc + Reply-To =
  email tài khoản của người bấm duyệt**, tên hiển thị người gửi = "Tên nhân viên - GlauxFlow". Email nhân viên là địa chỉ giả
  (`.local`, `.invalid`, `example.com`…) ⇒ bỏ CC/Reply-To, vẫn gửi khách. Địa chỉ người gửi luôn là hộp thư hệ thống
  (`MAIL_FROM`) — Gmail không cho gửi dưới địa chỉ của người khác.
- **Chế độ thử** `MAIL_DEMO_REDIRECT=nguoi_duyet`: thư KHÔNG tới khách mà tới email người duyệt, tiêu đề
  `[Thử nghiệm - thư gửi <khách>] …`, header `X-GlauxFlow-Original-To`. Người duyệt chưa có email thật ⇒ 409, không xếp hàng.
  Quyết định chốt lúc duyệt (`delivered_to`), audit ghi `che_do_thu`.
- Tên hiển thị **GlauxFlow**; bản nháp cũ còn chữ "CollectFlow" được frontend đổi sang GlauxFlow khi hiển thị/gửi.

## Hạ tầng

| Biến (case-service) | Mặc định | Ghi chú |
| :-- | :-- | :-- |
| `SMTP_HOST` | `mailpit` (compose dev) · rỗng trong code | rỗng ⇒ **tắt**: route trả 409, không xếp hàng thư không gửi được |
| `SMTP_PORT` | `1025` | |
| `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_STARTTLS` | rỗng / rỗng / `false` | Gmail: địa chỉ Gmail / **App Password** / `true` |
| `MAIL_FROM` | rỗng ⇒ `GlauxFlow - Bộ phận Công nợ <congno@glauxflow.local>` | Gmail: cùng địa chỉ với `SMTP_USER` |
| `MAIL_DEMO_REDIRECT` | rỗng | `nguoi_duyet` = chế độ thử |
| `MAIL_DEMO_CUSTOMER_EMAIL` | rỗng | demo cho người xem: MỌI thư gửi khách tới hộp thư này thay liên hệ (giả) của khách; audit ghi `khach_goc`. Dùng thay cho `MAIL_DEMO_REDIRECT` |
| `MAIL_DEMO_STAFF_EMAIL` | rỗng | demo: tài khoản có email GIẢ (@demo.local) ⇒ CC / Reply-To / thư thử về địa chỉ này. KHÔNG đổi email đăng nhập (duy nhất; `customers.csv`, seed/reset, test cụm gắn theo nó) |
| `MAIL_DOMAIN` | `glauxflow.local` | phần sau @ của Message-ID |

**Dùng Gmail:** bật Xác minh 2 bước → tạo App Password (https://myaccount.google.com/apppasswords) → điền `infrastructure/.env`
(hoặc `.env.prod`) theo khối mẫu cuối `.env.example` → `docker compose up -d --no-deps case`. Bí mật chỉ ở `.env` (gitignore).
Gmail thường ~500 thư/ngày; một số VPS chặn cổng 587 ⇒ thử trước khi demo. Tài khoản demo có email giả ⇒ muốn nhận CC/thư thử,
quản trị tạo tài khoản nhân viên bằng email thật (Cài đặt → Người dùng).

- **Mailpit** (`axllent/mailpit:v1.21`, compose dev): hộp thư SANDBOX nhận mọi thư, **không chuyển ra Internet** (dữ liệu khách là
  giả lập, địa chỉ `@example.invalid`). Xem thư: http://localhost:8025 (chỉ máy chạy cụm).
- Ô liên hệ `contact_ref` là chữ tự do: dữ liệu CF- chỉ có email, bộ giả lập HS- là "email · số điện thoại" ⇒ `letters.email_in`
  lấy email đầu tiên (lỗi tìm thấy 03/12: trước đó mọi hồ sơ HS- bị báo "chưa có email").
- Bảng mới `outgoing_letters` (migration `ca_0003`, chỉ thêm bảng; `ca_0004` thêm `cc_addr`, `from_name`, `delivered_to`).
- **Chưa làm**: lớp `docker-compose.prod.yml` / `ghcr.yml` chưa có Mailpit ⇒ trên VPS tính năng tắt (409) tới khi chọn SMTP;
  liên kết xác minh trong thư vẫn là đường dẫn tương đối `/verify` tới khi đặt `XAC_MINH_URL` (agent-service) = địa chỉ đầy đủ.

## Kiểm chứng (03/12/2026)

- `services/case/tests/test_letters.py` 14/14 (thêm CC/Reply-To, bỏ CC khi email giả, chế độ thử); toàn bộ case-service
  112 passed, 1 skipped; agent `test_thu_giai_trinh.py` 15/15.
- Sau CC: gửi thử qua Mailpit → From "Nhân viên tài chính (demo) - GlauxFlow", không Cc (tài khoản demo email giả) — đúng thiết kế.
- Gmail thật (03/12, cụm dev, chế độ thử `nguoi_duyet`): smtp.gmail.com:587 STARTTLS + App Password → `SENT` sau 1 lần thử,
  thư tới hộp thư của người duyệt (email demo). Lưu ý: tài khoản Gmail mới phải BẬT Xác minh 2 bước (có số điện thoại) thì mục
  App passwords mới hiện.
- Cụm dev qua api-gateway: duyệt-gửi CF-1003 → 201 `QUEUED`; gửi lại cùng khoá → cùng thư; ≤ 3 s sau `SENT` (1 lần thử);
  Mailpit nhận **1** thư, người gửi GlauxFlow, tới `lienhe03@example.invalid`, nội dung không còn "CollectFlow"; dòng thời gian
  có thư; không đăng nhập → 401; staff2 gửi hồ sơ của staff → 404. Thư kiểm thử mang dấu `[TEST-…]` ở tiêu đề.

## Định dạng thư + giảm khả năng vào Spam (03/12)

- Thư gửi dạng **multipart/alternative**: bản chữ thường = đúng văn bản nhân viên đã duyệt (băm ở `body_sha256`), bản HTML dựng
  **tất định** từ chính văn bản đó (`case_service/letter_html.py`): thẻ trắng kiểu kính trên nền xám nhạt theo bảng màu sáng của
  frontend, phần đầu thẻ chuyển màu nhẹ (xanh nhạt → trắng, có màu dự phòng), không logo/linh vật/ảnh, không chữ ẩn (preheader — dấu hiệu spam); mọi ký tự được escape, chỉ URL tuyệt đối http(s) thành liên kết; đoạn bắt đầu "Lưu ý" có khung nhấn.
- Header: `Message-ID` cùng miền với địa chỉ gửi (không còn `glauxflow.local`), có `Date`, `From` = đúng tài khoản SMTP đã xác thực
  (SPF/DKIM/DMARC của Gmail đạt), `Reply-To` = nhân viên.
- Phần code chỉ gỡ các dấu hiệu kỹ thuật. Tài khoản Gmail mới vẫn có thể vào Spam vài thư đầu: người nhận bấm **"Không phải thư rác"**
  và thêm địa chỉ gửi vào danh bạ. Gửi thật ở quy mô lớn ⇒ dùng tên miền riêng + dịch vụ gửi thư (SPF/DKIM theo miền).
- Tên người gửi cố định `Bộ phận Công nợ GlauxFlow` (khớp chữ ký), không ghép tên tài khoản nhân viên; nhân viên ở CC + Reply-To.
- **Việc còn treo (vùng K12 giữ):** mẫu thư của agent (`thu_giai_trinh.py`) vẫn in đường dẫn tương đối `/verify` khi `XAC_MINH_URL`
  chưa là địa chỉ đầy đủ ⇒ nên thay bằng câu "kiểm tra mã trên cổng xác minh của GlauxFlow" (đường dẫn cụt là dấu hiệu lừa đảo).
- Demo bằng Gmail: hộp nhận tạo bộ lọc *Từ: địa chỉ gửi ⇒ Không bao giờ gửi vào thư rác*; tránh gửi lặp cùng một nội dung.

## Gộp với luồng duyệt thư P4 (03/12, merge main)

- Duyệt thư = luồng P4 của agent-service (`/cases/{ref}/letters`, `/letters/{id}/approve|reject`; code kiểm số liệu). Gửi email =
  case-service, đường dẫn đổi thành **`/cases/{id}/emails`** (trước là `/letters`, trùng route P4 ở gateway).
- Chỉ thư `APPROVED` mới có nút **Gửi email cho khách**; khoá chống gửi trùng = `p4` + id thư ⇒ mỗi thư đã duyệt tối đa một email.
  Lượt chạy cũ chưa có thư P4 vẫn dùng khung soạn + gửi cũ (`LetterComposer`).
