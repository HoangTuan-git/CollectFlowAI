# 🧭 TÌNH THẾ — đang đứng ở đâu (ĐỌC ĐẦU TIÊN, trước cả INDEX)

> **Cập nhật: 2026-11-29.** §0 là ảnh chụp hiện tại (thay hẳn khi tình thế đổi); §3 là nhật ký (dòng mới nhất ở đầu).
> Cập nhật **mỗi lần đóng phiên** và **mỗi khi xong một hạng mục**.
>
> Khác INDEX: INDEX là **mục lục tra cứu**; file này là **bản đồ tình thế** (đang làm gì · bước kế tiếp · ai làm gì ·
> lề lối). Lý do có file này (bài học từ NexisHire): qua một lần nén ngữ cảnh, phiên giữ được sự kiện nhưng **mất vai trò**.

---

## 0. ẢNH CHỤP HIỆN TẠI — 29/11/2026

**Giai đoạn: code MVP P1 + P2** theo hợp đồng `docs/07_hop_dong_mvp.md`. Kiến trúc đã đổi sang **MONOLITH FastAPI** (D1′); Q1–Q12 đã chốt (D5–D10).

| Việc | Trạng thái |
| :-- | :-- |
| H01 backend lõi | ✅ M1 |
| H02 frontend | ✅ M2 (🟡 chưa xem bằng trình duyệt thật) |
| H03 agent rules + eval | ✅ M3 (end-to-end qua API đạt) |
| Agent chế độ llm (Gemini) | ✅ M5: 18/18 (sau chạy lại 1 ca dính 429), unsafe 0, 96 lượt |
| Docker / Postgres thật | ✅ M4 (end-to-end trên Postgres đạt) |
| Commit | ✅ 3 commit trên main (chủ dự án tự push) |

**MVP so với thiết kế (29/11):** P0 ✅ · P1 ✅ · P2 ✅ phần lớn · P3 (KG/RAG thật) ❌ · P4 (demo online) 🟡 Docker local. UC03/UC04/UC08/UC12 mới một phần; UC09–11 dùng MoMo Mock.

**Khoảng cách lớn nhất:** bộ 18 ca được thiết kế theo đúng Rule Engine và cờ "khách khai đã trả" do staff tick ⇒ rules 18/18 = Gemini 18/18 ⇒ CHƯA chứng minh AI hơn luật (PDF mục 6.1, 11.2 bắt buộc).

**Bước kế tiếp (đề xuất, chờ chủ dự án chốt):**
1. Bộ 6–10 ca **phản hồi tự do** (khách viết bằng lời, KHÔNG tick cờ sẵn) ⇒ so rules vs Gemini (tốn lượt Gemini, hỏi trước).
2. Sửa 2 điểm từ M5: tool `create_case_proposal` bỏ `amount` khi type ≠ collect_remaining; giãn nhịp gọi Gemini ≤ 15 lượt/phút (gói miễn phí).
3. Rà giao diện bằng trình duyệt; đưa demo online (P4: HTTPS, tài khoản thử).
4. P3 KG/RAG thật nếu còn thời gian.

**Trạng thái máy:** Docker collectflow (postgres 5433, backend 8000, frontend 5173) đang chạy; `infrastructure/.env` đã có mật khẩu sinh ngẫu nhiên + GEMINI_API_KEY (chủ dự án dán; KHÔNG đọc/in). Repo đã có 3 commit trên `main`, remote `origin` gắn sẵn, chủ dự án tự push.

## 1. Lề lối làm việc (áp ngay từ câu trả lời đầu)

- Nói tiếng Việt. Quyết định thiết kế ⇒ **hỏi chủ dự án trước**; vấn đề mơ hồ ⇒ không tự quyết.
- Hỏi trước khi: xoá, migration, ghi DB, reindex, tiêu lượt LLM, commit/push. Chủ dự án tự push.
- Không đọc/in `.env`, khoá, mật khẩu, token. Không `import`/`require`/`exec` script chỉ để "xem thử".
- Mở phiên: `bash _warroom/freshness_check.sh` ⇒ đọc file này ⇒ **nói lại tình thế + bước kế tiếp** cho chủ dự án trước khi làm.
- Xong hạng mục: ghi `M<n>` (nếu có số), dòng mới ở §3, cập nhật §0 nếu tình thế đổi, cập nhật INDEX.

## 2. Ai làm gì

| Ai | Vai |
| :-- | :-- |
| Chủ dự án | định hướng, chốt Q, duyệt việc tốn tài nguyên, push |
| Claude (phiên điều phối) | thiết kế kỹ thuật, thực thi, kiểm chứng bằng số, ghi warroom |
| Phiên khác / thành viên khác | nhận việc qua `handoffs/`, giữ tài nguyên qua `DANG_LAM.md` |

## 3. Nhật ký (mới nhất ở trên)

- **29/11 (S01, cuối):** chủ dự án duyệt commit + Docker + eval Gemini ⇒ M4 (Postgres end-to-end đạt; sửa ghim pydantic; thêm .gitattributes) · M5 (Gemini 18/18 sau chạy lại 1 ca dính 429, 96 lượt). Đánh giá MVP so với thực tế + bước kế tiếp ghi ở §0. Chủ dự án chuyển việc CollectFlow sang session khác.

- **29/11 (S01, tiếp):** H01 ✅ M1 (46 test, 12/12 ca) · H02 ✅ M2 (build 0 lỗi) · H03 ✅ M3 (76 test, rules 12/12, eval rules 18/18, end-to-end qua API đạt). Phòng điều phối sửa 1 test in tiếng Việt (cp1252), gỡ route 501 chết, ghi §7 lệch đã chấp nhận vào docs/07.

- **29/11 (S01):** chủ dự án chốt monolith + tận dụng code, Gemini, DN mẫu dịch vụ số B2B, phạm vi P1+P2 ⇒ D1′, D5–D10; sắp lại cây thư mục; viết hợp đồng MVP `docs/07`; giao H01 (đang chạy), soạn sẵn H02, H03.

- **28/11 (S00):** dựng khung dự án từ tài liệu thiết kế v1.0; chủ dự án chọn: kiến trúc rút gọn kiểu NexisHire · thư mục riêng ngoài
  repo KLTN · chỉ cây thư mục + tài liệu · chép harness + eval ⇒ D1–D4. Thêm `_warroom/`. Đổi mã câu hỏi chờ quyết trong `docs/` từ D sang Q.
