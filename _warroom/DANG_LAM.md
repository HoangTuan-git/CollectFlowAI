# 🚧 ĐANG LÀM — ai đang giữ file / tài nguyên gì (đọc TRƯỚC khi sửa bất cứ gì)

> **Luật:**
> 1. Trước khi sửa một file hoặc dùng tài nguyên chung: đọc file này. Bị người khác GIỮ ⇒ KHÔNG sửa; nhắn người đó hoặc hỏi chủ dự án.
> 2. Mỗi phiên/thành viên CHỈ sửa khối của mình. Giữ gì thì ghi **trước khi bắt đầu**; xong thì ghi "XONG, ĐÃ NHẢ" + ngày giờ.
> 3. Tài nguyên chung = MỘT người một lúc, phải ghi giữ: build/khởi động container · ghi DB (Postgres/Neo4j/Qdrant/Redis) · migration ·
>    seed/nhập CSV · reindex · lượt LLM (ghi ước lượng số lượt).
> 4. `TINH_THE.md` chỉ do phiên điều phối (A) ghi; phiên khác ghi nhật ký ở mục "Nhật ký" trong khối của mình, A gộp sau.
> 5. Không ghi khoá API / mật khẩu / email / dữ liệu tài chính thật vào file này.

---

## Phiên A — điều phối chính

**02/12 (A, S02) — XONG, ĐÃ NHẢ (M34; 287 lượt M7 + 9 lượt biên lai; khoá Gemini đã gỡ khỏi cụm test; cụm dev đã up lại (image cũ, CHƯA có tính năng T1–T3)) (M7 đo chung, chủ dự án duyệt TRẦN 300 LƯỢT Gemini): lượt Gemini ≤ 300 TOÀN BỘ M7 (chặn cứng bằng `GEMINI_DAILY_CAP=300` ở llm-gateway cụm test) · cụm test `collectflow-ct` (build lại kg-rag + agent, bật khoá Gemini qua lớp `docker-compose.eval.yml` + `.env.eval` gitignore; eval reset dữ liệu demo của cụm test) · file: kg_rag embedder/routes/tests, agent eval (gateway_env, run_eval, eval_retrieval mới), infrastructure/docker-compose.eval.yml. Cụm dev: tạm `stop` (giữ volume) trong lúc đo để nhường CPU/RAM (Docker 4 CPU/5,8 GB; 31 container làm reset hết hạn) — đo xong `docker compose --profile ui up -d`.**

**02/12 (A, S02) — XONG, ĐÃ NHẢ (M33; 0 lượt Gemini; cụm dev chạy kiến trúc mới, 16 container) (chuyển cụm dev `collectflow` sang kiến trúc mới, chủ dự án duyệt): GHI DB Postgres dev (db-init + chép dữ liệu một lần vào DB từng service; `collectflow_db` CHỈ ĐỌC) · Neo4j dev (dựng lại đồ thị) · build + khởi động toàn bộ container dev, gỡ container backend cũ · `infrastructure/.env` (thêm khoá trống, không in). Sao lưu trước: `_warroom/backups/`. 0 lượt Gemini.**

**02/12 (A, S02) — ĐANG GIỮ (D15 chuyển microservices theo docs/09; M0 ✅ M26, M1 ✅ M27, M2 ✅ M28, M3 ✅ M29; M5 ✅ M30, M4 ✅ M31, M6 ✅ M32; còn M7 — chờ chủ dự án duyệt trần lượt Gemini). Cụm prod thử `collectflow-prod` (cục bộ, DOMAIN=localhost) đang `stop`, giữ volume: toàn repo phần backend/, services/, libs/, infrastructure/, tests_cluster/; cụm test `collectflow-ct` (project riêng, volume riêng). Cụm dev `collectflow` ĐÃ chuyển (M33). 0 lượt Gemini tới M7.**

**01/12 (A, S02) — XONG, ĐÃ NHẢ (M24, M25; 7 lượt Gemini; container dev backend + frontend đã build lại) (M24 sửa E05 + M25 mở hồ sơ, chủ dự án duyệt): file harness/loop.py, types.py, dieu_tra/__init__.py, services/case_opening.py, routes/admin.py, DataSources UI, tests; build + khởi động lại container backend và frontend dev; lượt Gemini E05 trần 15. — Trước đó XONG phần đo (M23, 123 lượt) (đo lại demo với M22, chủ dự án duyệt; khoá Gemini mới do chủ dự án đổi): lượt Gemini demo trần 230; container dùng một lần, SQLite tạm, đồ thị trong bộ nhớ. Sau đó: code chức năng mở hồ sơ cho hoá đơn quá hạn (thiết kế hỏi trước).**

**01/12 17:10 (A, S02) — XONG, ĐÃ NHẢ (62 lượt Gemini) (M22, hướng a chủ dự án chọn): file tools.py, prompt.py, graph_rag.py, test_deviation_vanban.py; build image backend (không khởi động lại container dev); lượt Gemini vanban trần 120; container dùng một lần, SQLite tạm, đồ thị trong bộ nhớ.**

