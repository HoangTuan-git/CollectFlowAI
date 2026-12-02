# CollectFlow AI

AI Agent kết hợp **Graph RAG** hỗ trợ **điều tra và xử lý công nợ quá hạn** trong hệ thống tài chính nội bộ một doanh
nghiệp. Agent chỉ **đọc dữ liệu và tạo đề xuất**; mọi thay đổi về tiền do người có thẩm quyền duyệt, hệ thống kiểm tra
lại bằng Rule Engine trước khi thực hiện. Toàn bộ dữ liệu là **giả lập**.

**Hướng đề tài:** Trợ lý AI (Trợ lý thanh toán) + Chống lừa đảo.

Lớp hướng ra khách hàng *(đang hiện thực, 02/12)*: khách **không cần tài khoản** vẫn tự xác minh được một yêu cầu thanh
toán là thật qua mã/QR trên trang công khai `/xac-minh/<mã>` (mã giả ⇒ cảnh báo lừa đảo); sau mỗi lượt điều tra có **thư
giải trình số dư** ghép bằng code từ dữ liệu đã xác minh để nhân viên duyệt rồi tự gửi; ảnh **biên lai** khách gửi được
đối chiếu bằng code với sổ (không bao giờ đổi số dư). Hợp đồng: [docs/07](docs/07_hop_dong_mvp.md) §9 · kịch bản demo:
[docs/10](docs/10_kich_ban_demo.md).

Thiết kế gốc: *CollectFlow AI — Tài liệu tổng quan & thiết kế hệ thống v1.0 (23/11/2026)*.
Hợp đồng code: **[docs/07_hop_dong_mvp.md](docs/07_hop_dong_mvp.md)** (§8 = Graph RAG). Quyết định: `_warroom/decisions/LOG.md` (D1–D15).

## Kiến trúc (D15 — microservices, [docs/08](docs/08_kien_truc_microservices.md))

```
React (Vite, nginx) ──► api-gateway (Caddy, chỉ định tuyến) ──► 12 service FastAPI, mỗi service một DB Postgres riêng
   identity (JWT RS256) · customer · ledger (sổ + Rule Engine MỘT bản) · case (cổng đọc theo phạm vi hồ sơ)
   approval · payment (MoMo Mock) · document · kg-rag (Neo4j: bản chiếu + vector) · agent · llm-gateway (khoá Gemini
   DUY NHẤT) · audit-report
Sự kiện: outbox cùng giao dịch ──► Redis Streams ──► inbox chống lặp. Lời gọi đồng bộ ngay lúc thực thi khi đụng tiền (B3).
```

| Thư mục | Nội dung |
| :-- | :-- |
| `services/<tên>/` | một service: `<tên>_service/` (code), `alembic/`, `scripts/` (seed, chép dữ liệu một lần), `tests/`, `Dockerfile` |
| `services/ledger/ledger_service/engine.py` | **Rule Engine MỘT bản**, hàm thuần: số dư, cờ, khuyến nghị, kiểm hành động/phê duyệt, ý định khách (D14) |
| `services/agent/agent_service/agent/` | harness, gói `dieu_tra` (11 tool gọi API bằng JWT người dùng, không tool nào đổi tiền), eval |
| `libs/collectflow_common/` | thư viện chung: JWT/JWKS, client HTTP giữa service, outbox/inbox, Redis Streams, hàng đợi chiếu đồ thị |
| `frontend/` | React · TypeScript · Tailwind — hồ sơ, Agent Workspace, phê duyệt, thanh toán mock, quản trị |
| `infrastructure/` | `docker-compose.yml` (dev) · `.ct.yml` (cụm test) · `.prod.yml` + `Caddyfile` (demo online, HTTPS) · `gateway/` |
| `tests_cluster/` | test CỤM qua api-gateway (`bash tests_cluster/run.sh`) |
| `data/` | dữ liệu demo: 12 hồ sơ, 3 chính sách, 20 tài liệu (hợp đồng, phụ lục, biên bản, email, chứng từ) |

Bản monolith trước D15: tag git `monolith-final`.

## Bất biến (AGENTS.md)

- Agent không có đường nào đổi tiền; số dư chỉ từ giao dịch SUCCESS đã xác minh.
- Văn bản, phản hồi khách là **dữ liệu không đáng tin**: chỉ dẫn tới đề xuất *xác minh*, không bao giờ thành dữ kiện tiền.
- Agent chỉ được đề xuất **thận trọng hơn** Rule Engine (yêu cầu chứng từ / chuyển duyệt), phải dẫn văn bản; trước khi
  đề xuất thu tiền phải rà văn bản hồ sơ — kiểm bằng code.
