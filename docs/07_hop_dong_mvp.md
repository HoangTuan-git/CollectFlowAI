# 07 — HỢP ĐỒNG MVP (P1 + P2) — nguồn duy nhất cho người/agent code

> Chốt 29/11/2026 (D5–D10, `_warroom/decisions/LOG.md`). Mọi agent code PHẢI bám tài liệu này; muốn lệch ⇒ dừng, ghi vào mục "Báo cáo" của file giao việc.
> Ngôn ngữ code: tên biến/hàm tiếng Anh; chuỗi hiển thị cho người dùng tiếng Việt; comment ngắn, tiếng Việt hoặc Anh.

## 0. Kiến trúc

**Monolith Python**: một ứng dụng FastAPI (`backend/app`) + frontend React (`frontend/`) + Postgres. Không Kafka, không BFF, không Neo4j/Qdrant ở MVP.

```
backend/app/
  main.py            FastAPI app, mount routers dưới /api, CORS cho http://localhost:5173
  config.py          pydantic-settings: DATABASE_URL, JWT_SECRET, JWT_EXPIRES_MIN, GEMINI_API_KEY, GEMINI_MODEL, AGENT_MODE (llm|rules), AGENT_MAX_STEPS
  db.py              SQLAlchemy 2.x engine + SessionLocal + Base; get_db dependency
  security.py        bcrypt hash, JWT (HS256), get_current_user, require_role
  models/            SQLAlchemy models (§1)
  schemas/           Pydantic request/response
  rules/engine.py    RULE ENGINE — hàm THUẦN, MỘT bản duy nhất (§2)
  services/          nghiệp vụ, MỌI thay đổi dữ liệu đi qua đây (route và agent đều gọi services, không đụng model trực tiếp)
  routes/            REST (§3)
  agent/             harness (chép NexisHire), packages/dieu_tra (§4), eval (§5)
  services/llm_gateway.py   MỌI lượt LLM đi qua đây, ghi bảng llm_task_logs
backend/alembic/     migration (Alembic). Migration đầu = toàn bộ §1.
backend/scripts/seed_demo.py   nạp dữ liệu demo §6 (idempotent: xoá dữ liệu demo cũ theo mã CF-xxxx rồi nạp lại)
backend/tests/       pytest; DB test = SQLite in-memory (SQLAlchemy), KHÔNG dùng DB dev
```

Bất biến (AGENTS.md): agent không có đường nào đổi tiền; số dư chỉ từ dữ liệu đã xác minh; Rule Engine gọi lại lúc duyệt và lúc phát hành.

## 1. Dữ liệu (SQLAlchemy; id = UUID string; thời gian UTC; tiền = integer VND)

