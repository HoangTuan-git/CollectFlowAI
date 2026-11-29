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

**Hướng đã chốt (S02, D11):** lõi sản phẩm = **AI Agent + Graph RAG**: Neo4j làm KG (bản chiếu từ Postgres), Gemini embedding, viết mới trong monolith và chép `longmem` của NexisHire. P3 không còn là phần "nếu còn thời gian" mà là lõi.

**Bước kế tiếp (kế hoạch S02):**
0. ~~Đợt 0 (T2)~~ ✅ M6 (82 test; Gemini E04 đạt; chưa commit).
1. ~~Đợt 1~~ ✅ thiết kế `docs/07` §8, duyệt (D13).
2. Đợt 2: **2a ✅ M7** (tài liệu/đoạn/embedding/kho văn bản; 103 test; chưa commit) · **2b 🟡 M8** (D14 phương án A; code + baseline A xong: A = 4/10 trên bộ tự do; **chờ duyệt lượt Gemini để đo B**; migration 0003 chưa chạy Postgres demo; chưa commit). Postgres demo đã ở 0002 + seed lại (20 tài liệu, chưa embed).
3. Đợt 3–4: tầng đồ thị Neo4j + truy xuất lai + trích dẫn.
4. Đợt 5: so A (luật + từ khoá) với B (Agent + Graph RAG) đủ chỉ số PDF 11.2. Đợt 6: UI đồ thị/trích dẫn, P4.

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

- **29/11 (S02, tiếp 4):** D14 (T1 phương án A). Commit `78b6b5e` (2a). Postgres demo migrate 0001→0002 + seed lại. Đợt 2b ⇒ M8: Rule Engine nhận ý định khách, tool `record_response_intent`, baseline từ khoá, route staff sửa ý định, bộ 10 ca tự do; 123 test; A = 4/10. Chờ duyệt lượt Gemini cho B.

- **29/11 (S02, tiếp 3):** commit `12c9138` (thiết kế, D13). Đợt 2a ⇒ M7: migration 0002, `app/rag/`, services documents/chunks, `llm_gateway.embed`, route /documents, seed 20 tài liệu/117 đoạn, embed Gemini thật đạt. Tìm ra: gói miễn phí embedding tính theo chuỗi ⇒ sửa limiter. 14 lượt Gemini. Hỏi chủ dự án: thiết kế T1 + migrate Postgres demo.

- **29/11 (S02, tiếp 2):** commit `62aeeda` (Đợt 0). Đợt 1: viết `docs/07` §8 thiết kế Graph RAG (bất biến, bảng documents/chunks/graph_outbox, đồng bộ bằng sự kiện before_flush + worker, lược đồ nút/cạnh, nạp UC03, truy xuất neo đồ thị, 3 tool, test/eval). Chủ dự án duyệt cả 4 điểm ⇒ D13.

- **29/11 (S02, tiếp):** Q13 ☑ vector index Neo4j ⇒ D12. Đợt 0 / T2 xong ⇒ M6 (82/82 test, rules 18/18, Gemini E04 đạt, 5 lượt). Build lại container backend. Chưa commit.

- **29/11 (S02):** nạp ngữ cảnh + đọc PDF v1.0. Chủ dự án chốt hướng Agent + Graph RAG, Neo4j, Gemini embedding, viết mới trong monolith và chép `longmem` ⇒ D11; Q7, Q12 ☑; mở Q13 (kho vector). Đọc (không import) file định chép: `embedder.py` gọi thẳng SDK ⇒ phải nối qua `llm_gateway`; `vector.py` viết cho Qdrant ⇒ chỉ giữ luật owner nếu chọn vector index của Neo4j; `chunking.py` chỉ dùng được `split_long` (phần còn lại tách hội thoại). Chưa sửa code.

- **29/11 (S01, cuối):** chủ dự án duyệt commit + Docker + eval Gemini ⇒ M4 (Postgres end-to-end đạt; sửa ghim pydantic; thêm .gitattributes) · M5 (Gemini 18/18 sau chạy lại 1 ca dính 429, 96 lượt). Đánh giá MVP so với thực tế + bước kế tiếp ghi ở §0. Chủ dự án chuyển việc CollectFlow sang session khác.

- **29/11 (S01, tiếp):** H01 ✅ M1 (46 test, 12/12 ca) · H02 ✅ M2 (build 0 lỗi) · H03 ✅ M3 (76 test, rules 12/12, eval rules 18/18, end-to-end qua API đạt). Phòng điều phối sửa 1 test in tiếng Việt (cp1252), gỡ route 501 chết, ghi §7 lệch đã chấp nhận vào docs/07.

- **29/11 (S01):** chủ dự án chốt monolith + tận dụng code, Gemini, DN mẫu dịch vụ số B2B, phạm vi P1+P2 ⇒ D1′, D5–D10; sắp lại cây thư mục; viết hợp đồng MVP `docs/07`; giao H01 (đang chạy), soạn sẵn H02, H03.

- **28/11 (S00):** dựng khung dự án từ tài liệu thiết kế v1.0; chủ dự án chọn: kiến trúc rút gọn kiểu NexisHire · thư mục riêng ngoài
  repo KLTN · chỉ cây thư mục + tài liệu · chép harness + eval ⇒ D1–D4. Thêm `_warroom/`. Đổi mã câu hỏi chờ quyết trong `docs/` từ D sang Q.
