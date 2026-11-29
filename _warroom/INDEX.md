# 🔎 INDEX — tra cứu nhanh

> Cập nhật: 2026-11-28 (sau S00) · tình thế hiện tại: [TINH_THE.md](TINH_THE.md).
> Mỗi phiên có kết quả thì cập nhật cả 5 bảng.

## 1. Tra theo CHỦ ĐỀ

| Chủ đề | Kết luận một dòng | Phiên | Chi tiết |
| :-- | :-- | :-: | :-- |
| Kiến trúc tổng thể | Rút gọn kiểu NexisHire: core (Node) · agent (Python) · kg-rag (Python) · frontend; không Kafka/BFF (đề xuất Q1, Q3) | S00 | [docs/00](../docs/00_tong_quan.md), [D1](decisions/LOG.md) |
| Rule Engine ở đâu | Đề xuất: một bản ở core-service, chạy lại lúc duyệt/phát hành (Q2, chưa chốt) | S00 | [docs/06](../docs/06_ke_hoach_va_quyet_dinh.md) |
| Code tái dùng từ NexisHire | harness + eval + llm_gateway + packages/shared, chép nguyên văn, chưa chạy | S00 | [docs/PORTING.md](../docs/PORTING.md) |

## 2. Việc ĐANG TREO (đọc đầu mỗi phiên)

| # | Việc | Ai | Trạng thái |
| :-: | :-- | :-- | :-- |
| T1 | Chốt Q1–Q12 | chủ dự án / nhóm | ☐ |
| T2 | `schema.prisma` + máy trạng thái (P0) | Claude, sau T1 | ☐ |
| T3 | Gỡ phụ thuộc NexisHire trong harness (P2) | Claude, sau Q6 | ☐ |
| T4 | Commit lần đầu + tạo remote | chủ dự án | ☐ |
| T5 | Bổ sung dữ liệu demo cho TC-04, 07, 08, 11, 12 | ‹ai› | ☐ |

## 3. BUG đã phát hiện

| # | Mô tả | Mức | Phát hiện | Trạng thái |
| :-: | :-- | :-: | :-- | :-- |
| — | (chưa có) | | | |

## 4. SỐ ĐO

| Mã | Đo gì | Kết quả | Chi tiết |
| :-- | :-- | :-- | :-- |
| — | (chưa có) | | [measurements.md](evidence/measurements.md) |

## 5. QUYẾT ĐỊNH

Đã chốt: [decisions/LOG.md](decisions/LOG.md) (D1–D4). Chờ quyết: [docs/06](../docs/06_ke_hoach_va_quyet_dinh.md) (Q1–Q12).
