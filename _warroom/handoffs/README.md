# 📦 HANDOFFS — việc giao cho phiên khác

> **Bàn ở phiên điều phối, làm song song ở phiên khác, nghiệm thu bằng số ở đây.**

## Cách dùng — 3 bước

**1. Mở phiên mới**, dán đúng câu này (thay `H01`):

```
Đọc _warroom/handoffs/H01_*.md và làm theo. Bắt đầu từ mục "0. Đo trước".
Nếu số đo khác kỳ vọng: DỪNG, ghi vào mục "Báo cáo" của chính file đó, không làm tiếp.
```

**2. Phiên đó làm xong** thì ghi kết quả vào mục **"Báo cáo"** cuối file, đổi trạng thái thành `🟡 chờ nghiệm thu`.
**Không** tự sửa `INDEX.md`, `decisions/LOG.md`, `measurements.md`, `TINH_THE.md`.

**3. Quay lại phiên điều phối**, nói *"nghiệm thu H01"*. Phiên điều phối **đo lại** (không chỉ đọc diff), rồi mới ghi warroom và đổi `✅`.

Chia việc theo **hình dạng**: việc "đọc, đo, đối chiếu, báo cáo" giao được dễ; việc cần quyết định thiết kế thì giữ ở phiên điều phối.

## Bảng giao việc

| # | Việc | Giao | Trạng thái |
| :-: | :-- | :-- | :-- |
| H01 | Backend lõi P1 (FastAPI, dữ liệu, Rule Engine, API, seed, test) | agent Sonnet | ✅ M1 |
| H02 | Frontend 9 màn hình | agent Sonnet | ✅ M2 (còn xem trình duyệt) |
| H03 | Agent P2 (gỡ harness, dieu_tra, rules/llm, eval) | agent Sonnet | ✅ M3 |
| H04 | Đặc tả bản nộp MoMo (P1 cổng xác minh ✅, P2 OTP + P3 Intake chưa triển khai, P4/P5/tài liệu chưa làm) | Duyên → Tuấn | 🟡 làm dở |

## Mẫu file giao việc (`Hnn_ten_viec.md`)

```markdown
# Hnn — <tên việc> (<chỉ đọc | sửa file X, Y>)

> Giao <ngày>. Bối cảnh: … Quyết định liên quan: D…, Q…

## Câu hỏi / mục tiêu
## 0. Đo trước            ← số kỳ vọng; lệch thì DỪNG
## Phạm vi được sửa        ← liệt kê ĐÚNG file; ngoài danh sách thì không đụng
## Cấm
- Không đọc/in .env, khoá, mật khẩu, token.
- Không ghi DB, không gọi LLM, không build/restart container (trừ khi ghi rõ ở trên và chủ dự án đã duyệt).
- Không import/exec script để "xem thử" — đọc file.
## Tiêu chí xong (bằng số)
## Báo cáo                 ← phiên nhận việc ghi ở đây; trạng thái: ⬜ chưa làm / 🟡 chờ nghiệm thu / ✅
```