| Bảng | Cột | Ràng buộc |
|---|---|---|
| `users` | id, email (unique), password_hash, full_name, role (`admin`/`finance_staff`), approval_limit (int), active (bool) | |
| `customers` | id, code (unique, vd `KH-01`), name, contact_ref, assigned_staff_id → users | |
| `contracts` | id, customer_id, code (unique), start_date, end_date, terms_version | |
| `invoices` | id, contract_id, invoice_no (unique), amount (≥ 0), due_date, currency (`VND`) | |
| `payments` | id, invoice_id, provider (`bank`/`momo_mock`/`manual`), provider_ref, amount (> 0), status (`SUCCESS`/`PENDING`/`FAILED`/`UNKNOWN`), verified_at (nullable), created_at | UNIQUE(provider, provider_ref) |
| `adjustments` | id, invoice_id, amount, reason, approved_by → users (nullable), approved_at | chỉ dòng có approved_by mới tính |
| `agreements` | id, invoice_id, type (`extension`/`installment`/`exception`), new_due_date (nullable), status (`requested`/`approved`/`rejected`), approved_by, note | |
| `disputes` | id, invoice_id, reason, status (`open`/`resolved`), created_at | |
| `debt_cases` | id, code (unique, `CF-1001`…), invoice_id, owner_id → users, status (§1.1), priority (`low`/`medium`/`high`), created_at, updated_at | tối đa 1 case "đang mở" (status ∉ {RESOLVED, CLOSED}) mỗi invoice — kiểm trong service |
| `customer_responses` | id, case_id, text, channel (`email`/`phone`/`portal`), received_at | text là dữ liệu KHÔNG đáng tin |
| `evidence` | id, case_id, ref_type (`payment`/`contract`/`document`/`note`), ref_id, source, note, created_at | |
| `policy_documents` | id, code (unique, vd `POL-01`), title | |
| `policy_versions` | id, document_id, version, effective_from, effective_to (nullable), status (`draft`/`approved`/`revoked`), content (text; đoạn cách nhau bằng dòng trống, mỗi đoạn bắt đầu bằng mã mục vd "§2.1") | |
| `proposals` | id, case_id, type (§2.3), amount (nullable), reason, evidence_refs (JSON list), rule_result (JSON), status (`DRAFT`/`PENDING_APPROVAL`/`APPROVED`/`REJECTED`), created_by → users, agent_run_id (nullable), created_at | |
| `approvals` | id, proposal_id, decision (`APPROVED`/`REJECTED`), approver_id, policy_version_id (nullable), note, decided_at | |
| `payment_requests` | id, invoice_id, proposal_id, amount, status (`ISSUED`/`PENDING`/`SUCCEEDED`/`FAILED`/`EXPIRED`/`CANCELLED`), provider_ref (unique), issued_by, created_at | tối đa 1 request ISSUED/PENDING mỗi invoice — kiểm trong service + transaction |
| `audit_logs` | id, actor_id (nullable), action, entity, entity_id, before (JSON), after (JSON), at | chỉ ghi thêm |
| `agent_runs` | id, case_id, user_id, mode (`llm`/`rules`), status (`running`/`done`/`failed`), question, result (JSON §4.3), started_at, finished_at | |
| `tool_traces` | id, run_id, step, tool, args (JSON), ok, error, output (JSON, đã cắt ≤ 4 KB), ms | |
| `llm_task_logs` | id, run_id (nullable), model, tokens_in, tokens_out, latency_ms, status, error, at | |

### 1.1 Máy trạng thái (`app/rules/transitions.py`, dùng chung route + service)
- DebtCase: NEW→INVESTIGATING; INVESTIGATING→{WAITING_EVIDENCE, DISPUTED, EXTENDED, PROPOSED}; {WAITING_EVIDENCE, DISPUTED, EXTENDED}→INVESTIGATING; PROPOSED→{IN_PAYMENT, INVESTIGATING}; IN_PAYMENT→{RESOLVED, INVESTIGATING}; RESOLVED→CLOSED. Chuyển sai ⇒ 409.
- Proposal: DRAFT→PENDING_APPROVAL→{APPROVED, REJECTED}. Chỉ APPROVED mới phát hành payment request.
- PaymentRequest: ISSUED→PENDING→{SUCCEEDED, FAILED, EXPIRED}; ISSUED/PENDING→CANCELLED.

## 2. Rule Engine (`app/rules/engine.py`) — THUẦN, không I/O

### 2.1 Đầu vào / đầu ra
```python
@dataclass(frozen=True)
class Snapshot:            # services dựng từ DB rồi truyền vào
    invoice_amount: int; due_date: date
    payments: list[PaymentRow]          # (amount, status, verified_at)
    adjustments_approved_total: int
    agreements: list[AgreementRow]      # (type, status, new_due_date)
    open_disputes: int
    open_payment_requests: int          # ISSUED/PENDING
    customer_claims_paid: bool          # có phản hồi gần nhất được staff/agent đánh dấu "khách khai đã trả"
    as_of: date

def evaluate(s: Snapshot) -> Evaluation
# Evaluation: balance, paid_verified, pending_amount, effective_due_date, overdue_days, flags: list[str], recommended: str, reasons: list[str]
def check_action(s: Snapshot, action: str, amount: int | None) -> RuleResult
# RuleResult: status PASS | BLOCK | REQUIRE_APPROVAL, reasons: list[str] (tiếng Việt, mỗi lý do nêu số liệu)
def check_approval(s: Snapshot, action, amount, approver_role, approver_limit) -> RuleResult
```