**30/11 22:15 (A, S02) — XONG, ĐÃ NHẢ (M21; 235 lượt Gemini; container dev giữ nguyên, image backend đã build mới) (đo lại B, chủ dự án duyệt): build image backend (KHÔNG khởi động lại container dev); lượt Gemini vanban trần 120 + demo trần 230; container dùng một lần, SQLite tạm, đồ thị trong bộ nhớ (NEO4J_URI rỗng). Không triển khai online.**

**30/11 (A, S02) — XONG, ĐÃ NHẢ (trạng thái hệ thống UC04 + rà trang Thanh toán + khung báo cáo A/B, song song eval): backend routes/misc (status), frontend Settings/Payments, docs/05. Không Gemini, không ghi DB.**

**30/11 (A, S02) — XONG, ĐÃ NHẢ (P4 chuẩn bị, song song với eval Đợt 5): infrastructure/docker-compose.prod.yml, Caddyfile, frontend/Dockerfile.prod, backend (llm_gateway trần lượt/ngày, scripts/reset_demo.py), docs/DEPLOY.md. Thử cụm prod CỤC BỘ với project riêng `collectflow-prod` (volume riêng, không đụng dev). KHÔNG triển khai ra ngoài khi chưa hỏi.**

**30/11 (A, S02) — XONG, ĐÃ NHẢ (Đợt 6 UI, song song với eval Đợt 5): frontend/src (AgentWorkspace, Cases detail, Admin Policies/DataSources, api), build + khởi động lại container frontend. Không dùng Gemini, không ghi DB.**

**30/11 (A, S02) — XONG, ĐÃ NHẢ (M13; hết hạn mức NGÀY Gemini giữa bộ demo — M20) (eval B Đợt 5, chủ dự án duyệt): lượt Gemini (a) vanban trần 120 + (b) tudo trần 120 + demo trần 230; container dùng một lần, SQLite tạm, đồ thị trong bộ nhớ (không đụng Neo4j demo). Lần chạy lại trên image Đợt 4 đã DỪNG (bị thay bởi lần này).**

**30/11 (A, S02) — XONG, ĐÃ NHẢ (Đợt 5 code, song song với lần chạy lại eval): backend agent (tools, prompt, result, eval runner/metrics, run_eval), rules/engine (hằng DEVIATION_OK), bộ ca mới, tests. KHÔNG dùng Gemini tới khi chủ dự án duyệt lượt cho eval Đợt 5.**

**29/11 (A, S02) — XONG, ĐÃ NHẢ (Đợt 3, song song với eval B): file backend/app/graph/, services/graph.py, scripts/rebuild_graph.py, config, main (worker), seed (đánh dấu dựng lại đồ thị), infrastructure/docker-compose.yml (thêm neo4j), tests. KHÔNG dùng Gemini (eval đang dùng quỹ). Container: thêm + khởi động neo4j (volume riêng).**

**29/11 (A, S02) — XONG, ĐÃ NHẢ (eval B + migrate 0003): lượt Gemini (a) tudo trần 140 + (b) demo trần 250 — chủ dự án duyệt; build + khởi động lại container backend (alembic 0003 trên collectflow_db); eval chạy SQLite tạm trong container dùng một lần.**

**29/11 (A, S02) — XONG, ĐÃ NHẢ (M8; 0 lượt Gemini; Postgres demo ở 0002 + seed lại; container backend chạy image 2a) (migrate + 2b): GHI DB collectflow_db (alembic 0002 + seed lại); khởi động lại container backend; file backend (rules/engine, snapshots, agent dieu_tra, services cases, eval), tests. Lượt Gemini 2b: ước ≤ 40 (chờ báo trước khi chạy eval).**

**29/11 (A, S02) — XONG, ĐÃ NHẢ phần 2a (M7; 14 lượt Gemini; image backend đã build nhưng container đang chạy vẫn image cũ; Postgres demo KHÔNG đụng) (Đợt 2): backend (models, alembic migration mới, services documents/chunks/embeddings, llm_gateway.embed, policies, cases.add_response, snapshots, agent dieu_tra, seed), data/documents/, tests. Migration chỉ chạy trên SQLite test/tạm — KHÔNG đụng Postgres demo khi chưa hỏi. Lượt Gemini: ≤ 15 (kiểm embed thật + vài ca).**

**29/11 (A, S02) — XONG, ĐÃ NHẢ (M6; 5 lượt Gemini; container backend đã build lại và đang chạy) (Đợt 0 / T2): file `backend/app/agent/packages/dieu_tra/tools.py`, `backend/app/services/llm_gateway.py` (+ test liên quan); lượt Gemini ≤ 10 (kiểm chứng 1 ca, DB SQLite tạm trong container, không đụng Postgres demo); build lại + khởi động lại container `backend` (Postgres giữ nguyên).**

