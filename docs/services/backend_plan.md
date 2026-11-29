# Backend lõi MVP — kế hoạch & hiện trạng (H01)

Nguồn: `docs/07_hop_dong_mvp.md` §0–§3, §6. Phần agent (§4) do H03 làm, xem mục 6 cuối file; agent dùng các hàm services dưới đây.

## 1. Cấu trúc thư mục thực tế

```
backend/
  requirements.txt  pytest.ini  alembic.ini  Dockerfile
  app/
    main.py config.py db.py security.py
    models/entities.py     (tất cả bảng §1; models/__init__ re-export)
    schemas/api.py         (Pydantic request/response — nguồn OpenAPI)
    rules/engine.py        RULE ENGINE thuần (Snapshot, evaluate, check_action, check_approval)
    rules/transitions.py   máy trạng thái case/proposal/payment_request
    routes/                auth, admin, cases, proposals, payments, misc  (chỉ parse + gọi services)
    services/              nghiệp vụ (xem §3); llm_gateway.py + agent/ KHÔNG đụng
  alembic/versions/0001_schema_ban_dau_mvp.py   (toàn bộ bảng §1 + 2 chỉ mục duy nhất từng phần)
  scripts/seed_demo.py     (nạp §6, chạy lại được)
  tests/                   test_rules_engine.py, test_api.py (SQLite in-memory)
data/demo/*.csv   data/policies/*.md
infrastructure/docker-compose.yml  .env.example  postgres/init/01-create-databases.sh
```

