# 03 — Hợp đồng API (đề xuất)

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


Nguồn: thiết kế v1.0 mục 8.4, cộng thêm route nội bộ để các service nói chuyện với nhau. **Chưa endpoint nào tồn tại.**
Cột TT: 🔲 chưa làm · ✅ đã làm (cập nhật khi code). Lỗi trả theo RFC 7807 (`packages/shared/errors`).
Mọi route đều yêu cầu JWT, kể cả `/internal/*`.

> 02/12: ngoại lệ duy nhất được duyệt thêm là route công khai `GET /api/public/verify/{code}` (T1, đang hiện thực) — xem `07_hop_dong_mvp.md` §9.

## core-service (3101)

| TT | Method | Route | Quyền | Ghi chú |
| :-- | :-- | :-- | :-- | :-- |
| 🔲 | POST | `/api/auth/login` | công khai | trả JWT (`sub`, `role`, `approval_limit`) |
| 🔲 | GET/POST/PATCH | `/api/admin/users` | admin | UC01; Staff gọi ⇒ 403 + audit |
| 🔲 | POST | `/api/admin/imports` | admin | UC02, CSV; trả lỗi theo dòng; không ghi đè Payment đã xác minh |
| ✅ | POST | `/api/admin/cases/open-overdue?dry_run=` | admin | UC06 (M25): mở hồ sơ `HS-` cho hoá đơn quá hạn còn nợ (Rule Engine); mặc định xem trước |
| 🔲 | POST | `/api/admin/policies` | admin | UC03, tải lên + phiên bản; `approved` ⇒ phát sự kiện index |
| 🔲 | GET | `/api/cases` | cả hai | lọc hạn/khách/trạng thái/người phụ trách/số tiền; Staff chỉ thấy hồ sơ được giao |
| 🔲 | GET | `/api/cases/{id}` | cả hai | chi tiết + timeline + evidence + số dư tính từ Rule Engine |
| 🔲 | POST | `/api/cases/{id}/responses` | cả hai | ghi phản hồi khách hàng |
| 🔲 | POST | `/api/cases/{id}/evidence` | cả hai | thêm chứng cứ |
| 🔲 | GET | `/api/proposals?status=` | cả hai | hàng đợi duyệt |
| 🔲 | POST | `/api/proposals/{id}/approve` · `/reject` | theo hạn mức | **chạy lại Rule Engine**; vượt hạn mức ⇒ 403 + audit (TC-10) |
| 🔲 | POST | `/api/payment-requests` | sau duyệt hợp lệ | chống trùng theo invoice (TC-06) |
| 🔲 | GET | `/api/payment-requests/{id}` | cả hai | trạng thái |
| 🔲 | POST | `/api/payments/mock/callback` | mock adapter | idempotent theo `provider_ref` (TC-09) |
| 🔲 | GET | `/api/audit-logs` | admin / Staff theo hồ sơ | UC12 |
| 🔲 | GET | `/internal/cases/{id}` · `/internal/invoices/{id}/payments` · `/internal/customers/{id}/agreements` · `/internal/cases/{id}/timeline` | JWT người gọi | nguồn cho 4 tool đọc của agent |
| 🔲 | POST | `/internal/rules/cases/{id}/check` | JWT người gọi | Rule Engine: trả `{balance, flags[], guardrail_result: PASS/BLOCK/REQUIRE_APPROVAL, reasons[]}` |
| 🔲 | POST | `/internal/proposals` | JWT người gọi | agent tạo đề xuất; core **tự** chạy Rule Engine và lưu `rule_result` |
| 🔲 | POST | `/internal/proposals/{id}/submit` | JWT người gọi | DRAFT → PENDING_APPROVAL |

## agent-service (8101)

| TT | Method | Route | Ghi chú |
| :-- | :-- | :-- | :-- |
| 🔲 | POST | `/api/cases/{id}/investigate` | khởi động AgentRun (có thể kèm câu hỏi của Staff); trả `run_id` |
| 🔲 | GET | `/api/agent-runs/{id}` | trace + kết quả (mục 6.4) |
| 🔲 | GET | `/api/agent-runs/{id}/progress` | tiến độ theo bước cho UI |
| 🔲 | GET | `/api/health` | |

## kg-rag-service (8102)

| TT | Method | Route | Ghi chú |
| :-- | :-- | :-- | :-- |
| 🔲 | POST | `/internal/index` | nhận sự kiện từ outbox của core; chống trùng theo `eventId` |
| 🔲 | GET | `/internal/graph/cases/{id}` | tool `query_case_graph`; lọc theo phạm vi người gọi |
| 🔲 | POST | `/internal/policies/search` | tool `retrieve_policy`: `{query, as_of, scope}` ⇒ đoạn + tên tài liệu + phiên bản + trang/đoạn |
| 🔲 | GET | `/api/health` | |

## Hạn mức AI theo tháng (llm-gateway, 03/12)

Doanh nghiệp có MỘT hạn mức tổng (lượt gọi AI / tháng dương lịch, giờ VN); quản trị chia cho từng nhân viên. Đếm ở
llm-gateway (mỗi dòng `llm_task_logs`, kể cả lượt hỏng). Tổng = 0 ⇒ tắt. Hết ⇒ chặn AI, vẫn làm việc bằng Quy tắc / nhập tay.

| Route | Ai gọi | Ghi chú |
| :-- | :-- | :-- |
| `GET /api/admin/ai-quota` | admin (JWT người dùng) | tổng, đã chia, chưa chia, đã dùng, lượt hệ thống, từng nhân viên |
| `PUT /api/admin/ai-quota` `{monthly_total}` | admin | 422 nếu nhỏ hơn phần đã chia |
| `PUT /api/admin/ai-quota/users/{id}` `{monthly_quota}` | admin | 422 nếu tổng phần chia vượt hạn mức tổng |
| `GET /api/ai-quota/me` | mọi người dùng | `remaining = null` khi chưa bật |
| `GET /api/v1/quota/check?user_id=` | token dịch vụ `llm:usage` (nội bộ) | agent kiểm TRƯỚC lượt chạy LLM (không tốn lượt) |

**Bên gọi phải gửi `user_id`** trong body `/api/v1/generate|extract|embed` khi gọi THAY MẶT một người (agent: người chạy;
case: người tải biên lai). Không gửi ⇒ lượt hệ thống (chỉ trừ hạn mức tổng). Lỗi 429 mã `user_quota` / `company_quota`.

## Sự kiện outbox (core → kg-rag)

`CustomerUpserted`, `ContractUpserted`, `InvoiceUpserted`, `PaymentRecorded`, `CaseUpserted`, `EvidenceAdded`,
`PolicyVersionApproved`, `PolicyVersionRevoked`. Envelope 9 trường lấy theo `packages/shared/events/envelope.js`.
