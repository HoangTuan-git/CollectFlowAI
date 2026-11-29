# 00 — Tổng quan kiến trúc (MONOLITH, từ 29/11/2026 — D1′)

> Chi tiết để code: **`07_hop_dong_mvp.md`** (dữ liệu, Rule Engine, API, agent, dữ liệu demo). File này chỉ là bản đồ.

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
| CollectFlow AI Agent | `backend/app/agent/` (chế độ `llm` = Gemini, `rules` = baseline) |
| LLM Provider Adapter | `backend/app/services/llm_gateway.py` + `app/agent/harness/llm.py` |
| KG + RAG | KG-lite (quan hệ SQL) + tra chính sách bằng từ khoá theo hiệu lực (MVP); KG/RAG thật để P3 |
| MoMo Adapter | `backend/app/services/payments.py` (Mock) |

Luồng end-to-end (PDF mục 5.2): Rule Engine tính số dư/quá hạn → staff chọn case → `POST /cases/{id}/investigate` (agent gọi tool) → agent tạo đề xuất DRAFT + gửi duyệt → người có quyền duyệt (Rule Engine chạy lại) → `POST /payment-requests` (Mock) → callback mock (idempotent) → số dư + trạng thái case cập nhật.

Chưa có (cố ý): gửi email/SMS, ERP/CRM thật, MoMo Sandbox, SSO/MFA, Neo4j/Qdrant.
