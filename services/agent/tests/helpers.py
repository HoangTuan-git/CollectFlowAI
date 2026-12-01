"""LLM giả + tiện ích kịch bản (chuyển từ monolith tests/agent/conftest.py)."""
from agent_service.agent.harness.types import AssistantTurn, ToolCall


class ScriptedLLM:
    """LLM GIẢ: trả lần lượt các AssistantTurn cho sẵn (kịch bản tool call cố định). Không gọi mạng."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = 0

    def chat(self, messages, tools, *, temperature=0.0):
        self.calls += 1
        if self.turns:
            t = self.turns.pop(0)
            self.last_text = t.text if not t.tool_calls else None
            return t
        last = getattr(self, "last_text", None)
        return AssistantTurn(text=last if last else "Chưa đủ bằng chứng.")


def call(name, **args):
    return ToolCall(name=name, arguments=args)


def turn(*calls, text=""):
    return AssistantTurn(text=text, tool_calls=list(calls))
