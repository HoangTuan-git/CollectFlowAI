# 09 — Kế hoạch chi tiết các đợt chuyển sang microservices (D15)

> Đi kèm `docs/08_kien_truc_microservices.md` (kiến trúc đích, đã duyệt 01/12/2026). Tài liệu này nói **làm gì, theo thứ tự nào,
> xong khi nào** cho từng đợt.
>
> **Nhịp làm việc (chủ dự án yêu cầu 01/12):** code xong các đợt M0–M6 trước; mỗi đợt chỉ kiểm chứng bằng test **không tốn lượt
> Gemini** (test đơn vị, test hợp đồng, test cụm ở chế độ quy tắc). **Đo chung** (eval A/B bằng Gemini, so với M21–M25) dồn về
> đợt cuối M7. Mỗi đợt có commit riêng; tag `monolith-final` là phương án lùi.

## 0. Quy ước chung cho mọi đợt

**Cấu trúc kho:**

```
libs/collectflow_common/        thư viện hạ tầng dùng chung (KHÔNG chứa nghiệp vụ, KHÔNG chứa Rule Engine)
services/<tên>/                 app/ (main, models, routes, services), alembic/, tests/, Dockerfile, requirements.txt
backend/                        monolith — thu nhỏ dần qua từng đợt; cuối M4 trở thành services/ledger
infrastructure/                 compose dev (cả cụm) + prod, Caddyfile (api-gateway), init nhiều DB
contracts/<service>.openapi.json   hợp đồng API đã chốt
data/                           dữ liệu demo dùng chung cho seed của mọi service
```

**Định danh xuyên service:** khoá chính vẫn là UUID chuỗi. Dữ liệu demo dùng **id tất định** `uuid5(NS, "<loại>:<mã>")`
(ví dụ `invoice:INV-1001`), nên seed của từng service tự chạy độc lập mà id vẫn khớp nhau. Bỏ mọi khoá ngoại trỏ sang bảng
của service khác; chỉ giữ cột id và kiểm tồn tại qua API khi cần.

**Người dùng trong service:** thay ORM `User` bằng `Principal(id, email, role, full_name, approval_limit)` dựng từ JWT. Hạn mức
duyệt **luôn hỏi lại identity** lúc duyệt hoặc phát hành (claim trong JWT chỉ để hiển thị).

**Lỗi và audit:** `ServiceError` (NotFound, Conflict, Invalid, Forbidden) và trình xử lý lỗi chuyển vào thư viện chung.
`audit.log(...)` giữ nguyên chữ ký, nhưng ghi sự kiện `audit.recorded` vào outbox của service, trong cùng giao dịch.

**Mỗi đợt xong khi:**
1. Test đơn vị của service mới và phần monolith còn lại đều xanh. Tổng số test ≥ 167, không xoá test cũ: chỉ chuyển về service sở hữu.
2. Test hợp đồng cho các API mới xanh.
3. Test cụm (`tests_cluster/`, chạy trên `docker compose`, chế độ quy tắc, 0 lượt Gemini) cho các luồng chạm tới đợt đó xanh.
4. Ghi warroom: một dòng M ở measurements (số test, số luồng cụm) và nhật ký trong TINH_THE.

## M0 — Nền tảng (ước 2–3 ngày)

**Mục tiêu:** có đủ hạ tầng để tách service; monolith chạy sau api-gateway, chưa đổi hành vi.

| Hạng mục | Nội dung |
| :-- | :-- |
| `libs/collectflow_common` | `auth` (kiểm JWT RS256 qua JWKS có cache; `require_role`; `Principal`; xin token dịch vụ bằng client credentials) · `http` (client httpx: hạn thời gian, chuyển tiếp `Authorization` và `X-Request-Id`, chỉ thử lại thao tác đọc hoặc có khoá idempotency, lỗi ⇒ `ServiceError`) · `errors` + trình xử lý FastAPI · `outbox` (mixin bảng outbox, `before_flush` ghi sự kiện, luồng chuyển tiếp lên Redis Streams) · `inbox` (vòng tiêu thụ consumer group, bảng inbox chống lặp, ack sau commit) · `events` (phong bì) · `ids` (uuid5 tất định) · `logging` (gắn request id) |
| Broker | Redis 7 (Streams), một container, có volume |
| Postgres | script khởi tạo tạo database + user riêng cho 11 service (mật khẩu lấy từ `.env`, không cài cứng) |
| api-gateway | Caddy: định tuyến theo tiền tố `/api/...`; ở M0 mọi đường dẫn vẫn tới monolith |
| Khung test | `pytest` riêng cho thư viện; thư mục `tests_cluster/` + script chạy cụm; khung test hợp đồng (so lời gọi httpx giả với `contracts/*.openapi.json`) |
| Script | `scripts/test_all.sh` chạy pytest của mọi service + monolith |

