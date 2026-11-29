# 🔎 INDEX — tra cứu nhanh

> Cập nhật: 2026-11-29 (sau S01) · tình thế hiện tại: [TINH_THE.md](TINH_THE.md).
> Mỗi phiên có kết quả thì cập nhật cả 5 bảng.

## 1. Tra theo CHỦ ĐỀ

| Chủ đề | Kết luận một dòng | Phiên | Chi tiết |
| :-- | :-- | :-: | :-- |
| Kiến trúc tổng thể | MONOLITH FastAPI + React + Postgres (D1′ thay D1) | S01 | [docs/00](../docs/00_tong_quan.md), [D1′](decisions/LOG.md) |
| Rule Engine ở đâu | Một bản `backend/app/rules/engine.py`, chạy lại ở tạo/gửi/duyệt/phát hành (D5, M1) | S01 | [docs/07 §2](../docs/07_hop_dong_mvp.md) |
| Graph RAG | Neo4j là bản chiếu từ Postgres; đồ thị không mang tiền; văn bản chỉ dẫn tới đề xuất xác minh; lọc quyền trước truy xuất | S02 | [docs/07 §8](../docs/07_hop_dong_mvp.md) |
| Code tái dùng từ NexisHire | harness + eval + llm_gateway đã gỡ phụ thuộc, chạy được (H03) | S01 | [docs/PORTING.md](../docs/PORTING.md) |
| MVP P1+P2 | monolith FastAPI + React; 76 test; rules 18/18; Gemini 18/18; Postgres end-to-end đạt | S01 | [M1–M5](evidence/measurements.md), [docs/07](../docs/07_hop_dong_mvp.md) |

## 2. Việc ĐANG TREO (đọc đầu mỗi phiên)

| # | Việc | Ai | Trạng thái |
| :-: | :-- | :-- | :-- |
| T1 | Bộ ca phản hồi tự do để chứng minh AI > luật | Claude, cần duyệt lượt Gemini | 🟡 M8: code + A = 4/10; chờ đo B |
| T2 | `create_case_proposal` bỏ amount khi không thu tiền; giãn nhịp Gemini ≤ 15/phút | Claude | ☑ M6 |
| T3 | Rà UI bằng trình duyệt; demo online (P4) | Claude + chủ dự án | 🟡 M14 UI xong, M15 cụm prod thử cục bộ đạt; chờ máy chủ/tên miền + rà trình duyệt |
| T4 | **Lõi** Graph RAG: Neo4j + vector index + Gemini embedding (D11, D12); thiết kế `docs/07` §8 chờ duyệt | Claude | ☐ |
| T5 | Push lên GitHub | chủ dự án | ☐ |

## 3. BUG đã phát hiện

| # | Mô tả | Mức | Phát hiện | Trạng thái |
| :-: | :-- | :-: | :-- | :-- |
| — | (chưa có) | | | |

## 4. SỐ ĐO

| Mã | Đo gì | Kết quả | Chi tiết |
| :-- | :-- | :-- | :-- |
| M1–M5 | backend, frontend, agent, Postgres, eval Gemini | xem từng mục | [measurements.md](evidence/measurements.md) |
| M15 | P4 chuẩn bị demo online (thử cục bộ) | HTTPS + đủ đường chạy; 3 lỗi sửa; chưa lên máy chủ thật | [measurements.md](evidence/measurements.md) |
| M14 | Đợt 6 UI Graph RAG | build 0 lỗi; 152 test; chưa rà trình duyệt | [measurements.md](evidence/measurements.md) |
| M12 | Đợt 5 code + baseline A vanban | 150 test; A vanban 4/8, thu sai 4/8; B chờ duyệt | [measurements.md](evidence/measurements.md) |
| M11 | Đợt 4 truy xuất A vs B | A hit@1 14/20 · B hit@1 20/20 (4 lượt) | [measurements.md](evidence/measurements.md) |
| M10 | Đợt 3 tầng đồ thị Neo4j | 136 test + 2 tích hợp; demo 210 nút/343 cạnh khớp Postgres | [measurements.md](evidence/measurements.md) |
| M8 | Đợt 2b ý định khách, baseline A | 123/123 test; bộ tự do A = 4/10, thu sai 4/10 | [measurements.md](evidence/measurements.md) |
| M7 | Đợt 2a Graph RAG phía Postgres | 103/103 test, 20 tài liệu/117 đoạn, embed Gemini đạt (14 lượt) | [measurements.md](evidence/measurements.md) |
| M6 | Đợt 0 / T2: bỏ amount sai nghĩa + giãn nhịp Gemini | 82/82 test, rules 18/18, Gemini E04 đạt (5 lượt) | [measurements.md](evidence/measurements.md) |

## 5. QUYẾT ĐỊNH

Đã chốt: [decisions/LOG.md](decisions/LOG.md) (D1–D4, D1′, D5–D14). Q1–Q13 đã chốt hết.