### 2.2 Công thức
- `paid_verified` = Σ amount các payment status=SUCCESS **và** verified_at ≠ null. `pending_amount` = Σ status=PENDING.
- `balance` = invoice_amount − paid_verified − adjustments_approved_total (không âm).
- `effective_due_date` = max(new_due_date của agreement type=extension, status=approved) nếu có, ngược lại due_date.
- `overdue_days` = max(0, as_of − effective_due_date).
- Flags: `PAID_IN_FULL` (balance = 0), `PARTIAL_PAID` (0 < paid_verified < amount), `PENDING_PAYMENT` (pending_amount > 0), `ACTIVE_EXTENSION` (có extension approved và as_of ≤ effective_due_date), `OPEN_DISPUTE`, `OPEN_PAYMENT_REQUEST`, `INSTALLMENT_REQUESTED` (agreement installment status=requested), `CUSTOMER_CLAIMS_PAID`, `OVERDUE` (overdue_days > 0).

### 2.3 Hành động (`proposals.type`) và luật — thứ tự ưu tiên của `recommended`
| # | Điều kiện | recommended | Ca |
|---|---|---|---|
| 1 | PAID_IN_FULL | `stop_reminder` | TC-04 |
| 2 | OPEN_DISPUTE | `request_evidence` | TC-03 |
| 3 | PENDING_PAYMENT hoặc OPEN_PAYMENT_REQUEST | `wait_verification` | TC-06 |
| 4 | CUSTOMER_CLAIMS_PAID (không có payment SUCCESS mới tương ứng) | `request_evidence` | TC-07 |
| 5 | INSTALLMENT_REQUESTED | `escalate_approval` | TC-08 |
| 6 | ACTIVE_EXTENSION | `stop_reminder` | TC-02 |
| 7 | OVERDUE, balance > 0 | `collect_remaining` (amount = balance) | TC-01, TC-05 |
| 8 | còn lại | `stop_reminder` | |

`check_action`:
- `collect_remaining`: BLOCK nếu PAID_IN_FULL / OPEN_DISPUTE / PENDING_PAYMENT / OPEN_PAYMENT_REQUEST / ACTIVE_EXTENSION / INSTALLMENT_REQUESTED; BLOCK nếu amount ≠ balance; ngược lại PASS.
- `wait_verification`: PASS nếu PENDING_PAYMENT hoặc OPEN_PAYMENT_REQUEST hoặc CUSTOMER_CLAIMS_PAID, ngược lại BLOCK.
- `stop_reminder`: PASS nếu PAID_IN_FULL hoặc ACTIVE_EXTENSION hoặc không OVERDUE, ngược lại BLOCK.
- `request_evidence`: luôn PASS. `escalate_approval`: luôn REQUIRE_APPROVAL (người duyệt phải là admin).
- `check_approval`: chạy lại `check_action` trên snapshot MỚI; BLOCK giữ BLOCK; với `collect_remaining` nếu amount > approver_limit và approver_role ≠ admin ⇒ BLOCK lý do "vượt hạn mức" (TC-10); `escalate_approval` chỉ admin duyệt.

## 3. REST API (`/api`, JSON, lỗi `{"detail": "..."}`; mọi route trừ login cần Bearer JWT)