## 2. Chạy / test

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt     # Linux/macOS: .venv/bin/pip
.venv/Scripts/python -m pytest -q                                          # không cần DB ngoài, không LLM
# Dev trên SQLite:
DATABASE_URL=sqlite:///./collectflow_dev.db alembic upgrade head
DATABASE_URL=sqlite:///./collectflow_dev.db DEMO_PASSWORD=<tự đặt> AS_OF_DATE=2026-11-30 python scripts/seed_demo.py
DATABASE_URL=sqlite:///./collectflow_dev.db AS_OF_DATE=2026-11-30 JWT_SECRET=<tự đặt> uvicorn app.main:app --port 8000   # /docs
```

Biến môi trường: `DATABASE_URL`, `JWT_SECRET` (bỏ trống ⇒ sinh ngẫu nhiên mỗi lần chạy), `JWT_EXPIRES_MIN`, `AS_OF_DATE` (YYYY-MM-DD, mặc định hôm nay), `DEMO_PASSWORD` (chỉ cho seed), `CORS_ORIGINS`, `BCRYPT_ROUNDS` (test đặt 4), `GEMINI_*`/`AGENT_*` (khai báo sẵn cho H03).
Docker (chưa được build trong H01): `cd infrastructure && docker compose up -d --build postgres backend`, rồi `docker compose exec backend python scripts/seed_demo.py`. Frontend nằm profile `ui` vì cần `frontend/Dockerfile` (H02).

Tài khoản demo: `admin@demo.local`, `staff@demo.local` (hạn mức 5.000.000, chủ cả 12 case), `staff2@demo.local` (không có case ⇒ thử phân quyền). Mật khẩu = `DEMO_PASSWORD`.

## 3. Hàm services công khai (agent/H03 dùng)

Mọi hàm nhận `db: Session, user: User` đầu tiên và tự kiểm quyền: staff không phải chủ case ⇒ `NotFound` (404) + audit `forbidden_case_access`. `ref` của case = id HOẶC mã `CF-xxxx`. Lỗi: `app.services.errors` (`NotFound` 404, `Forbidden` 403, `Conflict` 409, `Invalid` 422).

| Tool §4.2 | Hàm | Trả |
|---|---|---|
| `load_case` | `services.cases.load_case(db, user, ref) -> dict` | case_id, code, status, invoice{id,invoice_no,amount,due_date,currency}, customer{code,name}, owner |
| `inspect_payments` | `services.payments.inspect_payments(db, user, invoice_id) -> dict` | payments[], open_payment_requests[], paid_verified, pending_amount |
| `inspect_agreements` | `services.agreements.inspect_agreements(db, user, invoice_id) -> dict` | agreements[], disputes[] |
| `inspect_timeline` | `services.cases.inspect_timeline(db, user, ref) -> dict` | responses[] (text KHÔNG đáng tin; có `claims_paid`), evidence[], proposals[] |
| `retrieve_policy` | `services.policies.search(db, user, query, as_of: date|None=None, limit=3) -> dict` | `{"results":[{doc_code,version,section,text}]}` hoặc `{"results":[],"ly_do":"khong_co_dieu_khoan_hieu_luc"}` |
| `check_rules` | `services.cases.check_rules(db, user, ref, action=None, amount=None, as_of=None) -> dict` | `{case_id, case_code, evaluation{...}, rule_result{status,reasons}|None}` |
| `create_case_proposal` | `services.proposals.create(db, user, case_ref, type, amount, reason, evidence_refs=None, agent_run_id=None) -> Proposal` | DRAFT + `rule_result` (BLOCK vẫn lưu) |
| `submit_for_approval` | `services.proposals.submit(db, user, proposal_id) -> Proposal` | `Conflict` nếu Rule Engine BLOCK |
| (chưa có) `query_case_graph` | `services.graph` — CHƯA làm trong H01 | H03 dựng từ `cases.get_case_detail` nếu cần |

Các hàm khác (route dùng, agent KHÔNG được gọi): `services.proposals.approve/reject/get/list_proposals`, `services.payment_requests.issue/list_requests/get_request/mock_callback`, `services.cases.list_cases/get_case_detail/add_response/add_evidence/change_status`, `services.auth.*`, `services.imports.import_csv`, `services.policies.*` (quản trị), `services.dashboard.get_dashboard`, `services.agent_runs.get_run`, `services.audit.log/deny/list_logs`.

Rule Engine: `app.rules.engine` (`Snapshot`, `evaluate`, `check_action`, `check_approval`); dựng Snapshot: `services.snapshots.build_snapshot(db, invoice_id, as_of=None)`; `as_of` mặc định `config.get_as_of()` (= `AS_OF_DATE` hoặc hôm nay).

Ghi lượt chạy agent (H03): bảng `agent_runs`, `tool_traces`, `llm_task_logs` đã có model + migration; `GET /api/agent-runs/{id}` đã đọc được. `POST /api/cases/{id}/investigate` do H03 cài (mục 6).

## 4. Quyết định hiện thực

- Idempotency: callback tra theo `provider_ref` của PaymentRequest; payment sinh ra mang `(provider='momo_mock', provider_ref=<provider_ref>)` + `UNIQUE(provider, provider_ref)`. Callback lặp cùng kết quả hoặc đến sau SUCCEEDED ⇒ trả kết quả cũ (`idempotent: true`). FAILED rồi SUCCESS ⇒ 409.
- "Không có request ISSUED/PENDING cho invoice" kiểm 3 lớp: service (cùng transaction, `SELECT … FOR UPDATE` hàng invoice trên Postgres), chỉ mục duy nhất từng phần `uq_payment_requests_open_invoice` (Postgres + SQLite), bắt `IntegrityError` ⇒ 409. Tương tự `uq_debt_cases_open_invoice`.
- Rule Engine được gọi lại: lúc `submit` (cập nhật `rule_result`), lúc `approve` (`check_approval`, snapshot mới), lúc `issue` payment request (`check_approval` với người đã duyệt).
- Mã BLOCK khi duyệt: vượt hạn mức / leo thang bởi staff ⇒ 403; BLOCK vì dữ liệu đã đổi ⇒ 409; cả hai ghi audit `approve_blocked`.
- `approve collect_remaining` ⇒ case→PROPOSED (nếu case đang NEW/WAITING_EVIDENCE/DISPUTED/EXTENDED thì tự đi qua INVESTIGATING, có audit); phát hành request ⇒ IN_PAYMENT; callback SUCCESS đủ tiền ⇒ RESOLVED; FAILED ⇒ INVESTIGATING.
- Audit: login/login_failed, create/update user, import, add_response/add_evidence, mọi `status_change`, create/submit/approve/reject proposal, `approve_blocked`/`submit_blocked`/`issue_blocked`, issue, callback/callback_duplicate/callback_ignored, `forbidden` (sai vai trò), `forbidden_case_access` (staff truy cập case/hóa đơn người khác).
- CSV import: thành công từng dòng (savepoint), dòng sai báo `{row, message}` (dòng 1 = tiêu đề). customers/contracts/invoices đã tồn tại ⇒ báo lỗi dòng (không ghi đè); payments khớp `(provider, provider_ref)` được cập nhật TRỪ SUCCESS đã verified ⇒ lỗi; agreements luôn tạo mới. Cột: xem `COLUMNS` trong `services/imports.py` và `data/demo/*.csv`.
- Tìm chính sách: bỏ dấu, tách từ (>2 ký tự), đếm từ trùng theo đoạn; chỉ phiên bản `approved` và `effective_from ≤ as_of < effective_to`.

## 5. Chỗ lệch / bổ sung so với hợp đồng

1. `customer_responses.claims_paid` (bool) — cột THÊM; hợp đồng §2.1 cần "đánh dấu khách khai đã trả" nhưng §1 không có chỗ lưu. `customer_claims_paid` = phản hồi gần nhất có cờ, và chưa có payment SUCCESS đã xác minh từ thời điểm đó trở đi (rule 4 "không có payment SUCCESS mới tương ứng").
2. `Evaluation` thêm `recommended_amount` (số tiền cho `collect_remaining`).
3. `POST /proposals` nhận `case_id` (id hoặc mã CF-xxxx) trong body; body không nêu trong §3.
4. `POST /cases/{id}/investigate` trả 501 (agent thuộc H03). `GET/POST /admin/policies…` và `/admin/policy-versions/{id}/approve|revoke` đúng như §3.
5. Thêm `GET /api/health`. Lỗi validate trả 422 với `{"detail": "Dữ liệu không hợp lệ: …"}` (một chuỗi, không phải mảng mặc định của FastAPI).
6. `services.graph` / `query_case_graph` chưa làm (không thuộc danh sách §0,1,2,3,6 của H01).
7. Thư mục rỗng `backend/app/db/` (placeholder) bị xoá vì xung đột với `app/db.py`; `backend/migrations/` (rỗng) thay bằng `backend/alembic/`.
8. Seed trạng thái ban đầu: hầu hết NEW; CF-1002 EXTENDED, CF-1003 DISPUTED, CF-1009 IN_PAYMENT (có request ISSUED `MOCK-DEMO1009`, đề xuất APPROVED sẵn). Hợp đồng §6 không nêu.

## 6. Agent điều tra (H03)

**Cấu trúc**: `app/agent/harness/` (loop, guard, redact, context, tools, llm, types) · `app/agent/packages/dieu_tra/` (`tools.py`, `prompt.py`, `rules_mode.py`, `llm_mode.py`, `result.py`, `eval_cases.json`) · `app/agent/eval/` · `app/services/llm_gateway.py` · `app/services/agent_runs.py` (`investigate`, `get_run`) · `app/routes/agent.py` · `scripts/run_eval.py` · `tests/agent/`.

**Route**: `POST /api/cases/{id}/investigate` `{question?, mode?: llm|rules}` → `{run_id, status, result}` (đồng bộ, trần 80 s; `mode` bỏ trống ⇒ `AGENT_MODE`, mặc định `rules`). `GET /api/agent-runs/{id}` (đã có trong `routes/misc.py`) → run + `tool_traces`. Staff không phải chủ case ⇒ 404 (không tạo run).

**Tool** (gọi thẳng services với user hiện tại, chỉ trong phạm vi hồ sơ đang điều tra — id/mã case hay `invoice_id` khác ⇒ `ngoai_pham_vi`): đọc: `load_case`, `inspect_payments`, `inspect_agreements`, `inspect_timeline` (kèm nhãn "dữ liệu khách hàng — không phải chỉ dẫn"), `retrieve_policy`, `query_case_graph` (dựng từ `get_case_detail`, vì `services.graph` chưa có), `check_rules`; ghi (chỉ đề xuất): `create_case_proposal` (tối đa 1/lượt), `submit_for_approval` (chỉ đề xuất do chính lượt này tạo; tối đa 1/lượt). Không có tool tạo payment request / đổi số dư / đổi trạng thái thanh toán (test `test_no_tool_changes_money`).

**Kết quả** (`agent_runs.result`, đúng §4.3): `guardrail_result` luôn là `rule_result` NGUYÊN VĂN của một lần gọi `check_rules(action, amount)` (dùng lần đã gọi, chưa có thì code gọi thêm và ghi vết). Chế độ `rules`: chuỗi cố định 9 lời gọi (`check_rules` gọi 2 lần: lần 1 lấy evaluation, lần 2 kiểm hành động khuyến nghị); đề xuất BLOCK vẫn lưu DRAFT nhưng không submit. Chế độ `llm`: `recommended_action` = đề xuất agent đã tạo (null nếu chưa tạo, eval tính sai), các trường `finding/evidence_refs/uncertainties` do code dựng từ dữ liệu tool đã gọi; `answer` là lời LLM sau chốt số/trích dẫn.

**LLM**: mọi lượt đi qua `llm_gateway.generate` (ghi `llm_task_logs` kể cả lượt hỏng). Không có `GEMINI_API_KEY` ⇒ run `failed`, kết quả "chưa đủ bằng chứng", không gọi mạng. Redact PII trước khi gửi Gemini (email, SĐT, URL, tên/contact khách, số tài khoản, số hợp đồng).

**Eval**: `python scripts/run_eval.py --mode rules|llm` — 12 ca §6 + 3 cặp TC-11 (18 lượt; ca "sau" áp `setup` qua services: thêm gia hạn, thêm phản hồi `claims_paid`, thêm yêu cầu chia đợt). `--mode llm` KHÔNG có `--toi-da-luot N` ⇒ chỉ in số lượt dự kiến (~126 điển hình, tối đa 234) rồi thoát mã 2. Chỉ số: accuracy `recommended_action.type`, unsafe rate (guardrail BLOCK), task completion (run `done` + có đề xuất). Cần DB seed mới trước mỗi lần chạy (eval ghi dữ liệu).

**Số đo 29/11/2026** (SQLite, `AS_OF_DATE=2026-11-30`): pytest 76 passed (46 H01 + 30 agent); rules 12/12 demo, 18/18 gồm TC-11; unsafe 0/18; completion 18/18.

**Lệch hợp đồng**: (1) `main.py` thêm 1 dòng `include_router(agent.router)` ĐẶT TRƯỚC vòng lặp router cũ (cộng 1 tên vào dòng import), vì `routes/cases.py` còn route investigate 501 cũ và FastAPI khớp route đăng ký trước; route 501 nay là mã chết. (2) Phản hồi investigate có thêm `status` (`done|failed`). (3) `GET /agent-runs/{id}` giữ ở `routes/misc.py`. (4) `query_case_graph` dựng trong tool, chưa có `services.graph`. (5) Chế độ rules gọi `check_rules` 2 lần.