- Knowledge Graph không chứa số tiền / trạng thái thanh toán; lọc quyền trước truy xuất.

## Chạy cục bộ (dev)

```bash
cd infrastructure
cp .env.example .env && python ../scripts/ensure_env_keys.py .env    # sinh mật khẩu DB + bí mật client; KHÔNG commit .env
docker compose up -d --wait postgres redis && docker compose --profile init run --rm db-init
docker compose --profile ui up -d --build
# dữ liệu demo theo thứ tự phụ thuộc (cần DEMO_PASSWORD trong .env):
for s in identity customer ledger case document approval payment; do docker compose exec $s python scripts/seed_demo.py; done
```
Mở http://localhost:5173 · tài khoản `admin@demo.local`, `staff@demo.local`, `staff2@demo.local` (mật khẩu = `DEMO_PASSWORD`).

Test đơn vị (không cần Docker, 0 lượt Gemini): `bash scripts/test_all.sh` (thư viện + từng service).
Test cụm (project riêng `collectflow-ct`, không đụng cụm dev): `bash tests_cluster/run.sh`.

## Đánh giá (PDF §11.2)

So **A** (quy tắc + từ khoá) với **B** (Agent + Graph RAG) trên cùng bộ ca — kết quả và giới hạn ở
[docs/05_kiem_thu.md](docs/05_kiem_thu.md) §4, số liệu gốc ở `_warroom/evidence/measurements.md`. Eval chạy TRONG container
agent, mọi bước qua api-gateway như người dùng thật:

```bash
docker compose exec agent python scripts/run_eval.py --mode rules --bo tudo --tach-ca          # A, không tốn lượt
docker compose exec agent python scripts/run_eval.py --mode llm --bo vanban --toi-da-luot 120   # B (TỐN lượt Gemini)
```
`--tach-ca` đặt lại dữ liệu demo trước mỗi ca — chỉ chạy khi các service bật `DEMO_RESET_ENABLED=on` (cụm test).

## CI

GitHub Actions (`.github/workflows/ci.yml`) — không cần secrets, **0 lượt Gemini** (không bao giờ đặt `GEMINI_API_KEY` trong CI):

| Job | Khi nào chạy | Làm gì |
| :-- | :-- | :-- |
| `unit` | mọi push lên `tuan`/`main`, PR vào `main`, chạy tay | `bash scripts/ci_unit.sh`: test thư viện chung + từng service (Python 3.12) |
| `frontend` | như trên | `npm ci && npm run build` (tsc + vite, Node 22) |
| `cluster` | **chỉ** PR vào `main` hoặc chạy tay (Actions → CI → Run workflow), sau khi `unit` đạt | `bash tests_cluster/run.sh` (cụm test + pytest cụm) rồi eval `--mode rules` qua api-gateway |

Đọc kết quả: job đỏ ⇒ mở log; trong `unit`, bộ hỏng được in đầy đủ (nhóm "HỎNG …") và dòng "Tổng hợp" cuối liệt kê từng
service. Trong `cluster`, **cổng chặn** là eval bộ `demo` (phải 18/18); `tudo`/`vanban` (và `gialap` nếu có) chỉ in số —
chế độ Quy tắc thấp hơn Agent là kỳ vọng nên bước đó "đạt" kể cả khi accuracy < 1. Kết quả eval (và log cụm khi hỏng) nằm
ở artifact `cluster-eval-<run_id>`. Chạy job `unit` y hệt trên máy: `PY=.venv/Scripts/python bash scripts/ci_unit.sh`.

## Demo online

Xem [docs/DEPLOY.md](docs/DEPLOY.md): Caddy (HTTPS tự động) + reset dữ liệu định kỳ + trần lượt Gemini/ngày.

## Đọc thêm

[AGENTS.md](AGENTS.md) (luật) · [docs/07](docs/07_hop_dong_mvp.md) (hợp đồng) · [docs/05](docs/05_kiem_thu.md) (kiểm thử) ·
[docs/10](docs/10_kich_ban_demo.md) (kịch bản demo) · [docs/DEPLOY.md](docs/DEPLOY.md) · [docs/PORTING.md](docs/PORTING.md) (code chép từ NexisHire) · `_warroom/` (ngữ cảnh dài hạn).
