# 📌 DECISION LOG — quyết định đã chốt

> Mỗi quyết định một mã `D<n>`, **không sửa nội dung cũ**. Đổi ý ⇒ thêm dòng `D<n>′` trỏ về dòng cũ và ghi *thông tin mới nào*
> làm đổi quyết định. Câu hỏi **chưa** chốt nằm ở `docs/06_ke_hoach_va_quyet_dinh.md` (Q1–Qn); chốt xong thì thêm dòng ở đây
> (cột Lý do nhắc mã Q nguồn) và đánh dấu ☑ ở docs/06.
>
> Cột `LV`: `AI` · `HT` hạ tầng/vận hành · `NV` nghiệp vụ/sản phẩm · `TL` tài liệu/quy trình. Một file chung, không tách theo lĩnh vực.

## Đang hiệu lực

| # | LV | Quyết định | Ngày · Phiên | Lý do | Phương án bị bác |
| :-: | :-: | :-- | :-- | :-- | :-- |
| **D1** | HT | Kiến trúc **rút gọn kiểu NexisHire**: core-service (Node), agent-service (Python), kg-rag-service (Python), frontend; DB riêng mỗi service | 11-28 · S00 | chủ dự án chọn; giữ các luật đã kiểm chứng ở NexisHire mà không gánh 13 service | microservice đầy đủ như NexisHire (nặng, khó kịp); monolith FastAPI theo PDF |
| **D2** | TL | Dự án ở **thư mục riêng** `D:\Download\Năm 4\CollectFlow-AI`, repo git riêng | 11-28 · S00 | chủ dự án chọn; không lẫn commit, warroom, luật của KLTN | thư mục con trong repo KLTN |
| **D3** | TL | Lần dựng đầu **chỉ cây thư mục + tài liệu**, chưa code chạy | 11-28 · S00 | chủ dự án chọn | khung chạy tối thiểu; khung + luồng mẫu CF-1001 |
| **D4** | AI | **Chép** harness agent + eval + llm_gateway + `packages/shared` từ NexisHire (commit `a910279`), gỡ phụ thuộc ở P2 | 11-28 · S00 | chủ dự án chọn; harness đã có chốt trích dẫn, chốt số, đề xuất chờ duyệt, eval | viết mới từ đầu |
| **D1′** | HT | **Thay D1: kiến trúc MONOLITH** — một backend FastAPI (Python) + frontend React + Postgres; bỏ core-service Node, kg-rag-service, `packages/shared` Node, Kafka, BFF, Neo4j/Qdrant ở MVP | 11-29 · S01 | chủ dự án chốt "monolithic, ưu tiên tận dụng code đã xây"; code tái dùng giá trị nhất (harness, eval, llm_gateway) là Python, MVP trong PDF cũng FastAPI | 3 service kiểu NexisHire (D1) |
| **D5** | NV | Rule Engine MỘT bản, module thuần `app/rules/engine.py`; gọi lại lúc duyệt + phát hành (Q2) | 11-29 · S01 | chủ dự án đồng ý đề xuất | |
| **D6** | AI | LLM = **Gemini** (Q6); có chế độ `rules` (RULES_DEMO) không LLM làm baseline A | 11-29 · S01 | harness đã chạy với Gemini | Claude, Ollama |
| **D7** | NV | Doanh nghiệp mẫu = **dịch vụ số B2B theo hợp đồng** "NovaCloud Việt (giả lập)" (Q10); 12 ca demo CF-1001…1012 ứng TC-01…12 | 11-29 · S01 | | trung tâm đào tạo |
| **D8** | NV | Q5 số dư từ DB của monolith · Q8 không gửi thông báo ra ngoài · Q9 hạn mức theo user, demo 5.000.000 · Q11 MoMo Mock · Q12 không chép KG NexisHire (KG-lite từ quan hệ SQL) | 11-29 · S01 | chủ dự án đồng ý đề xuất; Q1/Q3/Q4 hết ý nghĩa với monolith | |
| **D9** | TL | Phạm vi đợt này **P1 + P2**; KG/RAG tối thiểu (tra chính sách bằng từ khoá, KG-lite); hợp đồng code = `docs/07_hop_dong_mvp.md` | 11-29 · S01 | | P1 → P3 đủ |
| **D10** | HT | Test chạy trên SQLite in-memory (không đụng DB dev); dev/demo dùng Postgres qua Docker | 11-29 · S01 | nhanh, cách ly; bài học NexisHire "test trên DB dev làm bẩn dữ liệu" | test trên DB dev |
| **D11** | AI | **Hướng lõi = AI Agent + Graph RAG.** KG lưu ở **Neo4j** (thêm 1 container), là *bản chiếu* từ Postgres — Postgres vẫn là nguồn đúng duy nhất của tiền/số dư; ghi đồ thị bằng UNWIND + MERGE idempotent. **Embedding = Gemini** (đi qua `llm_gateway`, có log). Viết mới trong monolith, chép `longmem/{embedder,vector,chunking}.py` của NexisHire (giữ luật "truy vấn bắt buộc có owner, rỗng ⇒ ValueError", đổi owner → customer/tenant), học mẫu `graph_writer.py`; KHÔNG chép mật khẩu cài cứng của KG service. Thay một phần D1′ (bỏ Neo4j), Q12 trong D8 (KG-lite) và "KG/RAG tối thiểu" trong D9. Kho vector: **Q13 còn mở** | 11-29 · S02 | chủ dự án chốt "hướng thiết kế là AI agent kết hợp graph RAG; dùng neo4j, dùng gemini embedding"; lõi KG NexisHire mang lược đồ tuyển dụng, không có API dùng chung | Postgres + pgvector làm KG (đề xuất trong ghi chú chủ dự án dán, bị bác bởi lời chốt trực tiếp); gắn lõi KG NexisHire |
| **D12** | AI | **Kho vector = vector index có sẵn của Neo4j** (Q13): đồ thị + vector một kho, truy xuất neo đồ thị bằng một câu Cypher; `vector.py` NexisHire chỉ giữ luật owner bắt buộc + kiểm số chiều | 11-29 · S02 | chủ dự án chốt | Qdrant (thêm container, đồng bộ 2 kho); pgvector |
| **D13** | AI | Duyệt thiết kế Graph RAG `docs/07` §8: (1) đồ thị không mang tiền/trạng thái thanh toán; (2) văn bản không thành dữ kiện Rule Engine, chỉ dẫn tới đề xuất xác minh; (3) worker đồng bộ = luồng nền trong backend; (4) thứ tự Đợt 2–6 theo §8.9 | 11-29 · S02 | chủ dự án "đồng ý cả 4" | đồ thị mang số tiền; worker container riêng |
| **D15** | HT | **Chuyển sang microservices, phương án C** (tách theo ngữ cảnh nghiệp vụ phủ 12 UC, mỗi service một DB, HTTP + sự kiện qua broker). Thiết kế `docs/08_kien_truc_microservices.md` ĐÃ DUYỆT cả Q15a–g (12 service, Redis Streams, Python/FastAPI, monorepo `services/`, một cụm Postgres nhiều DB, tag `monolith-final`, đợt M0–M6); chủ dự án yêu cầu code xong các đợt trước, đo chung sau cùng. Monolith (D1′) vẫn là hệ thống chạy thật tới khi chuyển đổi xong | 12-01 · S02 | chủ dự án "chọn c, viết thiết kế trước"; Claude đã khuyên (A) modular monolith hoặc (B) 3 service vì rủi ro luồng tiền nhiều service, chi phí 15–25 ngày, đo lại eval | (A) giữ monolith + kế hoạch tách; (B) 3 service rút gọn |
| **D14** | NV | **T1/UC08 — phương án A:** Rule Engine nhận TẬP Ý ĐỊNH khách (đã trả, khiếu nại dịch vụ, xin gia hạn, xin chia đợt, …) rút từ phản hồi tự do; agent ghi bằng tool có kiểm soát `record_response_intent` (bắt buộc trích nguyên văn, code kiểm có trong phản hồi); staff sửa được. Dữ liệu đã xác minh đứng trên lời khách; ý định chỉ đẩy về hướng thận trọng, không bao giờ dẫn tới thu/đổi tiền. Baseline A rút ý định bằng từ khoá trên cùng văn bản | 11-29 · S02 | chủ dự án chọn A | B: giữ Rule Engine, ý định chỉ hiển thị; C: staff xác nhận ý định trước khi Rule Engine dùng |

## Đã thay thế

| # | Bị thay bởi | Vì sao |
| :-: | :-- | :-- |
| D1 | D1′ | monolith thay 3 service (S01) |
| D1′ (một phần), D8-Q12, D9 (KG/RAG tối thiểu) | D11 | chủ dự án chốt Graph RAG là lõi, Neo4j + Gemini embedding (S02); monolith giữ nguyên |
