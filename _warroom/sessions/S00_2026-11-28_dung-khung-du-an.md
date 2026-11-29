# S00 — 28/11 · Dựng khung dự án CollectFlow AI từ tài liệu thiết kế v1.0

> Đầu vào: *CollectFlow AI — Tài liệu tổng quan & thiết kế hệ thống v1.0 (23/11/2026)*, 18 trang. Phiên chạy từ repo KLTN (NexisHire),
> lấy NexisHire làm mẫu kiến trúc.

## 1. Chủ dự án chốt (⇒ D1–D4)

Kiến trúc rút gọn kiểu NexisHire · thư mục riêng ngoài repo KLTN · lần đầu chỉ cây thư mục + tài liệu · chép harness + eval.

## 2. Đã làm

- Cây thư mục: `backend/{core-service, agent-service, kg-rag-service}`, `frontend/` (9 màn hình), `packages/shared`, `infrastructure/`
  (compose với Postgres, Redis, Neo4j, Qdrant; cổng lệch NexisHire để chạy song song), `data/demo`, `docs/`. `git init`, chưa commit.
- Tài liệu: `README`, `AGENTS.md` (bất biến về tiền + bẫy từ NexisHire), `docs/00–06`, plan từng service, `PORTING.md`.
- Chép từ NexisHire commit `a910279`: `packages/shared` (đổi tên `@collectflow/shared`, bỏ `reminders/`), harness (11 file),
  eval (`runner.py`, `metrics.py`), `llm_gateway.py`. Quét chuỗi bí mật: không có.
- Kiểm: `docker compose config` hợp lệ; `git check-ignore` không nuốt thư mục code.

## 3. Đề xuất của Claude (chưa chốt ⇒ Q trong docs/06)

- **Q2, Rule Engine một bản ở core-service**: core giữ dữ liệu tiền; agent gọi qua REST; core chạy lại lúc duyệt/phát hành.
  Lý do: bài học NexisHire "thứ gì có hai hiện thực thì sẽ lệch nhau âm thầm".
- Thêm tool `check_rules` (ngoài 8 tool mục 6.3) để pha Verify dùng đúng Rule Engine; thêm bảng `Adjustment` vì công thức số dư
  ở UC05 cần "điều chỉnh đã duyệt" mà mục 7.1 không có thực thể này.
- Ca CF-1004 (PENDING) thêm vào dữ liệu demo (bản HTML có trạng thái "Chờ xác minh").
- Q6 (LLM), Q10 (loại doanh nghiệp), Q11 (MoMo Sandbox): **không đề xuất**, chờ chủ dự án.

## 4. Còn mở

Xem `TINH_THE.md` §0 và `INDEX.md` §2.
