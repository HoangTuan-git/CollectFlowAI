# 08 — Thiết kế chuyển GlauxFlow (tên cũ CollectFlow AI) sang microservices (D15, phương án C)

> **Trạng thái: ĐÃ DUYỆT** (01/12/2026, S02; chủ dự án duyệt cả Q15a–g theo đề xuất). Kế hoạch chi tiết từng đợt: `docs/09_ke_hoach_chuyen_doi.md`.
> Đến khi duyệt và hoàn tất chuyển đổi, monolith hiện tại (D1′) vẫn là hệ thống chạy thật; mọi số đo M1–M25 thuộc monolith.
>
> Phạm vi: tách theo **ngữ cảnh nghiệp vụ** phủ đủ 12 Use Case, mỗi service một CSDL riêng, giao tiếp bằng HTTP (đồng bộ)
> và sự kiện qua broker (bất đồng bộ). Không tách thành đúng 12 service (mỗi UC một service), vì nhiều UC dùng chung dữ liệu:
> tách dữ liệu dùng chung ra hai nơi sẽ phá bất biến số dư (§3). Bảng ánh xạ UC → service ở §2.2.

## 1. Bất biến phải giữ nguyên (từ AGENTS.md)

Chuyển kiến trúc **không** được nới bất kỳ điều nào dưới đây. Mỗi bất biến có chỗ thực thi cụ thể trong thiết kế mới.

| # | Bất biến | Thực thi ở đâu sau khi tách |
| :-: | :-- | :-- |
| B1 | Agent không bao giờ thay đổi tiền | `agent-service` không có quyền gọi API ghi của `ledger`, `payment`; token dịch vụ của agent không mang scope ghi tiền; tool chỉ đọc hoặc tạo đề xuất (`approval-service`) |
| B2 | Số dư = nghĩa vụ − SUCCESS đã xác minh − điều chỉnh đã duyệt | Chỉ `ledger-service` tính số dư; service khác **không** tự tính, chỉ hỏi ledger hoặc đọc bản chiếu có ghi rõ là "để hiển thị" |
| B3 | Rule Engine một bản, gọi lại lúc thực thi | `rules/engine.py` chỉ nằm trong `ledger-service`; `approval-service` và `payment-service` gọi `POST /rules/check-action` **đồng bộ, ngay lúc duyệt/phát hành**, không dùng kết quả cũ, không chép engine |
| B4 | Phát hành payment request chỉ khi APPROVED + trong hạn mức + không có request đang mở; IPN lặp không cộng tiền hai lần | `payment-service`: chỉ mục duy nhất cho request đang mở theo hóa đơn + bảng inbox idempotency cho IPN; `ledger`: khoá duy nhất `(provider, provider_ref)` khi ghi giao dịch |
| B5 | Phê duyệt lưu người duyệt, thời điểm, chính sách (id + phiên bản), trạng thái trước/sau, căn cứ | `approval-service` lưu đủ; sự kiện `approval.decided` mang đủ các trường cho `audit` |
| B6 | Mọi lượt gọi LLM qua một gateway có log | `llm-gateway-service` là **nơi duy nhất** giữ khoá Gemini; `agent` và `kg-rag` (embedding) gọi qua HTTP; mạng nội bộ chặn ra Internet trừ gateway |
| B7 | Văn bản/phản hồi khách là dữ liệu không đáng tin | Giữ nguyên ở `agent-service` (nhãn `NHAN_KHONG_TIN`, kiểm trích dẫn, kiểm lệch có căn cứ) |
| B8 | Least privilege: staff chỉ thấy hồ sơ được giao | Đọc theo phạm vi hồ sơ **luôn đi qua `case-service`** (§4.3); service khác chỉ nhận token dịch vụ hoặc admin |
| B9 | Eval chạy như route thật | Eval gọi `agent-service` qua API gateway trên cả cụm, không gọi hàm nội bộ |
| B10 | Postgres là nguồn đúng, đồ thị là bản chiếu không mang tiền | `kg-rag` dựng đồ thị từ sự kiện của các service; vẫn không nhận số tiền/trạng thái thanh toán |

