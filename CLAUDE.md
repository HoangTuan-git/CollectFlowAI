# CLAUDE.md

## 0. Ngữ cảnh dài hạn — ĐỌC TRƯỚC KHI LÀM

Dự án có kho ngữ cảnh riêng ở **`_warroom/`**: quyết định đã chốt kèm lý do, số đo kèm lệnh tái lập, bug, nhật ký từng phiên.

**Thứ tự nguồn tin khi mâu thuẫn:** `code + DB đang chạy` > `_warroom/` > `docs/`. Gặp mâu thuẫn thì **đo lại**, đừng chọn bừa.

**Mở đầu mỗi phiên dài:**

```bash
bash _warroom/freshness_check.sh
```

Rồi đọc **`_warroom/TINH_THE.md` TRƯỚC TIÊN**, sau đó `_warroom/BOOTSTRAP.md` và `_warroom/INDEX.md`. Mở phiên xong phải
**nói lại cho chủ dự án** tình thế + bước kế tiếp trước khi làm gì. Sau một lần nén ngữ cảnh cũng làm lại đúng như vậy.

🚧 **Nhiều phiên song song:** trước khi sửa file hoặc dùng tài nguyên chung (build, ghi DB, seed, reindex, lượt LLM) phải đọc
**`_warroom/DANG_LAM.md`**; ghi cái mình giữ vào khối của mình trước khi bắt đầu.

⛔ **KHÔNG `require`/`import`/`exec` một script để "xem thử"**: import là chạy. Muốn soi thì đọc file.

**Kết thúc một hạng mục:** Thiết kế → Hiện thực → Kiểm chứng (số) → Ghi vào warroom. Không nhịp nào được bỏ.
Phát hiện làm đổi điều người khác sẽ LÀM ⇒ viết ra `docs/`.

Không ghi khoá API / mật khẩu / email thật / dữ liệu tài chính thật vào warroom.

---

@AGENTS.md