**Xong khi:** test thư viện xanh (outbox → Redis → inbox nhận đúng một lần dù giao lặp; JWT sai chữ ký hoặc hết hạn bị từ chối);
167 test monolith xanh; frontend chạy qua gateway như cũ.

## M1 — identity + llm-gateway (ước 2–3 ngày)

**identity-service** (UC01): bảng `users`; API `POST /auth/login`, `GET /me`, `GET/POST/PATCH /admin/users`,
`/.well-known/jwks.json`, `POST /internal/token` (token dịch vụ theo scope), `GET /internal/users/{id}` và
`GET /internal/users?ids=` (tên hiển thị, hạn mức). Mỗi lần từ chối quyền phát `audit.recorded`.

**llm-gateway-service** (UC04 phần LLM): chuyển nguyên `services/llm_gateway.py` cùng bảng `llm_task_logs`. API `POST /v1/generate`
(nhận messages, tools, temperature, `run_id`, `budget`), `POST /v1/embed`, `GET /v1/usage/today`. **Chỉ service này đọc
`GEMINI_API_KEY`.**

**Monolith:**
- `security.py` kiểm JWT qua JWKS và trả `Principal`; bỏ HS256.
- Migration 0004: bỏ khoá ngoại tới `users`, chuyển bảng users sang identity bằng script sao chép dữ liệu, giữ nguyên id.
- `llm_gateway.py` thành client HTTP **giữ nguyên chữ ký hàm**, nên harness và tool không đổi.
- Chỗ nào cần tên người dùng thì hỏi identity theo lô.

**Gateway:** `/api/auth/*`, `/api/me`, `/api/admin/users*` → identity.

**Xong khi:**
- test 403 + audit, đăng nhập sai, token hết hạn đều xanh ở identity;
- test của llm_gateway (nhịp, 429, 503, trần ngày, hạn mức nhà cung cấp) xanh ở service mới với Gemini giả;
- test cụm: đăng nhập → danh sách hồ sơ → chạy agent chế độ quy tắc.

### M1 — đã làm (02/12, M27) và chỗ lệch so với kế hoạch trên

- **Không bỏ bảng `users` của monolith:** giữ làm **BẢN SAO chỉ-đọc** (cập nhật bằng sự kiện `user.upserted` và từ claim
  JWT đã kiểm chữ ký), để khoá ngoại `owner_id`… và tên hiển thị không phải đổi trước M4. `password_hash` chỉ chuyển sang
  cho phép NULL (migration 0004), **chưa xoá** — tránh mất mật khẩu nếu migration chạy trước script chuyển dữ liệu.
- Hạn mức duyệt lúc duyệt/từ chối/phát hành hỏi identity (`remote.fresh_approver`); identity không trả lời ⇒ 503, không duyệt.
- `audit.recorded` của identity được monolith ghi vào `audit_logs` (tới M5).
- Script chuyển dữ liệu một lần (chỉ THÊM, không ghi đè): `services/identity/scripts/import_from_monolith.py` (giữ id +
  hash), `services/llm_gateway/scripts/import_from_monolith.py` (`llm_task_logs`, để trần ngày đếm đúng).
