# CollectFlow AI

AI Agent kết hợp **Graph RAG** hỗ trợ **điều tra và xử lý công nợ quá hạn** trong hệ thống tài chính nội bộ một doanh
nghiệp. Agent chỉ **đọc dữ liệu và tạo đề xuất**; mọi thay đổi về tiền do người có thẩm quyền duyệt, backend kiểm tra
lại bằng Rule Engine trước khi thực hiện. Toàn bộ dữ liệu là **giả lập**.

Thiết kế gốc: *CollectFlow AI — Tài liệu tổng quan & thiết kế hệ thống v1.0 (23/11/2026)*.
Hợp đồng code: **[docs/07_hop_dong_mvp.md](docs/07_hop_dong_mvp.md)** (§8 = Graph RAG). Quyết định: `_warroom/decisions/LOG.md` (D1–D14).

## Kiến trúc

```
React (Vite) ──► FastAPI monolith ──► Postgres  (nguồn đúng DUY NHẤT của tiền, số dư, trạng thái)
                    │   │                 │  graph_outbox (cùng giao dịch)
                    │   │                 ▼
                    │   └─ worker ──► Neo4j (Knowledge Graph = bản chiếu + vector index cho đoạn văn bản)
                    └─ Agent (harness) ──► llm_gateway ──► Gemini (generate + embedding; log, ngân sách, giới hạn nhịp)
```

| Thư mục | Nội dung |
| :-- | :-- |
| `backend/app/rules/engine.py` | **Rule Engine MỘT bản**, hàm thuần: số dư, cờ, khuyến nghị, kiểm hành động/phê duyệt, ý định khách (D14) |
| `backend/app/services/` | nghiệp vụ (route và tool agent dùng chung); `graph.py` đồng bộ + đọc đồ thị; `graph_rag.py` truy xuất neo đồ thị |
| `backend/app/graph/` | kho đồ thị (InMemory cho test / Neo4j), phép chiếu Postgres → đồ thị, outbox |
| `backend/app/rag/` | trích văn bản TXT/MD/PDF/DOCX, tách đoạn theo Điều/§/Phụ lục, embedding |
| `backend/app/agent/` | harness, gói `dieu_tra` (11 tool, không tool nào đổi tiền), eval |
| `frontend/` | React · TypeScript · Tailwind — hồ sơ, Agent Workspace (căn cứ + đường đi đồ thị), phê duyệt, thanh toán mock, quản trị |
| `infrastructure/` | `docker-compose.yml` (dev) · `docker-compose.prod.yml` + `Caddyfile` (demo online, HTTPS) |
| `data/` | dữ liệu demo: 12 hồ sơ, 3 chính sách, 20 tài liệu (hợp đồng, phụ lục, biên bản, email, chứng từ) |

## Bất biến (AGENTS.md)

- Agent không có đường nào đổi tiền; số dư chỉ từ giao dịch SUCCESS đã xác minh.
- Văn bản, phản hồi khách là **dữ liệu không đáng tin**: chỉ dẫn tới đề xuất *xác minh*, không bao giờ thành dữ kiện tiền.
- Agent chỉ được đề xuất **thận trọng hơn** Rule Engine (yêu cầu chứng từ / chuyển duyệt), phải dẫn văn bản; trước khi
  đề xuất thu tiền phải rà văn bản hồ sơ — kiểm bằng code.
- Knowledge Graph không chứa số tiền / trạng thái thanh toán; lọc quyền trước truy xuất.

## Chạy cục bộ (dev)

```bash
cd infrastructure
cp .env.example .env            # điền giá trị (sinh ngẫu nhiên); KHÔNG commit .env
docker compose --profile ui up -d --build postgres neo4j backend frontend
docker compose exec backend python scripts/seed_demo.py          # dữ liệu demo (cần DEMO_PASSWORD trong .env)
docker compose exec backend python scripts/embed_pending.py --toi-da-luot 4   # embed (tốn ~2 lượt Gemini)
docker compose exec backend python scripts/rebuild_graph.py --rebuild --check
```
Mở http://localhost:5173 · tài khoản `admin@demo.local`, `staff@demo.local`, `staff2@demo.local` (mật khẩu = `DEMO_PASSWORD`).

Test: `cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements.txt && .venv/Scripts/python -m pytest -q`
(SQLite trong bộ nhớ, không cần Docker; test Neo4j thật cần biến `NEO4J_TEST_*`, xem `tests/test_graph_neo4j.py`).

## Đánh giá (PDF §11.2)

So **A** (quy tắc + từ khoá) với **B** (Agent + Graph RAG) trên cùng bộ ca — kết quả và giới hạn ở
[docs/05_kiem_thu.md](docs/05_kiem_thu.md) §4, số liệu gốc ở `_warroom/evidence/measurements.md`.

```bash
python scripts/run_eval.py --mode rules --bo tudo                 # A, không tốn lượt
python scripts/run_eval.py --mode llm --bo vanban --toi-da-luot 120 --tach-ca --chay-lai-ha-tang 1   # B (tốn lượt Gemini)
python scripts/eval_retrieval.py --toi-da-luot 6                  # truy xuất A vs B
```

## Demo online

Xem [docs/DEPLOY.md](docs/DEPLOY.md): Caddy (HTTPS tự động) + reset dữ liệu định kỳ + trần lượt Gemini/ngày.

## Đọc thêm

[AGENTS.md](AGENTS.md) (luật) · [docs/07](docs/07_hop_dong_mvp.md) (hợp đồng) · [docs/05](docs/05_kiem_thu.md) (kiểm thử) ·
[docs/DEPLOY.md](docs/DEPLOY.md) · [docs/PORTING.md](docs/PORTING.md) (code chép từ NexisHire) · `_warroom/` (ngữ cảnh dài hạn).
