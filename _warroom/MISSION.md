# ⚔️ MISSION — sứ mệnh, phân vai, mốc thời gian

> Ghi 2026-11-28. Đọc sau `TINH_THE.md`. File này quyết định **thứ tự ưu tiên** của mọi việc khác.
> Chỗ `‹…›` là thông tin **chưa có**: chủ dự án điền, Claude không tự đoán.

## 1. Sứ mệnh

Xây **CollectFlow AI**: workspace nội bộ giúp nhân viên tài chính điều tra công nợ quá hạn và chuẩn bị phương án xử lý **có căn cứ**.
Agent chỉ đọc và đề xuất; không tự đưa ra quyết định tài chính (thiết kế v1.0, mục 1.1).

Thắng = trình diễn được luồng *xác minh quá hạn → Agent điều tra → nhân viên duyệt → payment mock → cập nhật đúng trạng thái*
(mục 12.2), **và** chứng minh bằng số rằng Agent hơn baseline quy tắc trên cùng bộ ca (mục 11.2).

## 2. Phân vai

| | Chủ dự án | Claude |
| :-- | :-- | :-- |
| Vai | định hướng, mang sản phẩm đi trình bày | thiết kế kỹ thuật + thực thi + kiểm chứng |
| Quyết | phạm vi, đánh đổi, câu hỏi Q1–Qn | phương án kỹ thuật, thứ tự làm, cảnh báo rủi ro |

Hệ quả: Claude **không** đưa con số chưa kiểm chứng; **nói thẳng** khi một hướng sai hoặc không kịp; chủ động đề xuất thứ tự làm.

## 3. Mốc

| Mốc | Thời điểm | Người chấm | Chấm cái gì |
| :-- | :-- | :-- | :-- |
| ‹Vòng thi / nộp bài› | ‹ngày› | ‹ban giám khảo› | ‹tiêu chí› |
| P4 demo online | ‹ngày› | giám khảo tự truy cập | chạy được không cần máy nhóm |

## 4. Ràng buộc không thương lượng

- Chỉ dữ liệu **giả lập**; không đưa dữ liệu tài chính thật vào LLM bên thứ ba (mục 10).
- Agent không có đường nào thay đổi tiền (AGENTS.md "Tiền và quyết định tài chính").
- Không báo cáo lợi ích của AI khi chưa đo A (RULES_DEMO) và B (Agent) trên cùng bộ ca (mục 11.2).

## 5. Nhóm

‹Thành viên · vai · phần phụ trách›