- **Chuyển cụm dev — ĐÃ LÀM 02/12 (M33)** sau M6, một lần cho cả 11 service (bản cũ ở đây dành cho M1 đã lỗi thời vì
  backend/ đã xoá). Trong `infrastructure/`: sao lưu `docker compose exec postgres pg_dumpall -U postgres > ../_warroom/backups/….sql`
  → `python ../scripts/ensure_env_keys.py .env` → `docker compose --profile init run --rm db-init` →
  `docker compose --profile ui up -d --build --wait --remove-orphans` (gỡ container backend) → `restart gateway` →
  `exec <svc> python scripts/import_from_monolith.py` theo thứ tự identity, llm-gateway, customer, ledger, case, document,
  kg-rag, approval, payment, agent, report → admin `POST /api/admin/graph/rebuild` (xoá đồ thị cũ, 0 lượt Gemini).
  `collectflow_db` chỉ bị đọc, giữ làm nguồn đối chiếu.

## M2 — document + kg-rag (ước 3–4 ngày)

**document-service** (UC03 + tài liệu nghiệp vụ):
- Bảng `policy_documents`, `policy_versions`, `documents`; chuyển `services/policies.py`, `services/documents.py`, `rag/extract.py`.
- API như hiện tại: `/admin/policies*`, `/admin/policy-versions/*`, `/documents*`, `/policies/search` (từ khoá, dùng làm đường dự phòng).
- Liên kết hồ sơ, hợp đồng, khách lưu bằng id; mã được tra qua API của chủ sở hữu.
- Sự kiện: `policy_version.approved/revoked`, `document.approved/revoked`, kèm văn bản đã trích (hoặc đường lấy văn bản).

**kg-rag-service:**
- Bảng `chunks`, bảng tra `owners` (hồ sơ nào thuộc staff nào), Neo4j.
- Chuyển `rag/chunking.py`, `rag/embedder.py` (embed gọi llm-gateway), `graph/*`, `services/graph.py`, `services/graph_rag.py`, `services/chunks.py`.
- Phép chiếu (`projection.py`) đổi nguồn: dựng nút và cạnh từ **dữ liệu trong sự kiện** thay vì đọc DB. Sự kiện cho đồ thị không mang tiền (B10).
- API: `POST /retrieve` (query, kinds, case_id, as_of, k), `GET /cases/{id}/graph`, `POST /admin/rebuild`, `GET /admin/check`, `POST /admin/embed-pending`.
- Dựng lại và kiểm tra đồ thị: gọi `GET /internal/export?entity=&page=` của từng service.

**Monolith:**
- Bỏ `graph_outbox` và GraphWorker; phát sự kiện qua outbox chung (M0) cho các thực thể nó còn giữ.
- Tool `retrieve_policy`, `search_case_documents`, `query_case_graph` gọi kg-rag; Neo4j hỏng thì rơi về `/policies/search` (giữ `tu_khoa_du_phong`).

**Gateway:** `/api/admin/policies*`, `/api/admin/policy-versions*`, `/api/documents*`, `/api/policies/search` → document; `/api/cases/*/graph` → kg-rag.

**Xong khi:**
- test của graph, graph_rag, rag, documents xanh ở service mới;
- test cụm: tải → duyệt → tách đoạn → đồ thị có Chunk; dựng lại rồi kiểm tra cho kết quả KHỚP;
- truy xuất với embedder giả trả đúng thứ tự như test hiện tại. Đo hit@k bằng Gemini để sang M7.

### M2 — đã làm (02/12, M28) và chỗ lệch so với kế hoạch trên

- **Cạnh giữa service tham chiếu bằng MÃ** (`to_code`: CF-/HD-/KH-/POL-…), kg-rag tra id trong kho (`find_by_prop`) — id
  của monolith đổi sau mỗi lần seed lại, mã thì ổn định. document-service lưu liên kết bằng mã (+ id lúc tải).
- **Dựng lại đồ thị = kéo ẢNH CHỤP** `GET /internal/graph/export` của monolith + document (đồng bộ, nút trước rồi cạnh),
  không phát lại sự kiện — tránh lệch thứ tự khi sự kiện tới bất đồng bộ; `check` so đúng số nút + cạnh như trước.
