# DEPLOY — đưa GlauxFlow lên mạng cho giám khảo (P4; D15 M6: kiến trúc microservices)

> Mục tiêu PDF §12: **giám khảo truy cập không phụ thuộc máy nhóm** — Docker, HTTPS, tài khoản kiểm thử, dữ liệu reset.
> Toàn bộ dữ liệu là **GIẢ LẬP**. Danh sách kiểm (M15) đã chạy lại trên kiến trúc mới — kết quả ở mục 6.

## 1. Kiến trúc chạy

```
Internet ──443/80──► Caddy (HTTPS tự động) ──► frontend (nginx: SPA + /api) ──► api-gateway (Caddy nội bộ, chỉ định tuyến)
   ──► identity · customer · ledger · case · approval · payment · document · kg-rag · agent · llm-gateway · audit-report
   ──► Postgres (mỗi service một DB) · Redis Streams (sự kiện) · Neo4j (bản chiếu đồ thị + vector)
   + reset (image agent): đặt lại dữ liệu demo mỗi RESET_EVERY_HOURS giờ
```
- Chỉ Caddy ngoài cùng mở cổng (80/443). Mọi container khác chỉ trong mạng Docker.
- `/api/internal/*` **không bao giờ** đi qua gateway (trả 404); service gọi nhau trực tiếp bằng token dịch vụ đúng scope.
- Tệp: `infrastructure/docker-compose.yml` (cấu hình gốc) + `infrastructure/docker-compose.prod.yml` (lớp ghi đè prod:
  bỏ cổng, `restart`, giới hạn RAM, Caddy, reset), `infrastructure/Caddyfile`, `infrastructure/.env.prod.example`.

## 2. Cần chuẩn bị (chủ dự án quyết)

| Việc | Gợi ý | Ghi chú |
| :-- | :-- | :-- |
| Máy chủ | VPS Linux **4 vCPU / 8 GB RAM / 40 GB SSD** (tối thiểu 4 vCPU / 4 GB + 2 GB swap / 30 GB), Docker + Compose v2 (≥ 2.24 vì dùng `!reset`) | đo M36: RAM dùng thật ≈ 1,9 GB (giới hạn cộng lại 6,4 GB); CPU nghỉ ≈ 1,5 nhân ⇒ không nên 2 vCPU; image ≈ 3,5 GB + volume ≈ 1 GB + bộ đệm build |
| Tên miền | bản ghi A trỏ về IP máy chủ | Caddy cần cổng 80/443 mở để xin chứng chỉ Let's Encrypt |
| Khoá Gemini | khoá RIÊNG cho demo, gói có hạn mức | để trống ⇒ chỉ chế độ Quy tắc; `GEMINI_DAILY_CAP` chặn tiêu quá |
| Tài khoản giám khảo | 3 tài khoản demo (admin/staff/staff2) với `DEMO_PASSWORD` riêng | gửi mật khẩu qua kênh riêng, KHÔNG ghi vào repo/slide |

## 3. Các bước (trong thư mục `infrastructure/` trên máy chủ)

```bash
cp .env.prod.example .env.prod && chmod 600 .env.prod
# điền DOMAIN, DEMO_PASSWORD (+ GEMINI_API_KEY nếu có); sinh MỌI mật khẩu DB + bí mật client còn trống (không in giá trị):
python3 ../scripts/ensure_env_keys.py .env.prod
PROD=(docker compose -p collectflow-prod --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml)
"${PROD[@]}" up -d --wait postgres redis
"${PROD[@]}" --profile init run --rm db-init                   # DB + user riêng từng service (chạy lại được)
"${PROD[@]}" up -d --build --wait                              # 12 service + gateway + frontend + Caddy + reset
"${PROD[@]}" exec identity python scripts/seed_demo.py         # 3 tài khoản demo (mật khẩu = DEMO_PASSWORD)
"${PROD[@]}" run --rm reset python scripts/reset_demo.py       # dữ liệu demo + bộ giả lập ~100 hồ sơ (K7) + dựng đồ thị + đối soát (0 lượt Gemini)
# (tuỳ chọn, TỐN ≈ 6 lượt Gemini — 12 hồ sơ demo + bộ giả lập) embed đoạn văn để Graph RAG dùng vector thay vì từ khoá:
"${PROD[@]}" run --rm reset python scripts/reset_demo.py --embed --toi-da-luot 8
```

Kiểm tra sau khi lên: `https://<DOMAIN>/` 200 · `https://<DOMAIN>/api/health` ok · đăng nhập staff ⇒ 65 hồ sơ (12 CF- + 53 HS-
của bộ giả lập; `--khong-gia-lap` ⇒ 12), staff2 ⇒ 47 · lệnh reset in "Bộ giả lập: … lech_ky_vong 0" · CF-1004 ›
"Xem đồ thị" có nút · Agent Workspace chế độ Quy tắc ra đề xuất · `https://<DOMAIN>/api/internal/...` ⇒ 404 · lệnh reset in
"Đồ thị … KHỚP".

