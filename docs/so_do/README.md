# Sơ đồ GlauxFlow (cho khoá luận / slide)

## Bản minh hoạ (cho người không chuyên) — dùng TRƯỚC

Hai sơ đồ hình là chính, ít chữ (mỗi nhãn ≤ 4 từ, ~60–90 âm tiết cả sơ đồ, so với ~800–1000 ở bản kỹ thuật), chữ ≥ 18px,
tiêu đề 40px, nền trắng, tỉ lệ 16:9 để chiếu slide. Không có tên service, cổng hay giao thức.

| Tệp | viewBox | Nội dung |
| :-- | :-- | :-- |
| `minh_hoa_tong_the.svg` | 1600 × 900 | GlauxFlow hoạt động thế nào: 3 nhóm người, khối GlauxFlow, dữ liệu + AI Gemini, 5 bước |
| `minh_hoa_ai.svg` | 1600 × 900 | Trợ lý AI điều tra một hồ sơ: 5 bước + Người duyệt; dải "AI / Máy / Con người" |

Màu (dùng chung hai bản): **xanh dương** = người dùng, khách hàng · **hồng** = AI · **xanh ngọc** = GlauxFlow, máy kiểm,
thanh toán an toàn · **cam** = con người quyết định · xám = dữ liệu, kết nối.

Sinh lại (từ `src/`, chỉ cần Python chuẩn; script tự in lỗi tràn/chồng chữ):

```bash
python minh_hoa_1.py ../minh_hoa_tong_the.svg
python minh_hoa_2.py ../minh_hoa_ai.svg
```

`src/hinh.py` chứa các biểu tượng vẽ bằng hình cơ bản (người, máy tính, điện thoại, cú, khiên, ổ khoá, sổ, hoá đơn, tài
liệu, đám mây, kính lúp, mạng nút). Phông `Be Vietnam Pro, Segoe UI, Arial, sans-serif`; bộ kiểm ước lượng chữ rộng hơn
12 % (`WSCALE_MH`) để vẫn an toàn khi máy có Be Vietnam Pro.

---

## Phụ lục — bản kỹ thuật

Hai sơ đồ SVG viết tay, không cần phông hay thư viện ngoài (phông hệ thống `Segoe UI, Arial, sans-serif`), nền sáng, tỉ lệ
hợp slide 16:9. Nội dung bám **code đang chạy** (03/12/2026). Chỗ nào tài liệu cũ nói khác thì sơ đồ theo code (xem cuối trang).
Sinh lại: `python so_do_1.py ../he_thong_tong_the.svg`, `python so_do_2.py ../ai_rag.svg` (trong `src/`).

| Tệp | viewBox | Nội dung |
| :-- | :-- | :-- |
| `he_thong_tong_the.svg` | 1600 × 900 | Kiến trúc tổng thể: người dùng, khách hàng, biên, 11 service, dữ liệu, triển khai |
| `ai_rag.svg` | 1600 × 1000 | Một lượt điều tra: Intake, vòng agent, Graph RAG, đề xuất và duyệt, thư giải trình |

### Sơ đồ 1 — Kiến trúc tổng thể

- **Người dùng nội bộ** (Nhân viên tài chính, Kế toán trưởng, Quản trị hệ thống) dùng trình duyệt và đăng nhập JWT.
  **Khách hàng** không có tài khoản, chỉ vào trang `/verify`: tầng 1 tra mã yêu cầu thanh toán, tầng 2 nhập mã + OTP để
  xem chi tiết và thư đã duyệt.
- **Biên:** Caddy (HTTPS, `glauxflow.click`) là cổng duy nhất mở ra ngoài. Sau đó là frontend (React SPA, nginx), rồi
  api-gateway (Caddy nội bộ :8080). api-gateway chỉ định tuyến và chặn `/api/internal/*` (trả 404). Route công khai chỉ gồm
  đăng nhập và `/api/public/{verify, pay, case-detail}`.
- **11 service** (FastAPI). Mỗi service có một database và một user Postgres riêng. Các mũi tên đánh số ①–⑩ là lời gọi
  đồng bộ chính, có bảng giải thích ngay trên sơ đồ.
- **Sự kiện:** outbox ghi cùng giao dịch → Redis Streams → inbox chống lặp. Bên nhận theo code: kg-rag, ledger, case,
  audit-report.
- **Dữ liệu:** PostgreSQL 16 (nguồn đúng), Neo4j 5.26 (bản chiếu đồ thị + vector index, chỉ kg-rag dùng), Redis 7.
  Gemini API chỉ được gọi từ llm-gateway.
- **Khối B1:** agent không có đường nào ghi tiền.
- **Góc triển khai:** GitHub Actions CI (không bí mật, 0 lượt Gemini). Release đẩy 12 image lên GHCR. VPS kéo image rồi
  chạy bằng Docker Compose; bí mật chỉ nằm trên VPS.

### Sơ đồ 2 — Luồng AI Agent + Graph RAG

1. **Intake cô lập.** Phản hồi thô của khách (không đáng tin) đi qua **một** lượt LLM **không tool** (chế độ Quy tắc dùng
   regex) để ra JSON ý định. Code kiểm JSON bằng Pydantic, kiểm `quote` có nguyên văn trong phản hồi, rồi case-service ghi
   ý định. Agent chỉ thấy JSON này.
