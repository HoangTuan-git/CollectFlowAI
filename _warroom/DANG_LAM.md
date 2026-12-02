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

**02/12 (A, S02) — XONG, ĐÃ NHẢ (M35; cụm dev chạy image mới + bộ giả lập; cụm test `stop`) (nạp bộ giả lập K7 vào cụm dev, chủ dự án duyệt): chạy cụm test `collectflow-ct` (run.sh) rồi `stop`; sao lưu Postgres dev; build + khởi động lại TOÀN BỘ cụm dev (migration pay_0002, ap_0002, ca_0002); GHI DB dev (sim_load: CSV + mở hồ sơ HS- + phản hồi + tài liệu); Neo4j dev. 0 lượt Gemini.**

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

**K7 — XONG, ĐÃ NHẢ 02/12 (test_all xanh: customer 6→7, ledger 24→30, case 90→95, document 19→20, approval 15→16, payment 27→28, agent 95; 0 Docker/DB/Gemini; CHƯA nạp thử trên cụm — phiên A build agent + 6 service rồi `exec agent python scripts/sim_load.py`; thiết kế reset (b): reset-demo xoá CẢ bộ giả lập, reset_demo.py nạp lại; thêm services/agent/Dockerfile (COPY sim_load + data_sim) + test_sim_* ở 6 service) (bộ dữ liệu GIẢ LẬP ~100 hồ sơ cho demo, chủ dự án duyệt; chỉ code + test, KHÔNG Docker/DB/Gemini/commit):** `data_sim/**` (mới, gốc repo), `scripts/sim_*.py` (mới), phần reset-demo của các service sở hữu dữ liệu (CHỈ hàm seed/reset: services/{customer,ledger,case,document,approval,payment}/scripts/seed_demo.py + route reset nếu cần), services/agent/scripts/reset_demo.py, docs/10_kich_ban_demo.md (thêm mục dữ liệu), docs/DEPLOY.md §4–5.

## ‹Phiên / thành viên khác›

