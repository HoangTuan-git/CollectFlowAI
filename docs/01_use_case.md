# 01 — Use Case → service, màn hình, tiêu chí chấp nhận

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


> **K15 (03/12) — 3 vai trò:** `finance_staff` (Nhân viên tài chính), `manager` (Kế toán trưởng / Giám đốc — nghiệp vụ cấp
> cao, duyệt chuyển cấp, duyệt chính sách/tài liệu, phân công), `admin` (Quản trị HỆ THỐNG — người dùng, cấu hình, tích hợp
> dữ liệu; KHÔNG có quyền nghiệp vụ tài chính). "Admin" ở UC02/UC03 dưới đây = admin hoặc manager (duyệt: chỉ manager);
> "Staff" ở UC05–UC15 = finance_staff hoặc manager. Ma trận đầy đủ: `docs/07_hop_dong_mvp.md` §11.

Nguồn: thiết kế v1.0 mục 3, Phụ lục A. Cột "Kiểm bằng" cho biết tiêu chí chấp nhận được giữ bằng gì;
"code" nghĩa là phải có test tự động, không chỉ dựa vào prompt.

| UC | Tên | Vai trò | MVP | Service | Màn hình | Tiêu chí chấp nhận | Kiểm bằng |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| UC01 | Tài khoản & phân quyền | Admin | Có | core | 09 Cài đặt | Staff không gọi được API quản trị; lần bị từ chối được ghi log | code (test 403 + audit) |
| UC02 | Dữ liệu doanh nghiệp | Admin, Kế toán trưởng | Rút gọn | core | 07 Nguồn dữ liệu | Dòng sai báo rõ; không ghi đè giao dịch đã xác minh | code |
| UC03 | Chính sách & điều khoản | Admin soạn / Kế toán trưởng duyệt | Có | core (siêu dữ liệu) + kg-rag (chỉ mục) | 06 Chính sách | Agent trích đúng phiên bản có hiệu lực; bản hết hiệu lực không được ưu tiên | code + eval |
| UC04 | Cấu hình & tích hợp | Admin | Rút gọn | core + agent | 09 Cài đặt | Bí mật không hiện trên UI/log; đổi cấu hình không tắt được quy tắc an toàn | code |
| UC05 | Theo dõi & tra cứu công nợ | Staff | Có | core | 01, 02 | Số dư = nghĩa vụ − SUCCESS hợp lệ − điều chỉnh đã duyệt | code |
| UC06 | Hồ sơ quá hạn | Staff | Có | core | 02 | Một hóa đơn không sinh hồ sơ trùng không kiểm soát | code (ràng buộc DB) |
| UC07 | Agent điều tra | Staff | Trọng tâm | agent | 03 Agent Workspace | Có trace tool + căn cứ; thiếu dữ liệu ⇒ "chưa đủ bằng chứng" | eval |
| UC08 | Phân tích phản hồi | Staff | Trọng tâm | agent | 03 | Phản hồi tự khai **không** đổi thanh toán thành SUCCESS | code (agent không có tool ghi thanh toán) + eval |
| UC09 | Lập phương án | Staff | Trọng tâm | agent → core | 03 | Mọi phương án qua guardrail trạng thái/hạn mức/bằng chứng | code (Rule Engine) |
| UC10 | Phê duyệt & payment request | Staff/Kế toán trưởng (admin: ✗) | Có (Mock) | core | 04 Phê duyệt | Không phát hành cho khoản đã trả đủ / đang chờ xác minh / trùng | code |
| UC11 | Xác minh thanh toán | Staff | Có (Mock) | core | 05 Thanh toán thử | FAILED/PENDING không ghi là đã thu; callback lặp không cộng lần hai | code |
| UC12 | Thống kê, báo cáo, lịch sử | Cả hai | Rút gọn | core | 01, 08 Nhật ký | Staff chỉ xem phạm vi được giao | code |
| UC13 | Xác minh yêu cầu thanh toán (T1) | **Khách hàng (không tài khoản)** | Có — *đang hiện thực 02/12* | payment (+ api-gateway, audit-report) | 10 Xác minh công khai | Mã hợp lệ ⇒ trạng thái, số tiền, số hoá đơn, tên doanh nghiệp, người duyệt che bớt; mã sai ⇒ cảnh báo giả mạo; đã thanh toán / hết hạn / thất bại ⇒ cảnh báo tương ứng; không lộ thông tin khách; tra quá nhiều lần theo IP ⇒ 429; mọi lần tra có audit | code (TC-13) |
| UC14 | Thư giải trình số dư (T2) | Staff | Có — *đang hiện thực 02/12* | agent (dữ liệu từ ledger qua case) | 03 Agent Workspace | Thư ghép bằng code (0 lượt LLM), chỉ nêu khoản SUCCESS đã xác minh là đã nhận; khoản khách báo / PENDING nêu riêng, không trừ; hệ thống không tự gửi | code (TC-14) |
| UC15 | Kiểm tra ảnh biên lai (T3) | Staff | Có — *đang hiện thực 02/12* | case (+ llm-gateway trích ảnh, ledger đối chiếu) | 02 Hồ sơ (chi tiết) | Kết quả `KHOP` / `KHONG_KHOP_NGHI_GIA` / `CHO_XAC_MINH` / `CHUA_TRICH_DUOC` do code quyết; biên lai không tạo giao dịch, không đổi số dư | code (TC-15) |

## Màn hình (mục 9.1) → thư mục frontend

| # | Màn hình | Vai trò | Thư mục |
| :-- | :-- | :-- | :-- |
| 01 | Tổng quan | Cả hai | `src/pages/shared/Dashboard` |
| 02 | Hồ sơ công nợ | Cả hai | `src/pages/shared/Cases` |
| 03 | AI Agent Workspace | Cả hai | `src/pages/shared/AgentWorkspace` |
| 04 | Phê duyệt | Cả hai, theo quyền | `src/pages/shared/Approvals` |
| 05 | Thanh toán thử | Cả hai, theo quyền | `src/pages/shared/Payments` |
| 06 | Chính sách & điều khoản | Admin | `src/pages/admin/Policies` |
| 07 | Nguồn dữ liệu | Admin | `src/pages/admin/DataSources` |
| 08 | Nhật ký | Admin | `src/pages/admin/AuditLog` |
| 09 | Cài đặt | Admin | `src/pages/admin/Settings` |
| 10 | Xác minh yêu cầu thanh toán (công khai, `/xac-minh/<mã>`) | Khách hàng — không đăng nhập | `src/pages/public/` *(đang hiện thực)* |

Lưu ý từ mục 9.3: đổi vai trò phải qua đăng nhập thật (không có nút "đổi vai trò" ở bản thật); màn hình agent ghi rõ
"Agent đã thực thi" hay "demo mô phỏng theo quy tắc"; luôn hiện trạng thái payment để không ai hiểu "tạo link = đã thu".

Khách hàng của doanh nghiệp **không cần tài khoản** và không vào được màn hình 01–09; nhưng có **cổng xác minh công khai**
(màn hình 10, UC13): chỉ đọc, chỉ trả lời về đúng một yêu cầu thanh toán theo mã, không lộ thông tin khách. Thư giải trình (UC14)
đến tay khách qua nhân viên (sao chép gửi), không qua hệ thống.
