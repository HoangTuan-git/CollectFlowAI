# 00 — Tổng quan kiến trúc (MONOLITH, từ 29/11/2026 — D1′)

> Chi tiết để code: **`07_hop_dong_mvp.md`** (dữ liệu, Rule Engine, API, agent, dữ liệu demo). File này chỉ là bản đồ.
> ⚠️ Sơ đồ khối dưới đây là bản MONOLITH; kiến trúc đang chạy từ 01/12 là microservices (D15) — xem `08_kien_truc_microservices.md`.

## Hướng đề tài và người dùng

**Hướng đề tài:** Trợ lý AI (Trợ lý thanh toán) + Chống lừa đảo. Tên dự án: **GlauxFlow** (tên cũ CollectFlow AI, đổi ngày 03/12/2026; định danh nội bộ `collectflow*` giữ nguyên).

| Tác nhân | Có tài khoản? | Làm gì |
| :-- | :-- | :-- |
| Admin | có (đăng nhập) | quản trị dữ liệu, chính sách, người dùng; duyệt ngoài hạn mức |
| Finance Staff | có (đăng nhập) | hồ sơ được giao, chạy Agent, duyệt trong hạn mức, duyệt thư giải trình, tải biên lai khách gửi |
| Khách hàng của doanh nghiệp | **không cần tài khoản** | tự xác minh một yêu cầu thanh toán qua **cổng xác minh công khai** (mã/QR, chỉ đọc) — *đang hiện thực, 02/12* |

Khách không đăng nhập và không thấy hồ sơ công nợ; cổng xác minh chỉ trả lời "yêu cầu này có thật, còn hiệu lực không"
và không lộ thông tin khách (hợp đồng: `07_hop_dong_mvp.md` §9).

## Giá trị cho khách hàng của doanh nghiệp

Bản thiết kế v1.0 nhìn từ phía doanh nghiệp (thu đúng, không thu sai). Lớp hướng ra khách hàng (T1–T3, *đang hiện thực
02/12*) biến cùng các bất biến đó thành lợi ích khách cảm nhận được:

1. **Không bị đòi khoản đã trả.** Số dư chỉ tính từ giao dịch SUCCESS đã xác minh (B2); Rule Engine chặn phát hành yêu cầu
   cho khoản đã trả đủ, đang chờ xác minh hoặc trùng (UC10). Khoản khách đã trả và đã về sổ không bao giờ bị nhắc lại.
2. **Nhận giải trình minh bạch (T2).** Sau mỗi lượt điều tra có bản nháp thư giải trình ghép bằng code từ dữ liệu đã xác
   minh: đã nhận khoản nào, còn lại bao nhiêu, khoản khách báo nhưng chưa xác nhận (nêu rõ là chưa trừ). Nhân viên duyệt
   rồi tự gửi — hệ thống không tự gửi.
3. **Xác minh được yêu cầu thanh toán là thật (T1).** Mỗi yêu cầu thanh toán mang mã xác minh + QR; khách tra trên trang
   công khai trước khi chuyển tiền. Mã không tồn tại ⇒ cảnh báo "có thể giả mạo, đừng chuyển tiền" — chống kẻ gian giả
   danh doanh nghiệp gửi yêu cầu thanh toán.
4. **Biên lai được đối chiếu công bằng (T3).** Ảnh biên lai khách gửi được đối chiếu bằng code với sổ giao dịch, kết quả
   `KHOP` / `KHONG_KHOP_NGHI_GIA` / `CHO_XAC_MINH` kèm lý do; biên lai chỉ là chứng cứ, không tự đổi số dư (B1/B2), nên
   một biên lai giả không xoá được nợ, và một biên lai thật chưa về sổ được ghi nhận "chờ xác minh" chứ không bị bác bỏ.

```
Admin · Finance Staff
        │  (trình duyệt)
   frontend React (5173) ──HTTP /api──►  backend FastAPI (8000)  ──►  Postgres (collectflow_db)
                                          ├─ routes/      REST
                                          ├─ services/    nghiệp vụ (MỌI ghi dữ liệu đi qua đây)
                                          ├─ rules/       Rule Engine thuần (MỘT bản)
                                          ├─ agent/       harness + gói dieu_tra (tool gọi thẳng services)
                                          └─ services/llm_gateway.py ──► Gemini (mọi lượt LLM ghi llm_task_logs)
```

| Khối trong thiết kế PDF (mục 8.1) | Nằm ở |
| :-- | :-- |
| Internal Web UI | `frontend/` (9 màn hình) |
| Backend API, Approval & Audit | `backend/app/routes`, `services` |
| Rule Engine | `backend/app/rules/engine.py` |
| GlauxFlow AI Agent | `backend/app/agent/` (chế độ `llm` = Gemini, `rules` = baseline) |
| LLM Provider Adapter | `backend/app/services/llm_gateway.py` + `app/agent/harness/llm.py` |
| KG + RAG | KG-lite (quan hệ SQL) + tra chính sách bằng từ khoá theo hiệu lực (MVP); KG/RAG thật để P3 |
| MoMo Adapter | `backend/app/services/payments.py` (Mock) |

Luồng end-to-end (PDF mục 5.2): Rule Engine tính số dư/quá hạn → staff chọn case → `POST /cases/{id}/investigate` (agent gọi tool) → agent tạo đề xuất DRAFT + gửi duyệt → người có quyền duyệt (Rule Engine chạy lại) → `POST /payment-requests` (Mock) → callback mock (idempotent) → số dư + trạng thái case cập nhật.

Chưa có (cố ý): gửi email/SMS (thư giải trình T2 chỉ là bản nháp, nhân viên tự sao chép gửi), tài khoản cho khách hàng (khách chỉ dùng cổng xác minh công khai), ERP/CRM thật, MoMo Sandbox, SSO/MFA. *(Neo4j đã thêm từ S02 — D11/D12.)*
