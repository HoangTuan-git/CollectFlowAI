# GlauxFlow

> **GlauxFlow (trước đây: CollectFlow AI)** — xem [Ghi chú về tên gọi](#ghi-chú-về-tên-gọi).

**Trợ lý AI điều tra và xử lý công nợ quá hạn, với con người là người quyết định cuối cùng về tiền.**

Hướng đề tài: *Trợ lý thanh toán* + *Chống lừa đảo* · Toàn bộ dữ liệu trong dự án là **giả lập**.

---

## Bài toán

Ở bộ phận công nợ, mỗi hồ sơ quá hạn buộc nhân viên tự đối chiếu hoá đơn, giao dịch, hợp đồng, chính sách và phản hồi của
khách. Việc này chậm và dễ sai. Khách báo "đã chuyển khoản" nhưng giao dịch chưa được xác minh. Kẻ gian giả mạo yêu cầu thanh
toán để lừa khách chuyển tiền.

## Giải pháp

GlauxFlow cho AI làm phần điều tra và cho con người giữ phần quyết định:

| Tính năng | Mô tả |
| :-- | :-- |
| **Điều tra hồ sơ bằng AI** | Agent đọc hoá đơn, giao dịch, thoả thuận, tranh chấp và văn bản liên quan (Graph RAG), rồi đề xuất hướng xử lý kèm căn cứ trích dẫn. Chạy từng hồ sơ hoặc **hàng loạt** (có trần lượt AI). |
| **Hai chế độ** | *Quy tắc*: chỉ dùng Rule Engine, không tốn lượt AI. *AI*: mô hình ngôn ngữ đọc thêm văn bản, nhưng chỉ được đề xuất **thận trọng hơn** quy tắc. |
| **Số dư đáng tin** | Số dư = nghĩa vụ − giao dịch thành công **đã xác minh** − điều chỉnh đã duyệt. Lời khách tự khai, giao dịch đang chờ hay thất bại không bao giờ được tính là đã thu. |
| **Phê duyệt theo hạn mức** | Mọi đề xuất liên quan đến tiền đi qua người duyệt có thẩm quyền. Rule Engine kiểm lại ngay lúc thực thi. |
| **Thanh toán MoMo có mã xác minh** | Yêu cầu thanh toán chỉ được phát hành sau khi duyệt. Khách tự kiểm tra một yêu cầu là thật tại trang công khai `/verify` mà không cần tài khoản; mã sai sẽ hiện cảnh báo lừa đảo. |
| **Thư giải trình cho khách** | Hệ thống soạn sẵn thư từ dữ liệu đã xác minh. Nhân viên đọc, sửa, bấm *Duyệt và gửi email*. Thư gửi tới email đã lưu của khách, có CC cho nhân viên và chống gửi trùng. |
| **Kiểm toán đầy đủ** | Mỗi phê duyệt lưu người duyệt, thời điểm, chính sách áp dụng (id + phiên bản), trạng thái trước/sau và căn cứ. |

## Nguyên tắc an toàn

Các nguyên tắc dưới đây được kiểm bằng code và test, không chỉ bằng lời dặn trong prompt:

1. **AI không bao giờ thay đổi tiền.** Agent chỉ đọc dữ liệu và tạo đề xuất. Không có công cụ nào để duyệt, phát hành thanh toán hay gửi thư.
2. **Rule Engine chỉ có một bản** (`services/ledger/ledger_service/engine.py`). Agent và các service cùng gọi bản đó, nên kết quả không lệch nhau.
3. **Văn bản là dữ liệu không đáng tin.** Hợp đồng, email hay phản hồi của khách không thể cấp quyền hay đổi chỉ dẫn cho agent (chống prompt injection).
4. **Mọi con số trong câu trả lời phải có nguồn** từ dữ liệu mà công cụ trả về. Thiếu căn cứ thì agent trả lời "chưa đủ bằng chứng".
5. **Mọi lượt gọi AI đi qua một cổng duy nhất** (`llm-gateway`). Lượt nào cũng được ghi log, và khoá API chỉ nằm ở đó.

Toàn bộ luật nằm trong [AGENTS.md](AGENTS.md).

## Kiến trúc

```
Trình duyệt (React) ──► api-gateway (Caddy, chỉ định tuyến)
                           │
     ┌─────────────────────┼──────────────────────────────────────────────┐
     identity · customer · ledger (sổ + Rule Engine) · case · approval
     payment (MoMo) · document · kg-rag (Neo4j) · agent · llm-gateway · audit-report
     └── 12 service FastAPI, mỗi service một CSDL PostgreSQL riêng ─────────┘

Sự kiện: outbox cùng giao dịch ──► Redis Streams ──► inbox chống xử lý lặp
```

- Mỗi service sở hữu dữ liệu của mình và không đọc CSDL của service khác.
- Số dư và khuyến nghị chỉ do **ledger** tính.
- Mọi truy cập theo phạm vi hồ sơ đi qua **case**. Nhân viên không phụ trách hồ sơ sẽ nhận 404, và lần truy cập được ghi kiểm toán.

Chi tiết: [docs/08_kien_truc_microservices.md](docs/08_kien_truc_microservices.md).

**Công nghệ:** Python 3.12 · FastAPI · SQLAlchemy/Alembic · PostgreSQL · Redis Streams · Neo4j (đồ thị + vector) · Gemini
(qua llm-gateway) · React · TypeScript · Vite · Tailwind CSS · Docker Compose · Caddy · GitHub Actions.

## Cấu trúc thư mục

| Đường dẫn | Nội dung |
| :-- | :-- |
| `services/<tên>/` | Một service: mã nguồn `<tên>_service/`, `alembic/`, `scripts/` (seed), `tests/`, `Dockerfile` |
| `services/agent/agent_service/agent/` | Harness của agent, gói điều tra (công cụ chỉ đọc hoặc chỉ tạo đề xuất), bộ eval |
| `libs/collectflow_common/` | Thư viện dùng chung: JWT/JWKS, HTTP giữa service, outbox/inbox, Redis Streams |
| `frontend/` | Giao diện cho nhân viên, người duyệt, quản trị, và trang xác minh công khai cho khách |
| `infrastructure/` | Docker Compose cho dev / cụm test / production, cấu hình gateway |
| `tests_cluster/` | Test tích hợp cả cụm qua api-gateway |
| `data/` | Dữ liệu demo: 12 hồ sơ, 3 chính sách, hợp đồng, phụ lục, biên bản, email, chứng từ |
| `docs/` | Tài liệu thiết kế, hợp đồng API, kiểm thử, kịch bản demo, triển khai |

## Chạy thử trên máy

Yêu cầu: Docker Desktop, Python 3.12 (để tạo cấu hình).

```bash
cd infrastructure
cp .env.example .env && python ../scripts/ensure_env_keys.py .env   # sinh mật khẩu CSDL + bí mật dịch vụ (không commit .env)
docker compose up -d --wait postgres redis
docker compose --profile init run --rm db-init
docker compose --profile ui up -d --build

# nạp dữ liệu demo theo thứ tự phụ thuộc (cần DEMO_PASSWORD trong .env)
for s in identity customer ledger case document approval payment; do
  docker compose exec $s python scripts/seed_demo.py
done
```

Mở <http://localhost:5173> và đăng nhập bằng một trong các tài khoản `admin@demo.local`, `staff@demo.local`, `staff2@demo.local`. Mật khẩu là giá trị `DEMO_PASSWORD`.

- **Chế độ AI** cần `GEMINI_API_KEY` trong `.env`. Không có khoá thì chế độ *Quy tắc* vẫn chạy đầy đủ.
- **Gửi email:** mặc định thư đi vào hộp thử Mailpit tại <http://localhost:8025>. Cách gửi qua Gmail xem [docs/11_gui_thu_khach.md](docs/11_gui_thu_khach.md).

> Lưu ý: `docker compose up -d <svc>` không tự build lại; hãy thêm `--build`. Không dùng `docker compose down -v` vì lệnh này xoá dữ liệu.

## Kiểm thử và đánh giá

```bash
bash scripts/test_all.sh        # test đơn vị: thư viện chung + từng service (không cần Docker, không tốn lượt AI)
bash tests_cluster/run.sh       # test cả cụm trên project Docker riêng, không đụng cụm dev
```

**Đánh giá agent:** so sánh **A** (quy tắc + từ khoá) với **B** (Agent + Graph RAG) trên cùng một bộ ca. Eval chạy trong
container agent và đi qua api-gateway như người dùng thật:

```bash
docker compose exec agent python scripts/run_eval.py --mode rules --bo tudo --tach-ca          # A: không tốn lượt AI
docker compose exec agent python scripts/run_eval.py --mode llm --bo vanban --toi-da-luot 120   # B: có tốn lượt Gemini
```

`--tach-ca` đặt lại dữ liệu demo trước mỗi ca, nên chỉ dùng trên cụm có `DEMO_RESET_ENABLED=on`. Kết quả và giới hạn:
[docs/05_kiem_thu.md](docs/05_kiem_thu.md) §4.

## CI/CD

GitHub Actions không cần secrets và **không bao giờ gọi AI** (không đặt `GEMINI_API_KEY` trong CI).

| Job | Khi nào | Nội dung |
| :-- | :-- | :-- |
| `unit` | Push lên `tuan`/`main`, PR vào `main` | Test thư viện chung + từng service (Python 3.12) |
| `frontend` | Như trên | `npm ci && npm run build` (TypeScript + Vite, Node 22) |
| `cluster` | PR vào `main` hoặc chạy tay, sau khi `unit` đạt | Dựng cụm test, chạy test tích hợp, rồi chạy eval `--mode rules`. Cổng chặn: bộ `demo` phải đạt 18/18 |

Có thể chạy job `unit` y hệt trên máy: `PY=.venv/Scripts/python bash scripts/ci_unit.sh`.

Bản phát hành build image lên GHCR; máy chủ chỉ cần kéo image về. Có HTTPS tự động (Caddy), dữ liệu demo được đặt lại định
kỳ, và số lượt AI mỗi ngày có trần. Xem [docs/DEPLOY.md](docs/DEPLOY.md).

## Tài sản có sẵn, công cụ AI và nguồn dữ liệu

### Tài sản có sẵn

- **NexisHire** là hệ thống tuyển dụng dùng Knowledge Graph và AI Agent, do nhóm làm trong khoá luận tốt nghiệp (KLTN). Ngày 28/11/2026,
  nhóm chép một phần mã từ repo KLTN (nhánh `tuan`, commit `a910279`) rồi chỉnh lại cho bài toán thu hồi công nợ:
  - harness của agent: vòng lặp, sổ công cụ, chốt số và trích dẫn (guard), ngữ cảnh, bộ nhớ, che dữ liệu cá nhân, adapter LLM;
  - bộ chạy eval và các chỉ số đánh giá;
  - `llm_gateway`;
  - gói dùng chung `packages/shared`.

  Danh sách file chép và những gì đã sửa: [docs/PORTING.md](docs/PORTING.md). Mọi phần còn lại được viết mới trong thời gian cuộc thi:
  nghiệp vụ công nợ, Rule Engine, các microservice, luồng duyệt, thanh toán MoMo, trang xác minh và giao diện.
- **Thư viện mã nguồn mở** (FastAPI, SQLAlchemy, React, Vite, Tailwind CSS, Neo4j driver…) được dùng theo giấy phép của từng thư viện.

### Công cụ AI

| Công cụ | Dùng ở đâu | Vai trò |
| :-- | :-- | :-- |
| Google **Gemini 2.5 Flash** | Trong sản phẩm, qua llm-gateway | LLM của AI Agent: điều tra hồ sơ, soạn đề xuất và thư giải trình |
| Google **gemini-embedding-001** | Trong sản phẩm (kg-rag) | Tạo vector cho đoạn văn hợp đồng và chính sách (Graph RAG) |
| **Claude** (Anthropic) | Linh vật Glaux | Nhóm tự thiết kế hình gốc của cú Glaux. Claude vẽ lại thành bộ biểu cảm và chuyển động (SVG + JavaScript, `frontend/src/vendor/glaux/`, `frontend/public/glaux/`) |
| **Claude Code** (Anthropic) | Trong quá trình phát triển | Hỗ trợ viết code, test, tài liệu và slide. Thành viên nhóm review và chịu trách nhiệm toàn bộ kết quả |

AI trong sản phẩm chỉ điều tra và đề xuất. AI không có công cụ nào để đổi tiền, đổi số dư hay tự duyệt (xem [AGENTS.md](AGENTS.md)).

### Nguồn dữ liệu

- **Toàn bộ dữ liệu là giả lập.** Không có dữ liệu cá nhân, tài chính hay bí mật doanh nghiệp thật nào trong repo hoặc trong bản demo.
  - `data/demo/`: 12 hồ sơ, hợp đồng, chính sách, chứng từ do nhóm tự soạn.
  - `data_sim/`: 60 khách, 132 hoá đơn sinh bằng `scripts/sim_generate.py` (seed cố định `20261130`).
  - Tên khách có nhãn "(giả lập)". Email khách dùng tên miền `example.invalid` / `example.com`.
- Trên bản demo online, thư gửi cho "khách" được chuyển về một hộp thư kiểm thử của nhóm. Thông tin đăng nhập hộp thư này chỉ có trong
  tài liệu hướng dẫn nộp kèm bài thi, không có trong repo.
- **MoMo Sandbox** dùng khoá test công khai trong mẫu chính thức [github.com/momo-wallet/payment](https://github.com/momo-wallet/payment)
  và không có tiền thật (xem [docs/12_momo_sandbox.md](docs/12_momo_sandbox.md)).
- Số liệu thị trường trong slide thuyết trình lấy từ nguồn công khai: Hiệp hội An ninh mạng quốc gia (NCA), Viettel Threat
  Intelligence (qua VnEconomy), Atradius Payment Practices Barometer, Ngân hàng Nhà nước Việt Nam.

## Tài liệu

| Tài liệu | Nội dung |
| :-- | :-- |
| [AGENTS.md](AGENTS.md) | Luật dự án: tiền, ranh giới service, agent và LLM, dữ liệu |
| [docs/00_tong_quan.md](docs/00_tong_quan.md) | Tổng quan hệ thống |
| [docs/07_hop_dong_mvp.md](docs/07_hop_dong_mvp.md) | Hợp đồng MVP (nguồn sự thật sau code), §8 Graph RAG |
| [docs/08_kien_truc_microservices.md](docs/08_kien_truc_microservices.md) | Kiến trúc microservices |
| [docs/05_kiem_thu.md](docs/05_kiem_thu.md) | Chiến lược kiểm thử và kết quả đánh giá |
| [docs/10_kich_ban_demo.md](docs/10_kich_ban_demo.md) | Kịch bản demo khoảng 3 phút |
| [docs/11_gui_thu_khach.md](docs/11_gui_thu_khach.md) | Luồng duyệt và gửi thư cho khách |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Triển khai demo online |

## Ghi chú về tên gọi

Dự án trước đây tên là **CollectFlow AI**, và đổi thành **GlauxFlow** từ ngày 03/12/2026. Các định danh kỹ thuật vẫn giữ tên
cũ để không làm vỡ dữ liệu và môi trường đang chạy: gói `collectflow_common`, tên project/volume/CSDL/image Docker, khoá
localStorage. Bản monolith trước khi tách microservices được lưu ở tag git `monolith-final`.
