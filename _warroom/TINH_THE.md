# 🧭 TÌNH THẾ — đang đứng ở đâu (ĐỌC ĐẦU TIÊN, trước cả INDEX)

> **Cập nhật: 2026-11-29.** §0 là ảnh chụp hiện tại (thay hẳn khi tình thế đổi); §3 là nhật ký (dòng mới nhất ở đầu).
> Cập nhật **mỗi lần đóng phiên** và **mỗi khi xong một hạng mục**.
>
> Khác INDEX: INDEX là **mục lục tra cứu**; file này là **bản đồ tình thế** (đang làm gì · bước kế tiếp · ai làm gì ·
> lề lối). Lý do có file này (bài học từ NexisHire): qua một lần nén ngữ cảnh, phiên giữ được sự kiện nhưng **mất vai trò**.

---

## 0. ẢNH CHỤP HIỆN TẠI — 30/11/2026

**Hướng (D11–D14):** AI Agent + Graph RAG. Monolith FastAPI + React + Postgres (nguồn đúng duy nhất) + **Neo4j** (bản chiếu + vector index). Gemini (generate + embedding).

| Đợt | Việc | Trạng thái |
| :-- | :-- | :-- |
| 0 | bỏ amount sai nghĩa, giãn nhịp Gemini | ✅ M6 |
| 1 | thiết kế Graph RAG `docs/07` §8 | ✅ D13 |
| 2a | tài liệu, tách đoạn, embedding, kho văn bản | ✅ M7 |
| 2b | T1 ý định khách (D14) | ✅ M8 (A = 4/10), B sơ bộ M9 |
| 3 | tầng đồ thị Neo4j, outbox, worker | ✅ M10 (210 nút/343 cạnh khớp) |
| 4 | truy xuất neo đồ thị + tool | ✅ M11 (B hit@1 20/20 vs A 14/20) |
| 5 | lệch thận trọng có căn cứ + bộ vanban | ✅ M23 demo B 17/18, thu tiền sai 0 · M22 (hướng a) vanban B **6/8, thu tiền sai 1/8** (A 4/8, 4/8) |
| 6 | UI Graph RAG | 🟡 M14 build xong · chưa rà trình duyệt |
| P4 | demo online | 🟡 M15 cụm prod thử cục bộ đạt · chờ máy chủ/tên miền |
| — | trạng thái hệ thống, tự rà mã | ✅ M16, M17 (156 test + 2 tích hợp) |

**Bước kế tiếp:** (0) **D15 microservices đang chuyển đổi theo `docs/09`:** M0 ✅ (M26), M1 ✅ (M27), M2 ✅ (M28), M3 ✅ (M29), M5 ✅ (M30), M4 ✅ (M31: customer + ledger + case, backend/ đã xoá), M6 ✅ (M32: prod thử cục bộ 12/12, reset KHỚP), cụm dev ĐÃ chuyển ✅ (M33: 20/20 bảng khớp, đồ thị KHỚP, kiểm 12/12; sao lưu ở `_warroom/backups/`) M7 ✅ (M34: demo 17/18, tudo 10/10, vanban 4/8 — cần chạy lại khi Gemini ổn định; lớp hướng ra khách hàng T1–T3 đã code + đo biên lai) ⇒ còn triển khai máy chủ thật (chủ dự án chốt máy/tên miền/khoá). Đo Gemini dồn về M7. (1) chủ dự án đang tìm dữ liệu thật ⇒ đã có đường nạp đủ (CSV + mở hồ sơ HS-, M25); cần D15 chốt nguồn (công khai ẩn danh ⇒ A+B; dữ liệu doanh nghiệp ⇒ chỉ A) + gán nhãn mẫu để đánh giá. (2) Chủ dự án rà giao diện bằng trình duyệt. (3) Chủ dự án chốt máy chủ, tên miền, khoá Gemini riêng, tài khoản giám khảo ⇒ triển khai theo `docs/DEPLOY.md`.

**Trạng thái máy:** Docker collectflow: postgres 5433, backend 8000 (GRAPH_SYNC=on), frontend 5173, neo4j 127.0.0.1:7474/7687; collectflow_db ở migration 0003, đã seed + embed 117 đoạn, đồ thị khớp. `infrastructure/.env` có GEMINI_API_KEY (chủ dự án dán) + NEO4J_PASSWORD + GRAPH_SYNC=on (Claude ghi thêm, KHÔNG đọc/in). Chủ dự án tự push.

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

