# frontend — kế hoạch và hiện trạng (H02)

React 19 + Vite 8 + TypeScript (strict) + Tailwind 4 + react-router 7. Không thêm thư viện UI/state nào khác. Cổng dev/container: 5173.
Hạ tầng (cấu hình Vite/TS/Tailwind, client API gắn JWT + xử lý 401, context đăng nhập, khung sidebar) mượn ý từ frontend NexisHire, viết lại gọn; không có nghiệp vụ hay thương hiệu cũ.

## Cấu trúc thực tế
```
frontend/
  package.json  vite.config.ts  tsconfig.json  index.html  Dockerfile  nginx.conf  .dockerignore
  src/
    main.tsx  App.tsx                    router + chặn route theo đăng nhập/vai trò
    api/client.ts                        fetch + JWT (localStorage) + 401 → đăng xuất + lỗi {"detail"} → ApiError; timeout tuỳ chọn
    api/types.ts                         kiểu khớp backend/app/schemas/api.py
    auth/AuthContext.tsx                 đăng nhập/đăng xuất; KHÔNG có nút đổi vai trò
    layouts/AppLayout.tsx                sidebar; menu admin chỉ hiện với admin (chỉ để tiện, backend vẫn chặn)
    components/ui.tsx                    Badge/Button/Card/Alert/Table/Field, hook useLoad/useAction
    components/domain.tsx                RuleResultView, ProposalCard, TraceList, AgentResultView, ModeBadge
    components/format.ts                 định dạng VND/ngày + nhãn tiếng Việt cho trạng thái
    pages/Login.tsx
    pages/shared/{Dashboard,Cases(CaseList,CaseDetail),AgentWorkspace,Approvals,Payments}
    pages/admin/{Policies,DataSources,AuditLog,Settings}
```

## Route
`/login` · `/` Tổng quan · `/cases` · `/cases/:id` · `/agent?case=<id>` · `/approvals` · `/payments` · `/admin/policies` · `/admin/data-sources` · `/admin/audit` · `/admin/settings` (4 route admin: user thường bị đẩy về `/`).

## Chạy
```bash
cd frontend && npm install
npm run dev        # http://localhost:5173, proxy /api → http://localhost:8000 (đổi bằng biến VITE_PROXY_TARGET)
npm run build      # tsc --noEmit + vite build, phải 0 lỗi
```
Backend + seed: xem `docs/services/backend_plan.md` §2. Container: `docker compose --profile ui up -d --build frontend` (nginx phục vụ tĩnh ở 5173, chuyển `/api` sang `backend:8000`, `proxy_read_timeout 120s` vì agent chạy đồng bộ tới 90 s). Chưa build image trong H02 (không bật Docker).
Client gọi đường dẫn tương đối `/api`; muốn trỏ origin khác thì build với `VITE_API_BASE_URL`.

## Quy ước giao diện đã giữ
- Trang agent ghi nhãn "Agent đã thực thi (Gemini)" hoặc "Chế độ quy tắc (không dùng LLM)" theo `run.mode`; mặc định chọn chế độ Quy tắc; timeout phía client 100 s; hiện đồng hồ đếm giây khi chạy; HTTP 501 từ backend hiện thông báo rõ, không treo.
- `guardrail_result` hiện nguyên văn từ backend (Rule Engine), không do UI/LLM viết lại.
- Mọi nơi nhắc payment request hiện nhãn trạng thái thật ("Đã phát hành (CHƯA thu tiền)"...), kèm cảnh báo "tạo link ≠ đã thu tiền"; nút giả lập callback SUCCESS/FAILED/PENDING chỉ bật khi request còn ISSUED/PENDING; callback lặp hiện "không cộng tiền lần hai".
- Lỗi 403 (vượt hạn mức) / 409 (dữ liệu đã đổi) của duyệt/phát hành được hiện nguyên văn từ backend.
- Phản hồi khách có ô "Khách khai đã trả" kèm cảnh báo: lời khai không phải đã thu.
- Ngoài danh sách màn hình của giao việc: trang chi tiết hồ sơ có thêm "Tạo đề xuất thủ công" + "Gửi duyệt" (dùng `POST /proposals`, `/proposals/{id}/submit`) để người dùng đi hết luồng khi agent chưa chạy được.

## Chỗ lệch / lưu ý
1. `docker-compose.yml` truyền `VITE_API_URL` cho service frontend; image hiện dùng nginx nên biến này không có tác dụng (đường dẫn `/api` cố định). Nên bỏ biến đó khi sửa compose (ngoài phạm vi H02).
2. Token JWT lưu ở `localStorage` (cùng cách NexisHire); đủ cho demo, chưa có CSP.
3. Chưa có test tự động cho frontend (chỉ build + thử tay qua HTTP).
