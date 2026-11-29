# H01 — Backend lõi MVP (P1): FastAPI monolith, dữ liệu, Rule Engine, API, seed, test

> Giao 29/11/2026 (S01). Quyết định: D1′, D5–D10 (`_warroom/decisions/LOG.md`). **Hợp đồng bắt buộc: `docs/07_hop_dong_mvp.md`** (đọc hết trước khi code).
> Luật dự án: `AGENTS.md`. Trạng thái: ✅ nghiệm thu 29/11 (M1).

## Mục tiêu
Hiện thực §0, §1, §2, §3, §6 của hợp đồng: backend chạy được, có migration, có dữ liệu demo 12 ca, có test. KHÔNG làm agent (§4) — H03 làm sau, dùng các hàm services của bạn.

## 0. Đo trước
- `python --version` (cần ≥ 3.11). Ghi phiên bản vào Báo cáo.
- Xem `backend/` hiện có: `app/agent/harness`, `app/agent/eval`, `app/services/llm_gateway.py` là code CHÉP từ dự án khác, CHƯA chạy được — KHÔNG sửa, KHÔNG import chúng (H03 lo).

## Phạm vi được sửa / tạo
- `backend/pyproject.toml` hoặc `backend/requirements.txt` (ghim phiên bản: fastapi, uvicorn, sqlalchemy>=2, alembic, psycopg[binary], pydantic-settings, pyjwt, bcrypt, python-multipart, httpx, pytest).
- `backend/app/{main.py,config.py,db.py,security.py}`, `backend/app/models/*`, `schemas/*`, `rules/*`, `routes/*`, `services/*` (TRỪ `services/llm_gateway.py`).
- `backend/alembic.ini`, `backend/alembic/**` (migration đầu = toàn bộ bảng §1, kể cả `agent_runs`, `tool_traces`, `llm_task_logs`).
- `backend/scripts/seed_demo.py`, `backend/tests/**` (TRỪ `tests/agent/`), `backend/Dockerfile`.
- `infrastructure/docker-compose.yml`, `infrastructure/.env.example`, `infrastructure/postgres/init/01-create-databases.sh` — viết lại cho monolith: services `postgres` + `backend` (8000) + `frontend` (5173, build từ `frontend/`); một DB `collectflow_db`.
- `data/demo/*.csv` (dữ liệu §6 dạng CSV, để thử màn nhập dữ liệu) và `data/policies/*.md` (3 chính sách mẫu §6).
- `docs/services/backend_plan.md` (MỚI): cấu trúc thư mục thực tế, **danh sách hàm services công khai kèm chữ ký** (H03 sẽ dùng cho tool agent), cách chạy, cách test, chỗ lệch hợp đồng nếu có.

## Yêu cầu chi tiết
1. Services nhận `(db: Session, user: User, ...)` và tự kiểm quyền (staff chỉ case owner_id = mình ⇒ không tìm thấy = 404). Route chỉ parse + gọi service. Viết audit_logs cho: login, mọi thay đổi trạng thái, approve/reject, payment request, callback, mọi lần bị từ chối quyền.
2. Rule Engine đúng §2 (hàm thuần, có `Snapshot`, `evaluate`, `check_action`, `check_approval`); services có hàm dựng Snapshot từ DB (`build_snapshot(db, invoice_id, as_of)`). `as_of` mặc định = ngày hôm nay, cho phép ghi đè bằng biến môi trường `AS_OF_DATE` (demo dùng 2026-11-30).
3. Phát hành payment request: kiểm "không có request ISSUED/PENDING cho invoice" trong CÙNG transaction; callback idempotent theo `provider_ref` (TC-09) — gọi lần 2 không tạo payment thứ hai, trả kết quả cũ.
4. Seed §6 đầy đủ 12 ca + 3 user + 4 bản chính sách; mật khẩu từ env `DEMO_PASSWORD` (thiếu ⇒ dừng với thông báo). Seed chạy lại được (xoá dữ liệu demo theo mã rồi nạp lại).
5. CORS cho `http://localhost:5173`. OpenAPI tự sinh (`/docs`) phải đầy đủ schema response — H02 đọc nó.

## Tiêu chí xong (bằng số, ghi vào Báo cáo)
- `pytest -q` trong `backend/` xanh; liệt kê số test và các ca: Rule Engine TC-01…TC-08 + biến thể hết gia hạn; TC-09; TC-10 (403 + audit); request trùng ⇒ 409; staff2 xem case của staff ⇒ 404; staff gọi /admin ⇒ 403 + audit; CSV dòng sai ⇒ errors có số dòng; chuyển trạng thái sai ⇒ 409.
- Một test end-to-end bằng TestClient: seed (vào SQLite) → login staff → `GET /cases` thấy đúng case của mình → evaluation của 12 case khớp cột "Kỳ vọng `recommended`" §6 (in bảng 12 dòng vào Báo cáo).
- `python -c "import app.main"` chạy được; `alembic upgrade head` chạy được trên SQLite tạm (`DATABASE_URL=sqlite:///./tmp_check.db`, xoá file sau đó).

## Cấm
- Không đọc/in file `.env` thật, khoá, mật khẩu. Không gọi Gemini/LLM. Không bật/build Docker. Không cài gói toàn cục ngoài `pip install -r` cho backend (dùng venv `backend/.venv`, đã có trong .gitignore — nếu chưa có thì thêm dòng `backend/.venv/`).
- Không sửa file ngoài phạm vi trên. Không `git commit`.
- Không import/exec script lạ để "xem thử" — đọc file.

