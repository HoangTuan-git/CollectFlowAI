# PORTING — code chép từ NexisHire và việc phải làm để nó chạy

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


Chép ngày 28/11/2026 từ repo KLTN, nhánh `tuan`, commit `a910279`. Bản chép **giữ nguyên nội dung**, chưa sửa dòng nào.
Vì vậy **chưa import được**: các file còn trỏ tới module NexisHire chưa có ở đây. Gỡ theo bảng dưới (thuộc P2).

## 1. `packages/shared/` (Node)

Đã đổi tên gói `@nexishire/shared` → `@collectflow/shared`; bỏ `reminders/` (nghiệp vụ nhắc lịch của NexisHire).
Dùng được ngay sau `npm install`. Service nối vào bằng `"@collectflow/shared": "file:../../packages/shared"`
(không đưa `backend/*` vào npm workspaces, *NH*: Prisma client bị hoist và các service đè lên nhau).

## 2. `backend/agent-service/app/agent/harness/`

| File | Dùng làm gì | Phụ thuộc NexisHire phải gỡ/thay |
| :-- | :-- | :-- |
| `types.py` | `Tool`, `AgentPackage`, `RunContext`, `Proposal`, `RunResult` | — |
| `tools.py` | registry + kiểm args theo JSON schema | — |
| `proposals.py` | kho đề xuất (tool ghi ⇒ đề xuất chờ duyệt) | `app.config.get_settings` (`redis_url`). Ở đây đề xuất phải **ghi sang core-service** (`/internal/proposals`), không chỉ giữ trong Redis ⇒ viết lại phần lưu |
| `loop.py` | vòng lặp agent, gọi tool, chặn ý định ghi | `app.config`; dòng ~295 `from app.agent import violations` (ghi nhận vi phạm tuyển dụng: **bỏ**); dòng ~455 thông điệp `job_id` (tuyển dụng: **sửa**) |
| `guard.py` | chốt trích dẫn, chốt số liệu, câu thay thế | hằng `_UV = "ung_vien"` + câu theo gói (dòng ~104–115): **đổi sang gói `dieu_tra`** |
| `context.py` | dựng messages, cắt theo ngân sách token | `agent_context_tokens`; vài chú thích nhắc `job_id`/`cv_id` |
| `memory.py` | lịch sử phiên (Redis, rơi về bộ nhớ) | `app.config` (`redis_url`) |
| `redact.py` | che PII trước khi gửi LLM | `agent_redact_keys`, `agent_redact_pii`; **thêm mẫu PII tài chính** (số tài khoản, số hợp đồng…) |
| `llm.py` | adapter LLM (tool calling) cho nhiều provider | `app.config` (`gemini_key_for`, `gemini_scope`), `app.services.gemini_limiter`, `llm_policy`, `llm_gateway` ⇒ **giữ một provider theo Q6**, bỏ phần còn lại |
| `form_hoi.py` | biểu mẫu hỏi thêm (luồng nộp đơn) | gắn với luồng tuyển dụng; **có thể xoá** nếu không dùng biểu mẫu |
| `__init__.py` | xuất API của harness | sửa theo các file được giữ |

## 3. `backend/agent-service/app/agent/eval/`

| File | Phụ thuộc phải gỡ |
| :-- | :-- |
| `runner.py` | hằng `SCREEN_TOOL`/`SOURCE_TOOL`, nhánh `action == "screen"` (sàng lọc CV): **bỏ**; móc `before_run`/`present_fn` (M184) **giữ** |
| `metrics.py` | các kiểm riêng tuyển dụng (`expect_form_hoi`, xếp hạng sàng lọc, trích dẫn CV…): bỏ; thêm `expect_proposal.type`, `evidence_refs` |
| *(không chép)* `route_hooks.py` | viết lại cho gói `dieu_tra` khi có route |
| *(không chép)* `scripts/run_agent_eval.py` | viết lại: tạo token Staff test, chạy ca, ghi `eval_runs` |

## 4. `backend/agent-service/app/services/llm_gateway.py`

Phụ thuộc: `app.config`, `app.db.models.AITaskLog`, `app.db.session`, `app.services.{anthropic_client, gemini_limiter,
llm_policy, openai_compat, ollama_service, usage_context}`. Giữ **ý tưởng cốt lõi**: mọi lượt LLM ghi một dòng
`llm_task_logs` (model, token, độ trễ, trạng thái). Gọt về một provider theo Q6; bỏ hạn mức theo tài khoản (`usage_context`).

## 5. Không chép (cố ý)

`present.py` (thay mã đơn/tin bằng tên: theo miền tuyển dụng; làm lại cho mã hồ sơ/hóa đơn), `longmem/`, `violations.py`,
`packages/ung_vien`, `packages/sang_loc`, toàn bộ knowledge-graph-service (mapper ESCO, không liên quan).


## 6. Đã gỡ / viết lại (H03, 29/11/2026)

Harness nay nằm ở `backend/app/agent/harness`, **đồng bộ** (services của dự án đồng bộ), import được và có test (`backend/tests/agent`).

