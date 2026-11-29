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

## Đã thay thế

| # | Bị thay bởi | Vì sao |
| :-: | :-- | :-- |
| D1 | D1′ | monolith thay 3 service (S01) |
