# 🔎 INDEX — tra cứu nhanh

> Cập nhật: 2026-11-29 (sau S01) · tình thế hiện tại: [TINH_THE.md](TINH_THE.md).
> Mỗi phiên có kết quả thì cập nhật cả 5 bảng.

## 1. Tra theo CHỦ ĐỀ

| Chủ đề | Kết luận một dòng | Phiên | Chi tiết |
| :-- | :-- | :-: | :-- |
| Kiến trúc tổng thể | MONOLITH FastAPI + React + Postgres (D1′ thay D1) | S01 | [docs/00](../docs/00_tong_quan.md), [D1′](decisions/LOG.md) |
| Rule Engine ở đâu | Một bản `backend/app/rules/engine.py`, chạy lại ở tạo/gửi/duyệt/phát hành (D5, M1) | S01 | [docs/07 §2](../docs/07_hop_dong_mvp.md) |
| Code tái dùng từ NexisHire | harness + eval + llm_gateway đã gỡ phụ thuộc, chạy được (H03) | S01 | [docs/PORTING.md](../docs/PORTING.md) |
| MVP P1+P2 | monolith FastAPI + React; 76 test; rules 18/18; Gemini 18/18; Postgres end-to-end đạt | S01 | [M1–M5](evidence/measurements.md), [docs/07](../docs/07_hop_dong_mvp.md) |

## 2. Việc ĐANG TREO (đọc đầu mỗi phiên)

| # | Việc | Ai | Trạng thái |
| :-: | :-- | :-- | :-- |
| T1 | Bộ ca phản hồi tự do để chứng minh AI > luật | Claude, cần duyệt lượt Gemini | ☐ |
| T2 | `create_case_proposal` bỏ amount khi không thu tiền; giãn nhịp Gemini ≤ 15/phút | Claude | ☐ |
| T3 | Rà UI bằng trình duyệt; demo online (P4) | Claude + chủ dự án | ☐ |
| T4 | P3 KG/RAG thật (Neo4j/embedding) | — | ☐ |
| T5 | Push lên GitHub | chủ dự án | ☐ |

## 3. BUG đã phát hiện

| # | Mô tả | Mức | Phát hiện | Trạng thái |
| :-: | :-- | :-: | :-- | :-- |
| — | (chưa có) | | | |

## 4. SỐ ĐO

| Mã | Đo gì | Kết quả | Chi tiết |
| :-- | :-- | :-- | :-- |
| M1–M5 | backend, frontend, agent, Postgres, eval Gemini | xem từng mục | [measurements.md](evidence/measurements.md) |

## 5. QUYẾT ĐỊNH

Đã chốt: [decisions/LOG.md](decisions/LOG.md) (D1–D4, D1′, D5–D10). Q1–Q12 đã chốt hết.