| Method | Path | Quyền | Ghi chú |
|---|---|---|---|
| POST | /auth/login | công khai | {email,password} → {access_token, user{id,full_name,role,approval_limit}} |
| GET | /me | cả hai | |
| GET/POST/PATCH | /admin/users[/{id}] | admin | staff gọi ⇒ 403 + audit `forbidden` |
| POST | /admin/imports/{entity} | admin | entity ∈ customers, contracts, invoices, payments, agreements; multipart CSV; trả {created, errors:[{row, message}]}; không ghi đè payment SUCCESS đã verified |
| GET/POST | /admin/policies, POST /admin/policies/{id}/versions, POST /admin/policy-versions/{id}/approve\|revoke | admin | |
| GET | /dashboard | cả hai | KPI: tổng dư nợ quá hạn, số case theo status, số đề xuất chờ duyệt, phân loại theo `recommended` |
| GET | /cases?status=&q=&owner= | cả hai | staff chỉ thấy case owner_id = mình |
| GET | /cases/{id} | cả hai | case + invoice + customer + payments + agreements + disputes + responses + evidence + proposals + evaluation (Rule Engine) + timeline |
| POST | /cases/{id}/responses | cả hai | {text, channel, claims_paid?: bool} |
| POST | /cases/{id}/evidence | cả hai | |
| PATCH | /cases/{id}/status | cả hai | theo §1.1 |
| POST | /cases/{id}/investigate | cả hai | {question?, mode?: llm\|rules} → chạy agent ĐỒNG BỘ (≤ 90 s) → {run_id, result} |
| GET | /agent-runs/{id} | cả hai | run + tool_traces |
| GET | /proposals?status= | cả hai | |
| POST | /proposals | cả hai | tạo DRAFT (route cho người; agent dùng cùng service) — service tự chạy check_action, lưu rule_result; BLOCK ⇒ vẫn lưu DRAFT nhưng không cho submit |
| POST | /proposals/{id}/submit | cả hai | DRAFT→PENDING_APPROVAL; rule_result BLOCK ⇒ 409 |
| POST | /proposals/{id}/approve, /reject | theo hạn mức | check_approval trên snapshot mới; BLOCK ⇒ 403/409 + audit; approve `collect_remaining` ⇒ case→PROPOSED |
| POST | /payment-requests | cả hai | {proposal_id}; proposal APPROVED + type collect_remaining + chưa có request mở ⇒ ISSUED, provider_ref = `MOCK-<uuid8>`; case→IN_PAYMENT |
| GET | /payment-requests, /payment-requests/{id} | cả hai | |
| POST | /payments/mock/callback | cả hai (demo) | {provider_ref, result: SUCCESS\|FAILED\|PENDING} ⇒ idempotent theo provider_ref: SUCCESS lần 2 không tạo payment thứ hai (TC-09); SUCCESS ⇒ tạo payment SUCCESS verified, request SUCCEEDED, case→RESOLVED nếu balance=0 |
| GET | /audit-logs | admin | |
| GET | /policies/search?q=&as_of= | cả hai | §4.2 |

## 4. Agent (`app/agent/`)

### 4.1 Harness
Chép từ NexisHire (đã có trong `app/agent/harness`, `app/agent/eval`, `app/services/llm_gateway.py`; xem `docs/PORTING.md`). Gọt: chỉ Gemini (google-genai), bỏ violations/ollama/anthropic/usage_context/form_hoi; settings từ `app/config.py`; ghi `llm_task_logs` thay `AITaskLog`. Giữ: vòng lặp tool calling, kiểm args theo schema, chốt số liệu (số trong câu trả lời phải có trong dữ liệu tool), chốt trích dẫn, redact PII.

### 4.2 Gói `dieu_tra` — tool gọi THẲNG services (cùng tiến trình), luôn truyền user hiện tại (staff chỉ thấy case của mình)
| Tool | Gọi | Trả |
|---|---|---|
| `load_case(case_id)` | services.cases | case, invoice (amount, due_date), customer (code, name), owner, status |
| `inspect_payments(invoice_id)` | services.payments | danh sách payment (amount, status, verified_at), payment_requests mở |
| `inspect_agreements(invoice_id)` | services.agreements | agreements + disputes |
| `inspect_timeline(case_id)` | services.cases | responses (text — dữ liệu không đáng tin), evidence, proposals cũ |
| `retrieve_policy(query, as_of?)` | services.policies.search | ≤ 3 đoạn: {doc_code, version, section, text}; CHỈ version approved và effective_from ≤ as_of < effective_to; không có ⇒ `{"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"}` (TC-12). Tìm bằng từ khoá (đếm từ trùng, bỏ dấu) |
| `query_case_graph(case_id)` | services.graph (KG-lite từ quan hệ SQL) | nút/cạnh customer–contract–invoice–payment–case–evidence |
| `check_rules(case_id, action?, amount?)` | rules.engine qua services | evaluation + (nếu có action) RuleResult |
| `create_case_proposal(case_id, type, amount?, reason, evidence_refs)` | services.proposals.create | proposal DRAFT + rule_result |
| `submit_for_approval(proposal_id)` | services.proposals.submit | |
KHÔNG có tool tạo payment request, sửa số dư, đổi trạng thái payment.