## 3b. Triển khai bằng image GHCR (khuyên dùng — VPS KHÔNG build)

GitHub Actions `.github/workflows/release.yml` build 12 image (11 service + frontend; `reset` dùng chung image agent) và đẩy
lên `ghcr.io/<owner>/collectflow-<tên>` mỗi khi push `main`, push tag `v*`, hoặc chạy tay (Actions → Release (GHCR) → Run
workflow). **Không cần secret nào trên GitHub** (đăng nhập GHCR bằng `GITHUB_TOKEN`). Trang tóm tắt của lần chạy in tag bất
biến `sha-xxxxxxx`.

Máy chủ chỉ cần thư mục `infrastructure/` (3 file compose, `Caddyfile`, `gateway/Caddyfile.dev`, `postgres/`) +
`scripts/ensure_env_keys.py` — clone repo, hoặc chép qua SSH (repo private không cần deploy key).

```bash
cp .env.prod.example .env.prod && chmod 600 .env.prod
# điền DOMAIN, DEMO_PASSWORD, GEMINI_API_KEY, IMAGE_TAG=sha-xxxxxxx; sinh mật khẩu/bí mật còn trống (không in):
python3 ../scripts/ensure_env_keys.py .env.prod
# image PRIVATE ⇒ đăng nhập MỘT lần (PAT chỉ quyền read:packages); image public ⇒ bỏ qua
docker login ghcr.io -u <github-user>
PROD=(docker compose -p collectflow-prod --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.ghcr.yml)
"${PROD[@]}" pull
"${PROD[@]}" up -d --wait postgres redis
"${PROD[@]}" --profile init run --rm db-init
"${PROD[@]}" up -d --wait
"${PROD[@]}" exec identity python scripts/seed_demo.py
"${PROD[@]}" run --rm reset python scripts/reset_demo.py                      # ≈ 6–11 phút, 0 lượt Gemini
"${PROD[@]}" run --rm reset python scripts/reset_demo.py --embed --toi-da-luot 8   # tuỳ chọn, ≈ 6 lượt Gemini
python3 ../scripts/deploy_check.py --base https://<DOMAIN> --env .env.prod          # danh sách kiểm (chỉ đọc); --ghi để thử cả luồng ghi
```

**Cập nhật phiên bản:** đổi `IMAGE_TAG` trong `.env.prod` ⇒ `"${PROD[@]}" pull && "${PROD[@]}" up -d --wait` (migration tự
chạy khi container khởi động). **Quay lui:** đặt lại `IMAGE_TAG` cũ rồi làm như trên (migration không tự hạ — chỉ quay lui
trong cùng phiên bản DB, hoặc khôi phục bản sao lưu).

## 3c. Bí mật: tạo MỘT lần, nằm trên máy chủ + bản sao lưu trên máy chủ dự án (KHÔNG để trên GitHub)

Cách làm như NexisHire: GitHub chỉ build image (Release, `GITHUB_TOKEN` có sẵn, **không cần secret/variable nào**); bí mật không
bao giờ lên GitHub.

- **Bí mật tự sinh** (mật khẩu DB, bí mật dịch vụ, `VERIFY_SECRET`): `ensure_env_keys.py` sinh TRÊN máy chủ lần đầu, nằm luôn
  trong `/opt/collectflow/infrastructure/.env.prod` (quyền 600).
- **Bí mật lấy từ ngoài** (`GEMINI_API_KEY`, `GEMINI_API_KEY_2` (tuỳ chọn), `DEMO_PASSWORD`, `GEMINI_MODEL`): giữ trong
  `~/.collectflow/prod.secrets.env` trên máy chủ dự án (ngoài git, quyền 600). Đẩy lên máy chủ qua STDIN của SSH (không lên
  dòng lệnh/log):
  ```bash
  ssh -i ~/.ssh/collectflow_vps root@<IP> 'cd /opt/collectflow/infrastructure && python3 ../scripts/set_env_keys.py .env.prod'       < ~/.collectflow/prod.secrets.env
  # rồi áp: "${PROD[@]}" up -d --wait   (+ đổi DEMO_PASSWORD ⇒ "${PROD[@]}" exec identity python scripts/seed_demo.py)
  ```
