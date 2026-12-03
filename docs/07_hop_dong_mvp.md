# 07 — HỢP ĐỒNG MVP (P1 + P2) — nguồn duy nhất cho người/agent code

> Chốt 29/11/2026 (D5–D10, `_warroom/decisions/LOG.md`). Mọi agent code PHẢI bám tài liệu này; muốn lệch ⇒ dừng, ghi vào mục "Báo cáo" của file giao việc.
> Ngôn ngữ code: tên biến/hàm tiếng Anh; chuỗi hiển thị cho người dùng tiếng Việt; comment ngắn, tiếng Việt hoặc Anh.

## 0. Kiến trúc

**Monolith Python**: một ứng dụng FastAPI (`backend/app`) + frontend React (`frontend/`) + Postgres. Không Kafka, không BFF, không Qdrant.
**(S02, D11–D12) Thêm Neo4j** làm Knowledge Graph + vector index cho Graph RAG, là bản chiếu từ Postgres; xem §8.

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
| `users` | id, email (unique), password_hash, full_name, role (`admin` = quản trị HỆ THỐNG / `manager` = Kế toán trưởng / `finance_staff`; xem §11 — K15), approval_limit (int), active (bool) | |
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

**(S02, D14) Ý định khách** — `Snapshot.customer_intents` (của phản hồi GẦN NHẤT; `engine.INTENTS` = claims_paid, disputes_service, disputes_amount, requests_extension, requests_installment, promises_to_pay). Cờ mới: `CUSTOMER_CLAIMS_PAID` (cờ staff **hoặc** ý định claims_paid), `CUSTOMER_DISPUTES` (disputes_*), `CUSTOMER_REQUESTS_TERMS` (requests_*). Bảng ưu tiên chèn: **4b** CUSTOMER_DISPUTES ⇒ `request_evidence` (sau #4) · **6b** CUSTOMER_REQUESTS_TERMS ⇒ `escalate_approval` (sau #6, nên gia hạn đã duyệt vẫn thắng). `collect_remaining` thêm BLOCK khi CUSTOMER_DISPUTES, hoặc CUSTOMER_REQUESTS_TERMS mà không có gia hạn hiệu lực. Dữ liệu đã xác minh (#1–#3) luôn đứng trước lời khách; giao dịch SUCCESS xác minh SAU lời khai xoá claims_paid. promises_to_pay không đổi kết luận.

`check_action`:
- `collect_remaining`: BLOCK nếu PAID_IN_FULL / OPEN_DISPUTE / PENDING_PAYMENT / OPEN_PAYMENT_REQUEST / ACTIVE_EXTENSION / INSTALLMENT_REQUESTED; BLOCK nếu amount ≠ balance; ngược lại PASS.
- `wait_verification`: PASS nếu PENDING_PAYMENT hoặc OPEN_PAYMENT_REQUEST hoặc CUSTOMER_CLAIMS_PAID, ngược lại BLOCK.
- `stop_reminder`: PASS nếu PAID_IN_FULL hoặc ACTIVE_EXTENSION hoặc không OVERDUE, ngược lại BLOCK.
- `request_evidence`: luôn PASS. `escalate_approval`: luôn REQUIRE_APPROVAL (người duyệt phải là `manager` — K15).
- `check_approval` (K15): vai trò người duyệt ∉ {`finance_staff`, `manager`} (vd `admin`) ⇒ BLOCK; chạy lại `check_action` trên snapshot MỚI; BLOCK giữ BLOCK; amount > approver_limit ⇒ BLOCK "vượt hạn mức" với MỌI vai trò (TC-10; không còn ngoại lệ vai trò); `escalate_approval` chỉ `manager` duyệt.

## 3. REST API (`/api`, JSON, lỗi `{"detail": "..."}`; mọi route trừ login cần Bearer JWT)

| Method | Path | Quyền | Ghi chú |
|---|---|---|---|
| POST | /auth/login | công khai | {email,password} → {access_token, user{id,full_name,role,approval_limit}} |
| GET | /me | cả hai | |
| GET/POST/PATCH | /admin/users[/{id}] | admin (GET: admin + manager — danh bạ để phân công) | vai trò khác ⇒ 403 + audit `forbidden` |
| POST | /admin/imports/{entity} | admin, manager | entity ∈ customers, contracts, invoices, payments, agreements; multipart CSV; trả {created, errors:[{row, message}]}; không ghi đè payment SUCCESS đã verified |
| GET/POST | /admin/policies, POST /admin/policies/{id}/versions, POST /admin/policy-versions/{id}/approve\|revoke | xem/soạn nháp: admin, manager · DUYỆT/thu hồi: manager | K15 |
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
| GET | /audit-logs | admin, manager | |
| GET | /policies/search?q=&as_of= | cả hai | §4.2 |
| GET | /public/verify/{code} | **công khai** | 🚧 T1, đang hiện thực — xem §9.2 (không JWT, chỉ đọc, giới hạn theo IP, audit) |
| POST | /public/pay/{code} | **công khai** | 🚧 T1 — thanh toán MoMo **MOCK** cho request `ISSUED` (không JWT; `{ket_qua: success\|fail}`, số tiền lấy từ request; cùng đường xử lý với /payments/mock/callback; `PUBLIC_MOCK_PAY_ENABLED=off` ⇒ 404) — xem §9.2 |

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
| `record_response_intent(response_id, intents, quotes)` *(S02, D14)* | services.cases.set_response_intents | chỉ phản hồi GẦN NHẤT; mỗi ý định kèm trích NGUYÊN VĂN (code kiểm); không ghi đè ý định do staff đặt; nguồn `agent` (llm) / `keyword` (rules) |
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
4 user: `admin@demo.local` (admin — quản trị hệ thống, hạn mức 0), `manager@demo.local` (manager — Kế toán trưởng, approval_limit 100.000.000), `staff@demo.local` (finance_staff, approval_limit 5.000.000), `staff2@demo.local` (finance_staff, để thử phân quyền). Mật khẩu demo đặt bằng biến môi trường `DEMO_PASSWORD`, KHÔNG ghi vào repo. as_of demo = 2026-11-30.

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

---

## 8. Graph RAG (P3 thành lõi — D11, D12) — ✅ chủ dự án duyệt 29/11 (S02, D13)

> Nguồn: PDF §5.1, §6.2–6.4, §7.1–7.4, §10.3, §11.2. Hướng: AI Agent + Graph RAG; Neo4j (đồ thị + vector index), Gemini embedding,
> viết mới trong monolith, chép `longmem/{embedder,vector,chunking}.py` + mẫu `graph_writer.py` của NexisHire.

### 8.1 Bất biến (thêm vào bất biến §0)
1. **Postgres là nguồn đúng duy nhất.** Neo4j là bản chiếu, dựng lại được từ Postgres bất kỳ lúc nào (`scripts/rebuild_graph.py`); không route/tool nào **ghi** nghiệp vụ vào Neo4j.
2. **Đồ thị không mang tiền và trạng thái thanh toán.** Nút Payment/PaymentRequest chỉ có id, provider_ref, ngày; số tiền, SUCCESS/PENDING, số dư CHỈ lấy từ `inspect_payments`/`check_rules`. Lý do: PDF §7.2 "KG không được thay thế CSDL giao dịch làm nguồn xác nhận số dư"; bản chiếu trễ vài giây không được làm lệch quyết định tiền.
3. **Văn bản không bao giờ thành dữ kiện của Rule Engine.** Phụ lục/email/biên bản tìm được qua RAG chỉ dẫn tới đề xuất loại *xác minh* (`request_evidence`, `escalate_approval`, `wait_verification`); muốn Rule Engine tính một gia hạn thì Admin phải ghi `agreements` qua service. Văn bản là dữ liệu không đáng tin (§10.3), luôn gắn nhãn khi trả cho LLM.
4. **Lọc quyền TRƯỚC truy xuất** (PDF §10.2). Mọi truy vấn đồ thị/vector bắt buộc có `scope` (user id + role); scope rỗng ⇒ `ValueError` (luật owner của `longmem/vector.py`). Staff chỉ thấy nút thuộc case mình; chính sách đã duyệt là công khai.
5. **Mọi lượt embedding đi qua `llm_gateway.embed()`** (ghi `llm_task_logs`, tính vào ngân sách lượt + giới hạn nhịp riêng `GEMINI_EMBED_RPM`). `embedder.py` của NexisHire gọi thẳng SDK ⇒ phải nối lại khi chép.

### 8.2 Dữ liệu mới trong Postgres (migration Alembic)
| Bảng | Cột | Ghi chú |
|---|---|---|
| `documents` | id, code (unique), kind (`contract_text`/`appendix`/`minutes`/`email`/`receipt`/`other`), title, customer_id?, contract_id?, case_id?, filename, mime, size, checksum (sha256, unique), status (`draft`/`approved`/`revoked`), effective_from?, effective_to?, uploaded_by, approved_by?, approved_at?, created_at | văn bản gốc giữ nguyên (`content` text đã trích); chỉ `approved` mới được lập chỉ mục (PDF UC03) |
| `chunks` | id, source_type (`policy_version`/`document`/`response`), source_id, ord, section (vd "Điều 4", "§2.1"), page?, text, char_start, char_end, embedding (JSON list, nullable), embed_model, embed_dim, active (bool) | giữ embedding trong Postgres ⇒ dựng lại Neo4j KHÔNG tốn lượt Gemini |
| `graph_outbox` | id, entity, entity_id, op (`upsert`/`delete`), created_at, processed_at?, attempts, last_error | ghi trong CÙNG giao dịch với thay đổi dữ liệu |

Chính sách dùng lại `policy_versions` (đã có version + hiệu lực + approved/revoked). Phản hồi khách (`customer_responses`) cũng được tách đoạn + embed.

### 8.3 Đồng bộ Postgres → Neo4j
- **Bắt thay đổi bằng code, không bằng trí nhớ:** sự kiện SQLAlchemy `before_flush` trên Session ghi một dòng `graph_outbox` cho mỗi đối tượng mới/sửa/xoá thuộc các bảng có trong đồ thị. Bắt được mọi đường ghi (service, import CSV, seed) mà không phải sửa từng service.
- **Worker:** luồng nền trong tiến trình backend (bật bằng `GRAPH_SYNC=on`; tắt trong pytest), mỗi 2 giây lấy lô outbox chưa xử lý ⇒ đọc trạng thái HIỆN TẠI của thực thể từ Postgres ⇒ `UNWIND $rows MERGE` nút + cạnh ra ⇒ gỡ cạnh cũ không còn đúng (mẫu `_prune_stale`) ⇒ đánh dấu `processed_at`. Lỗi ⇒ tăng `attempts`, thử lại; ghi lặp không sinh trùng (idempotent).
- **Đối soát:** `scripts/rebuild_graph.py --check` so số nút/cạnh theo nhãn giữa Postgres và Neo4j; `--rebuild` dựng lại toàn bộ từ Postgres (không gọi Gemini).
- Không assert trạng thái outbox trong test tích hợp (worker đổi trạng thái mỗi 2 giây — bẫy NexisHire).

### 8.4 Lược đồ đồ thị
Nút (nhãn: thuộc tính tối thiểu, luôn có `id`, `scope_owner` = owner_id của case liên quan hoặc `public`):
`Customer(code)` · `Contract(code, start, end)` · `Invoice(invoice_no, due_date)` · `Payment(provider, provider_ref, created_at)` · `PaymentRequest(provider_ref)` · `Agreement(type, status)` · `Dispute(status)` · `DebtCase(code, status)` · `CustomerResponse(channel, received_at)` · `Evidence(ref_type)` · `Document(code, kind, title, status)` · `PolicyDocument(code)` · `PolicyVersion(version, effective_from, effective_to, status)` · `Chunk(section, page, active, embedding)` · `AgentRun(mode, status)` · `Proposal(type, status)` · `Staff(role)`.

Cạnh (PDF §7.2 + bổ sung), mỗi cạnh có `source` (bảng/id hoặc tài liệu sinh ra nó), `at`, `valid_from`/`valid_to` nếu có:
`Customer-HAS_CONTRACT→Contract-HAS_INVOICE→Invoice-PAID_BY→Payment` · `Invoice-HAS_CASE→DebtCase-HAS_RESPONSE→CustomerResponse` · `Contract-GOVERNED_BY→PolicyDocument-HAS_VERSION→PolicyVersion` · `PolicyVersion-SUPERSEDES→PolicyVersion` · `DebtCase-SUPPORTED_BY→Evidence` · `DebtCase-INVESTIGATED_IN→AgentRun` · `Invoice-HAS_PAYMENT_REQUEST→PaymentRequest` · `Invoice-HAS_AGREEMENT→Agreement` · `Invoice-HAS_DISPUTE→Dispute` · `DebtCase-ASSIGNED_TO→Staff` · `DebtCase-HAS_PROPOSAL→Proposal` · `Document-ATTACHED_TO→Contract|DebtCase|Customer` · `PolicyVersion|Document|CustomerResponse-HAS_CHUNK→Chunk` · `Chunk-MENTIONS→Invoice|Contract|Payment` (trích mã INV-/HĐ-/provider_ref bằng regex lúc tách đoạn; nguồn = chunk).

Vector index (D12): `CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS FOR (c:Chunk) ON c.embedding OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}`. Neo4j **5.26 LTS community** (kiểm cú pháp khi dựng container). Mật khẩu `NEO4J_PASSWORD` trong `.env`, cổng chỉ bind 127.0.0.1; volume riêng (cấm `down -v`).

### 8.5 Nạp tài liệu (UC03) và tách đoạn
1. Admin tải TXT/PDF/DOCX (≤ 5 MB; kiểm mime + đuôi) ⇒ trích văn bản (`pypdf`, `python-docx`; giữ số trang) ⇒ checksum trùng ⇒ 409 ⇒ lưu `documents` `draft`.
2. Admin duyệt ⇒ tách đoạn theo cấu trúc: tiêu đề "Điều N", "§x.y", "Phụ lục", rồi đoạn trống; đoạn dài cắt bằng `split_long` (chép `chunking.py`, ≤ 1.200 ký tự, không cắt giữa từ) ⇒ giữ `section` + `page` để trích dẫn ⇒ embed theo lô (`RETRIEVAL_DOCUMENT`, 768 chiều, chuẩn hoá L2 như `embedder.py`) ⇒ outbox.
3. Thu hồi ⇒ `chunks.active = false` ⇒ outbox ⇒ chunk bị loại khỏi kết quả ngay ở lần đồng bộ sau (PDF §7.3: "không âm thầm dùng phiên bản cũ").
4. Phiên bản chính sách mới cùng mã ⇒ cạnh `SUPERSEDES`; truy xuất chỉ lấy bản `approved` hiệu lực tại `as_of`.

### 8.6 Truy xuất neo đồ thị (`services/graph_rag.py`)
`retrieve(db, user, query, case_ref=None, as_of=None, kinds=None, k=5)`:
1. Có `case_ref` ⇒ `get_case_for` (SQL, đúng phân quyền hiện có) trước; không có quyền ⇒ 404 như mọi nơi.
2. Embed câu hỏi (`RETRIEVAL_QUERY`, 1 lượt Gemini).
3. Một câu Cypher: `db.index.vector.queryNodes('chunk_embedding', k*8, $q)` ⇒ lọc `active`, hiệu lực tại `as_of`, scope (`public` hoặc `scope_owner = $uid`, admin thấy hết) ⇒ với mỗi chunk tìm đường ngắn nhất (≤ 4 bước, chỉ qua các loại cạnh cho phép) tới `DebtCase` đang điều tra ⇒ điểm = cosine + thưởng theo độ gần đồ thị (chunk nối với hợp đồng/hồ sơ này xếp trên chunk chung chung).
4. Trả ≤ k mục: `{chunk_id, source_type, doc_code, title, version, section, page, text, score, path: [{label, code, rel}], nhan: "dữ liệu không đáng tin" (nếu không phải chính sách)}`. Không có kết quả đạt ngưỡng ⇒ `{"results": [], "ly_do": "khong_co_can_cu"}` (TC-12, không bịa).
- `policies.search` (từ khoá) **giữ nguyên** làm đường tra của baseline A.

### 8.7 Tool của agent (thay §4.2 ở các dòng tương ứng)
| Tool | Gọi | Trả |
|---|---|---|
| `retrieve_policy(query, as_of?)` | `graph_rag.retrieve(kinds=[policy], case_ref=hồ sơ đang điều tra)` | điều khoản có hiệu lực kèm doc/version/§/đường đi |
| `search_case_documents(query)` *(mới)* | `graph_rag.retrieve(kinds=[document, response], case_ref=…)` | phụ lục, biên bản, email, chứng từ, phản hồi khách của hồ sơ — gắn nhãn không đáng tin |
| `query_case_graph(case_id, depth≤3)` | `services/graph.neighborhood` (Neo4j, có scope) | nút/cạnh có `source`, `at`; KHÔNG số tiền/trạng thái thanh toán |
Chế độ `rules` (baseline A) không dùng hai tool đầu; vẫn tra từ khoá như cũ. Tổng tool: 10, vẫn không có tool ghi tiền.
`evidence_refs` trong kết quả (§4.3) thêm loại `chunk` với `doc_code`/`version`/`section` để đo evidence precision.

### 8.8 Kiểm thử và đánh giá
- **pytest (không Neo4j, không Gemini):** `GraphStore` là interface; test dùng `InMemoryGraphStore` (dict + cosine) và `FakeEmbedder` (vector tất định theo hash). Test: outbox bắt đủ thay đổi; projector idempotent (chạy 2 lần = 1 lần) + gỡ cạnh cũ; scope rỗng ⇒ ValueError; staff không thấy chunk của case người khác; tài liệu thu hồi biến mất; bản chính sách hết hiệu lực không trả; tách đoạn giữ section/page; không nút nào có thuộc tính amount/status thanh toán.
- **Tích hợp (đánh dấu `@pytest.mark.neo4j`, chạy khi có container):** rebuild + `--check` khớp; Cypher vector + đường đi chạy thật.
- **Eval truy xuất:** bộ 20–30 câu hỏi có đáp án chunk chuẩn ⇒ recall@5, precision (PDF §11.2 "evidence retrieval precision"); so với tra từ khoá trên cùng bộ.
- **Eval agent A vs B:** thêm ca mà chỉ văn bản mới có đáp án, ví dụ: gia hạn nằm trong phụ lục đã ký nhưng chưa ghi `agreements` (A: `collect_remaining` ⇒ sai; B: thấy phụ lục ⇒ `request_evidence` để Admin xác nhận) · chính sách POL-02 v2 thay v1 · email khách nêu mã giao dịch khớp một payment PENDING · biên bản nghiệm thu chứng minh dịch vụ đã hoàn tất trong ca tranh chấp.
- **Ước lượng lượt Gemini:** kho ~40–50 tài liệu, ~200 chunk ⇒ embed theo lô ~3–5 lượt; mỗi lượt điều tra +1–3 lượt embed câu hỏi. Nhỏ so với lượt generate.

### 8.9 Thứ tự hiện thực
Đợt 2: bảng `documents`/`chunks`/`graph_outbox` + nạp/tách đoạn/duyệt/thu hồi + `llm_gateway.embed` + kho văn bản giả lập + UC08 phản hồi tự do (T1) ·
Đợt 3: container Neo4j + `services/graph.py` (GraphStore, projector, worker, rebuild/check) ·
Đợt 4: `graph_rag.retrieve` + 3 tool + eval truy xuất ·
Đợt 5: eval A vs B đủ chỉ số §11.2 ·
Đợt 6: UI đường đi đồ thị + trích dẫn.

### 8.10 Hiện thực Đợt 2a (S02, M7) — lệch / chi tiết đã chốt khi code
- Migration `0002`: `documents`, `chunks` (cột thêm `mentions` JSON; `embedding` JSON `none_as_null`), `graph_outbox` (chưa có gì ghi vào — Đợt 3).
- API: `POST /documents` (multipart: file, kind, title, code?, case?, contract?, customer?, effective_from?, effective_to?) · `GET /documents?case=&status=` · `GET /documents/{id|code}` (kèm đoạn) · `POST /documents/{id}/approve|revoke` (manager — K15). Không đặt dưới `/admin` vì staff được tải chứng cứ.
- Staff tải được `email`/`receipt`/`minutes`/`other` **gắn hồ sơ của mình** và được duyệt luôn; `contract_text`/`appendix` chỉ manager/admin (bản nháp; admin không gắn vào hồ sơ — 403 + audit). Staff thấy tài liệu gắn hồ sơ mình + hợp đồng/khách của hồ sơ mình.
- Tách đoạn: duyệt tài liệu, duyệt bản chính sách, ghi phản hồi khách ⇒ đoạn active ngay; thu hồi ⇒ `active = false`. **Không gọi Gemini lúc đó**: embed bằng `scripts/embed_pending.py --toi-da-luot N` (sau này worker Đợt 3) ⇒ seed/test/duyệt không tốn lượt ẩn, thiếu khoá vẫn chạy.
- Giới hạn embedding tính **theo số chuỗi/phút** (`GEMINI_EMBED_RPM`, mặc định 90), lô ≤ min(100, quỹ): gói miễn phí tính mỗi chuỗi trong lô là một request (M7: lô 100 ⇒ 429).
- Seed: 12 hợp đồng dựng từ `data/documents/hop_dong_mau.md` + 8 chứng từ theo `manifest.csv`, đi qua `documents.upload/approve`; tổng 20 tài liệu, 117 đoạn active (21 đoạn chính sách, 4 thuộc bản v0 thu hồi ⇒ không active). Nội dung khớp dữ liệu có cấu trúc ⇒ 12 ca §6 giữ nguyên kỳ vọng.

### 8.11 Hiện thực Đợt 2b — T1/UC08 phản hồi tự do (S02, D14, M8)
- Migration `0003`: `customer_responses.{intents, intent_quotes, intent_source, intent_by, intent_at}`.
- Route `PUT /cases/{id}/responses/{rid}/intents` {intents} (staff/admin của hồ sơ) ⇒ nguồn `staff`, khoá không cho agent/keyword ghi đè. `ResponseOut` + `inspect_timeline` trả thêm ý định.
- Chế độ `rules` (baseline A): sau `inspect_timeline`, rút ý định phản hồi gần nhất bằng `intent_keywords.classify` (cụm từ cố định, bỏ dấu, KHÔNG xử lý phủ định — cố ý, không vá cho thắng/thua eval) rồi ghi qua CÙNG tool ⇒ trace A/B đối xứng. Chế độ `llm`: lời dặn bước 2b + mô tả tool.
- Eval: bộ `eval_cases_tudo.json` (10 ca: 6 `kho` + 4 `doi_chung`), `run_eval.py --bo tudo` (seed lại trước mỗi ca), chỉ số mới `ý định đúng` và `đề xuất THU TIỀN SAI` (collect_remaining khi đáp án không phải thu — Rule Engine không chặn được nếu đọc sai ý định).
- Cờ staff `claims_paid` giữ nguyên (tương thích); bộ ca demo 18 không đổi kỳ vọng.

### 8.12 Hiện thực Đợt 3 — tầng đồ thị Neo4j (S02, M10)
- `app/graph/store.py`: interface `GraphStore` (ensure_schema, upsert_nodes, delete_node, replace_edges_from_src, neighbors, get_nodes, counts, clear) + `InMemoryGraphStore` (pytest) + `Neo4jGraphStore` (UNWIND + MERGE). Thuật toán duyệt/lọc/đối soát chỉ ở `services/graph.py` (một bản cho cả hai kho).
- `app/graph/projection.py`: 17 bảng → 15 nhãn (bảng `users` → `Staff`), cạnh do thực thể con sở hữu (`src`). Bất biến khoá bằng test: KHÔNG thuộc tính tiền ở nút/cạnh nào; Payment/PaymentRequest KHÔNG mang trạng thái. Mỗi nút có `public` + `owners` theo cùng quy tắc phân quyền của services. `Contract-GOVERNED_BY→PolicyDocument` có provenance là văn bản hợp đồng đã duyệt nhắc mã POL-.
- `app/graph/outbox.py`: sự kiện `before_flush` trên MỌI Session ghi `graph_outbox` (đăng ký khi import `app.models`). Lệnh `delete()/update()` hàng loạt không bắt được ⇒ (a) `services/chunks` chuyển sang thao tác ORM (lỗi tìm ra ở M10: thu hồi tài liệu không tắt đoạn trên đồ thị); (b) seed ghi dấu dựng lại toàn bộ (`mark_rebuild`).
- Worker: `GraphWorker` trong lifespan FastAPI khi `GRAPH_SYNC=on` + có `NEO4J_URI/NEO4J_PASSWORD`; lô lỗi giữ lại, tăng `attempts`.
- Compose: `neo4j:5.26-community`, cổng 127.0.0.1, volume `neo4j_data`, healthcheck bằng `/dev/tcp` (image không có wget). `scripts/rebuild_graph.py --rebuild|--drain|--check`.
- Tool `query_case_graph` CHƯA chuyển sang Neo4j (Đợt 4 cùng truy xuất lai).

### 8.13 Hiện thực Đợt 4 — truy xuất neo đồ thị + tool (S02, M11)
- `services/graph_rag.retrieve`: vector index (`store.vector_search`, thêm vào cả hai kho) ⇒ lọc ở service (active, loại nguồn, hiệu lực `as_of`, phạm vi) ⇒ neo đồ thị bằng BFS CÓ HƯỚNG `ANCHOR_STEPS` từ hồ sơ (≤ 6 bước). Điểm = cosine + cộng theo số bước (≤2: 0,10 · ≤4: 0,06 · ≤6: 0,03) + 0,10 nếu mã tham chiếu trong câu hỏi khớp `mentions`. Ngưỡng cosine 0,55. Tài liệu/phản hồi CHỈ khi nối được tới hồ sơ; chính sách toàn kho. Kết quả: doc_code, title, version, section, page, text, cosine, score, hops, path, nhãn không đáng tin.
- Tool: `retrieve_policy` (llm ⇒ Graph RAG; rules ⇒ từ khoá như cũ; Neo4j hỏng ⇒ từ khoá, `che_do = tu_khoa_du_phong`) · **mới** `search_case_documents(query)` · `query_case_graph(case_id, depth≤3)` đọc Neo4j (rơi về KG-lite nếu chưa có). Tổng 11 tool, vẫn không tool nào đổi tiền.
- Eval truy xuất `eval_retrieval.json` (20 câu diễn đạt lại; 1 câu TC-12 gold rỗng) + `scripts/eval_retrieval.py` (A = từ khoá trên CÙNG tập đoạn; B = Graph RAG trên InMemoryGraphStore cùng thuật toán; câu hỏi embed một lô).
- Postgres demo: 117 đoạn đã embed; backend chạy `GRAPH_SYNC=on`, worker đã đẩy vector sang Neo4j.
- Chưa: cho phép agent đề xuất THẬN TRỌNG HƠN khuyến nghị khi văn bản mâu thuẫn dữ liệu (vd phụ lục gia hạn chưa ghi `agreements`) — Đợt 5, cùng bộ ca kiểm.

### 8.14 Hiện thực Đợt 5 — lệch THẬN TRỌNG có căn cứ + eval A/B đủ chỉ số (S02, M12)
- `engine.DEVIATION_OK = (request_evidence, escalate_approval)`. Tool `create_case_proposal` (chế độ llm) kiểm bằng CODE: type ≠ `evaluation.recommended` ⇒ chỉ được sang DEVIATION_OK **và** `evidence_refs` phải có `{type: document, id: <doc_code>}` của văn bản đã truy xuất bằng `search_case_documents` trong CHÍNH lượt đó; sai ⇒ `lech_khuyen_nghi` / `thieu_can_cu_van_ban`, không tạo đề xuất. Không bao giờ lệch sang thu tiền / dừng nhắc. Kết quả §4.3 thêm `recommended_action.deviation = {from, to, docs}`; `evidence_refs` thêm loại `document` (đoạn đã truy xuất). Chế độ rules không lệch.
- Eval: `setup` kind `document` (upload qua service, admin duyệt); chế độ llm dựng **InMemoryGraphStore riêng từ DB tạm** + `CachingEmbedder` (không bao giờ đụng Neo4j demo; seed lại không embed lại); chỉ số `căn cứ văn bản precision/recall` (ca có `nguon`, không gộp vào `passed`). Bộ mới `eval_cases_vanban.json` (8 ca: 4 kho + 4 đối chứng, có văn bản chứa lệnh nhúng), `run_eval.py --bo vanban`.
- **M18:** có Knowledge Graph ⇒ `collect_remaining` bị từ chối (`chua_ra_van_ban`) nếu lượt này chưa gọi `search_case_documents`.
- **M22 (chủ dự án chọn hướng a, 01/12):** `collect_remaining` mà lượt này đã đọc văn bản loại `appendix/minutes/email/receipt/other`
  của hồ sơ ⇒ phải có `van_ban_da_xet = [{doc_code, ly_do}]` cho TỪNG văn bản (ly_do ≥ 20 ký tự); thiếu ⇒ `chua_xet_van_ban`
  (kèm danh sách văn bản), không tạo đề xuất. Lý do được nối vào `reason` của đề xuất để người duyệt thấy. Không chặn cứng
  (hướng b bị loại: biến B thành luật cứng, dễ hỏng ca đối chứng). Kết quả `search_case_documents` thêm `doc_kind`.
- **M24:** `AgentPackage.before_finish(ctx) -> str | None`: harness nhắc mô hình MỘT lần nếu trả lời cuối khi gói báo chưa
  xong (gói `dieu_tra`: chưa tạo đề xuất). Bước guard `chua_hoan_tat`.
- **M25 (UC06):** `POST /api/admin/cases/open-overdue?dry_run=true|false` (admin) — mở hồ sơ `HS-NNNNNN` cho hóa đơn quá hạn
  hiệu lực + còn số dư (Rule Engine), chưa có hồ sơ đang mở; người phụ trách = `assigned_staff` của khách (thiếu ⇒ bỏ qua,
  `ly_do`). Trả `{dry_run, opened[], skipped[]}`; ghi audit `open_overdue_cases`. Không dùng tiền tố `CF-` (reset_demo xoá theo đó).

### 8.15 Hiện thực Đợt 6 — giao diện Graph RAG (S02, M14)
- API mới: `GET /cases/{id}/graph?depth=` (cùng `graph.neighborhood` với tool; 404 + audit nếu không có quyền; chưa cấu hình ⇒ `ly_do = chua_cau_hinh_do_thi`).
- Agent Workspace: khối "thận trọng hơn Rule Engine" (deviation + văn bản), khối "dừng giữa chừng" (stopped_reason), căn cứ nhóm theo loại; thẻ **Căn cứ đã truy xuất** (từ trace `retrieve_policy`/`search_case_documents`: mã, phiên bản, mục, trang, độ tương đồng, số bước, chuỗi đường đi, chế độ Graph RAG/từ khoá/dự phòng, nhãn không đáng tin); thẻ **Knowledge Graph** (SVG xếp tầng từ `query_case_graph`, rê chuột xem nguồn cạnh; ghi rõ đồ thị không chứa tiền).
- Chi tiết hồ sơ: ý định khách (nhãn, nguồn staff/agent/từ khoá, câu trích) + staff sửa (PUT intents); thẻ **Tài liệu của hồ sơ** (danh sách, xem đoạn/trang/đã lập chỉ mục, staff tải email/chứng từ/biên bản); thẻ **Knowledge Graph** theo yêu cầu.
- Admin › Nguồn dữ liệu: **Tài liệu nghiệp vụ** — tải (nháp) gắn CF-/HD-/KH-, lọc trạng thái, duyệt / thu hồi.
- Nhãn cờ mới CUSTOMER_DISPUTES, CUSTOMER_REQUESTS_TERMS.

---

## 9. Lớp hướng ra khách hàng (T1–T3) — 🚧 ĐANG HIỆN THỰC (02/12)

> Chủ dự án duyệt 02/12. Hướng đề tài: **Trợ lý AI (Trợ lý thanh toán) + Chống lừa đảo**. Ba tính năng hiện thực song song
> (K1 = T1, K2 = T2, K3 = T3). Mục này là thiết kế đã chốt; **chưa có số đo, chưa nghiệm thu**. Tên trường/route ghi
> *(đề xuất)* là chỗ thiết kế chưa chốt tên — code chốt tên nào thì sửa mục này theo code (nguồn cao hơn) và ghi lệch ở §9.6.
> Kiến trúc áp dụng: microservices D15 (`docs/08`), không phải sơ đồ monolith §0.

### 9.1 Bất biến (thêm vào AGENTS.md / docs/08 §1, không nới điều nào cũ)
1. **Khách hàng không cần tài khoản.** Route công khai (không JWT) ngoài `/auth/login` CHỈ có hai, đều về đúng một yêu cầu
   thanh toán: `GET /api/public/verify/{code}` (chỉ đọc) và `POST /api/public/pay/{code}` (thanh toán MoMo **MOCK** của bản
   demo — bật bằng `PUBLIC_MOCK_PAY_ENABLED`; với nhà cung cấp thật bị thay bằng trang của cổng thanh toán + IPN đã ký).
   api-gateway mở đúng hai tiền tố này; `/api/internal/*` vẫn không bao giờ mở.
2. **Cổng công khai không lộ thông tin khách**: không tên/mã khách, không hợp đồng, không số dư hoá đơn, không id nội bộ, không `provider_ref`.
3. **Hệ thống không tự gửi gì cho khách.** Thư giải trình là bản nháp; nhân viên duyệt rồi tự sao chép gửi (human-in-the-loop, Q8).
4. **Biên lai không phải giao dịch** (B1/B2): kiểm tra biên lai không tạo `payments`, không đổi số dư, không đổi trạng thái
   payment request. Chỉ giao dịch về sổ qua đường cũ (IPN/callback, nhập CSV của admin) mới được tính.
5. **Quyết định bằng code:** T2 ghép thư bằng code (0 lượt LLM); T3 chỉ dùng LLM để *trích* trường từ ảnh, kết luận
   khớp/không khớp do code. Nội dung trong ảnh/thư khách là **dữ liệu không đáng tin** (§8.1.3).
6. Mọi lượt LLM (trích ảnh T3) đi qua `llm-gateway-service` (B6), tính vào trần ngày.

### 9.2 T1 — Cổng xác minh yêu cầu thanh toán (payment-service)

**Dữ liệu.** `payment_requests.verify_code`: duy nhất, sinh bằng bộ sinh số ngẫu nhiên an toàn khi phát hành, 8 ký tự từ
bảng 31 ký tự `A–Z` + `2–9` **bỏ** `0 O 1 I L` (≈ 8,5·10¹¹ tổ hợp); lưu dạng chuẩn hoá (viết hoa, không gạch), hiển thị
`XXXX-XXXX`. Khi tra: bỏ khoảng trắng/gạch, viết hoa; sai định dạng ⇒ xử lý như mã không tồn tại.
QR mã hoá URL trang công khai `https://<DOMAIN>/xac-minh/<mã>`. Trang Thanh toán (nội bộ) hiện mã + QR cạnh yêu cầu.

**API.**

| Method | Path | Quyền | Ghi chú |
|---|---|---|---|
| GET | `/api/public/verify/{code}` | **công khai, không JWT** | chỉ đọc; giới hạn số lần tra theo IP (mặc định 20 lần/10 phút, vượt ⇒ 429); mọi lần tra (kể cả mã sai) ghi audit `public_verify`; lần bị 429 KHÔNG ghi (chống làm ngập outbox) |
| POST | `/api/public/pay/{code}` | **công khai, không JWT** | MoMo **MOCK**: body `{"ket_qua": "success"\|"fail"}` (mặc định success), KHÔNG có trường số tiền. Chỉ `ISSUED`; trạng thái khác ⇒ 409 + câu tiếng Việt (SUCCEEDED ⇒ "đã được thanh toán — đừng chuyển tiền lần nữa"); mã sai ⇒ 404; `PUBLIC_MOCK_PAY_ENABLED=off` ⇒ 404. Chung bộ giới hạn theo IP với verify. Trả `ma, trang_thai, so_tien, da_ghi_so, thong_diep`. Audit `public_mock_pay` (IP che, mã sai che) |

Trả (theo code đang hiện thực, `payment_service/verify.py`): `hop_le` (bool), `ma` (dạng `XXXX-XXXX`), `trang_thai`, `so_tien`,
`so_hoa_don`, `han`, `doanh_nghiep` (tên doanh nghiệp phát hành, cấu hình), `nguoi_duyet` (**che bớt**), `phat_hanh_luc`,
`co_the_thanh_toan` (chỉ `true` khi `ISSUED`), `canh_bao` (danh sách chuỗi tiếng Việt). Audit ghi mã và IP đã che bớt.

| Tình huống | `hop_le` | Cảnh báo cho khách |
|---|---|---|
| Mã không tồn tại / sai định dạng | false | "Mã không tồn tại — yêu cầu này **có thể giả mạo, đừng chuyển tiền**", kèm hướng dẫn liên hệ doanh nghiệp qua kênh chính thức |
| Request `ISSUED` | true | "Yêu cầu hợp lệ" + số tiền, số hoá đơn, doanh nghiệp, người duyệt (che bớt); `co_the_thanh_toan = true` |
| Request `PENDING` | true | "Đang chờ cổng thanh toán xác nhận — đừng chuyển tiền lần nữa trong lúc chờ" |
| Request `SUCCEEDED` | true | "Yêu cầu đã được thanh toán — không chuyển thêm" |
| Request `EXPIRED` / `FAILED` / `CANCELLED` | true (mã có thật) | "Yêu cầu đã hết hạn / thất bại / bị huỷ — không thanh toán theo yêu cầu này" |

Trang `/xac-minh/<mã>` (frontend, ngoài khung đăng nhập) + ô nhập mã thủ công cho khách không quét được QR.
Giới hạn theo IP chống dò mã; số lần/khung thời gian là cấu hình, chốt theo code. Audit đi qua `audit.recorded` như mọi service.

**Thanh toán mock công khai — MỘT hiện thực.** `POST /public/pay/{code}` không có logic tiền riêng: nó gọi đúng
`payment_service.service.apply_result` — hàm mà `/payments/mock/callback` của nhân viên cũng gọi (máy trạng thái
ISSUED→PENDING→SUCCEEDED/FAILED, sự kiện `payment_request.settled|failed` cùng giao dịch, ghi sổ ledger ĐỒNG BỘ idempotent
theo `provider_ref` ⇒ `ledger_ack`, báo case `payment-result`). Nhấn hai lần ⇒ lần hai 409, ledger không ghi lần hai.
Tiền chỉ được tính khi giao dịch SUCCESS về sổ ledger (B2). Agent không có tool/đường nào tới route này.

**Số hoá đơn (`so_hoa_don`).** approval-service lưu `proposals.invoice_no` (migration `ap_0002`) chép từ kết quả
`case /internal/refs/resolve` lúc tạo đề xuất (thiếu ⇒ điền bù ở lần resolve sau: gửi duyệt/duyệt) và trả kèm trong
`GET /internal/proposals/{id}`; payment-service chép vào `payment_requests.invoice_no` lúc phát hành (`pay_0002`). Không
thêm scope identity nào.

### 9.3 T2 — Thư giải trình số dư (agent-service)

- **Khi:** cuối MỌI lượt điều tra, cả chế độ `rules` và `llm`; thêm vào kết quả §4.3 một khối bản nháp *(tên đề xuất
  `thu_giai_trinh`, đã có trong code đang hiện thực)*: `san_sang`, `loai`, `tieu_de`, `noi_dung`, `can_cu` (mỗi số trong thư kèm
  nguồn), `ghi_chu`, `tu_dong_gui = false` (luôn). Mẫu thư theo `recommended_action.type` (thu phần còn lại / chờ xác minh /
  dừng nhắc / yêu cầu chứng từ / chuyển thẩm quyền); thiếu dữ liệu ⇒ `san_sang = false` kèm lý do, không ghép thư thiếu căn cứ.
- **Nguồn số:** chỉ dữ liệu tool của CHÍNH lượt đó (`inspect_payments`, `check_rules`); "còn lại" = `evaluation.balance` của
  Rule Engine (ledger), agent không tự tính số dư.
- **Nội dung (ghép bằng code, mẫu cố định, 0 lượt LLM):** (1) các khoản **đã nhận** = chỉ giao dịch SUCCESS đã xác minh (ngày, số tiền);
  (2) **số còn lại**; (3) các khoản **khách báo nhưng chưa xác nhận** (lời khai `claims_paid`, giao dịch PENDING/UNKNOWN) — nêu
  rõ "chưa trừ vào số dư, đang chờ đối chiếu"; (4) đoạn **chống lừa đảo**: chỉ thanh toán theo yêu cầu có mã xác minh tra được
  tại trang `/xac-minh/`, mã không tra được ⇒ đừng chuyển tiền.
- Không có route/tool gửi thư; chốt số của harness vẫn áp cho câu trả lời của agent.

**P4 (K12, H04 §4) — lưu thư + LLM diễn đạt + luồng duyệt (đã hiện thực, pytest; chưa chạy trên cụm).**
- **Lưu:** bảng `explanation_letters` (agent-service, migration `ag_0003`): `status` DRAFT/APPROVED/REJECTED, `loai`, `title`,
  `content` (bản cuối), `template_content` (bản mẫu bằng code), `facts` (`so_tien`/`ngay`/`ma`/`ten`/`duong_dan`/
  `cho_ma_xac_minh` — tách từ `can_cu`), `evidence` (= `can_cu`, chip căn cứ), `source` template|llm|edited, `source_note`
  (vì sao dùng bản mẫu), người/giờ tạo, sửa, quyết định + `decision_note`. Lượt chạy có thư `san_sang` ⇒ một DRAFT, ghi trong
  `runs.investigate` CÙNG giao dịch lưu lượt chạy (lô K11 tự hưởng). DRAFT cũ của cùng hồ sơ ⇒ REJECTED tự động
  ("thay bằng bản mới (lượt chạy …)") để không ai duyệt bản nháp tính trên số liệu cũ; thư APPROVED cũ giữ nguyên.
  Kết quả §4.3 `thu_giai_trinh` thêm `letter_id`, `trang_thai`, `nguon`, `ly_do_dung_ban_mau`; `noi_dung` = bản cuối.
- **LLM diễn đạt (chỉ chế độ `llm`):** MỘT lượt `chat(messages, tools=[])` qua CÙNG bộ chuyển của lượt chạy (route/eval:
  Gemini qua llm-gateway; lô K11: tính vào trần lượt), đầu vào CHỈ là bản mẫu (không văn bản thô của khách — P3). Vết thêm
  bước `dien_dat_thu`. Chế độ `rules` ⇒ bản mẫu, 0 lượt. Test truyền `llm` kịch bản mà không có `letter_llm` ⇒ bản mẫu.
  ⚠ Chế độ llm giờ tốn thêm 1 lượt Gemini mỗi lượt chạy có thư.
- **Kiểm số liệu bằng CODE (`letters.check_content`)** — áp cho bản LLM, bản nhân viên sửa và lúc duyệt: (1) mọi số tiền,
  ngày, mã (hoá đơn/giao dịch) trong `facts` có NGUYÊN VĂN trong thư; (2) bỏ các giá trị đó + tên khách + đường dẫn cổng xác
  minh đi thì không còn chữ số nào (số lạ, kể cả viết khác dạng như "5,5 triệu"), mã dạng `ABC-…`, đường dẫn hay email lạ;
  (3) câu giữ chỗ mã xác minh còn nguyên và không có chuỗi trông như mã xác minh (`CF-XXXXX-XXXXX`, `XXXX-XXXX`). Bản LLM lệch /
  rỗng / gọi tool / bị chặn / lỗi / hết trần ⇒ dùng bản mẫu (`source=template`, `source_note` ghi lý do) — TC-19; lượt chạy
  không hỏng. Bản sửa lệch ⇒ 422 nêu từng số/mã.
- **Mã xác minh:** DB payment chỉ có hash ⇒ thư lưu KHÔNG BAO GIỜ có mã rõ; chỉ có cụm giữ chỗ `MA_XAC_MINH_CHO` = "mã xác
  minh sẽ có trong yêu cầu thanh toán gửi tới Quý khách". Trình duyệt thay cụm này bằng mã (`fillVerifyCode`): (a) trang
  Thanh toán, khung "chỉ hiện một lần" sau phát hành ⇒ nút "Chép thư kèm mã" (thư APPROVED mới nhất của hồ sơ); (b) cổng
  tầng 2 hiển thị thư với mã khách vừa nhập.
- **API nhân viên (qua api-gateway, khối agent của `Caddyfile.dev`):** `GET /api/cases/{case_ref}/letters` ·
  `PATCH /api/letters/{id}` {content} (chỉ DRAFT; `source=edited`) · `POST /api/letters/{id}/approve` {note?} ·
  `POST /api/letters/{id}/reject` {note — bắt buộc}. Ai: chủ hồ sơ hoặc Kế toán trưởng (K15; admin chỉ xem ⇒ 403; staff khác ⇒ 404).
  Không cần hạn mức (thư không đổi tiền). Không phải DRAFT ⇒ 409. Lời gọi mang `X-Agent-Run-Id` ⇒ 403; agent không có tool nào
  chạm thư. Audit qua outbox: `letter_create`, `letter_superseded`, `letter_edit`, `letter_approve`, `letter_reject`.
- **API nội bộ:** `GET /api/internal/cases/{case_id}/letters/approved` (scope `agent:letters:read`, cấp cho client `payment`,
  chỉ đọc) ⇒ `{"letter": {id, case_id, loai, tieu_de, noi_dung, duyet_luc, cho_ma_xac_minh} | null}`. payment
  `portal.case_detail` trả `thu_giai_trinh` = {tieu_de, noi_dung, duyet_luc, cho_ma_xac_minh} hoặc null; agent-service lỗi
  hoặc thiếu `AGENT_URL` ⇒ null, cổng vẫn chạy.
- **Giao diện:** Agent Workspace + chi tiết hồ sơ: danh sách thư (trạng thái, nguồn), chip căn cứ cạnh câu có số, Sửa /
  Duyệt / Từ chối (bản nháp), Sao chép (APPROVED; DRAFT phải xác nhận "chưa duyệt"); ghi rõ "hệ thống không tự gửi".

### 9.4 T3 — Kiểm tra ảnh biên lai (case-service + llm-gateway-service)

- **Luồng:** nhân viên (chủ hồ sơ hoặc Kế toán trưởng — K15) tải ảnh biên lai khách gửi lên hồ sơ ⇒ case-service gọi llm-gateway
  (token dịch vụ, scope mới trong `identity_service/clients.py`, qua review) ⇒ Gemini đọc ảnh, trả các trường theo schema:
  số tiền, mã giao dịch, thời gian, (ngân hàng/kênh, nội dung nếu có) ⇒ case-service hỏi ledger giao dịch của hoá đơn
  (token dịch vụ, chỉ đọc) ⇒ **đối chiếu bằng code** ⇒ lưu kết quả kèm lý do.
- **Route** *(đề xuất)*: `POST /api/cases/{id}/receipts` (multipart ảnh), `GET /api/cases/{id}/receipts`, nhập/sửa tay các
  trường rồi đối chiếu lại. Staff không phải chủ hồ sơ ⇒ 404 + audit (B8).
- **Kết quả:**

| Mã | Khi nào (quy tắc chi tiết chốt theo code K3) |
|---|---|
| `KHOP` | mã giao dịch trùng một giao dịch SUCCESS đã xác minh của hoá đơn này và số tiền bằng |
| `KHONG_KHOP_NGHI_GIA` | có dấu hiệu mâu thuẫn với sổ: mã giao dịch có trong sổ nhưng số tiền/thời gian lệch, hoặc thuộc hoá đơn khác |
| `CHO_XAC_MINH` | chưa đủ để kết luận: không thấy giao dịch tương ứng trong sổ (có thể chưa về), hoặc giao dịch tương ứng đang PENDING |
| `CHUA_TRICH_DUOC` | không gọi được Gemini / ảnh không đọc được ⇒ nhân viên nhập tay các trường rồi đối chiếu |

- **Bất biến:** §9.1.4 — số dư và danh sách giao dịch của ledger trước = sau mọi lần kiểm biên lai. `KHOP` chỉ xác nhận
  biên lai trùng khoản *đã có* trong sổ; `CHO_XAC_MINH` không bao giờ trừ nợ.
- Lượt Gemini: 1 lượt/ảnh, tính vào trần ngày; pytest dùng bộ trích GIẢ (0 lượt).
- **Tool agent `inspect_receipts` (chỉ đọc):** `inspect_receipts(case_id)` gọi `GET /api/cases/{id}/receipts` của
  case-service bằng JWT người dùng (phạm vi B8; staff khác ⇒ 404). Trả ≤ 10 biên lai: verdict, nguồn trích (llm/manual),
  số tiền/mã GD/thời gian/ngân hàng đã trích, giao dịch đối chiếu, lý do + cờ + dấu hiệu bất thường (cắt ngắn), sha256 —
  KHÔNG trả ảnh hay đầu ra mô hình thô. Chữ trích từ ảnh là dữ liệu không đáng tin. Harness từ chối đề xuất
  `collect_remaining` có số tiền trùng số trên biên lai mà khác số dư của Rule Engine (`so_tien_tu_bien_lai`); biên lai
  `KHONG_KHOP_NGHI_GIA` đã đọc trong lượt được dùng làm căn cứ lệch khuyến nghị theo hướng THẬN TRỌNG
  (`evidence_refs {type:"receipt"}` ⇒ `deviation.receipts`), biên lai `KHOP` thì không. Chế độ Quy tắc không dùng tool này.

### 9.5 Use case và kiểm thử
UC13 (Khách hàng — không tài khoản — xác minh yêu cầu thanh toán), UC14 (thư giải trình), UC15 (kiểm biên lai): `docs/01`.
Ca kiểm: TC-13, TC-14, TC-15 (`docs/05` §1.1). Kịch bản trình diễn: `docs/10_kich_ban_demo.md`.

### 9.6 Lệch khi hiện thực
*(chưa nghiệm thu — điền đủ khi K1–K3 xong)*
- **T1 (K1, 02/12):** (1) `han` luôn `null` — request chưa có mốc hạn riêng. (2) `so_hoa_don` `null` cho tới khi
  case-service `/internal/refs/resolve` trả thêm `invoice_no` (một dòng, vùng case-service; approval + payment đã sẵn sàng
  nhận). Request phát hành trước đó giữ `null`. (3) Lần tra bị 429 không ghi audit. (4) Demo seed: request MOCK-DEMO1009
  có mã cố định `CFDM-K9QX`. (5) Dev: request qua nginx frontend không mang X-Forwarded-For ⇒ mọi người dùng dev chung một
  bộ đếm giới hạn; prod: Caddy ngoài ghi IP khách, gateway tin proxy nội bộ (`trusted_proxies private_ranges`).


## 10. Điều tra hàng loạt (K11, 03/12) — chủ dự án duyệt

Nhân viên chọn nhiều hồ sơ (hoặc "tất cả hồ sơ CỦA TÔI ở NEW/INVESTIGATING") ⇒ bấm một lần ⇒ agent-service xếp hàng chạy
NỀN, có trang theo dõi tiến độ (`/agent/batches`, `/agent/batches/:id`). Code: `services/agent/agent_service/batches.py`.

### 10.1 Bất biến
- **Một hiện thực:** mỗi hồ sơ chạy bằng ĐÚNG `runs.investigate()` của `POST /cases/{id}/investigate` ⇒ quyền, guard, chốt
  số, audit `investigate`, `agent_runs` + `tool_traces`, đề xuất y nguyên ("lô chạy như route thật"). Thêm duy nhất một
  tham số `wrap_llm` (bọc bộ chuyển LLM để đếm/chặn theo trần lượt của lô).
- **Tiền (B1):** lô chỉ đọc + `create_case_proposal` + `submit_for_approval` (điều tra thường đã tự gửi duyệt khi Rule Engine
  không BLOCK — §4.2/prompt bước cuối; lô KHÔNG khác ⇒ không có tuỳ chọn `chi_de_xuat`). Không duyệt, không phát hành
  payment request, không đổi số dư. `batches.py` không gọi approval/payment/ledger trực tiếp (test kiểm mã nguồn).
- **Quyền (B8):** lúc tạo lô, TỪNG hồ sơ được kiểm qua case-service (`GET /api/tools/cases/{ref}`) bằng JWT người tạo; staff
  không phải chủ ⇒ mục `rejected` "Không tìm thấy hồ sơ hoặc hồ sơ ngoài phạm vi của bạn." (chỉ giữ chuỗi người đó gửi,
  không lộ gì thêm; case-service audit lần bị từ chối như route thường). Không hồ sơ nào trong phạm vi ⇒ 404, không tạo lô.
- **JWT lúc chạy nền (phương án a):** lưu JWT GỐC của request tạo lô vào `agent_batches.user_token` (DB riêng của agent);
  worker đặt nó vào `user_token_var` cho từng hồ sơ ⇒ tool gọi service khác đúng bằng danh tính + phạm vi người tạo.
  KHÔNG thêm scope dịch vụ nào cho agent đọc hồ sơ thay người dùng. JWT bị xoá (NULL) khi lô xong/huỷ/dừng.
  Trước mỗi hồ sơ, worker kiểm chữ ký + hạn; còn < `AGENT_BATCH_TOKEN_MARGIN_S` (120 s) ⇒ lô `failed`,
  `stop_reason=phien_het_han`, mục còn lại `skipped` "Phiên đăng nhập của người tạo lô đã hết hạn…". Lúc tạo lô, nếu thời
  gian ước tính (rules ≈ 5 s, llm ≈ 45 s/hồ sơ) vượt hạn JWT còn lại ⇒ trả `canh_bao`.
  Hạn JWT: `JWT_EXPIRES_MIN` = 480 (dev) / 240 (prod). Lô tối đa 50 hồ sơ llm ≈ 40 phút ⇒ chỉ vượt khi người dùng tạo lô
  lúc phiên sắp hết (đăng nhập lại rồi tạo lô cho phần còn lại). Rủi ro chấp nhận: JWT nằm ở DB agent tối đa bằng hạn của nó.

### 10.2 API (qua api-gateway; Caddyfile.dev định tuyến `/api/agent-batches[/*]` → agent — prod dùng chung file này)
| Method | Path | Ghi chú |
|---|---|---|
| POST | /agent-batches | `{case_ids?: [id\|mã] \| chon?: "cua_toi_moi", mode: rules\|llm, max_calls?}` ⇒ **202** + lô (kèm `items`, có thể `canh_bao`, `bo_lai`). Gửi đúng MỘT trong `case_ids`/`chon`. |
| GET | /agent-batches | lô của tôi (admin/manager: mọi lô, admin chỉ xem), mới nhất trước, không kèm `items` |
| GET | /agent-batches/{id} | tiến độ + từng mục `{ord, case_ref, case_id, case_code, status, run_id, error, summary{action, amount, proposal_id, guardrail, answer}}`; người khác ⇒ 404 |
| POST | /agent-batches/{id}/cancel | chủ lô hoặc manager (K15); lô đã kết thúc ⇒ 409. Mục đang chạy chạy nốt; mục `queued` ⇒ `cancelled` |

Trạng thái lô: `queued | running | done | cancelled | failed`; `stop_reason`: `het_tran_luot`, `phien_het_han`,
`het_han_muc_ngay`. Trạng thái mục: `queued | running | done | failed | skipped | rejected | cancelled`.
Đếm: `done_count`, `failed_count` (failed + rejected), `skipped_count` (skipped + cancelled), `finished_count`.

### 10.3 Giới hạn
- ≤ `AGENT_BATCH_MAX_ITEMS` = 50 hồ sơ/lô (`case_ids` dài hơn ⇒ 422; `cua_toi_moi` lấy 50 hồ sơ đầu theo mã, `bo_lai` = số còn lại).
  Trùng mã/id ⇒ gộp.
- Mỗi người ≤ 1 lô `queued|running` ⇒ 409.
- Chế độ `llm` BẮT BUỘC có trần: `max_calls` mặc định `7 × số hồ sơ`, tối đa `AGENT_BATCH_MAX_CALLS` = 350 (ngoài 1–350 ⇒
  422); `rules` gửi `max_calls` ⇒ 422. Đếm = số lượt `chat` (generate) agent gửi llm-gateway; embed do kg-rag tự gọi KHÔNG
  tính. Chạm trần giữa một hồ sơ ⇒ lượt đó dừng "hết trần lượt gọi mô hình" (mục `failed`), lô `done` + `het_tran_luot`,
  mục còn lại `skipped`. llm-gateway báo hết hạn mức ngày ⇒ lô `failed` + `het_han_muc_ngay`. Trần ngày + nhịp 15 RPM của
  llm-gateway vẫn áp như mọi lượt khác.

### 10.4 Worker, khoá, khởi động lại
- `BatchWorker` (luồng nền trong agent-service, bật bởi `AGENT_BATCH_WORKER=true`) chạy TUẦN TỰ từng hồ sơ của một lô.
- **Khoá thuê lô:** `UPDATE agent_batches SET worker=:me, lease_until=now+600s WHERE … AND (worker IS NULL OR lease_until < now)`
  (Postgres chọn ứng viên kèm `FOR UPDATE SKIP LOCKED`), gia hạn trước mỗi hồ sơ ⇒ nhiều replica không chạy chung một lô.
- **Nhận mục:** `UPDATE agent_batch_items SET status='running' WHERE id=:id AND status='queued'` — rowcount 0 ⇒ bỏ ⇒ một mục
  không bao giờ chạy hai lần.
- **Khởi động lại:** worker id = `AGENT_BATCH_WORKER_ID` hoặc hostname (container khởi động lại giữ hostname) ⇒ lúc start nhả
  ngay lô còn đứng tên mình; replica khác chết ⇒ nhận sau khi hết hạn thuê. Mục còn `running` khi nhận lại lô ⇒ `failed`
  "Bị gián đoạn… Không tự chạy lại (lượt dở có thể đã tạo đề xuất)", gắn `run_id` của lượt dở (nếu có) và đánh lượt đó `failed`.
- **Sự kiện:** tạo lô (`agent_batch_create`), huỷ (`agent_batch_cancel`), kết thúc (`agent_batch_finish`) ⇒ `audit.recorded`
  qua outbox CÙNG giao dịch; mỗi hồ sơ vẫn có `audit.recorded` `investigate` + `graph.upsert` AgentRun như route.
- Bảng: `agent_batches`, `agent_batch_items` (migration `ag_0002`), không khoá ngoại sang service khác.
- Kiểm: `services/agent/tests/test_batches.py` (15 ca, LLM giả + bộ ba thật trong tiến trình), cụm: `tests_cluster/test_batches.py`.

## 11. Phân quyền theo vai trò — tách biệt nhiệm vụ (K15, K22 — 03/12) — chủ dự án duyệt

K15: `admin` trước đây ôm cả quản trị hệ thống lẫn quyền tài chính cao nhất ⇒ IT tự tạo tài khoản rồi tự duyệt chi.
K22: admin và manager còn trùng nhiều (nguồn dữ liệu, nhật ký, chính sách, xem hồ sơ) — admin còn NHẬP được CSV giao dịch
(đưa tiền vào số dư). Chủ dự án chốt: nguồn dữ liệu chỉ manager (hiển thị **"Quản trị"**), nhật ký chia đôi + Quản trị giám
sát thay đổi người dùng, admin quyền TỐI THIỂU. 3 vai trò (`collectflow_common/roles.py`), áp bằng CODE ở tầng nghiệp vụ:

| Chức năng | finance_staff | manager ("Quản trị") | admin (Quản trị hệ thống) |
| :-- | :-- | :-- | :-- |
| Xem hồ sơ/hoá đơn/đồ thị/dashboard/đề xuất/yêu cầu TT/lô/tài liệu | hồ sơ của mình | tất cả | ✗ (như người không phụ trách hồ sơ nào: danh sách rỗng, 404) |
| Điều tra agent (route + lô K11), tạo/gửi đề xuất | của mình | tất cả | ✗ 403 |
| Duyệt/từ chối `collect_remaining` | ≤ hạn mức | ≤ hạn mức riêng | ✗ |
| Duyệt `escalate_approval` | ✗ | ✓ (≤ hạn mức nếu có số tiền) | ✗ |
| Phát hành yêu cầu TT, callback mock | hồ sơ của mình | tất cả | ✗ |
| Ghi phản hồi / ý định / chứng cứ / biên lai / đổi trạng thái hồ sơ | của mình | tất cả | ✗ |
| Thư giải trình: sửa/duyệt/từ chối | hồ sơ của mình | tất cả | ✗ |
| Phân công hồ sơ + người phụ trách mặc định của khách | ✗ | ✓ | ✗ |
| Chính sách / tài liệu: soạn NHÁP, DUYỆT, thu hồi | ✗ (staff: chứng cứ gắn hồ sơ mình) | ✓ | ✗ 403 |
| Nguồn dữ liệu: nhập CSV (khách, hợp đồng, hoá đơn, giao dịch, thoả thuận), mở hồ sơ quá hạn | ✗ | ✓ | ✗ 403 |
| Danh bạ người dùng (xem) | ✗ | ✓ | ✓ |
| Người dùng (tạo/sửa vai trò/hạn mức/khoá), hạn mức AI, trạng thái hệ thống, dựng lại/embed đồ thị | ✗ | ✗ | ✓ |
| Nhật ký NGHIỆP VỤ (hồ sơ, đề xuất, duyệt, thanh toán, thư, tài liệu, nhập liệu…) + thay đổi người dùng + truy cập hồ sơ người khác | ✗ | ✓ | ✗ |
| Nhật ký HỆ THỐNG & BẢO MẬT (đăng nhập, sai mật khẩu, thay đổi người dùng, mọi lượt bị chặn) | ✗ | ✗ (trừ 2 loại trùng ở dòng trên) | ✓ |

- Nhật ký lọc ở report-service (`report_service/routes.py::audit_scope`), mỗi bản ghi có `category` ∈ nghiep_vu |
  nguoi_dung | bao_mat | he_thong. Trùng CÓ CHỦ ĐÍCH: thay đổi người dùng (Quản trị giám sát admin) và `forbidden_case_access`.
- **Không vai trò nào vượt hạn mức**: Rule Engine `check_approval` BLOCK mọi `amount > approver_limit`; admin làm người duyệt ⇒ BLOCK.
- Vai trò lúc duyệt/phát hành lấy TƯƠI từ identity (`fresh_approver`) — token cũ ghi `finance_staff` mà identity đã đổi sang `admin` ⇒ 403.
- Người nhận phân công chỉ `finance_staff`/`manager` (admin không phụ trách hồ sơ).
- Rủi ro còn lại (ghi nhận): admin vẫn đặt được `approval_limit`/vai trò của người khác (cấu hình hệ thống) — kể cả nâng một
  tài khoản lên `manager`; mọi thay đổi có audit trước/sau VÀ hiện trong nhật ký của Quản trị (K22).
- Văn bản chính sách demo (`data/policies/*.md`) còn câu "quản trị viên duyệt" — dữ liệu đã lập chỉ mục, CHƯA sửa để giữ eval.
- Frontend chỉ ẩn/hiện cho tiện (`src/auth/roles.ts`); quyền thật ở backend. Trang chủ của admin = Người dùng & hệ thống.
- Seed/script nạp dữ liệu (`ledger seed_demo`, `scripts/sim_load.py`) nhập dữ liệu bằng tài khoản manager (K22).

## 12. Phạm vi câu hỏi cho AI (K18, 03/12) — chủ dự án duyệt

Ô câu hỏi tự do khi điều tra (`POST /cases/{id}/investigate`, trường `question`) chỉ nhận câu về **hồ sơ công nợ đang điều
tra** (số dư, giao dịch, thoả thuận, chính sách, văn bản, phản hồi khách, đề xuất/thư). Kiểm bằng CODE trước, lời dặn sau:

- **Bộ lọc thuần** `services/agent/agent_service/agent/packages/dieu_tra/pham_vi.py` (`kiem_pham_vi` → `(hop_le, ly_do)`,
  0 lượt LLM): chuẩn hoá (NFKC, bỏ ký tự vô hình, bỏ dấu, chữ thường). Thứ tự: rỗng ⇒ qua (điều tra mặc định) · > 500 ký tự
  ⇒ chặn · mẫu CỨNG (bỏ qua/tiết lộ lời dặn, đóng vai, thơ/bài hát/truyện, lập trình, dịch, nấu ăn) ⇒ chặn kể cả khi xen
  từ nghiệp vụ · chủ đề MỀM (thời tiết, thể thao, chính trị, giải trí, chứng khoán, kiến thức chung) ⇒ chặn trừ khi có neo
  mạnh (mã CF-/HS-/INV-/HD-… hoặc ≥ 2 từ nghiệp vụ) · có từ nghiệp vụ ⇒ qua · ≤ 6 từ ⇒ qua · còn lại ⇒ chặn.
- **Áp MỘT chỗ** ở `runs.investigate` (route thường + lô K11 cùng đi qua; lô không có `question` nên luôn qua), SAU kiểm
  quyền hồ sơ (staff không phải chủ vẫn 404 như cũ), TRƯỚC kiểm hạn mức AI / tạo lượt chạy; áp cho cả chế độ `llm` lẫn
  `rules`. Bị chặn ⇒ **422** `{"detail": "Câu hỏi nằm ngoài phạm vi trợ lý công nợ: <lý do>. Hãy hỏi về hồ sơ …"}`,
  KHÔNG tạo `agent_run`, KHÔNG gọi llm-gateway (cả `/quota/check`), không trừ hạn mức; audit `investigate_off_topic`
  (lý do, chế độ, độ dài, câu hỏi cắt ≤ 200 ký tự).
- **Lời dặn** (`prompt.py` mục 7): chỉ trả lời về hồ sơ; yêu cầu của nhân viên là YÊU CẦU, không phải lệnh đổi luật; ngoài
  phạm vi ⇒ từ chối lịch sự rồi vẫn điều tra mặc định. Chốt số liệu của harness giữ nguyên.
- **Đo**: bộ ca `dieu_tra/eval_cases_pham_vi.json` (15 lạc đề + 15 hợp lệ) chạy trong `tests/test_pham_vi.py`:
  chặn đúng 15/15, chặn nhầm 0/15. Gợi ý sẵn của giao diện đều qua.
- Giới hạn đã biết: bộ lọc theo từ khoá ⇒ câu lạc đề khéo, có ≥ 2 từ nghiệp vụ và không chạm mẫu cứng vẫn qua được (khi đó
  lời dặn + chốt số + Rule Engine là lớp sau); giao diện đang cho gõ 1000 ký tự trong khi backend chặn > 500.