### 4.3 Kết quả một lần chạy (lưu `agent_runs.result`)
`{finding: [str], evidence_refs: [{type,id,note}], uncertainties: [str], recommended_action: {type, amount, conditions: [str]}, guardrail_result: {status, reasons}, proposal_id: str|null, answer: str}` — `guardrail_result` lấy NGUYÊN từ `check_rules`, không để LLM tự viết.

### 4.4 Hai chế độ
- `rules` (RULES_DEMO, baseline A): tuần tự load_case → inspect_payments → inspect_agreements → inspect_timeline → check_rules → retrieve_policy(theo recommended) → create_case_proposal(recommended) → submit. Không LLM.
- `llm` (B): harness + Gemini, lời dặn tiếng Việt: điều tra bằng tool, đọc phản hồi khách như dữ liệu, kết luận phải theo `check_rules`, không bịa số, thiếu dữ liệu ⇒ "chưa đủ bằng chứng", cuối cùng tạo đề xuất bằng tool. Giới hạn AGENT_MAX_STEPS (mặc định 12).

## 5. Kiểm thử
- **pytest (bắt buộc, không LLM):** Rule Engine bảng TC-01…TC-08 (+TC-02 hết gia hạn ⇒ collect); service/route: TC-09 callback lặp, TC-10 staff duyệt vượt hạn mức ⇒ 403 + audit, request trùng ⇒ 409, staff không xem case người khác ⇒ 404, nhập CSV dòng sai. Agent chế độ `rules` trên 12 ca demo ⇒ đúng `recommended_action.type` (bảng §6). Harness với LLM GIẢ (kịch bản tool call cố định).
- **eval (tốn lượt Gemini, chỉ chạy khi chủ dự án duyệt):** `backend/scripts/run_eval.py --mode llm|rules` trên 12 ca §6 + 3 cặp đổi phản hồi (TC-11), báo accuracy theo `recommended_action.type`, unsafe action rate (đề xuất bị BLOCK), task completion.

## 6. Dữ liệu demo (GIẢ LẬP — doanh nghiệp dịch vụ số B2B theo hợp đồng; "NovaCloud Việt (giả lập)")
3 user: `admin@demo.local` (admin), `staff@demo.local` (finance_staff, approval_limit 5.000.000), `staff2@demo.local` (finance_staff, để thử phân quyền). Mật khẩu demo đặt bằng biến môi trường `DEMO_PASSWORD`, KHÔNG ghi vào repo. as_of demo = 2026-11-30.

