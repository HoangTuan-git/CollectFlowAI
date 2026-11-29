"""Gói agent `dieu_tra` — điều tra công nợ (hợp đồng §4)."""

from app.agent.harness.types import AgentPackage
from app.agent.packages.dieu_tra.prompt import SYSTEM_PROMPT
from app.agent.packages.dieu_tra.tools import build_tools


def build_package(max_steps: int = 12) -> AgentPackage:
    return AgentPackage(name="dieu_tra", system_prompt=SYSTEM_PROMPT, tools=build_tools(), max_steps=max_steps)