- **Khoá Gemini dự phòng `GEMINI_API_KEY_2` (K19)**: thêm dòng `GEMINI_API_KEY_2=...` vào `~/.collectflow/prod.secrets.env`, đẩy
  bằng đúng lệnh `set_env_keys` ở trên, rồi `"${PROD[@]}" up -d --wait llm-gateway` (chỉ llm-gateway đọc khoá; compose tự tạo lại
  container vì env đổi). llm-gateway chỉ chuyển sang khoá 2 khi khoá 1 lỗi NHÀ CUNG CẤP (hết quota ngày, 429 kéo dài sau khi đã
  thử lại, 5xx/quá tải, khoá bị từ chối) và cho khoá 1 nghỉ (quota ngày: tới lúc Gemini báo, không có thì hết ngày UTC; lỗi tạm
  thời: `GEMINI_KEY_COOLDOWN_S`, mặc định 300 giây). `GEMINI_DAILY_CAP`, `max_calls` và hạn mức AI tháng tính TỔNG hai khoá.
  Dùng cùng `GEMINI_MODEL`/`GEMINI_EMBED_MODEL` (embedding cùng không gian vector). Kiểm: trang Trạng thái hệ thống
  (`keys_configured`, `key_active`, `key1_resting_until`) — không lộ khoá; `llm_task_logs.key_slot` ghi lượt nào đi khoá nào.
- **Model (K21)**: chỉ dùng `GEMINI_MODEL=gemini-3.5-flash-lite` + `GEMINI_MODEL_FALLBACK=gemini-3.1-flash-lite` (đặt trong
  `prod.secrets.env`, đẩy như trên, rồi `up -d --wait llm-gateway`). Model chính báo QUÁ TẢI (503 "high demand" — tính theo
  model nên đổi khoá không cứu) ⇒ chuyển thẳng sang model dự phòng và model chính nghỉ `GEMINI_KEY_COOLDOWN_S`; hết quota /
  429 kéo dài ⇒ đổi khoá trước (quota tính theo từng model), hết khoá mới đổi model. Embedding không đổi model.
  Kiểm: Trạng thái hệ thống (`models`, `model_active`); `llm_task_logs.model` ghi model đã trả lời từng lượt.
- **Sao lưu** toàn bộ `.env.prod` về máy dự án sau mỗi lần đổi khoá (dựng lại máy chủ không phải tạo lại khoá; mất bản sao lưu
  + mất máy chủ ⇒ mất mật khẩu DB):
  ```bash
  ssh -i ~/.ssh/collectflow_vps root@<IP> 'cat /opt/collectflow/infrastructure/.env.prod' > ~/.collectflow/backup/env.prod.$(date +%Y%m%d_%H%M)
  ```
- **Triển khai bản mới**: chạy tay (như NexisHire) — đổi `IMAGE_TAG` trong `.env.prod` ⇒ `pull` + `up -d --wait` (§3b).
- Tài khoản demo = đúng script seed của local (`admin@`/`staff@`/`staff2@demo.local`), mật khẩu = `DEMO_PASSWORD` (đang để
  giống `infrastructure/.env` của dev).

## 4. An toàn cho bản demo công khai

- Bí mật chỉ ở `.env.prod` (gitignore chặn mọi `.env.*` trừ `*.example`); script sinh khoá không in giá trị.
- Khoá Gemini CHỈ ở llm-gateway; `GEMINI_DAILY_CAP` (mặc định 300 lượt/ngày UTC, đếm cả embed và lượt hỏng).
- `AGENT_MODE=rules` là mặc định; giám khảo chọn LLM trên giao diện.
- Agent không có đường nào đổi tiền (không scope ghi tiền/duyệt); thanh toán là MoMo **Mock**.
- Route CÔNG KHAI (không đăng nhập) chỉ thuộc payment-service, đều giới hạn số lần theo IP và có audit:
  `POST /api/public/verify` {code} (tầng 1, mã trong BODY, không trên URL) · `POST /api/public/verify/otp/request|confirm`
  (tầng 2: OTP gửi tới liên hệ đã lưu; `DEMO_SHOW_OTP=true` ⇒ hiện "mô phỏng SMS") · `GET /api/public/case-detail` (token 15
  phút sau OTP) · `POST /api/public/pay` (MoMo **Mock**, chỉ yêu cầu ISSUED còn hạn). Trang khách: `/verify#<mã>` (mã sau `#`,
  không gửi lên máy chủ). DB chỉ lưu HASH mã xác minh/OTP (`VERIFY_SECRET` — bắt buộc trên prod; đổi khoá ⇒ mã cũ hết hiệu lực).
  Sau khi lên, kiểm thêm: mã giả ⇒ "không tìm thấy — có thể giả mạo"; `/api/internal/*` vẫn 404.
- Reset demo: route `/internal/admin/reset-demo` cần token dịch vụ scope `demo:reset` (chỉ client agent) **và**
  `DEMO_RESET_ENABLED=on` ở service đích, **và** không đi qua gateway. Điều khiển eval của agent-service TẮT trên prod.
