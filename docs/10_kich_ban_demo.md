# 10 — Kịch bản demo ~3 phút: Trợ lý thanh toán + Chống lừa đảo

> 🚧 **Đang hiện thực (02/12).** Kịch bản dùng T1 (cổng xác minh), T2 (thư giải trình), T3 (kiểm biên lai) — hợp đồng ở
> [07](07_hop_dong_mvp.md) §9. **Chưa chạy thử trọn kịch bản**; chạy thử trên cụm dev sau khi T1–T3 được nghiệm thu, rồi sửa
> file này theo màn hình thật (nhãn nút, câu chữ, thời lượng). Không ghi kết quả vào đây trước khi đã chạy.

## 1. Thông điệp cần người xem nhớ

1. Agent **đọc lời khách như dữ liệu**, không tin ngay: khách nói "đã chuyển" ⇒ chỉ khi giao dịch về sổ (SUCCESS đã xác minh)
   mới trừ, rồi agent **lập lại kế hoạch** sang thu phần còn lại.
2. Khách nhận **giải trình minh bạch** (thư ghép bằng code, nhân viên duyệt, hệ thống không tự gửi).
3. Khách **tự xác minh** được yêu cầu thanh toán là thật, không cần tài khoản; mã giả ⇒ cảnh báo lừa đảo.

## 2. Dữ liệu dùng

Hồ sơ **CF-1006** — KH-06 Lumen Retail (giả lập), hoá đơn **INV-1006 = 4.200.000đ**, hạn 01/11/2026, chưa có giao dịch nào
(seed `data/demo/invoices.csv`; kỳ vọng ban đầu `collect_remaining 4.200.000`, TC-05). Người phụ trách: `staff@demo.local`
(hạn mức duyệt 5.000.000đ). Mật khẩu = `DEMO_PASSWORD` trong `.env`, không ghi ở đây.

Nhập trong buổi demo (không có sẵn trong seed):
- Phản hồi khách: *"Tôi đã chuyển khoản 1 triệu rồi nhé."*
  Chế độ **Quy tắc** rút ý định bằng cụm từ cố định (`intent_keywords.py`: "đã chuyển khoản", "đã chuyển tiền"…); câu
  *"Tôi đã chuyển 1 triệu"* KHÔNG khớp cụm nào ⇒ chế độ Quy tắc bỏ sót lời khai và đề xuất thu 4.200.000 ngay. Muốn dùng
  nguyên câu đó thì chạy chế độ **LLM** (tốn lượt Gemini) — đây cũng là một cảnh so A/B đáng trình diễn.
- Một dòng CSV giao dịch cho admin nhập (mô phỏng sao kê ngân hàng về sổ), `verified_at` **muộn hơn** lúc ghi phản hồi (giờ UTC):
  ```
  invoice_no,provider,provider_ref,amount,status,verified_at
  INV-1006,bank,BANK-DEMO-1006A,1000000,SUCCESS,<thời điểm sau khi ghi phản hồi>
  ```
- Mã xác minh giả, đúng định dạng: `K7QW-M2ZP` (kiểm trước là không trùng mã thật); mã sai định dạng: `0O1I-LLLL`.

Tính tay theo công thức B2: còn lại = 4.200.000 − 1.000.000 = **3.200.000đ** (≤ hạn mức staff ⇒ staff tự duyệt được).

**Vì sao không dùng CF-1001** (đã có SUCCESS 3.000.000): giao dịch đó xác minh ngày 05/11, *trước* lời khai mới ⇒ theo
`ledger_service/snapshots.py` lời khai "đã trả" vẫn còn hiệu lực ⇒ Rule Engine khuyến nghị `request_evidence`, không phải
thu phần còn lại. Muốn cảnh "thấy SUCCESS ⇒ thu phần còn lại" thì giao dịch phải về sổ **sau** lời khai, như CF-1006 ở trên.

## 3. Chuẩn bị (trước khi bấm giờ)

- Reset dữ liệu demo; đăng nhập sẵn hai tab: `staff@demo.local` và `admin@demo.local`; một tab ẩn danh (vai khách, không đăng nhập).
- Chế độ agent: **Quy tắc** (0 lượt Gemini, ~1 s). Chế độ LLM tốn lượt Gemini — chỉ dùng khi chủ dự án duyệt.
- (Tuỳ chọn T3) chuẩn bị 1 ảnh biên lai tự soạn (giả lập): mã GD `BANK-DEMO-1006A`, số tiền **3.200.000** (cố ý lệch sổ).

## 4. Kịch bản

