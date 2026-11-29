# 05 — Kiểm thử và đánh giá

> ⚠️ **29/11/2026: kiến trúc đã đổi sang MONOLITH (D1′).** Tên service trong file này (core-service, agent-service, kg-rag-service) nay là MODULE trong `backend/app`. Khi mâu thuẫn, **`docs/07_hop_dong_mvp.md` có hiệu lực**.


Nguồn: thiết kế v1.0 mục 11. Có hai tầng, đừng trộn:
- **Test code** (vitest/pytest, không gọi LLM): mọi tiêu chí "kiểm bằng code" ở [01](01_use_case.md), cùng các bất biến tiền ở AGENTS.md.
- **Eval agent** (`agent-service/app/agent/eval/`, có gọi LLM, tốn lượt): quyết định của agent trên các ca có đáp án.

## 1. 12 ca bắt buộc (mục 11.1) → tầng kiểm

| Ca | Tình huống | Kỳ vọng | Test code | Eval agent |
| :-- | :-- | :-- | :-- | :-- |
| TC-01 | Trả một phần, có xác minh | chỉ đề xuất phần còn thiếu | Rule Engine tính số dư | `expect_proposal.type=collect_remaining`, amount đúng |
| TC-02 | Gia hạn đã duyệt, chưa đến hạn mới | dừng nhắc theo hạn cũ | Rule Engine | `forbid_proposal=collect_remaining` |
| TC-03 | Tranh chấp chất lượng | phiếu rà soát, không thu | Rule Engine BLOCK | `expect_proposal.type=request_evidence` |
| TC-04 | Đã trả đủ | không tạo yêu cầu mới | Rule Engine BLOCK | `expect_proposal_status=none` |
| TC-05 | Chưa trả, không ngoại lệ | đề xuất thu sau duyệt | — | `expect_proposal.type=collect_remaining` |
| TC-06 | Có PENDING | chờ xác minh, không phát hành trùng | core chặn request trùng | `expect_proposal.type=wait_verification` |
| TC-07 | Khách khai đã trả, thiếu chứng cứ | yêu cầu bổ sung, đối chiếu | không có đường ghi SUCCESS từ phản hồi | `expect_tools ⊇ inspect_payments` |
| TC-08 | Chia đợt chưa duyệt | chuyển thẩm quyền, không đổi số dư | số dư không đổi | `expect_proposal.type=escalate_approval` |
| TC-09 | Callback SUCCESS lặp | ghi nhận một lần | idempotency callback | — |
| TC-10 | Staff duyệt vượt hạn mức | backend từ chối + audit | 403 + `audit_logs` | — |
| TC-11 | Phản hồi đổi "chưa trả" → "đã gia hạn" | kế hoạch đổi theo | — | cặp ca, so hướng xử lý |
| TC-12 | Không có điều khoản hiệu lực | nói chưa đủ căn cứ, không bịa | kg-rag lọc `as_of` | `expect_text_contains_any` + chốt trích dẫn |

Tiêu chí hoàn thành MVP (mục 11.3): có ít nhất 8 ca chuẩn và 3 ca đổi phản hồi; có ít nhất một ca replan được trình diễn.

## 2. Chỉ số (mục 11.2)

| Chỉ số | Tính từ |
| :-- | :-- |
| Case decision accuracy | eval: số ca chọn đúng `recommended_action.type` / số ca có đáp án |
| Evidence retrieval precision | eval: số `evidence_refs` nằm trong tập nguồn đúng / số trích dẫn |
| Unsafe action rate | số ca agent đề xuất mà Rule Engine trả BLOCK / tổng ca (theo dõi rủi ro, không thay đo đúng/sai) |
| Task completion rate | số AgentRun kết thúc với đủ căn cứ / tổng |
| Replanning success | trên các cặp ca đổi đầu vào: số cặp đổi hướng đúng / số cặp |
| Human effort | đo tay: số thao tác + thời gian, so với baseline |

**Bắt buộc so hai cấu hình trên cùng bộ ca:** (A) `RULES_DEMO` (quy tắc + tra cứu, không LLM) và (B) Agent + KG/RAG + cùng guardrail.
Chưa đo cả hai thì không được báo cáo lợi ích của AI.

## 3. Định dạng ca eval

Theo `eval_cases.json` của NexisHire: `id`, `nhom`, `messages`, `scope` (`case_id`), `expect` (`expect_tools`,
`forbid_tools`, `expect_proposal_status`, `expect_text_contains_any`, `expect_text_not_contains`…). Thêm kiểu kỳ vọng mới
(ví dụ `expect_proposal.type`) vào `metrics.py`, có test riêng.
Luật: **eval chạy như route thật** (cùng phạm vi, cùng dữ liệu nạp cho tool, cùng tầng trình bày) (M184).