## 2. Các service

### 2.1 Danh sách

| Service | Sở hữu dữ liệu (bảng hiện tại) | Việc chính | CSDL |
| :-- | :-- | :-- | :-- |
| `api-gateway` | — | định tuyến `/api/*`, kiểm JWT sơ bộ, giới hạn nhịp, gắn `X-Request-Id` | — |
| `identity-service` | `users` | đăng nhập, phát JWT (RS256) + JWKS, vai trò, hạn mức duyệt, token dịch vụ | Postgres `identity_db` |
| `customer-service` | `customers`, `contracts` | dữ liệu khách/hợp đồng, người phụ trách, nhập CSV khách + hợp đồng | Postgres `customer_db` |
| `ledger-service` | `invoices`, `payments`, `adjustments`, `agreements`, `disputes` | **sổ công nợ + Rule Engine**: số dư, cờ, khuyến nghị, kiểm hành động/phê duyệt; nhập CSV hóa đơn/giao dịch/thoả thuận | Postgres `ledger_db` |
| `case-service` | `debt_cases`, `customer_responses`, `evidence` | hồ sơ, trạng thái, phản hồi + ý định khách (D14), chứng cứ, mở hồ sơ quá hạn (M25), **cổng đọc theo phạm vi hồ sơ** | Postgres `case_db` |
| `approval-service` | `proposals`, `approvals` | đề xuất, gửi duyệt, duyệt/từ chối có kiểm hạn mức + Rule Engine lúc thực thi | Postgres `approval_db` |
| `payment-service` | `payment_requests` (+ `ipn_inbox`) | phát hành payment request, MoMo **Mock**, nhận callback/IPN idempotent, báo giao dịch cho ledger | Postgres `payment_db` |
| `document-service` | `policy_documents`, `policy_versions`, `documents` | chính sách + phiên bản hiệu lực, tài liệu nghiệp vụ (tải, trích văn bản, duyệt, thu hồi) | Postgres `document_db` |
| `kg-rag-service` | `chunks`, đồ thị Neo4j | tách đoạn, embedding (qua llm-gateway), bản chiếu đồ thị, truy xuất neo đồ thị, dựng lại/kiểm đồ thị | Postgres `kgrag_db` + Neo4j |
| `agent-service` | `agent_runs`, `tool_traces` | harness, gói `dieu_tra`, 11 tool (gọi service bằng HTTP), chế độ quy tắc/LLM, eval | Postgres `agent_db` |
| `llm-gateway-service` | `llm_task_logs` | lối ra DUY NHẤT tới Gemini: generate + embed, log, ngân sách theo lượt chạy, giới hạn nhịp, trần ngày, hạn mức nhà cung cấp | Postgres `llm_db` |
| `audit-report-service` | `audit_logs` + bảng đọc cho báo cáo | nhận sự kiện audit của mọi service, nhật ký, thống kê/dashboard, trạng thái hệ thống (UC04) | Postgres `report_db` |
| `web` | — | React SPA (giữ nguyên), gọi `api-gateway` | — |

Hạ tầng: một cụm Postgres (mỗi service **một database + một user riêng**, không user nào đọc được DB của service khác),
Neo4j (chỉ `kg-rag`), broker sự kiện (§5, chờ chốt Q15b).

### 2.2 Ánh xạ Use Case → service

