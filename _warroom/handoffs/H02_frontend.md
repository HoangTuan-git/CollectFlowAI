# H02 — Frontend MVP: React + Vite + TS + Tailwind, 9 màn hình

> Giao 29/11/2026 (S01), SAU khi H01 xong. Hợp đồng: `docs/07_hop_dong_mvp.md` §3 (API) + `docs/01_use_case.md` (bảng màn hình) + `docs/services/frontend_plan.md`.
> **Schema response thật: đọc OpenAPI của backend** (`backend/app/schemas/*` + chạy `uvicorn` local rồi lấy `/openapi.json`). Trạng thái: ✅ nghiệm thu 29/11 (M2).

## 0. Đo trước
- `node --version` (≥ 20), `npm --version`. Backend H01: `cd backend && .venv/Scripts/python -m pytest -q` phải xanh; nếu đỏ ⇒ DỪNG, ghi Báo cáo.
- Chạy backend local trên SQLite tạm để lấy OpenAPI và thử tay: `DATABASE_URL=sqlite:///./dev_tmp.db`, `alembic upgrade head`, `DEMO_PASSWORD=<giá trị tạm tự đặt>` `python scripts/seed_demo.py`, `uvicorn app.main:app --port 8000`. Xoá `dev_tmp.db` khi xong.

