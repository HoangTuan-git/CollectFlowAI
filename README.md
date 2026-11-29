# CollectFlow AI

AI Agent hỗ trợ **điều tra và xử lý công nợ quá hạn** trong hệ thống tài chính nội bộ một doanh nghiệp.
Agent chỉ **đọc dữ liệu và tạo đề xuất**. Mọi thay đổi về tiền đều do người có thẩm quyền duyệt, và backend
kiểm tra lại trước khi thực hiện.

> **Trạng thái (29/11/2026): đang code MVP P1 + P2** theo `docs/07_hop_dong_mvp.md`.

Thiết kế gốc: *CollectFlow AI — Tài liệu tổng quan & thiết kế hệ thống v1.0 (23/11/2026)*.
Kiến trúc **monolith** (D1′): một backend FastAPI tái dùng harness agent, eval và cổng LLM đã kiểm chứng ở NexisHire;
giữ các luật: agent chỉ tạo đề xuất, Rule Engine một bản, mọi lượt LLM qua một cổng.

## Thành phần (MONOLITH, D1′ 29/11/2026)

| Thư mục | Công nghệ | Trách nhiệm |
| :-- | :-- | :-- |
| `backend/` | Python · FastAPI · SQLAlchemy · Alembic · pytest | Toàn bộ nghiệp vụ, Rule Engine, agent (Gemini), eval |
| `frontend/` | React · Vite · TypeScript · Tailwind | 9 màn hình, hai vai trò |
| `infrastructure/` | Docker Compose | Postgres + backend + frontend |
| `data/` | CSV / văn bản | Dữ liệu demo giả lập, chính sách mẫu |
| `docs/` | Markdown | Thiết kế; **`docs/07_hop_dong_mvp.md` là hợp đồng code** |

## Đọc theo thứ tự

1. [AGENTS.md](AGENTS.md): luật dự án (bắt buộc).
2. [docs/00_tong_quan.md](docs/00_tong_quan.md): bản đồ kiến trúc monolith.
3. [docs/07_hop_dong_mvp.md](docs/07_hop_dong_mvp.md): **hợp đồng code MVP** (dữ liệu, Rule Engine, API, agent, dữ liệu demo).
4. Tài liệu theo việc: [use case](docs/01_use_case.md) · [dữ liệu & trạng thái](docs/02_du_lieu_va_trang_thai.md) ·
   [API](docs/03_api.md) · [Agent](docs/04_agent.md) · [kiểm thử](docs/05_kiem_thu.md) (bản cũ, xem ghi chú đầu file).

## Chạy (khi đã có code)

```bash
cp infrastructure/.env.example infrastructure/.env   # rồi điền giá trị THẬT, không commit .env
cd infrastructure && docker compose up -d postgres redis neo4j qdrant
```