| UC | Tên | Service chính | Service phụ |
| :-- | :-- | :-- | :-- |
| UC01 | Tài khoản & phân quyền | identity | gateway |
| UC02 | Dữ liệu doanh nghiệp | customer, ledger (mỗi service nhập CSV phần mình sở hữu) | — |
| UC03 | Chính sách & điều khoản | document | kg-rag (lập chỉ mục) |
| UC04 | Cấu hình & tích hợp | llm-gateway (cấu hình LLM) | audit-report (gộp trạng thái) |
| UC05 | Theo dõi & tra cứu công nợ | ledger | case (lọc theo phạm vi), audit-report (danh sách tổng hợp) |
| UC06 | Hồ sơ quá hạn | case | ledger (quá hạn/số dư), customer (người phụ trách) |
| UC07 | Agent điều tra | agent | case, ledger, document, kg-rag, llm-gateway |
| UC08 | Phân tích phản hồi | case (lưu phản hồi + ý định) | agent (rút ý định) |
| UC09 | Lập phương án | approval (đề xuất) | agent, ledger (Rule Engine) |
| UC10 | Phê duyệt & payment request | approval → payment | ledger (Rule Engine lúc thực thi), identity (hạn mức) |
| UC11 | Xác minh thanh toán | payment → ledger | — |
| UC12 | Thống kê, báo cáo, lịch sử | audit-report | mọi service (phát sự kiện) |
| UC13 | Khách xác minh yêu cầu thanh toán (T1, 🚧 02/12) — tác nhân **Khách hàng (không tài khoản)** | payment (`GET /api/public/verify/{code}`) | api-gateway (route công khai duy nhất ngoài đăng nhập), audit-report |
| UC14 | Thư giải trình số dư (T2, 🚧 02/12) | agent (ghép bằng code, 0 lượt LLM) | case, ledger (số liệu đã xác minh) |
| UC15 | Kiểm tra ảnh biên lai (T3, 🚧 02/12) | case (đối chiếu bằng code) | llm-gateway (trích ảnh), ledger (chỉ đọc giao dịch) |

UC13–UC15 thuộc lớp hướng ra khách hàng, hợp đồng ở `docs/07_hop_dong_mvp.md` §9. Không thêm service mới.

## 3. Vì sao sổ công nợ và Rule Engine ở chung một service

Rule Engine cần **ảnh chụp nhất quán** của một hóa đơn: số tiền, hạn, giao dịch, điều chỉnh, thoả thuận, tranh chấp
(`services/snapshots.build_snapshot`). Nếu tách giao dịch hay thoả thuận ra service khác, mỗi lần tính số dư phải ghép dữ liệu
từ nhiều nơi có độ trễ khác nhau — đúng kiểu lệch âm thầm mà B2/B3 cấm. Vì vậy `ledger-service` giữ cả năm bảng và engine.

Hai đầu vào còn lại của snapshot nằm ngoài ledger và được **lấy đồng bộ lúc tính** (không dùng bản sao):

| Đầu vào | Nguồn | Cách lấy |
| :-- | :-- | :-- |
| `open_payment_requests` | payment-service | `GET /internal/invoices/{id}/open-requests` (token dịch vụ) |
| `customer_intents`, `customer_claims_paid` (phản hồi gần nhất, D14) | case-service | `GET /internal/invoices/{id}/latest-response` |

Một trong hai không trả lời được ⇒ ledger **trả lỗi 503**, không tính với giá trị mặc định. Lý do: thiếu `open_payment_requests`
mà coi là 0 có thể dẫn tới phát hành request trùng; thiếu ý định khách mà coi là rỗng có thể dẫn tới đề xuất thu tiền thay vì xác minh.
Agent nhận lỗi này sẽ trả lời "chưa đủ bằng chứng" (đúng hành vi hiện tại khi tool lỗi).

## 4. Giao tiếp đồng bộ (HTTP)

### 4.1 Xác thực

- `identity-service` ký JWT RS256, công bố khoá ở `/.well-known/jwks.json`. Mọi service **tự kiểm** chữ ký + hạn + vai trò
  (không tin header do gateway gắn). Claim: `sub`, `role`, `approval_limit` (chỉ để hiển thị — lúc duyệt vẫn hỏi identity).