**Giữ file:** —
**Giữ tài nguyên:** 02/12 (phiên UI, lần 13: menu trang chủ bị chữ hero đè) — XONG, ĐÃ NHẢ: `Landing/landing.css`; build `frontend`. NGUYÊN NHÂN: `.lp-nav` viết `backdrop-filter: …; -webkit-backdrop-filter: …` (chuẩn TRƯỚC) ⇒ bộ thu gọn CSS của Vite build GIỮ bản -webkit, BỎ bản chuẩn ⇒ Chrome không blur, chữ/chip lộ rõ qua kính như nằm đè (hit-test vẫn đúng menu trên cùng). Sửa: viết -webkit TRƯỚC, chuẩn SAU (kiểm bundle: 6/6 cặp đủ); nền menu đục hơn (tối 0,42→0,82, sáng 0,94→0,86) để vẫn đọc được nếu trình duyệt không blur; main/footer gom vào lớp z=0. BẪY CẦN NHỚ: luôn viết `-webkit-backdrop-filter` trước `backdrop-filter`. 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 12: thanh cuộn trang dạng NỔI) — XONG, ĐÃ NHẢ: `theme/scrollbars.ts` (thanh nổi #page-sb tự vẽ, kéo được), `index.css` (ẩn hẳn thanh gốc của <html>; vùng cuộn con giữ thanh mảnh ẩn/hiện); build `frontend`. Kiểm Edge headless: clientWidth 1366 = innerWidth (không còn dải chiếm chỗ), cuộn ⇒ thanh hiện đè lên nội dung. 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 11: lưu ý tĩnh tắt được) — XONG, ĐÃ NHẢ: `components/ui.tsx` (Alert thêm `dismissKey`: nút ×, nhớ localStorage `glauxflow.dismissed.<khoá>`, thu thành chip "ⓘ Lưu ý" để mở lại — lưu ý về tiền không mất hẳn; KHÔNG áp cho thông báo lỗi), Payments, Approvals, CaseDetail (2 lưu ý); build `frontend`. tsc 0 lỗi; chụp kiểm Thanh toán sau khi tắt. 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 10: loading dạng skeleton toàn hệ thống) — XONG, ĐÃ NHẢ (tsc 0 lỗi; không còn <Spinner>; chụp Edge headless lúc đang tải: Tổng quan tối + Hồ sơ sáng đúng khung): `components/ui.tsx` (Skeleton*), `index.css`, các trang dùng Spinner (Dashboard, Cases, CaseDetail, Approvals, Payments, admin/*, AgentWorkspace/CasePicker) + build `frontend` (`--no-deps`). 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 9: lịch sử điều tra ở góc phải trang Agent) — XONG, ĐÃ NHẢ: `AgentWorkspace/history.tsx` (mới), `index.tsx`, `index.css`; build `frontend` (`--no-deps`). tsc 0 lỗi; chụp kiểm nút + ngăn (dữ liệu mẫu chèn vào hồ sơ trình duyệt tạm, KHÔNG chạy điều tra thật ⇒ không ghi DB). 0 Gemini.
  ⚠ Cho A (agent-service đang giữ): agent-service CHƯA có API liệt kê lượt chạy của người dùng (chỉ GET /agent-runs/{id}) ⇒ lịch sử tạm nhớ ở localStorage theo user (`glauxflow.agentHistory.<uid>`, tối đa 30), mở lại luôn đọc từ server. Đề xuất: `GET /api/agent-runs?mine=1&limit=30` (lọc theo user/phạm vi hồ sơ) rồi thay `loadHistory`.
02/12 (phiên UI, lần 8: tooltip chế độ Quy tắc/LLM dễ hiểu) — XONG, ĐÃ NHẢ: `AgentWorkspace/index.tsx`; build `frontend` (`--no-deps`) báo "Conflict … container name already in use" nhưng container đang chạy ĐÃ có bản mới (kiểm bundle). Nếu phiên khác cũng build frontend lúc 20:10 thì báo lại. 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 7: Tổng quan có biểu đồ + Agent dạng thanh hỏi) — XONG, ĐÃ NHẢ: `components/charts.tsx` (mới), `pages/shared/Dashboard/index.tsx`, `pages/shared/AgentWorkspace/index.tsx` + `CasePicker.tsx` (mới), `index.css` (biến `--viz-1..5`); build lại `frontend` (`--no-deps`). Kiểm: tsc 0 lỗi; validate_palette (skill dataviz) 5 màu phân loại: sáng đạt (cảnh báo tương phản ⇒ chú giải luôn có số), tối trên #1b1f25 đạt hết; chụp Edge headless (đăng nhập admin@demo.local bằng DEMO_PASSWORD của .env, không in): tổng cột tuổi nợ 45,9 + 9,1 = 55 tr KHỚP `overdue_balance_total` của ledger; tổng trạng thái 12 = open. Tuổi nợ/top khách cộng `balance` do ledger trả trên `/cases` (đã lọc quyền), không tự tính số dư. 0 Gemini, không ghi DB.
  Ghi chú đo: Edge headless hồ sơ mới mất ~6 s cho lượt fetch đầu (curl 0,24 s) ⇒ chờ ≥ 8 s trước khi chụp trang có gọi API.