- Monolith KHÔNG còn Neo4j: worker chiếu thay đổi thành sự kiện `graph.*` (outbox, cùng giao dịch) → Redis → kg-rag.
  Phản hồi khách phát `chunk.source_upserted`. Nút nguồn văn bản (tái) chiếu ⇒ kg-rag chiếu lại Chunk của nó (sự kiện lệch
  thứ tự vẫn nối được HAS_CHUNK).
- `owners` của tài liệu chụp lúc tải/duyệt (đổi người phụ trách hồ sơ sau đó không tự cập nhật — ghi nhận, xử lý ở M4).
- Eval chế độ llm trong tiến trình không còn dựng đồ thị trong bộ nhớ ⇒ eval B đầy đủ chạy qua cụm ở M5/M7.
  `scripts/eval_retrieval.py`, `embed_pending.py`, `rebuild_graph.py` của monolith đã bỏ (thay bằng API admin của kg-rag:
  `/api/admin/graph/{rebuild,check,embed-pending}`); eval truy xuất làm lại ở M5.
- Bảng `policy_documents/policy_versions/documents/chunks` cũ của monolith GIỮ (không còn ORM) để script chuyển dữ liệu đọc;
  migration 0006 gỡ khoá ngoại của `documents` cũ. Xoá hẳn ở M4.
- **Lỗi tìm ra nhờ cụm test:** khoá advisory cấp phiên trong worker đồ thị có thể bị giữ mãi (unlock chạy trên kết nối khác
  của pool) ⇒ worker treo. Đã đổi sang `pg_advisory_xact_lock`. Lỗi tiềm ẩn từ trước D15, lộ ra khi nhiều luồng dùng pool.

## M3 — approval + payment (ước 3–4 ngày, rủi ro cao nhất)

**approval-service** (UC09, UC10):
- Bảng `proposals`, `approvals`; chuyển `services/proposals.py`.
- API `/proposals*` (list, create, submit, approve, reject).
- Lúc tạo, gửi duyệt và duyệt đều gọi đồng bộ ledger `POST /rules/check-action` hoặc `/rules/check-approval`; lúc duyệt hỏi identity hạn mức. Ledger hoặc identity không trả lời thì **từ chối**.
- Route duyệt từ chối lời gọi có `X-Agent-Run-Id`.
- Sự kiện `proposal.*`, `approval.decided` mang đủ trường của B5.

**payment-service** (UC10 phát hành, UC11):
- Bảng `payment_requests` (thêm cột `ledger_ack`) và `ipn_inbox`; chuyển `services/payment_requests.py`.
- Phát hành **vẫn do người dùng bấm** `POST /payment-requests` như hiện nay. Đây là chỗ lệch với docs/08 §6.1: bản đó viết là phát hành tự động theo sự kiện; giữ cách hiện tại để không đổi sản phẩm. Khi phát hành:
  - hỏi approval: đề xuất APPROVED, loại `collect_remaining`, người duyệt;
  - hỏi identity hạn mức của người duyệt;
  - gọi ledger `/rules/check-approval` với snapshot tươi;
  - chỉ mục duy nhất từng phần chặn request mở thứ hai.
- `POST /payments/mock/callback`: ghi `ipn_inbox` (khoá duy nhất) → đổi trạng thái → outbox `payment_request.settled`, trong một giao dịch.
- `GET /internal/invoices/{id}/open-requests`: đếm ISSUED/PENDING, **cộng các request SUCCESS mà `ledger_ack = false`**.
- Nhận `payment.recorded` thì đặt `ledger_ack = true`.

**Monolith (phần ledger):**
- API mới `POST /rules/check-action`, `POST /rules/check-approval`, `POST /internal/invoices/evaluate`.
- `build_snapshot` lấy `open_payment_requests` từ payment-service; lỗi thì trả 503, không mặc định 0.
- Nhận `payment_request.settled` rồi ghi `Payment(SUCCESS, verified_at)` với khoá duy nhất `(provider, provider_ref)`, phát `payment.recorded`.
- Trạng thái hồ sơ theo luồng tiền (IN_PAYMENT, RESOLVED) đổi bằng sự kiện `payment_request.issued/settled`. Đến M4 việc này chuyển sang case-service.

**Gateway:** `/api/proposals*` → approval; `/api/payment-requests*`, `/api/payments/*` → payment.

