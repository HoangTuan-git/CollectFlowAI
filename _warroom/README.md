# 🛡️ WARROOM — bộ nhớ dài hạn của dự án CollectFlow AI

> Thư mục này là **trí nhớ** giữa các phiên Claude (và giữa các thành viên). Một phiên mới không nhớ gì về phiên trước;
> nó chỉ biết những gì được ghi ở đây. Viết ẩu ở đây ⇒ phiên sau suy luận sai.
>
> Nguyên tắc: *`docs/` ghi **cái gì** (kết luận để chia sẻ); `_warroom/` ghi **vì sao**, **đã thử gì**, **số đo ở đâu ra**.*

## 1. Vì sao cần

Không ghi lại thì: phiên sau hỏi lại câu đã trả lời; số đo phải đo lại dù dữ liệu không đổi; lý do bác một phương án bị quên
rồi có người đề xuất lại; bug tìm ra nhưng chưa sửa rơi khỏi tầm mắt.

## 2. Cấu trúc

```text
_warroom/
├── TINH_THE.md          ← ★★ ĐỌC ĐẦU TIÊN: đang làm gì · bước kế tiếp · lề lối làm việc
├── MISSION.md           ← sứ mệnh · phân vai · mốc thời gian
├── BOOTSTRAP.md         ← prompt mồi cho phiên Claude mới + quy ước nhiều phiên
├── INDEX.md             ← ★ TRA CỨU: chủ đề · việc treo · bug · số đo · quyết định
├── DANG_LAM.md          ← ai đang giữ file / tài nguyên gì (đọc TRƯỚC khi sửa)
├── freshness_check.sh   ← chạy đầu mỗi phiên: số trong warroom còn khớp hệ thống không (CHỈ ĐỌC)
├── snapshot.sh          ← chụp dấu vân tay hệ thống trước/sau một việc để so (CHỈ ĐỌC)
├── decisions/LOG.md     ← D1…Dn: quyết định ĐÃ CHỐT + lý do + phương án bị bác
├── evidence/measurements.md ← M1…Mn: số đo thật + LỆNH TÁI LẬP
├── sessions/            ← nhật ký từng phiên (S00, S01…), theo thời gian
├── handoffs/            ← H01…Hn: việc giao cho phiên khác, nghiệm thu bằng số
└── backups/             ← bản chụp DB trước khi ghi (KHÔNG commit, xem .gitignore)
```

## 3. Quy ước mã

| Mã | Ở đâu | Nghĩa |
| :-- | :-- | :-- |
| `D<n>` | `decisions/LOG.md` | quyết định **đã chốt** |
| `Q<n>` | `docs/06_ke_hoach_va_quyet_dinh.md` | câu hỏi **chờ** chủ dự án/nhóm quyết; chốt xong ⇒ thêm `D<n>` trỏ về `Q<n>` |
| `M<n>` | `evidence/measurements.md` | một lần đo, kèm lệnh chạy lại |
| `B<n>` | `INDEX.md` §3 | bug đã phát hiện |
| `T<n>` | `INDEX.md` §2 | việc đang treo |
| `S<nn>` | `sessions/` | một phiên làm việc |
| `H<nn>` | `handoffs/` | một việc giao đi |

## 4. Luật ghi

1. **Thứ tự nguồn tin khi mâu thuẫn:** `code + DB đang chạy` > `_warroom/` > `docs/`. Gặp mâu thuẫn thì **đo lại**, không chọn bừa.
2. **Bốn nhịp mỗi hạng mục:** Thiết kế → Hiện thực → Kiểm chứng (số) → Ghi warroom. Không bỏ nhịp nào.
3. Số nào cũng phải có `M<n>` kèm lệnh tái lập. Không có lệnh ⇒ ghi rõ "chưa tái lập".
4. `decisions/LOG.md` **không sửa dòng cũ**; đổi ý ⇒ thêm `D<n>′` ghi thông tin mới nào làm đổi.
5. `measurements.md` và `TINH_THE.md` §3: **mới nhất ở trên cùng**.
6. Phát hiện làm đổi điều người khác sẽ LÀM ⇒ phải viết ra `docs/` (warroom chỉ giữ lập luận và diễn biến).
7. **Không ghi** khoá API, mật khẩu, token, email thật hay dữ liệu tài chính thật vào warroom.
