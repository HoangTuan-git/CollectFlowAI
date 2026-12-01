# 06 — Kế hoạch và các quyết định còn mở

> **29/11/2026: đã chốt hết Q1–Q12** ⇒ xem D1′, D5–D10 trong `_warroom/decisions/LOG.md`. Kiến trúc đổi sang MONOLITH; bảng dưới giữ làm lịch sử.

## 1. Quyết định CẦN CHỐT trước P1

Cột "Đề xuất" là phương án mặc định khi dựng khung. **Chưa ai duyệt.** Chốt xong thì ghi ngày + người chốt.

| # | Câu hỏi | Đề xuất | Lý do | Chốt |
| :-- | :-- | :-- | :-- | :-- |
| Q1 | Có dùng Kafka không? | Không. Dùng outbox + worker đẩy HTTP sang kg-rag | chỉ có một luồng bất đồng bộ (core → kg-rag); Kafka nặng cho MVP | ☐ |
| Q2 | Rule Engine đặt ở đâu? | core-service, **một bản**; agent gọi qua REST | core giữ dữ liệu tiền; tránh hai bản luật lệch nhau | ☐ |
| Q3 | Có BFF/gateway không? | Không ở MVP: dev dùng proxy của Vite; demo online dùng reverse proxy (nginx/Caddy) | 3 service; BFF thêm một chỗ phải giữ đồng bộ route | ☐ |
| Q4 | Ngôn ngữ core-service | Node (Express + Prisma), giống NexisHire | tái dùng `packages/shared` (outbox, lỗi, JWT) | ☐ |
| Q5 | Nguồn đúng cuối cùng của số dư (mục 12.1) | MVP: `core_db` (hóa đơn + payment đã xác minh); payment adapter chỉ xác nhận trạng thái | chưa có ERP | ☐ |
| Q6 | LLM provider cho bản thi | chưa đề xuất: cần chủ dự án chọn (Gemini / Claude / OpenAI-compat / Ollama) | ảnh hưởng chi phí và việc gỡ `llm.py` | ☐ |
| Q7 | Embedding cho RAG | chưa đề xuất (theo Q6) | | ☐ |
| Q8 | Agent có gửi thông báo ra ngoài sau duyệt? (mục 12.1) | Không ở MVP, chỉ tạo bản nháp | mục 2.3 | ☐ |
| Q9 | Hạn mức duyệt chính thức (mục 12.1) | cấu hình theo user (`approval_limit`); demo 5.000.000đ | prototype ghi rõ 5 triệu chỉ là minh hoạ | ☐ |
| Q10 | Loại doanh nghiệp mẫu (mục 12.1) | chưa đề xuất | quyết định nội dung dữ liệu demo và chính sách | ☐ |
| Q11 | MoMo Sandbox? (mục 12.1) | Mock xuyên suốt nếu chưa có tài khoản hợp lệ | chất lượng demo | ☐ |
| Q12 | Có tái dùng lõi KG của NexisHire không? (mục 12.1) | Không chép mapper/ESCO; chỉ học mẫu `vector_shaper`/đối soát | miền dữ liệu khác hẳn | ☐ |
| Q13 | Kho vector cho Graph RAG (sau D11: Neo4j + Gemini embedding) | Vector index có sẵn của Neo4j (một kho cho cả đồ thị lẫn vector; truy xuất neo đồ thị bằng một câu Cypher) | Qdrant thêm container + phải đồng bộ 2 kho; pgvector tách vector khỏi đồ thị | ☑ 29/11 chủ dự án ⇒ D12 |
| Q15a–g | Chi tiết chuyển microservices (D15): danh sách service, broker, ngôn ngữ, kho mã, CSDL, tag lùi, thứ tự đợt | Xem `docs/08_kien_truc_microservices.md` §11 | — | ☑ 01/12 chủ dự án duyệt cả 7 theo đề xuất ⇒ D15 |

> **29/11 (S02):** Q7 ☑ Gemini embedding · Q12 ☑ không gắn lõi KG NexisHire, viết mới trong monolith, chép `longmem` + mẫu MERGE ⇒ **D11**. P3 dưới đây giờ là lõi (Neo4j trong monolith, không còn kg-rag-service).

## 2. Giai đoạn (mục 12)

| GĐ | Việc | Xong khi |
| :-- | :-- | :-- |
| P0 Chốt phân tích | chốt Q1–Q12; chốt `schema.prisma` + máy trạng thái + bảng quyền | nhóm duyệt state model và phân quyền |
| P1 Lõi nghiệp vụ | core-service: auth 2 vai trò, nhập CSV, cases, Rule Engine, proposals/approvals, payment mock, audit; test TC-01…10 (phần code) | 8 ca nghiệp vụ chạy lặp được |
| P2 AI thật | agent-service: gỡ phụ thuộc harness (PORTING), gói `dieu_tra`, cổng LLM, eval + baseline RULES_DEMO | có bảng so A/B trên cùng bộ ca |
| P3 KG/RAG | kg-rag-service: index qua outbox, `retrieve_policy` có hiệu lực + trích dẫn, đồ thị hồ sơ, đối soát | không còn tra cứu từ khoá cho tính năng lõi |
| P4 Demo online | Docker, HTTPS, tài khoản thử, reset dữ liệu | giám khảo truy cập không cần máy nhóm |

Ưu tiên của mục 12.2: làm chắc luồng *xác minh quá hạn → Agent điều tra → nhân viên duyệt → payment mock → cập nhật đúng trạng thái*
trước mọi mở rộng.
