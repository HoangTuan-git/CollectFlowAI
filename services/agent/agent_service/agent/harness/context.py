"""
context.py — dựng `messages` gửi LLM trong trần token của mô hình nhỏ (qwen3:4b = 4096).

NF2 (docs/95): lời dặn + tool ~800 · dữ liệu ~1800 · trả lời ~900 ⇒ phần gửi đi ≤
`agent_context_tokens - 900`. Quy tắc: KHÔNG cắt ngầm — kết quả tool quá dài thì rút gọn CÓ ĐÁNH DẤU
(`"…[đã rút gọn N mục]"`) để LLM (và người đọc vết) biết dữ liệu chưa đủ; lịch sử cũ bỏ dần từ cũ nhất.
"""

from __future__ import annotations

import json
import math
from typing import Any

from agent_service.agent.harness.types import Tool

CHARS_PER_TOKEN = 2.5     # tiếng Việt có dấu: ~2.5 ký tự/token (ước lượng, không có tokenizer)
# 21/11: khai báo công cụ (tên + mô tả + JSON schema) gần như toàn ASCII ⇒ ~4 ký tự/token. Đo trên cụm (ai_task_logs, gói ứng viên):
# phần công cụ ~5.600 token thật, trong khi 2,5 ký tự/token ước ~9.000 ⇒ trần ước lượng bị lấp đầy sớm (xem build_messages).
TOOL_CHARS_PER_TOKEN = 4.0
ANSWER_RESERVE = 900      # chừa cho câu trả lời của LLM
MIN_TOOL_CAP = 100        # không rút gọn một kết quả tool xuống dưới mức này


def estimate_tokens(text: str, chars_per_token: float = CHARS_PER_TOKEN) -> int:
    return math.ceil(len(text or "") / chars_per_token)


def _msg_tokens(m: dict) -> int:
    n = estimate_tokens(m.get("content") or "") + 4
    if m.get("tool_calls"):
        n += estimate_tokens(json.dumps(m["tool_calls"], ensure_ascii=False))
    return n


def _tools_tokens(tools: list[Tool]) -> int:
    return sum(
        estimate_tokens(t.name + t.description + json.dumps(t.parameters, ensure_ascii=False), TOOL_CHARS_PER_TOKEN) + 8
        for t in tools
    )


def shrink_tool_content(content: str, max_tokens: int) -> str:
    """Rút gọn nội dung một thông điệp `tool` xuống ≤ `max_tokens` (ước lượng), có đánh dấu.

    Nội dung là JSON: nếu có danh sách (gốc là list, hoặc khoá cấp 1 có giá trị list dài nhất) thì
    giữ phần đầu danh sách và thêm một phần tử `"…[đã rút gọn N mục]"`. Không có danh sách để
    rút (hoặc vẫn quá dài) thì cắt chuỗi và gắn `"…[đã rút gọn N ký tự]"`.
    """
    if estimate_tokens(content) <= max_tokens:
        return content
    try:
        data: Any = json.loads(content)
    except (TypeError, ValueError):
        data = None

    lst: list | None = None
    holder: dict | None = None
    key: str | None = None
    if isinstance(data, list):
        lst = data
    elif isinstance(data, dict):
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and v]
        if lists:
            key, lst = max(lists, key=lambda kv: len(json.dumps(kv[1], ensure_ascii=False)))
            holder = data

    if lst:
        def render(k: int) -> str:
            kept = lst[:k] + [f"…[đã rút gọn {len(lst) - k} mục]"]
            if holder is not None and key is not None:
                return json.dumps({**holder, key: kept}, ensure_ascii=False)
            return json.dumps(kept, ensure_ascii=False)

        k = len(lst) - 1
        while k > 0 and estimate_tokens(render(k)) > max_tokens:
            k -= 1
        out = render(k)
        if estimate_tokens(out) <= max_tokens:
            return out

    limit = max(int(max_tokens * CHARS_PER_TOKEN) - 40, 20)
    return content[:limit] + f"…[đã rút gọn {len(content) - limit} ký tự]"


def _units(history: list[dict]) -> list[list[dict]]:
    """Gom thành đơn vị bỏ-cùng-nhau: assistant có tool_calls đi kèm các thông điệp tool sau nó."""
    units: list[list[dict]] = []
    for m in history:
        if m.get("role") == "tool" and units and units[-1][0].get("tool_calls"):
            units[-1].append(m)
        else:
            units.append([m])
    return units


def build_messages(
    system_prompt: str,
    history: list[dict],
    tools: list[Tool],
    context_tokens: int = 4096,
) -> list[dict]:
    """Trả `[system] + lịch sử đã gọt` có tổng ước lượng ≤ `context_tokens - 900` (khi còn rút được).

    Luôn giữ system, thông điệp `user` MỚI NHẤT và MỌI thông điệp sau nó (lời gọi công cụ + kết quả của lượt đang chạy) —
    chỉ bỏ lịch sử TRƯỚC câu hỏi mới nhất; vẫn quá trần thì rút gọn kết quả công cụ có đánh dấu. 21/11 (đo thật trên cụm):
    trước đây khi hết lịch sử cũ, hàm bỏ luôn kết quả công cụ vừa chạy ⇒ mô hình không thấy kết quả, gọi lại y hệt.
    Không sửa `history` gốc.
    """
    ceiling = max(context_tokens - ANSWER_RESERVE, 200)
    system = {"role": "system", "content": system_prompt}
    fixed = _msg_tokens(system) + _tools_tokens(tools)
    hist = [dict(m) for m in history]

    last_user = max((i for i, m in enumerate(hist) if m.get("role") == "user"), default=None)
    protected = hist[last_user] if last_user is not None else None

    def total(ms: list[dict]) -> int:
        return fixed + sum(_msg_tokens(m) for m in ms)

    def shrink_all(ms: list[dict], cap: int) -> list[dict]:
        out = []
        for m in ms:
            if m.get("role") == "tool":
                m = {**m, "content": shrink_tool_content(m.get("content") or "", cap)}
            out.append(m)
        return out

    # Rút gọn kết quả tool trước (giữ nguyên danh tính `protected` — nó là user, không bị rút).
    cap = max((ceiling - fixed) // 2, MIN_TOOL_CAP)
    hist = shrink_all(hist, cap)

    # Bỏ dần đơn vị cũ nhất — CHỈ các đơn vị đứng TRƯỚC thông điệp user mới nhất (phần sau nó là lượt đang chạy).
    units = _units(hist)
    while total([m for u in units for m in u]) > ceiling:
        p_idx = next((i for i, u in enumerate(units) if any(m is protected for m in u)), None)
        if p_idx is None:
            idx = 0 if units else None   # không có user nào ⇒ như cũ: bỏ từ cũ nhất
        else:
            idx = 0 if p_idx > 0 else None
        if idx is None:
            break
        units.pop(idx)
    msgs = [m for u in units for m in u]

    # Vẫn quá: rút gọn kết quả tool mạnh hơn.
    while total(msgs) > ceiling and cap > MIN_TOOL_CAP:
        cap = max(cap // 2, MIN_TOOL_CAP)
        msgs = shrink_all(msgs, cap)
    return [system] + msgs
