# DEPLOY — đưa CollectFlow AI lên mạng cho giám khảo (P4)

> Mục tiêu PDF §12: **giám khảo truy cập không phụ thuộc máy nhóm** — Docker, HTTPS, tài khoản kiểm thử, dữ liệu reset.
> Toàn bộ dữ liệu là **GIẢ LẬP**. Đã thử cục bộ (M15): HTTPS + HSTS, HTTP → HTTPS, đăng nhập, 12 hồ sơ, đồ thị, chế độ quy tắc, tải tệp 2 MB, reset 2 lần khi worker đang chạy ⇒ đồ thị khớp.

## 1. Kiến trúc chạy

```
Internet ──443/80──► Caddy (HTTPS tự động) ──► frontend (nginx: SPA + /api) ──► backend (FastAPI + worker đồ thị)
                                                                                 ├─► postgres (nguồn đúng duy nhất)
                                                                                 └─► neo4j (bản chiếu + vector index)
```
Chỉ Caddy mở cổng. File: `infrastructure/docker-compose.prod.yml`, `infrastructure/Caddyfile`, `infrastructure/.env.prod.example`.

## 2. Cần chuẩn bị (chủ dự án quyết)

| Việc | Gợi ý | Ghi chú |
| :-- | :-- | :-- |
| Máy chủ | VPS Linux 2 vCPU / 4 GB RAM / 20 GB đĩa, có Docker + Compose v2 | Neo4j + Postgres + backend ~2,5 GB RAM |
| Tên miền | bản ghi A trỏ về IP máy chủ | Caddy cần cổng 80/443 mở để xin chứng chỉ Let's Encrypt |
| Khoá Gemini | khoá RIÊNG cho demo, gói có hạn mức | để trống ⇒ chỉ chế độ Quy tắc; `GEMINI_DAILY_CAP` chặn tiêu quá |
| Tài khoản giám khảo | dùng 3 tài khoản demo (admin/staff/staff2) với `DEMO_PASSWORD` riêng | gửi mật khẩu qua kênh riêng, KHÔNG ghi vào repo/slide |

## 3. Các bước

```bash
git clone <repo> collectflow && cd collectflow/infrastructure
cp .env.prod.example .env.prod          # điền mọi giá trị; sinh bí mật: python3 -c "import secrets;print(secrets.token_urlsafe(32))"
chmod 600 .env.prod
docker compose -p collectflow-prod -f docker-compose.prod.yml --env-file .env.prod up -d --build
# Dữ liệu demo + embed (≈ 2 lượt Gemini) + dựng đồ thị:
docker compose -p collectflow-prod -f docker-compose.prod.yml --env-file .env.prod exec backend python scripts/reset_demo.py
# Reset định kỳ mỗi RESET_EVERY_HOURS giờ:
docker compose -p collectflow-prod -f docker-compose.prod.yml --env-file .env.prod --profile reset up -d reset
```

Kiểm tra sau khi lên: `https://<DOMAIN>/` 200 · `https://<DOMAIN>/api/health` = `{"status":"ok"}` · đăng nhập staff ⇒ 12 hồ sơ · CF-1004 › "Xem đồ thị" có nút · Agent Workspace chế độ Quy tắc chạy ra đề xuất · `exec backend python scripts/rebuild_graph.py --check` ⇒ KHỚP.

## 4. An toàn cho bản demo công khai

- Bí mật chỉ ở `.env.prod` (gitignore chặn mọi `.env.*` trừ `*.example`); không in ra log.
- `GEMINI_DAILY_CAP` (mặc định 300 lượt/ngày UTC, đếm cả embed và lượt hỏng). Hết ⇒ agent trả lời rõ "đã dùng hết…", truy xuất tự rơi về từ khoá.
- `AGENT_MODE=rules` là mặc định; giám khảo chọn LLM trên giao diện.
- Agent không có đường nào đổi tiền; thanh toán là MoMo **Mock**.
- Reset xoá thay đổi của người dùng trên dữ liệu demo (theo mã CF-/KH-/POL-), giữ tài khoản demo.

## 5. Vận hành

| Việc | Lệnh |
| :-- | :-- |
| Xem log | `docker compose -p collectflow-prod -f docker-compose.prod.yml logs -f backend caddy` |
| Cập nhật mã | `git pull && docker compose -p collectflow-prod -f docker-compose.prod.yml --env-file .env.prod up -d --build` (build **cả** backend và reset) |
| Sao lưu Postgres | `docker compose ... exec postgres pg_dump -U postgres collectflow_db > backup.sql` |
| Dựng lại đồ thị | `docker compose ... exec backend python scripts/rebuild_graph.py --rebuild --check` (không tốn Gemini) |
| Đổi mật khẩu demo | sửa `DEMO_PASSWORD` ⇒ `up -d` ⇒ `exec backend python scripts/reset_demo.py` |

⚠️ KHÔNG `docker compose down -v` (mất volume dữ liệu).
