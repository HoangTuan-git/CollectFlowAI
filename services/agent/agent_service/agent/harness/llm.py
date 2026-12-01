"""
llm.py — bộ chuyển LLM của harness: `chat(messages, tools) -> AssistantTurn`.

Định dạng `messages` nội bộ:
  {"role": "system"|"user"|"assistant"|"tool", "content": str,
   "tool_calls": [{"function": {"name", "arguments": dict}, "thought_signature"?}]   # chỉ assistant
   "tool_name": str}                                                                  # chỉ tool
Gemini thật đi QUA `app.services.llm_gateway` (ghi llm_task_logs). Ở đây chỉ che PII trước khi gửi
và khôi phục token trên câu trả lời / tham số tool.
"""

from __future__ import annotations

from typing import Any, Protocol

from agent_service.agent.harness.redact import Redactor
from agent_service.agent.harness.types import AssistantTurn, Tool, ToolCall
from agent_service import llm_gateway


class LLMAdapter(Protocol):
    def chat(self, messages: list[dict], tools: list[Tool], *, temperature: float = 0.0) -> AssistantTurn: ...


class GeminiAdapter:
    """Gemini qua llm_gateway. `db`/`run_id` để gateway ghi `llm_task_logs`; `redact_pii` mặc định bật."""

    def __init__(self, db: Any, run_id: str | None, *, redact_pii: bool = True, client: Any = None) -> None:
        self._db = db
        self._run_id = run_id
        self._redact = redact_pii
        self._client = client   # test tiêm client giả; chạy thật để None

    def chat(self, messages: list[dict], tools: list[Tool], *, temperature: float = 0.0) -> AssistantTurn:
        redactor = Redactor() if self._redact else None
        if redactor is not None:
            messages = redactor.mask_messages(messages)
        specs = [{"name": t.name, "description": t.description, "parameters": t.parameters} for t in tools]
        out = llm_gateway.generate(self._db, self._run_id, messages, specs, temperature=temperature, client=self._client)
        if out.get("blocked"):
            return AssistantTurn(text="", tool_calls=[], blocked=out["blocked"])
        text = out.get("text") or ""
        calls = [ToolCall(name=c["name"], arguments=c["arguments"], signature=c.get("signature")) for c in out.get("tool_calls") or []]
        if redactor is not None:
            text = redactor.restore(text)
            calls = [ToolCall(name=c.name, arguments=redactor.restore(c.arguments), signature=c.signature) for c in calls]
        return AssistantTurn(text=text, tool_calls=calls)
