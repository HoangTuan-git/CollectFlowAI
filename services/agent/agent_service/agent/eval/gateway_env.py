"""Môi trường eval trên CỤM (D15 M5, B9): mọi bước đi qua api-gateway bằng tài khoản demo — đăng nhập, setup (nhập CSV
thoả thuận như admin — tích hợp dữ liệu, ghi phản hồi như staff, tải + duyệt tài liệu như Kế toán trưởng — K15), điều tra (`POST /cases/{id}/investigate` — ĐÚNG
route người dùng gọi), đọc ý định đã ghi. Reset dữ liệu demo giữa các ca: `POST /api/internal/admin/reset-demo` của từng
service sở hữu dữ liệu (chỉ bật khi DEMO_RESET_ENABLED=on), theo thứ tự phụ thuộc."""
from __future__ import annotations

import csv
import io
from typing import Any, Callable

import httpx

RESET_ORDER = ("customer", "ledger", "case", "document", "approval", "payment")   # theo thứ tự phụ thuộc seed


class GatewayEnv:
    def __init__(self, base_url: str, password: str, *, reset_urls: dict[str, str] | None = None,
                 service_token: Callable[[], str] | None = None, timeout: float = 180.0, http: Any = None):
        # `http` (K9): client kiểu httpx.Client có sẵn (test trong tiến trình); mặc định httpx tới api-gateway như cũ
        self.c = http if http is not None else httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout)
        self._password = password
        self.staff = self._login("staff@demo.local", password)
        self.admin = self._login("admin@demo.local", password)
        # K15: duyệt tài liệu là NGHIỆP VỤ ⇒ Kế toán trưởng (quản trị hệ thống chỉ còn nhập CSV/tích hợp dữ liệu)
        self.manager = self._login("manager@demo.local", password)
        self._users = {"staff@demo.local": self.staff, "admin@demo.local": self.admin,
                       "manager@demo.local": self.manager}
        # K9 (bộ gialap): mã hồ sơ → header của NGƯỜI PHỤ TRÁCH (điều tra đúng tài khoản chủ hồ sơ, như route thật).
        # Trống (bộ demo/tudo/vanban) ⇒ mọi ca chạy bằng staff như trước.
        self.case_owner: dict[str, dict] = {}
        self.reset_urls, self.service_token = reset_urls or {}, service_token
        self.last_rebuild = None              # diff đồ thị trước lần dựng lại gần nhất trong prepare_retrieval (để báo)

    def user(self, email: str) -> dict:
        """Header Authorization của một tài khoản demo (đăng nhập lần đầu khi cần — vd staff2@demo.local)."""
        if email not in self._users:
            self._users[email] = self._login(email, self._password)
        return self._users[email]

    def actor(self, case_ref: str) -> dict:
        """Tài khoản điều tra / ghi phản hồi cho hồ sơ: chủ hồ sơ nếu đã đăng ký (gialap), không thì staff."""
        return self.case_owner.get(case_ref, self.staff)

    def _login(self, email: str, password: str) -> dict:
        r = self.c.post("/auth/login", json={"email": email, "password": password})
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def _ok(self, r: httpx.Response) -> Any:
        if r.status_code >= 400:
            raise RuntimeError(f"{r.request.method} {r.request.url.path} ⇒ {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    def setup(self, case: dict) -> None:
        for step in case.get("setup") or []:
            if step["kind"] == "agreement":
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["invoice_no", "type", "new_due_date", "status", "note"])
                w.writerow([step["invoice_no"], step["type"], step.get("new_due_date", ""), step["status"], step.get("note", "")])
                res = self._ok(self.c.post("/admin/imports/agreements", headers=self.admin,
                                           files={"file": ("a.csv", buf.getvalue().encode("utf-8"))}))
                if res["errors"]:
                    raise RuntimeError(f"setup agreement lỗi: {res['errors']}")
            elif step["kind"] == "response":
                self._ok(self.c.post(f"/cases/{case['case']}/responses", headers=self.actor(case["case"]), json={
                    "text": step["text"], "channel": step.get("channel", "email"),
                    "claims_paid": bool(step.get("claims_paid", False))}))
            elif step["kind"] == "document":
                # "by": "admin" trong bộ ca = phía CẤP TRÊN tải văn bản ⇒ Kế toán trưởng (K15); còn lại ⇒ staff
                who = self.manager if step.get("by", "admin") == "admin" else self.staff
                form = {"kind": step["doc_kind"], "title": step["title"], "code": step["code"]}
                if step.get("case"):
                    form["case"] = step["case"]
                if step.get("contract"):
                    form["contract"] = step["contract"]
                d = self._ok(self.c.post("/documents", headers=who, data=form,
                                         files={"file": (step["code"] + ".md", step["text"].encode("utf-8"))}))
                if d["status"] == "draft":
                    self._ok(self.c.post(f"/documents/{d['id']}/approve", headers=self.manager))
            else:
                raise ValueError(f"setup không hỗ trợ: {step['kind']}")

    def investigate(self, case_ref: str, question: str | None, mode: str, llm: Any = None) -> dict:
        return self._ok(self.c.post(f"/cases/{case_ref}/investigate", headers=self.actor(case_ref),
                                    json={"question": question, "mode": mode}))

    def latest_response(self, case_ref: str) -> dict | None:
        return self._ok(self.c.get(f"/tools/cases/{case_ref}/latest-response",
                                   headers=self.actor(case_ref))).get("response")

    def reset(self) -> None:
        tok = self.service_token() if self.service_token else ""
        for name in RESET_ORDER:
            url = self.reset_urls.get(name)
            if url:
                r = httpx.post(url, headers={"Authorization": f"Bearer {tok}"}, timeout=180.0)
                if r.status_code >= 400:
                    raise RuntimeError(f"reset {name} ⇒ {r.status_code}: {r.text[:200]}")

    def prepare_retrieval(self, max_calls: int, wait_s: float = 120.0) -> dict:
        """Trước khi điều tra (chế độ llm) — như `before_run` của eval monolith (embed_pending + dựng đồ thị mỗi ca):
        (1) CHỜ kg-rag chiếu xong sự kiện của reset + setup (đối soát `ok`: đồ thị khớp ảnh chụp mọi service) — nếu
        không, Graph RAG có thể chưa thấy tài liệu vừa tải; (2) embed đoạn văn chưa có vector (đệm theo nội dung ở
        kg-rag ⇒ đoạn đã gặp: 0 lượt). Đi qua api-gateway bằng admin, như vận hành thật."""
        import time

        def wait_ok(limit: float) -> dict | None:
            end, chk = time.time() + limit, None
            while time.time() < end:
                chk = self._ok(self.c.get("/admin/graph/check", headers=self.admin, timeout=300))
                if chk["ok"]:
                    break
                time.sleep(2)
            return chk

        chk = wait_ok(wait_s)
        self.last_rebuild = None
        if not chk or not chk["ok"]:
            # M7: còn lệch sau khi chờ (vd nút mồ côi do một service seed lại mà không báo xoá) ⇒ dựng lại từ ảnh chụp
            # (0 lượt Gemini — như reset_demo.py; monolith dựng lại đồ thị MỖI ca). Ghi lại để báo, không giấu.
            self.last_rebuild = chk and chk.get("diff")
            self._ok(self.c.post("/admin/graph/rebuild", headers=self.admin, timeout=900))
            chk = wait_ok(wait_s)
        if not chk or not chk["ok"]:
            raise RuntimeError(f"đồ thị chưa khớp sau {wait_s:.0f} s kể cả dựng lại: {chk and chk.get('diff')}")
        out = self._ok(self.c.post("/admin/graph/embed-pending", headers=self.admin, json={"max_calls": max_calls},
                                   timeout=900))
        if out.get("stopped") or out.get("pending"):
            raise RuntimeError(f"embed chưa xong: {out}")
        return out

    def gateway_usage(self) -> int:
        """Tổng lượt Gemini hôm nay (UTC) theo llm-gateway — gồm cả embed của kg-rag, không chỉ lượt của agent."""
        from agent_service import api

        return int(api.llm().get("/api/v1/usage/today").get("used_today", 0))

    # ---- ngân sách lượt Gemini của agent-service (eval llm): đặt/đọc qua API nội bộ của CHÍNH agent-service
    def _self(self, method: str, path: str, body: dict | None = None) -> dict:
        import os
        base = os.environ.get("AGENT_SELF_URL", "http://127.0.0.1:8000")
        tok = self.service_token() if self.service_token else ""
        r = httpx.request(method, base + path, json=body, headers={"Authorization": f"Bearer {tok}"}, timeout=120.0)
        if r.status_code >= 400:
            raise RuntimeError(f"{path} ⇒ {r.status_code}: {r.text[:200]}")
        return r.json()

    def set_llm_budget(self, n: int | None) -> None:
        self._self("POST", "/api/internal/eval/llm-budget", {"max_calls": n})

    def llm_budget_used(self) -> int:
        return int(self._self("GET", "/api/internal/eval/llm-budget").get("used", 0))

    def wait_llm_idle(self) -> None:
        self._self("POST", "/api/internal/eval/wait-idle", {})