- **Gọi thay người dùng:** tool của agent chuyển tiếp nguyên JWT của người dùng ⇒ service đích áp quyền như khi người dùng gọi
  trực tiếp (B8). Lượt chạy tối đa 80 giây, JWT sống 480 phút ⇒ không cần làm mới giữa chừng.
- **Gọi giữa service** (không thay người dùng): token dịch vụ ngắn hạn do identity phát (client credentials), mang `scope`
  cụ thể, ví dụ `ledger:read`, `ledger:payments:write` (chỉ payment-service có), `audit:write`. Route `/internal/*` chỉ nhận token dịch vụ.
- **Không xác thực (công khai):** chỉ `POST /api/auth/login` và (T1, 🚧 02/12) `GET /api/public/verify/{code}` của payment-service —
  chỉ đọc, giới hạn số lần tra theo IP, mọi lần tra có audit, không trả thông tin khách (docs/07 §9.2). Khách hàng của doanh
  nghiệp không có tài khoản; đây là lối vào duy nhất dành cho họ.

### 4.2 Hợp đồng API

Mỗi service công bố OpenAPI (FastAPI sinh sẵn) và lưu bản chốt ở `contracts/<service>.openapi.json`. Test hợp đồng (§8) so
lời gọi của bên dùng với bản chốt — đổi API mà không cập nhật hợp đồng ⇒ test đỏ.

Lời gọi đồng bộ quan trọng:

| Bên gọi → bên nhận | API | Khi nào |
| :-- | :-- | :-- |
| approval → ledger | `POST /rules/check-action {invoice_id, action, amount}` | lúc tạo đề xuất, lúc gửi duyệt, **lúc duyệt** |
| approval → identity | `GET /internal/users/{id}/approval-limit` | lúc duyệt (hạn mức có thể vừa đổi) |
| payment → ledger | `POST /rules/check-action` | **lúc phát hành** payment request |
| ledger → payment, case | xem §3 | mỗi lần tính snapshot |
| case → ledger | `POST /internal/invoices/evaluate` (theo lô) | mở hồ sơ quá hạn (M25), hiển thị số dư |
| agent → case/ledger/document/kg-rag/approval | API công khai, JWT người dùng | 11 tool |
| agent, kg-rag → llm-gateway | `POST /v1/generate`, `POST /v1/embed` (kèm `run_id`, ngân sách) | mọi lượt LLM |

Mọi lời gọi có hạn thời gian (mặc định 5 giây, LLM 60 giây), thử lại tối đa 2 lần chỉ cho thao tác **đọc** hoặc có khoá
idempotency; thao tác ghi không có khoá idempotency thì **không** tự thử lại.

### 4.3 Đọc theo phạm vi hồ sơ

Staff chỉ được thấy hồ sơ được giao. Để không phải chép luật phạm vi vào mọi service, đọc theo hồ sơ **luôn đi qua
`case-service`**: ví dụ `GET /cases/{id}/payments` — case-service kiểm người gọi là chủ hồ sơ (sai ⇒ audit + 404, như hiện nay),
rồi gọi ledger bằng token dịch vụ. API của ledger/document/payment dành cho admin hoặc token dịch vụ, không mở cho staff trực tiếp.
`kg-rag` lọc theo `owners` trên nút (như hiện tại), dữ liệu `owners` lấy từ sự kiện của case-service.

## 5. Giao tiếp bất đồng bộ (sự kiện)

### 5.1 Outbox + inbox ở mọi service

Mỗi service ghi sự kiện vào bảng `outbox` **trong cùng giao dịch** với thay đổi dữ liệu (mở rộng cơ chế `graph_outbox` +
`before_flush` đang chạy). Một luồng chuyển tiếp đẩy outbox lên broker (ít nhất một lần). Bên nhận ghi `event_id` vào bảng
`inbox` trong cùng giao dịch xử lý ⇒ nhận lặp thì bỏ qua (đúng một lần về hiệu quả).

