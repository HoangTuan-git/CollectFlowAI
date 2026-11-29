# 02 — Dữ liệu và máy trạng thái

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


Nguồn: thiết kế v1.0 mục 5.4, 7.1, 7.2, 7.4. Tên trường là **gợi ý**; chốt khi viết `schema.prisma` (P1).

## 1. Thực thể theo kho

### core_db (core-service)

| Thực thể | Trường chính | Ràng buộc bắt buộc |
| :-- | :-- | :-- |
| `User` | id, email, password_hash, role (`admin`/`finance_staff`), approval_limit, active | enum role đóng; **không** cho tự đăng ký admin |
| `Customer` | id, name_code, contact_ref, assigned_staff_id | |
| `Contract` | id, customer_id, start_date, end_date, terms_version | |
| `Invoice` | id, contract_id, invoice_no, amount, due_date, currency | `invoice_no` duy nhất; `amount ≥ 0` |
| `Payment` | id, invoice_id, provider, provider_ref, amount, status, verified_at | duy nhất `(provider, provider_ref)` chống trùng SUCCESS |
| `Agreement` | id, contract_id/invoice_id, type (`extension`/`installment`/`exception`), new_due_date, status, approved_by | chỉ `approved` + còn hiệu lực mới tác động lịch |
| `Adjustment` | id, invoice_id, amount, reason, approved_by | *(thêm so với 7.1, vì công thức số dư UC05 cần "điều chỉnh đã duyệt")* |
| `DebtCase` | id, invoice_id, owner_id, status, priority | duy nhất hồ sơ **đang mở** theo `invoice_id` (partial index) |
| `CustomerResponse` | id, case_id, text, channel, received_at | `text` là dữ liệu không đáng tin |
| `Evidence` | id, case_id, ref_type, ref_id, source, checksum | |
| `PolicyDocument` / `PolicyVersion` | id, doc_ref, version, effective_from/to, scope, status (`draft`/`approved`/`revoked`), file_ref | chỉ `approved` mới được index |
| `Proposal` | id, case_id, type, amount, reason, evidence_refs, agent_run_id, rule_result | |
| `Approval` | id, proposal_id, status, approver_id, policy_version_id, decided_at, note | |
| `PaymentRequest` | id, invoice_id, proposal_id, amount, status, provider_ref, issued_by | không quá 1 request `ISSUED/PENDING` mỗi invoice |
| `AuditLog` | id, actor_id, action, entity, entity_id, before, after, at | chỉ ghi thêm |
| `OutboxEvent` | id, topic, event_type, payload, status | ghi cùng transaction |

### agent_db (agent-service)

| Thực thể | Trường chính |
| :-- | :-- |
| `AgentRun` | id, case_id, user_id, status, started_at, finished_at, result (finding, evidence_refs, uncertainties, recommended_action, guardrail_result) |
| `ToolTrace` | id, run_id, step, tool, args, ok, error, output_ref, ms |
| `LlmTaskLog` | id, run_id, model, tokens_in/out, latency_ms, status, error |
| `EvalRun` | id, package, model, label, summary_json, created_at |

## 2. Máy trạng thái (mục 5.4)

**DebtCase:** `NEW → INVESTIGATING → {WAITING_EVIDENCE | DISPUTED | EXTENDED | PROPOSED} → IN_PAYMENT → RESOLVED → CLOSED`.
Có chứng cứ mới thì quay về `INVESTIGATING` được.

**Approval:** `DRAFT → PENDING_APPROVAL → {APPROVED | REJECTED}`. Chỉ `APPROVED` mới cho phát hành payment request.

**PaymentRequest:** `DRAFT → ISSUED → PENDING → {SUCCEEDED | FAILED | EXPIRED | CANCELLED}`.
Đang `PENDING` thì không tái phát hành.

**Payment:** `SUCCESS | PENDING | FAILED/UNKNOWN`. Chỉ `SUCCESS` có `verified_at` mới tính vào số đã thu.

> Viết mỗi máy trạng thái thành **một bảng chuyển hợp lệ trong code** (`src/services/rules/transitions.js`) kèm
> CHECK constraint khớp ở DB. *(NH: CHECK constraint thiếu trạng thái hệ thống `closed` chỉ lộ ra khi consumer hỏng.)*

## 3. Đồ thị (kg-rag, mục 7.2)

```
Customer -HAS_CONTRACT-> Contract -HAS_INVOICE-> Invoice -PAID_BY-> Payment
Invoice -HAS_CASE-> DebtCase -HAS_RESPONSE-> CustomerResponse
Contract -GOVERNED_BY-> PolicyVersion
DebtCase -SUPPORTED_BY-> Evidence
DebtCase -INVESTIGATED_IN-> AgentRun
Invoice -HAS_PAYMENT_REQUEST-> PaymentRequest
```
Mỗi cạnh có `source` (sự kiện/bản ghi sinh ra nó), `at`, `scope`. KG chỉ để **tìm đường liên kết**, không để xác nhận số dư.

## 4. Kiểm tra đầu vào khi nhập (mục 7.4)

`invoice_no` duy nhất; `amount ≥ 0`; `due_date` hợp lệ; `provider_ref` truy vết được; SUCCESS chống trùng;
PENDING không tự thành đã thu. **Thứ tự ưu tiên nguồn khi mâu thuẫn: còn mở (Q5).**
