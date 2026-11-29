# 🚀 BOOTSTRAP — nạp ngữ cảnh cho một phiên Claude mới

## 1. Sự thật về "phiên khác"

Một phiên mới **không nhớ gì**. Thứ làm nó hành xử nhất quán là thư mục này, không phải trí nhớ. Vì vậy phải nạp có chủ đích (§2);
chất lượng phiên mới = chất lượng tài liệu ở đây.

## 2. Prompt mồi — dán nguyên văn vào phiên mới

```text
Bạn là phiên Claude của dự án CollectFlow AI. Ngữ cảnh dài hạn nằm ở _warroom/.
Đọc theo đúng thứ tự TRƯỚC KHI trả lời bất cứ điều gì:
0. _warroom/TINH_THE.md      — đang làm gì, bước kế tiếp, lề lối (áp ngay)
1. _warroom/MISSION.md       — sứ mệnh, phân vai, mốc
2. _warroom/INDEX.md         — mục "Việc đang treo" + bảng bug
3. _warroom/decisions/LOG.md — quyết định đã chốt (D1…Dn)
4. File phiên mới nhất trong _warroom/sessions/
5. AGENTS.md                 — luật code
Chạy: bash _warroom/freshness_check.sh — báo chỗ nào LỆCH.
Đọc xong, NÓI LẠI tình thế + bước kế tiếp trước khi làm bất cứ việc gì.
```

## 3. Nhiều phiên chạy song song

- Trước khi sửa file hoặc dùng tài nguyên chung (build, ghi DB, seed, reindex, lượt LLM): đọc `DANG_LAM.md`. Người khác giữ ⇒ không đụng.
- Ghi cái mình giữ vào khối của mình **trước** khi bắt đầu; xong thì đổi thành "XONG, ĐÃ NHẢ" kèm ngày.
- `TINH_THE.md`, `INDEX.md`, `decisions/LOG.md`, `measurements.md` chỉ do **phiên điều phối** ghi. Phiên làm việc giao (handoff)
  ghi kết quả vào mục "Báo cáo" của file giao việc; phiên điều phối **đo lại** rồi mới ghi vào warroom.

## 4. Sau một lần nén ngữ cảnh

Bản tóm tắt tự động giữ sự kiện nhưng làm rơi vai trò ⇒ đọc lại `TINH_THE.md` và nói lại tình thế, đúng như lúc mở phiên.