## Báo cáo
- **Python**: 3.13.7 (≥ 3.11). Venv `backend/.venv`; gói ghim trong `backend/requirements.txt`.
- **pytest -q** (trong `backend/`): `46 passed` (~6 giây, SQLite in-memory, không LLM). 19 test Rule Engine (`tests/test_rules_engine.py`: TC-01…TC-08, biến thể hết gia hạn, gia hạn mới "requested" không tính, payment chưa verified/FAILED/UNKNOWN không tính, điều chỉnh, check_action, TC-10 check_approval, escalate chỉ admin) + 27 test route/service (`tests/test_api.py`: login+audit, 401, staff gọi /admin ⇒ 403 + audit `forbidden`, CRUD user, staff2 xem case ⇒ 404 + audit, TC-10 (403 + audit `approve_blocked`), luồng thu tiền đủ, request trùng ⇒ 409, TC-09 (CF-1009 và request mới: callback lặp không tạo payment thứ hai), callback FAILED/PENDING, duyệt chạy lại Rule Engine trên snapshot mới, đề xuất sai trạng thái ⇒ 409, escalate chỉ admin, chuyển trạng thái sai ⇒ 409, claims_paid ⇒ request_evidence, TC-11, CSV dòng sai có số dòng, CSV không ghi đè payment SUCCESS đã verified, TC-12 + vòng đời phiên bản chính sách, dashboard, seed chạy lại được, OpenAPI có schema, CORS 5173, end-to-end 12 ca).
- **Kiểm khác**: `python -c "import app.main"` OK; `alembic upgrade head` + `downgrade base` OK trên `sqlite:///./tmp_check.db` (đã xoá file); `seed_demo.py` chạy 2 lần liền OK, thiếu `DEMO_PASSWORD` ⇒ dừng exit 1 với thông báo.
- **Bảng 12 ca** (end-to-end: seed → login staff → `GET /cases` thấy đúng 12 case của mình → `GET /cases/{id}` evaluation; AS_OF_DATE=2026-11-30):

| Ca | Kỳ vọng `recommended` | Thực tế | Số tiền |
|---|---|---|---|
| CF-1001 | collect_remaining | collect_remaining | 5.500.000 |
| CF-1002 | stop_reminder | stop_reminder | — |
| CF-1003 | request_evidence | request_evidence | — |
| CF-1004 | wait_verification | wait_verification | — |
| CF-1005 | stop_reminder | stop_reminder | — |
| CF-1006 | collect_remaining | collect_remaining | 4.200.000 |
| CF-1007 | request_evidence | request_evidence | — |
| CF-1008 | escalate_approval | escalate_approval | — |
| CF-1009 | wait_verification | wait_verification | — |
| CF-1010 | collect_remaining | collect_remaining | 12.000.000 |
| CF-1011 | collect_remaining | collect_remaining | 3.000.000 |
| CF-1012 | collect_remaining | collect_remaining | 2.500.000 |

- **File tạo/sửa**: `backend/requirements.txt, pytest.ini, alembic.ini, Dockerfile`; `backend/app/{main,config,db,security}.py`, `app/models/{__init__,entities}.py`, `app/schemas/api.py`, `app/rules/{engine,transitions}.py`, `app/routes/{auth,admin,cases,proposals,payments,misc}.py`, `app/services/{errors,audit,access,snapshots,auth,cases,proposals,payment_requests,payments,agreements,policies,imports,dashboard,agent_runs}.py`; `backend/alembic/{env.py,script.py.mako,versions/0001_schema_ban_dau_mvp.py}`; `backend/scripts/{__init__,seed_demo}.py`; `backend/tests/{conftest,test_rules_engine,test_api}.py`; `data/demo/{customers,contracts,invoices,payments,agreements}.csv`; `data/policies/POL-0{1,2,3}_*.md`; `infrastructure/{docker-compose.yml,.env.example,postgres/init/01-create-databases.sh}` (viết lại); `docs/services/backend_plan.md`.
- **Ngoài danh sách phạm vi (tối thiểu, cần biết)**: `.dockerignore` ở gốc repo (Dockerfile build từ gốc repo); thêm `backend/*.db` vào `.gitignore` (`.venv/` đã có sẵn); xoá thư mục rỗng `backend/app/db/` (xung đột `app/db.py`) và `backend/migrations/` (rỗng, thay bằng `alembic/`) cùng `scripts/.gitkeep`.
- **Lệch/bổ sung hợp đồng** (chi tiết `docs/services/backend_plan.md` §5): (1) cột thêm `customer_responses.claims_paid` (§1 không có chỗ lưu cờ "khách khai đã trả" mà §2.1 cần); (2) `Evaluation.recommended_amount`; (3) `POST /proposals` nhận `case_id` trong body; (4) `/cases/{id}/investigate` trả 501 (agent là H03); (5) lỗi validate 422 gộp thành một chuỗi `detail`; (6) `GET /api/health`; (7) trạng thái ban đầu của case seed (§6 không nêu): CF-1002 EXTENDED, CF-1003 DISPUTED, CF-1009 IN_PAYMENT, còn lại NEW; (8) thêm chỉ mục duy nhất từng phần ở DB cho "1 request mở / invoice" và "1 case mở / invoice" ngoài kiểm trong service.
- **Chưa làm / việc dở**: `services.graph` (`query_case_graph`) vì không thuộc §0-3,6; chưa build/chạy Docker và chưa thử trên Postgres thật (migration + chỉ mục từng phần mới kiểm trên SQLite; `FOR UPDATE` chỉ có tác dụng trên Postgres); `frontend` trong compose đặt profile `ui` vì chưa có `frontend/Dockerfile` (H02); `JWT_SECRET` bỏ trống ⇒ sinh ngẫu nhiên mỗi lần chạy (chạy nhiều worker phải đặt cố định). Không `git commit`.