**29/11 (A) — XONG, ĐÃ NHẢ (M4, M5; 96 lượt Gemini; Docker collectflow còn chạy): build/up Docker collectflow (postgres, backend, frontend); GHI DB collectflow_db (migrate + seed); lượt Gemini eval 18 ca gemini-3.1-flash-lite (~126, trần 234) — chạy khi chủ dự án dán khoá.**

**29/11 (A) — XONG, ĐÃ NHẢ (S01, code MVP P1+P2; M1–M3; chưa commit, chưa Docker, 0 lượt Gemini): toàn repo (sắp lại thành monolith FastAPI), docs/, _warroom/; phái 3 agent Sonnet (A backend lõi, B agent, C frontend). Chưa dùng lượt Gemini; chưa bật Docker.**

**28/11 (A) — XONG, ĐÃ NHẢ (S00): dựng khung dự án + `_warroom/`. 0 LLM, 0 DB.**

**Nhật ký:** —

---

## Agent con của A — "lớp hướng ra khách hàng" (02/12, chủ dự án duyệt; chỉ code + test đơn vị, KHÔNG Docker/DB/Gemini thật/commit)

**K1 — XONG, ĐÃ NHẢ 02/12 đợt 2 (pytest payment 19→26, approval 11→14 pass; build OK; 0 Docker/DB/Gemini; test cụm CHƯA chạy; cần case /internal/refs/resolve trả invoice_no) (đợt 2, chủ dự án duyệt: approval trả invoice_no cho payment (cách b) + luồng thanh toán mock CÔNG KHAI từ trang xác minh): vùng cũ dưới đây + services/approval/**, tests_cluster/test_m3_approval_payment.py.** Đợt 1: XONG (cổng xác minh yêu cầu thanh toán; pytest payment 7→19 pass, `npm run build` OK; 0 Docker/DB/Gemini; test cụm mới CHƯA chạy):** services/payment/**, infrastructure/gateway/Caddyfile.dev, infrastructure/Caddyfile, frontend/src/App.tsx, trang công khai mới frontend/src/pages/public/**, trang Thanh toán frontend/src/pages/**/Payments*.
**K2 — XONG, ĐÃ NHẢ 02/12 (thư giải trình số dư, mẫu điền bằng code; pytest agent 74→89 pass, `npm run build` OK; 0 Docker/DB/Gemini; image agent CHƯA build lại):** services/agent/agent_service/agent/** (trừ eval/), services/agent/tests (file mới), frontend/src/pages/**/AgentWorkspace*.
**K3 — XONG, ĐÃ NHẢ 02/12 (kiểm tra ảnh biên lai; pytest llm-gateway 19→41, case 37→72, agent 89; build OK; 0 Docker/DB/Gemini; test cụm mới CHƯA chạy):** services/llm_gateway/**, services/case/** (route + nghiệp vụ biên lai), services/identity/identity_service/clients.py, trang chi tiết hồ sơ frontend/src/pages/**/Cases* (KHÔNG App.tsx).
**K4 — XONG, ĐÃ NHẢ 02/12 (tài liệu; docs/10 kịch bản demo mới, chưa chạy thử):** docs/** (trừ docs/09), README.md.
Dùng chung, chỉ ĐỌC: libs/collectflow_common, frontend/src/api/* (K1/K2/K3 THÊM hàm mới ở CUỐI file, không sửa hàm có sẵn).

**K5 — XONG, ĐÃ NHẢ 02/12 (pytest agent 89→95; image agent CHƯA build — sau M7) (tool agent `inspect_receipts`, chỉ đọc; chủ dự án duyệt): services/agent/agent_service/agent/packages/dieu_tra/** (tools, prompt), services/agent/agent_service/api.py, services/agent/tests (file mới). KHÔNG build image agent tới khi M7 đo xong.**
**K6 — XONG, ĐÃ NHẢ 02/12 (pytest case 72→90; 0 Gemini/Docker; đo thật chờ sau M7) (bộ ảnh biên lai GIẢ LẬP + script đo biên lai, 0 lượt Gemini khi soạn; đo thật ≤ 30 lượt sau M7, chủ dự án duyệt): services/case/scripts/eval_receipts.py (mới), services/case/eval_data/receipts/** (mới).**

**K7 — ĐANG GIỮ 02/12 (bộ dữ liệu GIẢ LẬP ~100 hồ sơ cho demo, chủ dự án duyệt; chỉ code + test, KHÔNG Docker/DB/Gemini/commit):** `data_sim/**` (mới, gốc repo), `scripts/sim_*.py` (mới), phần reset-demo của các service sở hữu dữ liệu (CHỈ hàm seed/reset: services/{customer,ledger,case,document,approval,payment}/scripts/seed_demo.py + route reset nếu cần), services/agent/scripts/reset_demo.py, docs/10_kich_ban_demo.md (thêm mục dữ liệu), docs/DEPLOY.md §4–5.

## ‹Phiên / thành viên khác›

**Giữ file:** —
**Giữ tài nguyên:** —
**Nhật ký:** —