2. **Vòng agent.** Gemini (qua llm-gateway) chỉ đề xuất lời gọi tool. **Harness** kiểm bằng code: tham số, trần số lần, chống
   gọi lặp, hạn 80 s, tool đọc chạy song song, tool ghi chạy tuần tự như rào chắn, chốt số liệu, chốt trích dẫn, câu thoái
   hoá thì cho viết lại. Có 9 tool đọc: `check_rules` đi qua case-service tới **Rule Engine** của ledger; `retrieve_policy`
   và `search_case_documents` dùng **Graph RAG**. Có 2 tool ghi đề xuất, và code chặn trước khi tạo đề xuất.
3. **Graph RAG.**
   - *Nạp:* sự kiện → tách đoạn → embedding (`gemini-embedding-001`, 768 chiều, qua llm-gateway) → Neo4j.
   - *Truy xuất:* kiểm phạm vi qua case-service → tìm vector → lọc bằng code (active, loại nguồn, hiệu lực tại `as_of`,
     owner) → neo đồ thị bằng BFS có hướng từ `DebtCase`.
   - *Điểm:* cosine + thưởng theo số bước + thưởng khi câu hỏi nhắc mã có trong đoạn.
4. **Đề xuất → con người duyệt → phát hành.** Rule Engine được gọi lại lúc tạo, lúc gửi, lúc duyệt và lúc phát hành. Người
   duyệt dùng hạn mức lấy tươi từ identity. Nhân viên tự bấm phát hành. Tiền chỉ vào sổ khi IPN báo SUCCESS, qua sự kiện
   `settled`.
5. **Thư giải trình.** Code điền mẫu → LLM diễn đạt lại (một lượt, chỉ nhận bản mẫu) → code đối chiếu số tiền, ngày, mã (lệch
   thì dùng bản mẫu) → nhân viên duyệt → khách xem ở `/verify` tầng 2.

### Chú giải ký hiệu (hai sơ đồ kỹ thuật)

| Ký hiệu | Ý nghĩa |
| :-- | :-- |
| Ô xanh dương | Người dùng nội bộ / khách hàng |
| Ô xám | Biên, cổng vào (Caddy, frontend, api-gateway), CI/CD |
| Ô xanh lá | Service nghiệp vụ |
| Ô hồng | Thành phần AI: LLM, agent, kg-rag, llm-gateway, Gemini |
| Ô tím | Dữ liệu, broker, đồ thị (Postgres, Redis, Neo4j) |
| Ô xanh ngọc | Code kiểm tất định: Rule Engine, harness, chốt số, kiểm thư |
| Ô cam | Con người quyết định (duyệt, phát hành, duyệt thư) |
| Ô đỏ nhạt | Bất biến an toàn tiền (B1) / dữ liệu không đáng tin |
| Viền nét đứt | Hệ thống bên ngoài, ghi chú, hoặc khung vùng (vùng AI / vùng con người) |
| Mũi tên liền xám đậm | Gọi đồng bộ HTTP: JWT người dùng (chuyển tiếp) hoặc token dịch vụ theo scope |
| Mũi tên nét đứt tím | Sự kiện bất đồng bộ qua Redis Streams (outbox → stream → inbox) |
| Mũi tên liền tím / hồng | Truy cập kho dữ liệu (SQL, Bolt) / gọi ra Gemini |
| Số trong vòng tròn | Lời gọi đồng bộ chính, giải thích ở bảng trong sơ đồ 1 |

### Điểm sơ đồ theo code thay vì tài liệu

| Chủ đề | Tài liệu cũ nói | Code đang chạy (sơ đồ theo) |
| :-- | :-- | :-- |
| Đồng bộ đồ thị | docs/07 §8.3: `graph_outbox` + `before_flush`, worker 2 s trong backend | Sự kiện `graph.upsert` / `chunk.source_*` qua Redis Streams → consumer kg-rag (`consumer.py`) |
| Neo đồ thị | docs/07 §8.6: đường ngắn nhất ≤ 4 bước | BFS có hướng theo `ANCHOR_STEPS`, ≤ 6 bước; thưởng +0,10 / +0,06 / +0,03; nhắc mã +0,10; cosine ≥ 0,55 |
| `search_case_documents` | docs/07 §8.7: kinds = document + response | Chỉ `document`, loại phản hồi khách (P3: lời khách chỉ qua Intake) |
| Số tool | docs/07 §8.7: 10 tool | 11 (9 đọc + 2 ghi; `inspect_receipts` mới, `record_response_intent` đã bỏ) |
| Phát hành payment request | docs/08 §6.1 bước 4: tự động theo sự kiện `approval.decided` | Nhân viên bấm phát hành; payment gọi Rule Engine `check-approval` (không phải `check-action`) |
| Trang khách | README: `/xac-minh/<mã>` | `/verify` (đường cũ tự chuyển hướng) |
| Sự kiện approval → payment | docs/08 §5.2: payment nhận `approval.decided` | payment không có consumer; bên nhận là kg-rag, ledger, case, audit-report |
| Deploy | — | Không có workflow deploy; VPS kéo image từ GHCR, bí mật chỉ trên VPS |