Phong bì sự kiện: `{event_id, type, version, occurred_at, producer, aggregate_id, actor_id, data}`.

### 5.2 Danh mục sự kiện chính

| Sự kiện | Phát bởi | Ai nhận |
| :-- | :-- | :-- |
| `customer.upserted`, `contract.upserted` | customer | kg-rag, case |
| `invoice.upserted`, `payment.recorded`, `agreement.upserted`, `dispute.upserted`, `adjustment.approved` | ledger | kg-rag, audit-report |
| `case.opened`, `case.status_changed`, `case.response_added`, `case.intents_set` | case | kg-rag, audit-report |
| `proposal.created`, `proposal.submitted`, `approval.decided` | approval | payment (chỉ `approval.decided` = APPROVED), audit-report |
| `payment_request.issued`, `payment_request.settled` | payment | ledger (`settled` = SUCCESS), audit-report, kg-rag |
| `policy_version.approved`, `document.approved`, `document.revoked` | document | kg-rag |
| `agent_run.finished` | agent | audit-report, kg-rag |
| `audit.recorded` (kể cả lần bị từ chối quyền) | mọi service | audit-report |

Sự kiện cho kg-rag **không mang số tiền/trạng thái thanh toán** (B10) — trường tiền bị lược ở bộ chuyển cho đồ thị.

### 5.3 Broker — cần chốt (Q15b)

| Lựa chọn | Ưu | Nhược |
| :-- | :-- | :-- |
| **Redis Streams** (đề xuất) | một container nhẹ, consumer group + ack + giao lại tin chưa ack, đủ cho quy mô demo | ít công cụ quan sát; lưu trữ dài hạn kém Kafka |
| Kafka | nhóm đã dùng ở NexisHire, chuẩn công nghiệp, phát lại lịch sử | nặng (≥ 1 GB RAM), cấu hình nhiều |
| RabbitMQ | quen thuộc, giao diện quản trị | mô hình hàng đợi, phát lại khó hơn |

## 6. Luồng tiền qua nhiều service (saga)

### 6.1 Duyệt và phát hành payment request (UC10)

> **Sửa khi lập kế hoạch (01/12, docs/09 M3):** phát hành vẫn do NGƯỜI DÙNG bấm `POST /payment-requests` như monolith,
> không tự động theo sự kiện ở bước 4 dưới đây; payment-service kiểm APPROVED + hạn mức + Rule Engine lúc phát hành.

1. Staff/admin `POST approval/proposals/{id}/approve`.
2. approval-service: kiểm trạng thái đề xuất → hỏi identity hạn mức người duyệt → gọi `ledger /rules/check-approval`
   (snapshot tươi, §3). Bất kỳ bước nào lỗi ⇒ **từ chối**, không ghi APPROVED.
3. Ghi `Approval` + outbox `approval.decided(APPROVED, policy_id, policy_version, before/after, căn cứ)` trong một giao dịch (B5).
4. payment-service nhận sự kiện → gọi lại `ledger /rules/check-action(collect_remaining, amount)` → tạo payment request với
   khoá idempotency `approval_id`; chỉ mục duy nhất "một request đang mở mỗi hóa đơn" chặn trùng.
5. Phát `payment_request.issued`. Bước 4 thất bại (Rule Engine BLOCK vì dữ liệu đã đổi) ⇒ request **không** được tạo,
   phát `payment_request.rejected` kèm lý do ⇒ approval-service đánh dấu đề xuất cần xem lại.

### 6.2 Xác minh thanh toán (UC11)

1. MoMo Mock gọi `payment/ipn` → kiểm chữ ký → ghi `ipn_inbox(provider_ref)` (duy nhất) → request `SUCCESS` → outbox
   `payment_request.settled`, cùng giao dịch. IPN lặp ⇒ trùng khoá ⇒ trả 200, không làm gì thêm.
