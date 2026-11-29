import pytest
from sqlalchemy import select

from app.agent.harness.types import AssistantTurn, ToolCall
from app.models import User


class ScriptedLLM:
    """LLM GIẢ: trả lần lượt các AssistantTurn cho sẵn (kịch bản tool call cố định). Không gọi mạng."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = 0

    def chat(self, messages, tools, *, temperature=0.0):
        self.calls += 1
        return self.turns.pop(0) if self.turns else AssistantTurn(text="Chưa đủ bằng chứng.")


def call(name, **args):
    return ToolCall(name=name, arguments=args)


def turn(*calls, text=""):
    return AssistantTurn(text=text, tool_calls=list(calls))


@pytest.fixture()
def staff(seeded):
    return seeded.scalar(select(User).where(User.email == "staff@demo.local"))


@pytest.fixture()
def staff2(seeded):
    return seeded.scalar(select(User).where(User.email == "staff2@demo.local"))


@pytest.fixture()
def admin(seeded):
    return seeded.scalar(select(User).where(User.email == "admin@demo.local"))
