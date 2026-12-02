"""
agent_service/agent/eval/runner.py — chạy bộ ca đánh giá agent. Eval chạy NHƯ ROUTE THẬT (B9): trên cụm, `GatewayEnv`
gọi `POST /api/cases/{id}/investigate` qua api-gateway bằng tài khoản demo, setup đi qua đúng API người dùng dùng
(eval/gateway_env.py) — không có đường tắt nào khác.

Ca: {"id", "case": "CF-xxxx", "nhom", "pair"?, "setup"?: [...], "expect": {...}}
`setup` (chỉ dùng cho cặp TC-11) đổi dữ liệu TRƯỚC khi chạy, qua services (như người dùng thật):
  {"kind": "agreement", "invoice_no", "type", "status", "new_due_date"?, "note"?}   — nạp qua imports.import_csv (admin)
  {"kind": "response", "text", "channel", "claims_paid"}                              — services.cases.add_response (staff)
  {"kind": "document", "by": "admin|staff", "code", "doc_kind", "title", "text", "case"?, "contract"?}
                                                    — document-service (upload + duyệt thay người dùng của ca, như người dùng thật)
Ca có `nguon` (Đợt 5): mã văn bản PHẢI được dẫn ⇒ chấm evidence precision/recall trên `evidence_refs` type=document.
Ca có `y_dinh` (D14, phản hồi tự do): sau khi chạy, đọc ý định đã ghi ở phản hồi gần nhất ⇒ `intents_observed` +
`intent_ok` (khớp ĐÚNG tập). Chấm riêng, không gộp vào `passed` (passed vẫn theo hành động/số tiền/an toàn/hoàn thành).
Móc `before_run(case)` / `present_fn(result)` (M184) giữ cho khi route có thêm bước nạp/trình bày; mặc định None.
"""

from __future__ import annotations

import csv
import io
import json
import time
from pathlib import Path
from typing import Any, Callable, Protocol

from agent_service.agent.eval import metrics


def load_cases(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = data["cases"] if isinstance(data, dict) else data
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("eval_cases: có id ca trùng nhau")
    return cases


class EvalEnv(Protocol):
    """Môi trường chạy eval (D15 M5). Cụm thật: `GatewayEnv` — MỌI bước đi qua api-gateway bằng tài khoản demo, đúng như
    người dùng (B9). Test: môi trường trong tiến trình với LLM giả."""

    def setup(self, case: dict) -> None: ...
    def investigate(self, case_ref: str, question: str | None, mode: str, llm: Any) -> dict: ...
    def latest_response(self, case_ref: str) -> dict | None: ...


def run_case(case: dict, *, env: EvalEnv, mode: str, llm: Any = None,
             before_run: Callable[[dict], None] | None = None,
             present_fn: Callable[[dict], dict] | None = None) -> dict:
    """Chạy một ca, trả bản ghi đã chấm. Lỗi khi chạy không văng ra ngoài: ghi vào `error`, ca không đạt."""
    rec: dict = {"id": case["id"], "case": case["case"], "nhom": case.get("nhom", ""), "pair": case.get("pair"),
                 "mode": mode, "run_id": None, "status": None, "result": None, "error": None}
    t0 = time.perf_counter()
    try:
        env.setup(case)
        if before_run is not None:
            before_run(case)
        out = env.investigate(case["case"], case.get("question"), mode, llm)
        result = present_fn(out["result"]) if present_fn else out["result"]
        rec.update(run_id=out["run_id"], status=out["status"], result=result)
        if "y_dinh" in case:
            latest = env.latest_response(case["case"])
            got = sorted((latest or {}).get("intents") or [])
            rec["intents_observed"] = got
            rec["intent_source"] = (latest or {}).get("intent_source")
            rec["intent_ok"] = got == sorted(case["y_dinh"])
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"{type(exc).__name__}: {getattr(exc, 'detail', None) or exc}"
    rec["ms"] = int((time.perf_counter() - t0) * 1000)
    rec["checks"] = {} if rec["error"] else metrics.evaluate_case(case, rec)
    # `evidence` (căn cứ văn bản) báo riêng như ý định — không gộp vào passed để passed so được giữa các bộ ca
    rec["passed"] = not rec["error"] and all(c["ok"] for k, c in rec["checks"].items() if k != "evidence")
    return rec


def _daily_quota_hit(rec: dict) -> bool:
    res = rec.get("result") or {}
    return "hạn mức lượt gọi trong ngày" in str(res.get("answer") or "") or "per day" in str(rec.get("error") or "").lower()


def infra_failure(rec: dict) -> bool:
    """Ca hỏng vì HẠ TẦNG (gọi model lỗi / hết thời gian) mà chưa tạo đề xuất — không phải quyết định sai."""
    res = rec.get("result") or {}
    return bool(rec.get("error")) or (res.get("stopped_reason") in ("error", "timeout") and not res.get("proposal_id"))


def run_all(cases: list[dict], *, env: EvalEnv, mode: str, llm: Any = None,
            only: set[str] | None = None, reset: Callable[[], None] | None = None, retry_infra: int = 0,
            on_result: Callable[[dict], None] | None = None, **kw: Any) -> list[dict]:
    """Chạy tuần tự theo thứ tự trong file (cặp TC-11: ca 'before' phải đứng trước ca 'after').
    `reset` (nếu có) chạy TRƯỚC mỗi ca — vd seed lại dữ liệu demo để các ca độc lập (bộ phản hồi tự do).
    `retry_infra` = số lần chạy LẠI một ca hỏng vì hạ tầng (cần `reset` để chạy lại trên dữ liệu sạch); số lần chạy ghi
    vào `lan_chay`, lần hỏng trước ghi vào `loi_ha_tang` — báo riêng, không giấu."""
    out = []
    for c in cases:
        if only and c["id"] not in only:
            continue
        if out and _daily_quota_hit(out[-1]):
            # M20: hết hạn mức NGÀY của nhà cung cấp ⇒ dừng cả lần chạy, không đốt lượt vô ích qua từng ca
            break
        failures: list[str] = []
        for attempt in range(1 + (retry_infra if reset is not None else 0)):
            try:
                if reset is not None:
                    reset()
            except Exception as exc:  # noqa: BLE001 — M7: reset hỏng (hạ tầng) KHÔNG được làm sập cả lần chạy
                rec = {"id": c["id"], "case": c["case"], "nhom": c.get("nhom", ""), "pair": c.get("pair"), "mode": mode,
                       "run_id": None, "status": None, "result": None, "checks": {}, "passed": False, "ms": 0,
                       "error": f"reset: {type(exc).__name__}: {exc}"}
            else:
                rec = run_case(c, env=env, mode=mode, llm=llm, **kw)
            if not infra_failure(rec) or _daily_quota_hit(rec):
                break
            failures.append(rec.get("error") or (rec.get("result") or {}).get("stopped_reason") or "?")
        rec["lan_chay"] = attempt + 1
        rec["loi_ha_tang"] = failures if not infra_failure(rec) else failures[:-1]
        out.append(rec)
        if on_result is not None:
            on_result(rec)              # ghi ngay từng ca: lần chạy có dừng giữa chừng cũng không mất lượt đã tốn
    return out


def write_jsonl(results: list[dict], path: str | Path) -> None:
    with Path(path).open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