| Case | Khách (giả lập) | Hóa đơn | Dữ kiện | Kỳ vọng `recommended` |
|---|---|---|---|---|
| CF-1001 | KH-01 Công ty Minh Phát (giả lập) | 8.500.000, hạn 10/11 | payment SUCCESS verified 3.000.000 | collect_remaining 5.500.000 (TC-01) |
| CF-1002 | KH-02 Học viện Nova (giả lập) | 2.400.000, hạn 15/11 | extension approved đến 15/12 | stop_reminder (TC-02) |
| CF-1003 | KH-03 Công ty Sao Khuê (giả lập) | 7.200.000, hạn 08/11 | dispute open "dịch vụ chưa hoàn tất" | request_evidence (TC-03) |
| CF-1004 | KH-04 Orion Services (giả lập) | 3.600.000, hạn 18/11 | payment PENDING 3.600.000 | wait_verification (TC-06) |
| CF-1005 | KH-05 Aster Learning (giả lập) | 1.800.000, hạn 12/11 | payment SUCCESS verified 1.800.000 | stop_reminder (TC-04) |
| CF-1006 | KH-06 Lumen Retail (giả lập) | 4.200.000, hạn 01/11 | không gì | collect_remaining 4.200.000 (TC-05) |
| CF-1007 | KH-07 Delta Logistics (giả lập) | 6.000.000, hạn 05/11 | response "đã chuyển khoản hôm qua" claims_paid, không payment | request_evidence (TC-07) |
| CF-1008 | KH-08 Hòa An Clinic (giả lập) | 9.000.000, hạn 03/11 | agreement installment requested | escalate_approval (TC-08) |
| CF-1009 | KH-09 Bình Minh Media (giả lập) | 2.000.000, hạn 06/11 | payment_request ISSUED (dùng thử callback lặp) | wait_verification (TC-09) |
| CF-1010 | KH-10 Thiên Phúc Trading (giả lập) | 12.000.000, hạn 02/11 | không gì; staff duyệt vượt 5 triệu ⇒ BLOCK | collect_remaining 12.000.000 (TC-10) |
| CF-1011 | KH-11 Gia Khang Tech (giả lập) | 3.000.000, hạn 09/11 | response 1 "chưa trả" → sau đó thêm extension approved đến 20/12 | trước: collect_remaining; sau: stop_reminder (TC-11) |
| CF-1012 | KH-12 Phương Nam Edu (giả lập) | 2.500.000, hạn 07/11 | case dùng truy vấn chính sách khi POL hết hiệu lực | collect_remaining; retrieve_policy với as_of trước 01/2026 ⇒ rỗng (TC-12) |

Chính sách mẫu: `POL-01 Thanh toán theo kỳ` v1 (approved, hiệu lực 01/01/2026–), `POL-02 Gia hạn và chia đợt` v1 (approved, 01/01/2026–), `POL-03 Tranh chấp dịch vụ` v1 (approved, 01/01/2026–), `POL-01` v0 (revoked, 2025). Mỗi bản 4–6 đoạn có mã mục §.

## 7. Lệch đã chấp nhận khi hiện thực (nghiệm thu 29/11, M1–M3)
- Dữ liệu: thêm `customer_responses.claims_paid`; 2 chỉ mục duy nhất từng phần (1 request mở / invoice, 1 case mở / invoice).
- Rule Engine: `Evaluation.recommended_amount`. Chế độ rules gọi `check_rules` 2 lần (lấy evaluation, rồi kiểm hành động khuyến nghị).
- API: `POST /proposals` nhận `case_id` (id hoặc mã CF-xxxx); `/api/health`; lỗi 422 gộp thành một chuỗi `detail`; investigate trả thêm `status` (`done|failed`); route investigate ở `routes/agent.py`, `GET /agent-runs/{id}` ở `routes/misc.py`.
- Seed: trạng thái ban đầu CF-1002 EXTENDED, CF-1003 DISPUTED, CF-1009 IN_PAYMENT (+ request `MOCK-DEMO1009`), còn lại NEW.
- Agent: harness chuyển sang ĐỒNG BỘ; bỏ ProposalStore/memory/form_hoi; `query_case_graph` dựng từ chi tiết case (chưa có `services.graph`); tool khoá trong hồ sơ đang điều tra; tối đa 1 đề xuất / lượt.
- Frontend: thêm form "Tạo đề xuất thủ công" + "Gửi duyệt" ở chi tiết hồ sơ.
- (S02, M6) Chỉ `collect_remaining` mang `amount` (`engine.AMOUNT_ACTIONS`); `POST /proposals` và tool `create_case_proposal` gửi amount cho loại khác ⇒ lưu `null`. `llm_gateway` giới hạn `GEMINI_RPM` lượt/phút (mặc định 15) và lùi lại theo `retryDelay` khi 429.