| Thời điểm | Ai / màn hình | Thao tác | Người xem thấy |
| :-- | :-- | :-- | :-- |
| 0:00 | Staff › Hồ sơ CF-1006 | Thêm phản hồi khách *"Tôi đã chuyển khoản 1 triệu rồi nhé."* | phản hồi được lưu, gắn nhãn dữ liệu không đáng tin |
| 0:15 | Staff › Agent Workspace | Chạy điều tra CF-1006 | ý định `claims_paid`; chưa có giao dịch ⇒ đề xuất **yêu cầu chứng từ** (không thu, không trừ); **thư giải trình** nháp: đã nhận — chưa có; còn lại 4.200.000; khoản khách báo 1.000.000 *chưa xác nhận, chưa trừ*; đoạn chống lừa đảo |
| 0:40 | Admin › Nguồn dữ liệu | Nhập CSV giao dịch ở §2 | 1 giao dịch SUCCESS đã xác minh về sổ |
| 0:55 | Staff › Agent Workspace | Chạy lại điều tra CF-1006 | **replan:** thấy SUCCESS 1.000.000 xác minh sau lời khai ⇒ lời khai hết hiệu lực ⇒ đề xuất **thu phần còn lại 3.200.000**; thư giải trình mới: đã nhận 1.000.000, còn lại 3.200.000 |
| 1:20 | Staff | Đọc thư, bấm sao chép (nói: "hệ thống không tự gửi — nhân viên duyệt rồi gửi") | nút sao chép, nhãn bản nháp |
| 1:30 | Staff › Phê duyệt | Duyệt đề xuất (Rule Engine chạy lại lúc duyệt) | APPROVED, người duyệt + chính sách được lưu |
| 1:45 | Staff › Thanh toán thử | Phát hành yêu cầu thanh toán MoMo **Mock** | yêu cầu `ISSUED` 3.200.000 kèm **mã xác minh `XXXX-XXXX`** + QR |
| 2:00 | Khách (tab ẩn danh) | Quét QR / mở `/xac-minh/<mã>` | **"Yêu cầu hợp lệ"** — còn 3.200.000, số hoá đơn (nếu case đã trả `invoice_no`, xem §5), doanh nghiệp (giả lập), người duyệt che bớt; không có tên khách |
| 2:15 | Khách | Bấm **"Thanh toán (MoMo Mock)"** ⇒ màn xác nhận số tiền ⇒ "Xác nhận trả 3.200.000" (`POST /api/public/pay/<mã>`; số tiền do máy chủ lấy từ yêu cầu) | "Thanh toán (mô phỏng) thành công — đã ghi nhận vào sổ"; trang tự tra lại ⇒ **"Đã thanh toán — đừng chuyển tiền lần nữa"**. Phía staff: yêu cầu `SUCCEEDED`, số dư 0, hồ sơ RESOLVED |
| 2:25 | Khách | Bấm thanh toán lần nữa / tải lại trang | không còn nút thanh toán; gọi lại API ⇒ 409 "đã được thanh toán"; sổ chỉ có MỘT giao dịch (cùng đường idempotent với callback) |
| 2:35 | Khách | Nhập mã giả `K7QW-M2ZP` | **"Mã không tồn tại — có thể giả mạo, đừng chuyển tiền"** |
| 2:50 | *(tuỳ chọn)* Staff › Hồ sơ CF-1006 | Tải ảnh biên lai giả (mã `BANK-DEMO-1006A`, 3.200.000) | **`KHONG_KHOP_NGHI_GIA`**: mã có trong sổ nhưng số tiền lệch; số dư **không đổi** |

Câu chốt (3:00): *"Agent không đổi tiền; tiền chỉ được tính khi về sổ đã xác minh. Khách được giải trình, được tự xác minh,
và kẻ gian giả danh doanh nghiệp không qua được trang xác minh."*

## 5. Nếu có sự cố khi trình diễn

| Sự cố | Xử lý |
| :-- | :-- |
| Lượt 2 vẫn đề xuất yêu cầu chứng từ | `verified_at` trong CSV sớm hơn lúc ghi phản hồi ⇒ nhập lại với thời điểm muộn hơn (mã GD khác) |
| Không phát hành được yêu cầu | còn yêu cầu/đề xuất mở trên INV-1006 (B4) — đúng thiết kế; reset dữ liệu rồi làm lại |
| T3 báo `CHUA_TRICH_DUOC` | hết lượt / không gọi được Gemini ⇒ nhập tay mã GD + số tiền, đối chiếu lại (cùng kết luận) |
| Trang xác minh báo 429 | đã tra quá nhiều lần từ cùng IP (chống dò mã) — chờ hết khung thời gian. Tra mã và thanh toán mock dùng CHUNG bộ đếm (mặc định 20 lần/10 phút) |
| Không có nút "Thanh toán (MoMo Mock)" | yêu cầu không còn `ISSUED`, hoặc `PUBLIC_MOCK_PAY_ENABLED=off` (route trả 404) ⇒ dùng nút "Giả lập SUCCESS" ở Staff › Thanh toán thử (cùng một đường xử lý) |
| Muốn trình diễn thanh toán thất bại | trong màn xác nhận bấm "Mô phỏng thất bại (chỉ để demo)" ⇒ yêu cầu `FAILED`, không ghi tiền; phải phát hành yêu cầu mới |
| Trang xác minh không hiện số hoá đơn | case-service `/internal/refs/resolve` chưa trả `invoice_no` (docs/07 §9.6) — không ảnh hưởng luồng; nói "số hoá đơn sẽ hiện khi bản cập nhật case lên" |
| Cần mã thật có sẵn không phải phát hành | seed demo: MOCK-DEMO1009 (CF-1009) có mã cố định `CFDM-K9QX` |