**Xong khi**, toàn bộ là test cụm:
- TC-09: request trùng thì 409;
- TC-10: vượt hạn mức thì 403 + audit;
- callback lặp 3 lần thì số dư chỉ giảm một lần;
- PENDING/FAILED không trừ số dư;
- tắt ledger lúc duyệt hoặc phát hành thì bị từ chối, không có request;
- khoảng trễ `ledger_ack`: callback SUCCESS khi ledger tắt rồi phát hành lại thì bị chặn; bật ledger lại thì số dư đúng;
- đổi dữ liệu giữa lúc duyệt và lúc phát hành thì Rule Engine chặn.

### M3 — đã làm (02/12, M29) và chỗ lệch so với kế hoạch trên

- Callback SUCCESS: payment-service ghi request + sự kiện `settled` (cùng giao dịch) rồi gọi sổ công nợ **đồng bộ**
  `/internal/payments/record` (idempotent theo (provider, provider_ref)) để phản hồi callback vẫn có số dư/trạng thái hồ sơ
  như trước; sự kiện là đường bền nếu lời gọi lỗi (`ledger_ack` = false ⇒ request vẫn tính là ĐANG MỞ).
- Chuyển trạng thái hồ sơ (PROPOSED khi duyệt thu, IN_PAYMENT khi phát hành, RESOLVED/INVESTIGATING theo callback) qua API
  nội bộ đồng bộ của monolith (hồ sơ vẫn của monolith tới M4).
- Loại hành động hợp lệ + chỉ `collect_remaining` mang số tiền: approval-service HỎI Rule Engine (monolith trả `amount` đã
  chuẩn hoá) — không chép luật.
- Bảng proposals/approvals/payment_requests cũ của monolith giữ (không ORM) cho script chuyển dữ liệu; migration 0007 gỡ FK.
- Kịch bản "sổ công nợ tắt giữa callback" chỉ kiểm ở test đơn vị payment-service (cụm test không điều khiển được container).

> **Đổi thứ tự (02/12, chủ dự án duyệt "đổi"):** làm **M5 (agent + audit-report) TRƯỚC M4**. Lý do: agent tách ra trước thì 11
> tool gọi API ngay từ đầu (đích của docs/08); khi tách hồ sơ/khách ở M4 chỉ đổi định tuyến, không phải viết lại tool hai lần.

## M4 — customer + case; phần còn lại thành ledger (ước 3–4 ngày)

**customer-service** (UC02 phần khách/hợp đồng): bảng `customers`, `contracts`; nhập CSV `customers`, `contracts`;
`GET /internal/customers/{id}` (người phụ trách); sự kiện `customer.upserted`, `contract.upserted`.

**case-service** (UC05 phần danh sách, UC06, UC08):
- Bảng `debt_cases`, `customer_responses`, `evidence`; chuyển `services/cases.py`, `case_opening.py`, `access.py`, `dashboard.py`, `rules/transitions.py`.
- **Cổng đọc theo phạm vi hồ sơ:**
  - `GET /cases`, `GET /cases/{id}` ghép dữ liệu hoá đơn, giao dịch, thoả thuận, khách, hợp đồng (từ ledger và customer, bằng token dịch vụ) sau khi đã kiểm quyền;
  - `GET /cases/{id}/payments`, `/agreements`, `/timeline` cho tool của agent.
- `GET /internal/invoices/{id}/latest-response` cho ledger (D14).
- Mở hồ sơ quá hạn gọi ledger `/internal/invoices/evaluate` theo lô.
- Nhận `payment_request.issued/settled` để đổi trạng thái hồ sơ.

**ledger-service:** chuyển phần còn lại của `backend/` vào `services/ledger`, gồm `invoices`, `payments`, `adjustments`, `agreements`, `disputes`, `rules/engine.py`, `snapshots.py` và CSV hoá đơn, giao dịch, thoả thuận. `backend/` **bị xoá** ở cuối đợt (lịch sử còn trong git và tag).

**Gateway:** `/api/cases*`, `/api/dashboard`, `/api/admin/cases/*` → case; `/api/admin/imports/customers|contracts` → customer;
`/api/admin/imports/invoices|payments|agreements` → ledger.

