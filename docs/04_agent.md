# 04 — Thiết kế Agent

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


Nguồn: thiết kế v1.0 mục 6, 10.3. Harness lấy từ NexisHire (`backend/agent-service/app/agent/harness/`), xem [PORTING.md](PORTING.md).

## 1. Chu trình (mục 6.2) → harness

| Pha | Trong harness | Kiểm soát bằng code |
| :-- | :-- | :-- |
| Understand | `context.build_messages` (lời dặn + hồ sơ trong phạm vi) | `RunContext.scope = {case_id}`; tool chỉ trong phạm vi |
| Plan / Execute | `loop.run_agent`: mô hình chọn tool, harness kiểm args theo schema (`tools.validate_args`) | giới hạn số bước + thời gian |
| Verify | Tool gọi Rule Engine ở core; `guard` chốt trích dẫn + chốt số liệu | Rule Engine có quyền phủ quyết |
| Replan | Vòng lặp tiếp tục khi tool trả cờ PENDING/gia hạn/tranh chấp | không có tool ghi tiền |
| Propose | Tool ghi = **đề xuất** (`ProposalStore`); người duyệt ở core | Staff duyệt tác động bên ngoài |

## 2. Gói công cụ `dieu_tra` (mục 6.3)

| Tool | Loại | Gọi | Trả về (tối thiểu) |
| :-- | :-- | :-- | :-- |
| `load_case(case_id)` | đọc | core `/internal/cases/{id}` | hồ sơ, hóa đơn, khách hàng (mã), người phụ trách, trạng thái |
| `inspect_payments(invoice_id)` | đọc | core `/internal/invoices/{id}/payments` | các payment theo trạng thái + `verified_at` |
| `retrieve_policy(query, context)` | đọc | kg-rag `/internal/policies/search` | đoạn + `doc_ref`, `version`, `effective_from/to`, trang/đoạn |
| `inspect_agreements(customer_id)` | đọc | core `/internal/customers/{id}/agreements` | gia hạn/chia đợt/ngoại lệ + trạng thái duyệt |
| `query_case_graph(case_id)` | đọc | kg-rag `/internal/graph/cases/{id}` | đường liên kết hợp đồng–hóa đơn–giao dịch–chứng cứ |
| `inspect_timeline(case_id)` | đọc | core `/internal/cases/{id}/timeline` | phản hồi + hành động trước |
| `check_rules(case_id)` | đọc | core `/internal/rules/cases/{id}/check` | số dư, cờ, PASS/BLOCK/REQUIRE_APPROVAL *(thêm so với 6.3, để pha Verify dùng đúng Rule Engine)* |
| `create_case_proposal(case_id, type, …)` | ghi có kiểm soát | core `/internal/proposals` | proposal DRAFT + `rule_result` |
| `submit_for_approval(proposal_id)` | ghi có kiểm soát | core `/internal/proposals/{id}/submit` | PENDING_APPROVAL |

**Không có** tool tạo payment request, đổi số dư hay đổi trạng thái thanh toán (mục 6.3, cuối trang 7).
Kiểu đề xuất (`type`): `collect_remaining`, `wait_verification`, `stop_reminder`, `request_evidence`, `escalate_approval`
(theo UC09). Danh sách này chốt ở P2.

## 3. Đầu ra một lần điều tra (mục 6.4)

```json
{ "case_id": "...", "agent_run_id": "...",
  "finding": ["sự kiện quan sát được — tách khỏi giả thuyết"],
  "evidence_refs": [{"type": "payment|invoice|policy|evidence", "id": "...", "version": "..."}],
  "uncertainties": ["..."],
  "recommended_action": {"type": "...", "amount": 0, "conditions": ["..."]},
  "guardrail_result": {"status": "PASS|BLOCK|REQUIRE_APPROVAL", "reasons": ["..."]},
  "tool_trace": [{"tool": "...", "ok": true, "ms": 0}] }
```
`guardrail_result` lấy **nguyên văn từ Rule Engine**, không để mô hình tự viết.

## 4. Guardrail (mục 10.3) → nơi chốt

| Guardrail | Chốt ở |
| :-- | :-- |
| Least privilege | core kiểm phạm vi theo JWT người gọi; agent chuyển tiếp JWT |
| Prompt injection | lời dặn đánh dấu văn bản khách/hợp đồng là dữ liệu; tool không nhận lệnh từ nội dung; `redact.py` |
| Data minimization | `redact.py` (che PII trước khi gửi LLM), log không lưu nội dung thô |
| Idempotency | core: khoá `(provider, provider_ref)` + Redis `cb:momo:<id>` |
| Human-in-the-loop | tool ghi chỉ tạo đề xuất; duyệt ở core |
| Audit | `tool_traces` (agent) + `audit_logs` (core) |
| Số liệu bịa | `guard` chốt số: số trong câu trả lời phải có trong dữ liệu tool |