2. ledger nhận sự kiện → ghi `Payment(SUCCESS, verified_at)` với khoá duy nhất `(provider, provider_ref)` ⇒ lần hai bỏ qua.
3. **Khoảng trễ giữa bước 1 và 2:** request đã SUCCESS nhưng ledger chưa ghi giao dịch. Để không phát hành request mới
   trong khoảng này, payment-service tính request `SUCCESS` chưa được ledger xác nhận (`ledger_ack = false`) là **vẫn đang mở**
   khi trả `open-requests` (§3). Ledger ghi xong phát `payment.recorded` ⇒ payment-service đặt `ledger_ack = true`.
4. PENDING/FAILED không bao giờ phát `settled` (B2).

### 6.3 Đề xuất của agent

Agent chỉ gọi `approval-service` (`create`, `submit`). approval-service tự gọi Rule Engine. agent-service không có tool
duyệt hay phát hành (như hiện nay); thêm một lớp chặn ở hạ tầng: route duyệt của approval-service từ chối mọi lời gọi có
header `X-Agent-Run-Id`, nên kể cả khi sau này có ai thêm tool sai thì lời gọi duyệt từ agent vẫn bị chặn.

## 7. Agent, LLM và Graph RAG

- **agent-service:** giữ nguyên harness, prompt, kiểm lệch có căn cứ (Đợt 5), M18/M22/M24. Mỗi tool đổi từ gọi hàm sang gọi
  HTTP qua một client có hạn thời gian; lỗi HTTP ⇒ `{"error": ...}` cho mô hình như hiện nay. Chế độ quy tắc (A) cũng đi qua
  cùng các API ⇒ A và B so trên cùng đường dữ liệu.
- **llm-gateway-service:** chuyển nguyên `services/llm_gateway.py` (RateLimiter, ngân sách, trần ngày, `ProviderDailyQuota`,
  lùi 503). Ngân sách theo lượt chạy gửi kèm `run_id`; trần ngày giờ tính tập trung cho mọi service (trước đây chỉ một tiến trình).
- **kg-rag-service:** chuyển `graph/`, `rag/`, `services/graph.py`, `services/graph_rag.py`, `services/chunks.py`. Nguồn văn bản
  lấy từ document-service (sự kiện + `GET /internal/documents/{id}/text`). Dựng lại/kiểm đồ thị: gọi `GET /internal/export`
  (phân trang) của từng service rồi so số nút/cạnh như `rebuild_graph.py --check`.
- Neo4j hỏng ⇒ truy xuất rơi về tìm từ khoá ở document-service (giữ hành vi `tu_khoa_du_phong`).

## 8. Kiểm thử và đo

| Tầng | Nội dung | Ghi chú |
| :-- | :-- | :-- |
| Đơn vị | 167 test hiện tại chia về service sở hữu (Rule Engine → ledger, harness → agent, …) | số test sau khi chia phải ≥ 167 |
| Hợp đồng | mỗi cặp gọi ở §4.2 có test so với `contracts/*.openapi.json` | đổi API phải đổi hợp đồng |
| Tích hợp cụm | `docker compose` cả cụm: TC-01…TC-12, IPN lặp, phê duyệt vượt hạn mức, staff đọc hồ sơ không được giao, ledger tắt giữa chừng ⇒ không phát hành request | thay cho test API trong một tiến trình |
| Eval | `run_eval.py` gọi qua `api-gateway` (B9); đo lại đủ A/B: demo, tudo, vanban, truy xuất (≈ 400 lượt Gemini) | so với M21–M24; lệch ⇒ điều tra trước khi báo |
| Dữ liệu test | thực thể mang `[TEST]` + hậu tố ngẫu nhiên, như luật hiện tại | dọn được trên mọi DB |

## 9. Kế hoạch chuyển đổi (strangler — monolith chạy được suốt quá trình)