**Xong khi:**
- 167+ test đã chia về đúng service, đều xanh;
- test cụm: số dư và khuyến nghị của 12 hồ sơ demo **khớp từng con số** với monolith (so bằng ảnh chụp lấy từ tag `monolith-final`);
- staff2 đọc hồ sơ của staff thì 404 + audit;
- nhập CSV rồi mở hồ sơ HS- (M25) chạy qua 3 service.

### M4 — đã làm (02/12, M31) và chỗ lệch so với kế hoạch trên

- `backend/` đã xoá khỏi repo (lịch sử ở tag `monolith-final`). Ba service mới: `services/customer`, `services/ledger`
  (Rule Engine chuyển bằng `git mv`), `services/case`. Mỗi service một DB (`customer_db`, `ledger_db`, `case_db`);
  `collectflow_db` cũ chỉ còn là nguồn cho script chép dữ liệu một lần (giữ id).
- **owners trên đồ thị (hiện thực docs/08 §4.3):** `debt_cases` chép `invoice_no`, `contract_id`, `customer_id` lúc mở
  hồ sơ (sự thật bất biến của hoá đơn, không phải tiền) ⇒ case trả `owners` theo hoá đơn/hợp đồng/khách
  (`POST /internal/owners`). ledger + customer hỏi case khi chiếu nút; KHÔNG gọi HTTP trong giao dịch ghi mà ghi
  `graph_pending` rồi luồng nền chiếu (`collectflow_common.projq`). Hồ sơ mở/đổi người/xoá ⇒ `case.scope_changed`.
- **Snapshot Rule Engine (docs/08 §3):** ledger hỏi ĐỒNG BỘ case (`POST /internal/invoices/latest-responses`, theo lô)
  + payment (request đang mở); một trong hai không trả lời ⇒ 503.
- **Kết quả thanh toán:** ledger chỉ ghi giao dịch (idempotent) + phát `payment.recorded` (kèm `case_id`); trạng thái hồ
  sơ do case đổi: payment-service gọi đồng bộ `POST /internal/cases/{id}/payment-result` sau khi ghi sổ (lỗi không chặn
  ledger_ack), đường bền là case nhận `payment.recorded` / `payment_request.failed`.
- Client "monolith" của approval/payment/document/kg-rag đổi thành mặt tiền "core"/"case" (giao diện giữ nguyên). Scope
  đổi tên: `monolith:refs` → `case:refs`, `monolith:graph` → `case:graph` + `ledger:graph` + `customer:graph`; mới:
  `ledger:read`, `case:read`, `customer:read`. Client dịch vụ `monolith` bị gỡ; thêm `case`, `ledger`, `customer`.
- `/admin/status` chuyển sang case-service (không còn `graph_outbox` chung: hàng đợi = sự kiện chưa phát + nút chưa
  chiếu của case). API công cụ `/api/tools/*` ở case-service; tool hoá đơn kiểm phạm vi ở case rồi hỏi ledger.
- Test: bộ ba thật chạy trong một tiến trình (`services/case/tests/core.py`, HTTP qua transport TestClient, ảnh chụp
  SQLite cho mỗi test) — dùng chung cho test case và test agent. Bản cũ dùng bảng audit cục bộ; nay đếm sự kiện
  `audit.recorded` trong outbox. Test "dòng audit tại chỗ cùng id sự kiện" bỏ (case không còn bảng audit cục bộ).
- **Chưa làm:** `docker-compose.prod.yml`, `backend/scripts/reset_demo.py` cho bản demo công khai (thuộc M6).
- Lỗi tìm ra ở cụm test (đã sửa, có test): audit-report chưa nghe stream `case`/`ledger`/`customer`; kg-rag BỎ cạnh xuyên
  service khi nút đầu kia chưa tới (Invoice của ledger tới trước Contract của customer) — nay hoãn vào `deferred_edges` và
  nối bù khi nút tới; reset demo của document không xoá tài liệu eval gắn dữ liệu demo; `run.sh` khởi động lại service
  phụ thuộc ngay trước khi chạy test.
