"""Gói agent `dieu_tra` — điều tra công nợ (hợp đồng §4)."""

from agent_service.agent.harness.types import AgentPackage, RunContext
from agent_service.agent.packages.dieu_tra.prompt import SYSTEM_PROMPT
from agent_service.agent.packages.dieu_tra.tools import build_tools

NHAC_CHUA_DE_XUAT = (
    "Lượt điều tra CHƯA hoàn tất: chưa có đề xuất nào được tạo. Gọi create_case_proposal NGAY BÂY GIỜ với type = hành "
    "động đã kết luận (theo check_rules; collect_remaining thì amount đúng bằng số dư), kèm reason và evidence_refs; "
    "nếu Rule Engine không BLOCK thì gọi submit_for_approval. Sau đó mới trả lời người dùng.")


def _before_finish(ctx: RunContext) -> str | None:
    """M24: trả lời cuối mà chưa tạo đề xuất ⇒ nhắc một lần (harness chỉ nhắc tối đa 1 lần mỗi lượt)."""
    return None if ctx.proposal_ids else NHAC_CHUA_DE_XUAT


def build_package(max_steps: int = 12) -> AgentPackage:
    return AgentPackage(name="dieu_tra", system_prompt=SYSTEM_PROMPT, tools=build_tools(), max_steps=max_steps,
                        before_finish=_before_finish)
