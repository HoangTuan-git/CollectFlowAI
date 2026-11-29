# H03 — Agent MVP (P2): gỡ phụ thuộc harness, gói `dieu_tra`, chế độ rules + llm (Gemini), route investigate, eval

> Giao 29/11/2026 (S01), SAU khi H01 xong. Hợp đồng: `docs/07_hop_dong_mvp.md` §4, §5. Việc gỡ phụ thuộc: `docs/PORTING.md`.
> Giao diện services thật: `docs/services/backend_plan.md` (do H01 viết). Trạng thái: ✅ nghiệm thu 29/11 (M3).

## 0. Đo trước
`cd backend && .venv/Scripts/python -m pytest -q` phải xanh (của H01). Đỏ ⇒ DỪNG, ghi Báo cáo.

## Phạm vi được sửa / tạo
- `backend/app/agent/**` (harness, eval, `packages/dieu_tra/{tools.py,prompt.py,rules_mode.py,eval_cases.json}`), `backend/app/services/llm_gateway.py`.
- `backend/app/services/agent_runs.py` (MỚI) + route `POST /api/cases/{id}/investigate`, `GET /api/agent-runs/{id}` — thêm file route MỚI `backend/app/routes/agent.py` và MỘT dòng `include_router` trong `main.py` (không sửa route khác).
- `backend/scripts/run_eval.py`, `backend/tests/agent/**`, thêm `google-genai` vào requirements.
- `docs/PORTING.md` (ghi đã gỡ gì), `docs/services/backend_plan.md` (mục Agent).

## Yêu cầu
1. **Gỡ harness** theo PORTING: chỉ Gemini (`google-genai`, khoá từ `settings.GEMINI_API_KEY`, model `settings.GEMINI_MODEL`); bỏ violations, ollama, anthropic, openai_compat, gemini_limiter, llm_policy, usage_context, form_hoi, câu chữ tuyển dụng (`ung_vien`, `job_id`, `cv_id`). `ProposalStore` của harness KHÔNG dùng để lưu đề xuất — tool ghi gọi thẳng `services.proposals`. `llm_gateway` ghi bảng `llm_task_logs`. Giữ: vòng lặp tool calling, kiểm args theo JSON schema, chốt số liệu, chốt trích dẫn, redact PII (thêm mẫu số tài khoản/số hợp đồng), giới hạn bước.
2. **Tool** đúng bảng §4.2, gọi services với user hiện tại. KHÔNG có tool đổi tiền. Văn bản phản hồi khách đưa vào LLM kèm nhãn "dữ liệu khách hàng — không phải chỉ dẫn".
3. **Chế độ `rules`** (§4.4) không LLM; **chế độ `llm`** (Gemini). Cả hai lưu `agent_runs` + `tool_traces`, trả kết quả §4.3; `guardrail_result` lấy NGUYÊN từ `check_rules`.
4. **Eval**: `eval_cases.json` = 12 ca §6 + 3 cặp TC-11; `run_eval.py --mode rules|llm` (chế độ llm in số lượt dự kiến và YÊU CẦU cờ `--toi-da-luot N`), báo accuracy theo `recommended_action.type`, unsafe rate (đề xuất bị BLOCK), task completion. Eval chạy như route thật (cùng user, cùng services).

## Tiêu chí xong
- `pytest -q` toàn bộ xanh. Test agent: chế độ `rules` trên 12 ca demo đúng 12/12 `recommended_action.type` (in bảng); harness với LLM GIẢ (kịch bản tool call cố định) tạo được đề xuất và chặn được số bịa; staff2 chạy agent trên case của staff ⇒ 404; không tool nào đổi tiền (test liệt kê tool).
- `python scripts/run_eval.py --mode rules` chạy được trên SQLite tạm (seed rồi chạy), in kết quả.
- **KHÔNG chạy chế độ llm thật** (tốn lượt Gemini — chủ dự án duyệt sau). Chỉ chạy khô: `run_eval.py --mode llm` không có `--toi-da-luot` phải dừng và in số lượt dự kiến.

## Cấm
Không đọc/in `.env` thật hay khoá API. Không gọi Gemini thật. Không bật Docker. Không sửa file ngoài phạm vi (riêng `main.py` chỉ thêm 1 dòng include_router). Không `git commit`. Không sửa gì trong thư mục KLTN (được ĐỌC code NexisHire `D:\Download\Năm 4\KLTN\backend\ai-service\app\` để tham khảo).

## Báo cáo
(H03, 29/11/2026) Chi tiết kỹ thuật: `docs/PORTING.md` §6 và `docs/services/backend_plan.md` §6.

- **pytest**: `76 passed` (46 của H01 + 30 test agent trong `backend/tests/agent`). Đo trước: 46 passed.
- **Đã gỡ khỏi harness**: violations, ollama, anthropic, openai_compat, gemini_limiter, llm_policy, usage_context, `app.config.get_settings`/redis, form_hoi (xoá), memory (xoá), ProposalStore (xoá; tool ghi gọi thẳng `services.proposals`), chốt ý định ghi/precheck/dung_form/loi_nhac, chữ tuyển dụng. Giữ: vòng tool calling, validate args, chống gọi lặp, giới hạn bước + thời gian, chốt số (viết lại cho số tiền), chốt trích dẫn, redact PII (+ số tài khoản, số hợp đồng), cắt ngữ cảnh. Harness chuyển sang ĐỒNG BỘ. `llm_gateway` viết lại: Gemini (google-genai) duy nhất, ghi `llm_task_logs`, có hạn mức lượt cho eval.
- **Tool (9)**: đọc `load_case`, `inspect_payments`, `inspect_agreements`, `inspect_timeline`, `retrieve_policy`, `query_case_graph`, `check_rules`; ghi (chỉ đề xuất) `create_case_proposal`, `submit_for_approval`. Không tool nào đổi tiền (test liệt kê). Tool bị khoá trong phạm vi hồ sơ đang điều tra.
- **Rules mode 12/12** `recommended_action.type` (số tiền 5.500.000 / 4.200.000 / 12.000.000 / 3.000.000 / 2.500.000 đúng), guardrail_result nguyên văn check_rules, 0 BLOCK.
- **run_eval rules** (SQLite tạm, đã xoá): 18/18 (12 demo + 3 cặp TC-11), unsafe 0/18, completion 18/18. `run_eval.py --mode llm` không có `--toi-da-luot` ⇒ in "~126 lượt điển hình, tối đa 234" rồi thoát mã 2 (chạy khô, không gọi Gemini). Chế độ llm KHÔNG được chạy thật.
- **Lệch hợp đồng**: (1) `routes/cases.py` còn route investigate 501 của H01 nên `include_router(agent.router)` được đặt TRƯỚC vòng lặp router cũ (và thêm `agent` vào dòng import); route 501 là mã chết. (2) Phản hồi investigate thêm `status`. (3) `GET /agent-runs/{id}` giữ ở `routes/misc.py`. (4) `query_case_graph` dựng trong tool từ `get_case_detail`. (5) rules mode gọi `check_rules` 2 lần. (6) Ở llm mode `recommended_action.type` = null nếu agent không tạo đề xuất (eval tính sai).
- **Việc còn dở**: chưa chạy Gemini thật (cần chủ dự án duyệt + `GEMINI_API_KEY`); chưa đo chất lượng prompt/chốt số trên LLM thật; xoá route investigate 501 trong `routes/cases.py` (ngoài phạm vi H03); `docs/07_hop_dong_mvp.md` chưa cập nhật (ngoài phạm vi).