- Số đo (M31): 236 test đơn vị, cụm 26/26, eval rules qua gateway demo 18/18, tudo 4/10, vanban 4/8 (khớp M8/M12).

## M5 — agent + audit-report; frontend chỉ đi qua gateway (ước 3–4 ngày)

**agent-service** (UC07–UC09):
- Bảng `agent_runs`, `tool_traces`; chuyển `agent/` (harness, gói `dieu_tra`, eval) và `services/agent_runs.py`.
- 11 tool gọi HTTP bằng JWT của người dùng qua case, ledger, document, kg-rag, approval. Lỗi HTTP thì tool trả `{"error": ...}`.
- Chế độ quy tắc (A) đi cùng đường API với B.
- Eval (`run_eval.py`, `eval_retrieval.py`) gọi qua api-gateway bằng tài khoản demo:
  - setup (phản hồi, thoả thuận, tài liệu) bằng API;
  - reset từng ca bằng `POST /internal/admin/reset-demo` của mọi service. Route này chỉ bật khi `DEMO_RESET_ENABLED=on`, cần token dịch vụ scope `demo:reset`.

**audit-report-service** (UC12, UC04 phần trạng thái):
- Nhận `audit.recorded` và các sự kiện nghiệp vụ; bảng `audit_logs` cùng bảng đọc cho báo cáo.
- API `GET /audit-logs` (staff chỉ thấy hồ sơ được giao), `GET /agent-runs/{id}` (chuyển tiếp sang agent), `GET /admin/status`: gộp trạng thái LLM, đồ thị, chỉ mục, độ trễ outbox của từng service; không trả bí mật.

**Frontend:** đổi `VITE_API_URL` sang gateway; kiểm mọi trang gọi đúng đường dẫn đã định tuyến; ô "Gắn với" và các thẻ M25 chạy được.

**Xong khi:**
- test harness, tool, eval runner xanh với LLM giả + HTTP giả;
- test cụm: chế độ quy tắc của 18 ca demo cho **18/18** như hệ A hiện nay;
- `run_eval.py --mode rules --bo tudo|vanban` khớp M8 (4/10) và M12 (4/8);
- nhật ký audit đủ các loại hành động cũ.

### M5 — đã làm (02/12, M30) và chỗ lệch so với kế hoạch trên

- Tool của agent gọi API công cụ `/api/tools/*` của monolith (hồ sơ, timeline, Rule Engine, phản hồi + ý định, giao dịch,
  thoả thuận, kg-lite) bằng JWT người dùng chuyển tiếp. Sau M4 chỉ đổi định tuyến sang case/ledger; đường dẫn giữ nguyên.
- Eval: `services/agent/scripts/run_eval.py` chạy trong container agent, qua api-gateway. Token eval tách riêng (scope
  `demo:reset`); luồng điều tra thường không cầm scope này. Chế độ rules khớp M8/M12: demo 18/18, tudo 4/10, vanban 4/8.
- `eval_retrieval.py` chưa chuyển — làm cùng phần đo ở M7.
- `/audit-logs` (audit-report-service) giữ hành vi cũ: chỉ admin. "Staff thấy nhật ký hồ sơ được giao" chưa làm.
- `/admin/status` vẫn ở monolith (gộp trạng thái từng service để M4/M6).
- Monolith ghi dòng audit tại chỗ với id = event_id ⇒ script chép lịch sử sang report chạy lại không trùng. Bảng
  agent_runs/tool_traces/llm_task_logs/audit_logs cũ giữ cho script chuyển dữ liệu (migration 0008 gỡ FK), xoá ở M4.
- Frontend đã gọi gateway từ M0 (`VITE_API_URL`); chưa rà lại bằng trình duyệt.

## M6 — Triển khai (ước 1–2 ngày)