- **02/12 (S02, tiếp 19):** nhánh `tuan` (merge giao diện mới từ GitHub); bộ giả lập ~100 hồ sơ HS- (K7) nạp vào cụm dev ⇒ M35; cụm dev chạy đủ tính năng T1–T3.
- **02/12 (S02, tiếp 18):** M7 xong ⇒ M34 (287 lượt); lớp hướng ra khách hàng (K1–K6: xác minh + thanh toán mock công khai, thư giải trình, biên lai, inspect_receipts) đã code, test 337 + cụm 34/34; 5 lỗi tìm ra khi đo đã sửa.
- **02/12 (S02, tiếp 17):** chuyển cụm dev ⇒ M33: sao lưu, chép dữ liệu monolith sang 11 DB service (20/20 khớp, giữ id + mật khẩu), dựng lại đồ thị KHỚP 210/343, kiểm 12/12; container backend gỡ, `collectflow_db` giữ nguyên.
- **02/12 (S02, tiếp 16):** M6 xong ⇒ M32: prod = lớp ghi đè compose + Caddy HTTPS + reset cả cụm; thử cục bộ 12/12, reset 3 lần KHỚP, RAM ~1,9 GB; 4 lỗi tìm ra (mật khẩu Neo4j, tin thử lại làm sống lại dữ liệu đã xoá, reset chồng sự kiện, script).
- **02/12 (S02, tiếp 15):** M4 xong ⇒ M31: monolith tách thành customer + ledger + case, backend/ xoá; 236 test đơn vị, cụm 26/26; eval rules qua gateway khớp M8/M12. 5 lỗi tìm ra (cạnh đồ thị lệch thứ tự, audit mất, reset tài liệu, run.sh, SQLite test).
- **02/12 (S02, tiếp 14):** M5 xong ⇒ M30: agent-service + audit-report-service; 220 test đơn vị, cụm 23/23; eval rules qua gateway demo 18/18, tudo 4/10, vanban 4/8 (khớp M8/M12).
- **02/12 (S02, tiếp 13):** M3 xong ⇒ M29: approval + payment, luồng tiền saga; 211 test đơn vị, cụm 20/20.

- **02/12 (S02, tiếp 12):** M2 xong ⇒ M28: document + kg-rag, monolith phát sự kiện đồ thị; 200 test đơn vị, cụm 15/15 (Neo4j thật khớp). Sửa lỗi khoá advisory treo worker.

- **02/12 (S02, tiếp 11):** M1 xong ⇒ M27: identity + llm-gateway, monolith kiểm RS256, users thành bản sao, hạn mức tươi; 197 test đơn vị, cụm 9/9.

- **01/12 (S02, tiếp 10):** chủ dự án chọn microservices phương án C ⇒ D15, docs/08 (kiến trúc, duyệt Q15a–g), docs/09 (kế hoạch M0–M7: code hết trước, đo Gemini chung ở M7). Tag `monolith-final` = 9b10151. M0 xong ⇒ M26.

- **01/12 (S02, tiếp 9):** chủ dự án đổi khoá Gemini. M23 demo B 17/18. M24 harness nhắc một lần khi chưa tạo đề xuất (E05 đạt). M25 mở hồ sơ HS- cho hoá đơn quá hạn + chọn loại liên kết khi tải tài liệu. 167 test.

- **01/12 (S02, tiếp 8):** commit `b521931` (M21). Chủ dự án chọn hướng (a) ⇒ M22: đề xuất thu tiền phải xét từng văn bản đã đọc; vanban B 6/8, thu tiền sai 1/8; 162 test.

- **30/11 22:15 (S02, tiếp 7):** đo lại B trên image M18–M20 ⇒ M21 (235 lượt): demo 16/18, thu tiền sai 0; vanban 4/8 = A. Điền `docs/05` §4. Chủ dự án hỏi nạp dữ liệu thật ⇒ phát hiện nhập CSV không tạo hồ sơ công nợ. Chưa commit.

- **30/11 (S02, tiếp 6):** Đợt 3–6 + P4 + M16–M17 (song song eval). Eval B: bộ tự do gộp 10/10 (M9), bị 503 nhiều ⇒ thêm chạy lại ca hỏng hạ tầng + đồ thị riêng cho eval; eval Đợt 5 đang chạy. Commit theo yêu cầu chủ dự án (trừ file lan4 đang ghi).

- **29/11 (S02, tiếp 5):** commit `b315950` (2b). Migrate Postgres demo 0003. Eval B bộ tự do lần 1: 7/10 (3 ca hết hạn 80 giây do giới hạn nhịp xuyên ca) ⇒ sửa (eval chờ quỹ đầy mỗi ca; kết quả nói rõ khi hết thời gian) ⇒ đang chạy lại + bộ demo 18 (M9). Song song: Đợt 3 ⇒ M10 (Neo4j chạy, đồ thị demo 210 nút/343 cạnh khớp; 136 test + 2 tích hợp).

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