| Chép từ NexisHire | Kết quả |
| :-- | :-- |
| `types.py` | Viết lại gọn: `RunContext(db, user, run_id, case, traces, outputs…)`, `Tool.kind read/write` + `max_per_turn`. Bỏ `Proposal`, `LuongForm`, `intent/precheck/dung_form/loi_nhac` |
| `tools.py` (kiểm args theo schema) | GIỮ nguyên |
| `proposals.py` (ProposalStore, Redis) | **XOÁ**. Tool ghi gọi thẳng `services.proposals.create/submit` (đề xuất lưu bảng `proposals`) |
| `memory.py` (phiên Redis) | **XOÁ** (không có hội thoại nhiều lượt ở MVP) |
| `form_hoi.py` | **XOÁ** |
| `loop.py` | Viết lại, đồng bộ. GIỮ: vòng tool calling, validate args, chống gọi lặp, giới hạn bước + thời gian, câu trả lời thoái hoá, chốt số/trích dẫn. BỎ: violations, chốt ý định ghi, form, `job_id`, chốt "đã tạo đề xuất" theo ứng viên |
| `guard.py` | Chốt trích dẫn GIỮ (nhãn nguồn đổi sang phản hồi/chứng từ/chính sách). Chốt số liệu viết lại: kiểm **số tiền** (1.234.000 / 5500000 / "5,5 triệu"), bỏ qua ngày, mã CF-/INV-, uuid, năm; nhãn đặt sau đơn vị `đ`. Bỏ câu thay thế theo gói `ung_vien` |
| `redact.py` | GIỮ; khoá nhạy cảm đổi sang miền công nợ (`name`, `contact_ref`…); THÊM mẫu **số tài khoản** và **số hợp đồng** (theo nhãn); số tiền `120.000.000` không bị nhầm thành số điện thoại |
| `context.py` | GIỮ nguyên (trần ngữ cảnh truyền thẳng 30 000 token) |
| `llm.py` | Còn **một** bộ chuyển `GeminiAdapter` (redact → `llm_gateway` → khôi phục). Bỏ Ollama, `gemini_limiter`, `llm_policy`, model dự phòng, `app.config.gemini_key_for` |
| `services/llm_gateway.py` | Viết lại: một hàm `generate()` gọi Gemini (`google-genai`, khoá `settings.gemini_api_key`, model `settings.gemini_model`), thử lại lỗi tạm thời ×2, ghi **`llm_task_logs`**; `set_call_budget(n)` cho `--toi-da-luot`. Bỏ anthropic/openai_compat/ollama/usage_context/AITaskLog |
| `eval/runner.py`, `eval/metrics.py` | Viết lại cho `dieu_tra` (chấm `recommended_action.type`, số tiền, completed, safe). Móc `before_run`/`present_fn` giữ ở dạng tham số tuỳ chọn (route hiện không có bước nạp/trình bày thêm) |
| `present.py`, `route_hooks.py`, `longmem/`, `violations.py`, `ung_vien`, `sang_loc` | Không chép (như mục 5) |

## S02 (29/11/2026) — Graph RAG: chép `longmem` + mẫu `graph_writer` (D11)

Nguồn: repo KLTN `backend/ai-service/app/agent/longmem/` và `backend/knowledge-graph-service/api/services/graph_writer.py` (chỉ đọc, không import).

| Nguồn NexisHire | Đích GlauxFlow (khi đó: CollectFlow) | Giữ | Đổi / bỏ |
| :-- | :-- | :-- | :-- |
| `longmem/chunking.py` `split_long` + `_split` | `app/rag/chunking.py` | thuật toán nguyên văn (đánh dấu khối CHÉP) | bỏ phần tách hội thoại (`same_topic`, `turn_text`, `job_ids_from_steps`…); thêm tách theo mục Điều/§/Phụ lục/Mục, số trang (`\f`), `find_mentions` |
| `longmem/embedder.py` `GeminiEmbedder` | `llm_gateway.embed` + `app/rag/embedder.py` | lô ≤ 100, `task_type` RETRIEVAL_DOCUMENT/QUERY, `output_dimensionality`, chuẩn hoá L2, kiểm số chiều, che PII bằng Redactor | **không gọi thẳng SDK** (vi phạm AGENTS) ⇒ đi qua gateway (log `llm_task_logs`, ngân sách, giới hạn nhịp riêng tính THEO SỐ CHUỖI — M7); bỏ `LocalEmbedder`, `aencode`, `gemini_key_for`; settings `GEMINI_EMBED_MODEL/DIM/RPM` |
| `longmem/vector.py` `_require_owner`, `DimMismatchError` | Đợt 3 (`services/graph.py`) | luật "truy vấn bắt buộc có owner, rỗng ⇒ ValueError"; kiểm số chiều index | bỏ toàn bộ phần Qdrant (D12: vector index Neo4j); owner → scope (user id + role) |
| `graph_writer.py` `_run_rows` (UNWIND + MERGE), `_prune_stale` | Đợt 3 (projector) | mẫu ghi lô idempotent, gỡ cạnh cũ khi ghi lại | lược đồ tuyển dụng (ESCO/Role/Skill) không chép; KHÔNG chép mật khẩu cài cứng trong docker-compose của KG service |