## Tận dụng code đã xây (chủ dự án yêu cầu)
Được ĐỌC (không sửa) frontend NexisHire ở `D:\Download\Năm 4\KLTN\frontend\` để chép **hạ tầng** (cấu hình Vite/Tailwind/TS, client API có JWT + xử lý 401, context đăng nhập, khung layout sidebar, component nút/bảng/badge). KHÔNG chép nghiệp vụ tuyển dụng, tên thương hiệu, logo, chuỗi "NexisHire".

## Phạm vi được sửa / tạo
`frontend/**` (package.json, vite.config.ts có proxy `/api` → `http://localhost:8000`, tsconfig, index.html, src/**), `frontend/Dockerfile`, `docs/services/frontend_plan.md` (cập nhật: cấu trúc thực tế, cách chạy).

## Màn hình (vai trò theo docs/01) — tiếng Việt
1. Đăng nhập. 2. Tổng quan (KPI từ `/dashboard`). 3. Hồ sơ công nợ: danh sách + lọc, trang chi tiết (số dư, đánh giá Rule Engine, payments, agreements, disputes, phản hồi, chứng cứ, đề xuất, timeline; thêm phản hồi có ô "khách khai đã trả"; thêm chứng cứ).
4. AI Agent Workspace: chọn case, ô câu hỏi, chọn chế độ (LLM / Quy tắc), nút "Bắt đầu điều tra" (chờ ≤ 90 s, hiện đang chạy), hiện tool trace từng bước, kết quả (finding, evidence_refs, uncertainties, recommended_action, guardrail_result), đề xuất đã tạo. Ghi rõ nhãn "Agent đã thực thi (Gemini)" hay "Chế độ quy tắc".
5. Phê duyệt: hàng đợi PENDING_APPROVAL, duyệt/từ chối, hiện lỗi 403/409 từ backend (vượt hạn mức).
6. Thanh toán thử: tạo payment request từ đề xuất APPROVED, bấm giả lập SUCCESS/FAILED/PENDING (callback mock), hiện rõ trạng thái — KHÔNG để người dùng hiểu "đã tạo link = đã thu tiền".
7–10 (admin): Chính sách & phiên bản (tạo, duyệt, thu hồi; ô tìm thử `/policies/search` với ngày hiệu lực) · Nguồn dữ liệu (upload CSV theo entity, hiện lỗi theo dòng) · Nhật ký (audit) · Cài đặt (người dùng + hạn mức duyệt).
Ẩn menu theo vai trò chỉ để tiện; backend vẫn chặn. Không có nút "đổi vai trò".

## Tiêu chí xong
- `npm install && npm run build` thành công, 0 lỗi TypeScript.
- Thử tay với backend local (ghi Báo cáo từng bước đạt/không): đăng nhập staff → thấy đúng case của mình → mở CF-1001 thấy số dư 5.500.000 → chạy agent chế độ **Quy tắc** (nếu H03 chưa xong thì nút báo lỗi rõ ràng, không treo) → duyệt đề xuất (admin) → tạo payment request → callback SUCCESS → case RESOLVED; staff duyệt CF-1010 ⇒ thấy thông báo vượt hạn mức.

## Cấm
Không đọc/in `.env` thật hay khoá. Không gọi LLM (chế độ LLM trong UI chỉ gọi backend; không bấm khi thử). Không bật Docker. Không sửa `backend/**` (thấy lỗi backend ⇒ ghi Báo cáo). Không `git commit`. Không sửa gì trong thư mục KLTN.

## Báo cáo
**Môi trường:** node v22.18.0, npm 10.9.3. Backend `pytest -q`: 46 passed (trước khi bắt đầu).
**File chính:** `frontend/{package.json,vite.config.ts,tsconfig.json,index.html,Dockerfile,nginx.conf}`, `frontend/src/{main,App}.tsx`, `src/api/{client,types}.ts`, `src/auth/AuthContext.tsx`, `src/layouts/AppLayout.tsx`, `src/components/{ui,domain}.tsx`, `format.ts`, 10 trang dưới `src/pages/**` (chi tiết: `docs/services/frontend_plan.md`).
**Build:** `npm install && npm run build` (tsc --noEmit + vite build) thành công, 0 lỗi TypeScript; bundle JS 315 kB (gzip 96 kB).
**Thử tay** (backend SQLite tạm `dev_tmp.db`, as_of 2026-11-30, lái bằng HTTP qua proxy Vite :5173; không phải trình duyệt):
- Đăng nhập staff OK, sai mật khẩu → 401 thông báo tiếng Việt: ĐẠT. staff thấy 12 case, staff2 thấy 0, staff gọi /admin/users → 403: ĐẠT.
- CF-1001: số dư 5.500.000, khuyến nghị collect_remaining: ĐẠT.
- Chạy agent chế độ Quy tắc: `POST /cases/{id}/investigate` trả 501 "Agent điều tra chưa được cài đặt (H03)" (H03 chưa xong) → UI hiện thông báo rõ, không treo: KHÔNG THỬ ĐƯỢC end-to-end (chờ H03). Phần hiển thị kết quả/trace agent mới kiểm bằng build + đọc schema, chưa có dữ liệu thật.
- Thay bằng đề xuất thủ công (POST /proposals + submit): ĐẠT. Staff duyệt 5,5 triệu → 403 "Vượt hạn mức duyệt: 5.500.000đ > 5.000.000đ": ĐẠT. Admin duyệt → APPROVED: ĐẠT.
- Tạo payment request → ISSUED (MOCK-…); tạo lần hai → 409: ĐẠT. Callback PENDING → case IN_PAYMENT, số dư vẫn 5.500.000; SUCCESS → SUCCEEDED, số dư 0, case RESOLVED; SUCCESS lần hai → idempotent=true, không cộng lần hai: ĐẠT.
- Staff duyệt CF-1010 (12 triệu) → 403 vượt hạn mức; audit có approve_blocked: ĐẠT. Tìm chính sách as_of=2025-06-01 → rỗng + ly_do khong_co_dieu_khoan_hieu_luc: ĐẠT.
- Dev server Vite: trang /login render đúng bằng Chrome headless; 20/20 module nguồn trả 200; proxy /api → backend hoạt động. Các trang sau đăng nhập CHƯA được nhìn bằng trình duyệt thật.
**Lỗi backend / lưu ý:** không thấy lỗi backend. (1) Cổng 8000 máy này đang bị một app khác (NexisHire cũ) chiếm nên tôi chạy backend ở 8011 và đặt `VITE_PROXY_TARGET`; mặc định vite.config vẫn trỏ 8000. (2) `docker-compose.yml` truyền `VITE_API_URL` cho frontend nhưng image nginx không dùng (xem frontend_plan mục lưu ý).
**Việc còn dở:** thử UI end-to-end của AgentWorkspace khi H03 xong; xem bằng trình duyệt thật các trang sau đăng nhập; chưa build image Docker (cấm bật Docker); chưa có test tự động frontend. Thêm ngoài phạm vi liệt kê: form "Tạo đề xuất thủ công" + nút "Gửi duyệt" ở chi tiết hồ sơ.