| Đợt | Việc | Xong khi |
| :-: | :-- | :-- |
| M0 | Nền: thư viện dùng chung `collectflow_common` (kiểm JWT, outbox/inbox, lỗi, log có `request_id` — **không chứa nghiệp vụ**), broker, api-gateway, compose nhiều DB, khung test hợp đồng | monolith chạy sau gateway, 167 test xanh |
| M1 | Tách `llm-gateway` + `identity` (ít phụ thuộc nhất) | eval E05 + tudo một lần qua gateway mới khớp M24/M13 |
| M2 | Tách `document` + `kg-rag` (đã có outbox) | truy xuất 20 câu khớp M11; đồ thị khớp |
| M3 | Tách `payment` + `approval` (saga tiền, rủi ro cao nhất) | TC-09…TC-11, IPN lặp, vượt hạn mức, Rule Engine BLOCK lúc phát hành — test cụm xanh |
| M4 | Tách `customer`, `case`; phần còn lại của monolith trở thành `ledger` | test cụm xanh, số dư 12 hồ sơ demo khớp trước/sau |
| M5 | Tách `agent` (tool → HTTP), `audit-report`; frontend chỉ gọi gateway | eval đủ A/B qua gateway |
| M6 | Prod: compose prod + Caddy, reset dữ liệu nhiều DB, cập nhật DEPLOY.md, AGENTS.md (mục ranh giới module) | cụm prod thử cục bộ đạt như M15 |

Mỗi đợt đi đủ bốn nhịp (Thiết kế → Hiện thực → Kiểm chứng bằng số → Ghi warroom) và có commit riêng.

## 10. Chi phí và rủi ro (nói thẳng)

- **Khối lượng:** ước 15–25 ngày làm việc cho M0–M6, chưa tính sửa lỗi phát sinh. Trong thời gian đó không nên thêm tính năng.
- **Tài nguyên:** 11 service Python (~120–200 MB mỗi cái) + Postgres + Neo4j + broker ⇒ máy chủ demo nên 4 vCPU / 8 GB RAM
  (monolith hiện cần 2 vCPU / 4 GB).
- **Lượt Gemini:** đo lại đủ A/B ≈ 400 lượt + các lần đo từng đợt ≈ 150 lượt.
- **Rủi ro lớn nhất:** luồng tiền qua nhiều service (§6). Giảm rủi ro bằng: Rule Engine gọi đồng bộ lúc thực thi, khoá duy nhất
  ở cả payment lẫn ledger, `ledger_ack`, và test cụm cho từng tình huống lỗi trước khi bỏ đường cũ trong monolith.
- **Độ trễ:** một lượt agent hiện gọi ~10 tool trong tiến trình; sau khi tách mỗi tool thêm 1–3 lời gọi HTTP nội bộ
  (vài chục ms), không đáng kể so với lượt LLM (giây).
- **Phương án lùi:** nhánh `monolith-final` (gắn tag trước M0) giữ bản đang đạt M21–M25 để demo nếu chuyển đổi chưa xong kịp hạn.

## 11. Cần chủ dự án chốt trước khi code

| Mã | Câu hỏi | Đề xuất |
| :-: | :-- | :-- |
| Q15a | Duyệt danh sách 12 service ở §2 (gộp theo ngữ cảnh, không tách đúng 12 UC) | duyệt |
| Q15b | Broker sự kiện | Redis Streams |
| Q15c | Ngôn ngữ | Python/FastAPI cho mọi service (tái dùng code, test) |
| Q15d | Kho mã | monorepo `services/<tên>/`, thư viện chung `libs/collectflow_common` |
| Q15e | CSDL | một cụm Postgres, mỗi service một database + user riêng |
| Q15f | Gắn tag `monolith-final` làm phương án lùi cho demo | có |
| Q15g | Thứ tự đợt M0–M6 ở §9 | duyệt |
