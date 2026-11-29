# Dữ liệu demo (GIẢ LẬP)

Mọi giá trị đều là kịch bản mô phỏng để kiểm tra UI và logic (thiết kế v1.0, Phụ lục B.1), không phải dữ liệu
khách hàng hay doanh nghiệp thật. Tên khách hàng dùng mã (`name_code`), không dùng tên công ty có thật.

| Mã | Tình huống | Dữ liệu nổi bật | Ca kiểm |
| :-- | :-- | :-- | :-- |
| CF-1001 | Thanh toán một phần | HĐ 8.500.000đ; đã trả 3.000.000đ (SUCCESS, đã xác minh); còn 5.500.000đ | TC-01 |
| CF-1002 | Gia hạn | thỏa thuận gia hạn đã duyệt; chưa đến hạn mới | TC-02, TC-11 |
| CF-1003 | Tranh chấp | khách cho rằng dịch vụ chưa hoàn tất; cần chứng từ | TC-03 |
| CF-1004 | Chờ xác minh | payment PENDING *(thêm, bản HTML có "Chờ xác minh")* | TC-06 |
| CF-1005 | Khoản thông thường | dư nợ 1.800.000đ, thử duyệt trong hạn mức Staff | TC-05 |

Cần bổ sung để đủ 12 ca (docs/05): đã trả đủ (TC-04), khách tự khai đã trả (TC-07), chia đợt chưa duyệt (TC-08),
không có điều khoản hiệu lực (TC-12), và cặp ca đổi phản hồi (TC-11).

Định dạng nhập: một CSV cho mỗi thực thể (`customers.csv`, `contracts.csv`, `invoices.csv`, `payments.csv`,
`agreements.csv`, `responses.csv`). Dòng đầu là tiêu đề cột, theo [docs/02](../../docs/02_du_lieu_va_trang_thai.md).
Chính sách mẫu đặt ở `data/policies/` (PDF/DOCX/TXT), mỗi file kèm `version` và `effective_from/to`.