- `docker-compose.prod.yml`: 11 service, Caddy (HTTPS, api-gateway + SPA), Postgres nhiều DB, Redis, Neo4j, giới hạn RAM mỗi container.
- `reset_demo` cho cả cụm, gọi reset của từng service theo thứ tự; dựng lại đồ thị.
- Cập nhật `DEPLOY.md` (máy 4 vCPU / 8 GB), `README.md`, **`AGENTS.md`**: thay mục "Ranh giới module (monolith)" bằng luật service (ai sở hữu dữ liệu nào, Rule Engine chỉ ở ledger, mọi đọc theo hồ sơ qua case, mọi LLM qua llm-gateway, không gọi chéo DB). Cập nhật `freshness_check.sh` theo số container và số test mới.

**Xong khi:** cụm prod thử cục bộ đạt danh sách kiểm M15: HTTPS, đăng nhập, 12 hồ sơ, đồ thị, chế độ quy tắc, tải tệp 2 MB, reset 2 lần, đồ thị khớp.

### M6 — đã làm (02/12, M32) và chỗ lệch so với kế hoạch trên

- `docker-compose.prod.yml` là LỚP GHI ĐÈ lên `docker-compose.yml` (như cụm test) thay vì tệp riêng: không chép lại 12
  service; prod chỉ đổi cổng (chỉ Caddy 80/443), `restart`, giới hạn RAM, Caddy HTTPS, service `reset`.
- Reset cả cụm: `services/agent/scripts/reset_demo.py` (image agent — client DUY NHẤT có scope `demo:reset`), gọi reset của
  customer → ledger → case → document → approval → payment, chờ đồ thị đứng yên, đối soát; lệch mới dựng lại. Tài khoản
  demo (identity) không bị reset. Embed tuỳ chọn (`--embed --toi-da-luot N`), mặc định 0 lượt Gemini.
- api-gateway chặn `/api/internal/*` (và `/api/v1/*` của llm-gateway) từ bên ngoài — cả dev, cụm test, prod.
- `ensure_env_keys.py` điền cả khoá để trống (sao từ `.env.prod.example`) + sinh mật khẩu Postgres/Neo4j; giá trị dạng hex.
- AGENTS.md: mục "Ranh giới module (monolith)" thay bằng "Ranh giới service". README + DEPLOY.md viết lại.
- kg-rag: bỏ qua sự kiện cũ hơn sự kiện đã áp cho cùng nút/nguồn (`applied_versions`, migration kg_0003); dựng lại xoá đoạn
  văn mồ côi. Hai lỗi này có từ M2 nhưng chỉ lộ khi reset nhiều lần liên tiếp trên cụm có Neo4j thật.
- Kết quả thử cục bộ: DEPLOY.md §6. **Chưa triển khai lên máy chủ thật** (chủ dự án chốt máy, tên miền, khoá Gemini).

## M7 — Đo chung (sau cùng; tốn lượt Gemini, cần chủ dự án duyệt trần lượt lúc đó)

| Đo | Lệnh | So với |
| :-- | :-- | :-- |
| Toàn bộ test (mọi service + hợp đồng + cụm) | `scripts/test_all.sh`, `tests_cluster/run.sh` | ≥ 167 test + số luồng cụm của M0–M6 |
| Eval B bộ demo, tudo, vanban (≈ 330 lượt) | `run_eval.py --mode llm --bo … --tach-ca --chay-lai-ha-tang 1` qua gateway | M23 (17/18), M13 (tudo 8/10), M22 (vanban 6/8) |
| Truy xuất A/B (≈ 6 lượt) | `eval_retrieval.py` | M11 (B hit@1 20/20) |
| Độ trễ một lượt agent (chế độ quy tắc, 18 ca) | test cụm có đo thời gian | monolith tại tag `monolith-final` |
| Tài nguyên | `docker stats` khi chạy eval | ước 8 GB |

Số lệch so với monolith ⇒ điều tra nguyên nhân trước khi ghi; ghi M mới, cập nhật `docs/05` §4 (thêm dòng "sau microservices").

## Tổng ước lượng

| Đợt | Ngày làm việc |
| :-: | :-: |
| M0 | 2–3 |
| M1 | 2–3 |
| M2 | 3–4 |
| M3 | 3–4 |
| M4 | 3–4 |
| M5 | 3–4 |
| M6 | 1–2 |
| M7 | 1 (+ thời gian chờ hạn mức Gemini) |
| **Cộng** | **18–25** |