02/12 (phiên UI, lần 6) — XONG, ĐÃ NHẢ: chủ dự án chốt chuyển động trang chủ MẶC ĐỊNH "full" (kể cả máy bật giảm chuyển động); chỉ "soft" khi cấu hình localStorage `glauxflow.motion=soft`; BỎ nút chọn ở footer. File `Landing/motion.ts`, `Sections.tsx` (Footer), `index.tsx`, `landing.css` (xoá `.motion-pick`); build lại `frontend` (`--no-deps`). tsc 0 lỗi. 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 5: sáng/tối toàn hệ thống + thanh cuộn ẩn, chủ dự án yêu cầu — BỎ quyết định cũ "trang chủ luôn tối") — XONG, ĐÃ NHẢ: `theme/ThemeContext.tsx` (chú thích), `theme/scrollbars.ts` (mới), `main.tsx`, `index.css`, `components/ThemeSwitch.tsx` (mới), `layouts/AppLayout.tsx`, `pages/Login.tsx`, `pages/Landing/*` + build lại container `frontend` (`--no-deps`). Kiểm: tsc + vite build 0 lỗi; chụp Edge headless trang chủ + /login ở sáng và tối (chưa chụp khung app vì cần đăng nhập). 0 Gemini, không ghi DB.
  Ghi chú kỹ thuật: biến màu trang chủ giờ là bộ tối mặc định trong `.lp` + bộ sáng ở `html:not(.dark) .lp` (màu trắng/than viết cứng đã đổi sang `rgba(var(--fg-rgb)/…)`, `--panel-rgb`, `--card`, `--ok/warn/err/blue-fg`). CSS của ThemeSwitch nằm trong `@layer components` để lớp Tailwind đặt từ ngoài (absolute…) thắng.
02/12 (phiên UI, lần 4: khung app kính mờ + menu dọc thu gọn) — XONG, ĐÃ NHẢ (tsc + vite build 0 lỗi; chưa chụp kiểm trên trình duyệt): `frontend/src/layouts/AppLayout.tsx`, `frontend/src/index.css` (thêm khối glass cuối file) + build lại container `frontend` (`--no-deps`). 0 Gemini, không ghi DB.
02/12 (phiên UI, lần 3: motion màn hình Tính năng) — XONG, ĐÃ NHẢ: build lại container `frontend` cụm dev (`--no-deps`). 0 lượt Gemini, không ghi DB.
02/12 (phiên UI, lần 2) — XONG, ĐÃ NHẢ: build lại container `frontend` cụm dev (`--no-deps`, không đụng backend). 0 lượt Gemini, không ghi DB.
02/12 (phiên UI trang đăng nhập/landing, chủ dự án duyệt) — XONG, ĐÃ NHẢ: build + khởi động lại container `frontend` cụm dev `collectflow` (compose kéo theo khởi động lại identity/agent/approval/case/customer/document/kg-rag/ledger/payment/report vì depends_on). 0 lượt Gemini, không ghi DB.
**Nhật ký:** —

---

## Phiên UI — giao diện mới GlauxFlow + linh vật Glaux

**02/12 18:45 (UI, chuyển động) — XONG, ĐÃ NHẢ (chưa commit; container `frontend` dev build lại, `up --no-deps`, healthy): `Landing/motion.ts`, `index.tsx`, `Sections.tsx` (Footer), `landing.css`, `landing-v2.css`, `src/index.css`. 0 Gemini, không ghi DB.**
Vì sao: máy chủ dự án tắt Windows "Animation effects" ⇒ trình duyệt báo `prefers-reduced-motion: reduce` ⇒ trang chủ tắt SẠCH hiệu ứng (tưởng là lỗi). Đã bật lại Animation effects cho máy (chủ dự án yêu cầu).
Làm: `<html data-motion="full|soft">` do trang chủ đặt (`useMotionMode`); mặc định theo OS (reduce ⇒ "soft", KHÔNG còn tắt hẳn); người xem chọn "Đầy đủ / Nhẹ" ở footer, lưu localStorage `glauxflow.motion`. Soft giữ: hiện dần (mờ + 8px), đếm số, màn hình sản phẩm diễn tại chỗ, ánh nền; bỏ: Lenis, nghiêng 3D `.win` (thay bằng mờ theo cuộn), thẻ lơ lửng, rung nút, vòng sóng phóng to, nhấc nút khi hover. Quy tắc tắt-sạch toàn cục ở `index.css` giờ chỉ áp khi `html` KHÔNG có `data-motion` (trang app giữ nguyên hành vi cũ).
Kiểm (Edge headless CDP, giả lập media): reduce ⇒ mode soft, Lenis tắt, 30/30 `.rv` ẩn lúc tải rồi hiện dần khi cuộn (opacity giữa chừng 0,80/0,63), `.win` transform none, thẻ lơ lửng animation none; no-preference ⇒ full, Lenis bật, `.win` matrix3d → phẳng khi cuộn, bob chạy; reduce + chọn "Đầy đủ" ⇒ tải lại vẫn full. 0 lỗi console; `tsc` + `npm run build` 0 lỗi.