- Reset xoá thay đổi của người dùng trên dữ liệu demo (hồ sơ CF-, khách KH-, chính sách POL-, tài liệu gắn dữ liệu demo)
  **và trên bộ giả lập** (K7: khách `KH-S###`, hợp đồng `HD-S###`, hoá đơn `INV-S####` + giao dịch/thoả thuận, hồ sơ HS- của
  chúng, đề xuất/phê duyệt, yêu cầu thanh toán, tài liệu `…-S###` hoặc gắn khách/hợp đồng giả lập) rồi nạp lại bộ giả lập
  qua api-gateway; giữ tài khoản demo. Dữ liệu giám khảo tự nhập với mã khác KHÔNG bị xoá.

## 5. Vận hành

| Việc | Lệnh (`"${PROD[@]}"` như mục 3) |
| :-- | :-- |
| Xem log | `"${PROD[@]}" logs -f case ledger caddy` |
| Cập nhật mã | `git pull && "${PROD[@]}" up -d --build --wait` (migration chạy khi container khởi động) |
| Sao lưu Postgres | `"${PROD[@]}" exec postgres pg_dumpall -U postgres > backup.sql` (mọi DB) |
| Reset ngay | `"${PROD[@]}" run --rm reset python scripts/reset_demo.py` (≈ 1–3 phút với bộ giả lập; `--khong-gia-lap` ⇒ chỉ 12 hồ sơ demo) |
| Nạp lại bộ giả lập (không reset) | `"${PROD[@]}" run --rm reset python scripts/sim_load.py` — chạy lại không nhân đôi; `--embed --toi-da-luot 8` để embed |
| Sinh lại `data_sim/` (máy dev) | `python scripts/sim_generate.py` (tất định) ⇒ build lại image agent (`COPY data_sim/`) |
| Dựng lại đồ thị | admin: `POST /api/admin/graph/rebuild` (không tốn Gemini) — hoặc chạy reset |
| Đổi mật khẩu demo | sửa `DEMO_PASSWORD` ⇒ `"${PROD[@]}" up -d` ⇒ `exec identity python scripts/seed_demo.py` |

**Bộ giả lập trên cụm dev** (`collectflow`, KHÔNG bật `DEMO_RESET_ENABLED` ⇒ không reset được; chỉ nạp), trong `infrastructure/`:

```bash
docker compose --profile ui build agent customer ledger case document approval payment   # image agent có data_sim + sim_load; seed mới
docker compose --profile ui up -d --wait
docker compose --profile ui exec agent python scripts/sim_load.py      # 0 lượt Gemini; mã thoát 0 ⇔ khuyến nghị khớp + đồ thị KHỚP
```

Gặp "hoá đơn quá hạn NGOÀI bộ giả lập chưa có hồ sơ" ⇒ cụm có dữ liệu nhập tay quá hạn chưa mở hồ sơ; dọn trước hoặc thêm
`--cho-phep-mo-ho-so-khac` (sẽ mở hồ sơ HS- cho cả chúng, mã HS- của bộ giả lập khi đó lệch so với docs/10 §6).

⚠️ KHÔNG `docker compose down -v` (mất volume Postgres, Neo4j và **khoá ký JWT** của identity).

## 6. Kết quả thử cục bộ (M32, 02/12, DOMAIN=localhost, 0 lượt Gemini)

- 18 container (12 service + Postgres, Redis, Neo4j, frontend, Caddy, reset), chỉ Caddy mở 80/443.
- Danh sách kiểm **12/12 ĐẠT** (trước và sau reset): HTTPS 200 · HSTS · HTTP → HTTPS · `/api/health` · `/api/internal/*` ⇒ 404 ·
  staff thấy 12 hồ sơ · staff2 ⇒ 404 · đồ thị CF-1004 có nút · chế độ Quy tắc CF-1001 ⇒ thu 5.500.000 (0,9 s) · tải tệp 2,5 MB ·
  dashboard · admin xem nhật ký.
- Reset 3 lần liên tiếp khi cụm đang chạy: mỗi lần 4–10 s + chờ đồ thị đứng yên 15–37 s ⇒ **KHỚP** (211 nút, 343 cạnh).
- RAM thực tế ≈ **1,9 GB** (Neo4j 714 MB lớn nhất; mỗi service Python ~75–140 MB) — dưới xa giới hạn 6,4 GB.
- Lỗi tìm ra khi thử (đã sửa, có test): mật khẩu sinh ngẫu nhiên bắt đầu bằng "-" làm Neo4j không đặt được mật khẩu
  (nay sinh hex) · tin "upsert" thử lại tới SAU tin "xoá" làm sống lại đoạn văn/nút đã xoá (kg-rag nay bỏ qua tin cũ hơn tin
  đã áp) · dựng lại đồ thị chạy chồng với luồng sự kiện (reset nay chờ đồ thị đứng yên; dựng lại tự dọn đoạn văn mồ côi).