**02/12 (UI, tiếp) — XONG, ĐÃ NHẢ (chưa commit; container `frontend` dev build lại, healthy): viết lại trang chủ cho người dùng fintech, giảm mascot. 0 Gemini, không ghi DB.**
Trình tự mới: hero (nghiệp vụ) → vấn đề (3 nỗi đau) → tính năng (section ghim, 4 màn hình sản phẩm: ưu tiên hồ sơ · tóm tắt kèm căn cứ · duyệt theo hạn mức · thu qua MoMo) → dành cho ai (3 vai) → an toàn tiền (bento) → kết quả thử nghiệm (3 số) → hỏi đáp → CTA → footer. Glaux chỉ còn avatar tĩnh trong màn hình minh hoạ.
Rà sự thật trước khi viết: vượt hạn mức chỉ bị CHẶN, không tự chuyển cấp; danh sách hồ sơ sắp theo mã (không theo ưu tiên); MoMo là `momo_mock` ⇒ trang ghi “bản demo giả lập”; không có loại đề xuất “giãn nợ”. Chụp Edge headless máy tính + mobile, 0 lỗi console.

**02/12 (UI) — XONG, ĐÃ NHẢ (chưa commit; 0 lượt Gemini; không ghi DB; container `frontend` dev đã build lại, healthy): toàn bộ `frontend/` (trang chủ giới thiệu, đăng nhập, khung app, theme sáng/tối, Glaux) · `docs/10_linh_vat_glaux.md` (mới). KHÔNG đụng services/, libs/, infrastructure/.**

**Nhật ký:** chủ dự án chốt: tên hiển thị GlauxFlow · sáng + tối có nút chuyển (trang chủ luôn tối) · Glaux chỉ phía frontend (SSE `state` để sau khi A nhả agent-service) · thêm Lenis.
Làm: trang chủ `/` khi chưa đăng nhập (bố cục Figma 1:1249/1:1801 — bản chụp joincobalt, chỉ mượn bố cục; chuyển động theo Foresee: Lenis, hiện dần, đếm số, section ghim, nav ẩn khi cuộn; footer kiểu Hebbia) · token màu theo 2 bảng màu, thang slate/indigo/trạng thái của Tailwind ánh xạ vào token nên trang cũ tự có chế độ tối · Montserrat tự host (@fontsource, có gói tiếng Việt) · Glaux: hero/login, bảng agent, icon danh sách hồ sơ, trạng thái trống, lời chào (chi tiết + việc còn lại: docs/10 §0).
Kiểm: `npm run build` 0 lỗi TS · Edge headless máy tính 1440 + mobile 390, sáng + tối, 0 lỗi console; lượt agent kiểm bằng dữ liệu giả chặn request (không ghi DB). Số liệu trên trang chủ lấy từ M11, M23 (17/18, 0 thu tiền sai trên bộ demo, 20/20 vs 14/20).
Phát hiện (có từ trước, không sửa): đăng nhập qua gateway mất ~1,8 s; `/api/dashboard` ~1,2 s.
Logo (02/12, tiếp): logo gốc `D:\MOMO CONTEST\IMG\logo_dark.png`, `logo_light.png` (PNG nền đặc, 1,1 MB) ⇒ tách nền + cắt sát + cao 160px ở `frontend/public/brand/` (logo-dark/light ~77 KB, mark-dark/light 256 + 64px); component `Logo`/`LogoMark` (`tone="auto"` theo sáng/tối). Thay ở nav + footer trang chủ, `/login`, thanh bên app; favicon = mark-light-64, apple-touch-icon từ `glaux-white-smooth.png`. Đã chụp kiểm 5 chỗ, 0 lỗi console; container `frontend` dev build lại, healthy.
