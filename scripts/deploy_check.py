"""Danh sách kiểm SAU TRIỂN KHAI (cụm prod thử cục bộ hoặc máy chủ thật). 0 lượt Gemini (agent chế độ Quy tắc).

    python scripts/deploy_check.py --base https://<DOMAIN> --env infrastructure/.env.prod [--insecure] [--ghi]

Mặc định CHỈ ĐỌC. `--ghi` chạy thêm các bước GHI dữ liệu demo (điều tra, lô, duyệt, phát hành yêu cầu, OTP, thanh toán mock)
— dữ liệu demo được reset định kỳ. Mật khẩu demo đọc từ tệp env, KHÔNG in; mã xác minh/OTP KHÔNG in.
`--insecure`: bỏ kiểm chứng chỉ (Caddy CA nội bộ khi DOMAIN=localhost).
"""
import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.request

ok_all = True


def main() -> int:
    global ok_all
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True)
    ap.add_argument("--env", required=True)
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--ghi", action="store_true")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    ctx = ssl.create_default_context()
    if a.insecure:
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    pw = next(l.split("=", 1)[1].strip() for l in open(a.env, encoding="utf-8") if l.startswith("DEMO_PASSWORD="))

    def req(method, path, body=None, tok=None, headers=None, raw=False, url=None, timeout=120):
        r = urllib.request.Request(url or base + "/api" + path, method=method,
                                   data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json",
                                            **({"Authorization": f"Bearer {tok}"} if tok else {}), **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=timeout, context=ctx) as x:
                data = x.read()
                return x.status, (data if raw else json.loads(data or b"null")), dict(x.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read()[:300], dict(e.headers)

    def chk(name, cond, extra=""):
        global ok_all
        ok_all &= bool(cond)
        print(f"{'ĐẠT ' if cond else 'HỎNG'} {name} {extra}".rstrip(), flush=True)

    # ---- hạ tầng
    st, _, h = req("GET", "", url=base + "/", raw=True)
    chk("trang chủ HTTPS", st == 200, st)
    chk("HSTS", "max-age" in (h.get("Strict-Transport-Security") or h.get("strict-transport-security") or ""))
    st, _, _ = req("GET", "", url=base + "/verify", raw=True)
    chk("trang khách /verify", st == 200, st)
    st, body, _ = req("GET", "/health")
    chk("/api/health", st == 200, body)
    st, _, _ = req("GET", "/internal/graph/export?entity=case")
    chk("/api/internal/* bị chặn", st == 404, st)
    st, body, _ = req("POST", "/public/verify", {"code": "CF-ABCDE-FGHJK"}, headers={"X-Forwarded-For": "203.0.113.200"})
    chk("mã giả ⇒ NOT_FOUND", st == 200 and isinstance(body, dict) and body.get("ket_qua") == "NOT_FOUND",
        (body or {}).get("ket_qua") if isinstance(body, dict) else st)

    # ---- tài khoản + phạm vi
    tok = {}
    for who in ("admin", "manager", "staff", "staff2"):          # K15: + Kế toán trưởng (manager)
        st, body, _ = req("POST", "/auth/login", {"email": f"{who}@demo.local", "password": pw})
        tok[who] = body.get("access_token") if st == 200 else None
    chk("đăng nhập admin/manager/staff/staff2", all(tok.values()))
    if not all(tok.values()):
        return 1
    _, c1, _ = req("GET", "/cases", tok=tok["staff"])
    _, c2, _ = req("GET", "/cases", tok=tok["staff2"])
    hs1 = sum(1 for c in c1 if c["code"].startswith("HS-"))
    chk("staff thấy hồ sơ (12 CF- + HS- giả lập)", len(c1) >= 12, f"{len(c1)} ({hs1} HS-)")
    chk("staff2 có hồ sơ bộ giả lập", len(c2) > 0, len(c2))
    by = {c["code"]: c for c in c1}
    cid = by["CF-1001"]["id"]
    st, _, _ = req("GET", f"/cases/{cid}", tok=tok["staff2"])
    chk("staff2 ⇒ 404 hồ sơ của staff", st == 404, st)
    st, g, _ = req("GET", f"/cases/{by['CF-1004']['id']}/graph", tok=tok["staff"])
    chk("đồ thị CF-1004", st == 200 and len(g.get("nodes", [])) > 0, f"{len(g.get('nodes', [])) if st == 200 else st} nút")
    st, d, _ = req("GET", "/dashboard", tok=tok["staff"])
    chk("dashboard", st == 200, st)
    st, logs, _ = req("GET", "/audit-logs", tok=tok["admin"])
    chk("admin xem nhật ký", st == 200, st)
    st, s, _ = req("GET", "/admin/status", tok=tok["admin"])
    chk("trạng thái hệ thống", st == 200,
        json.dumps({"llm": (s.get("llm") or {}).get("configured"), "graph": (s.get("graph") or {}).get("configured")})
        if st == 200 else st)

    if not a.ghi:
        print("TỔNG (chỉ đọc):", "ĐẠT HẾT" if ok_all else "CÓ MỤC HỎNG")
        return 0 if ok_all else 1

    # ---- agent (ghi: tạo lượt chạy + đề xuất demo)
    t = time.time()
    st, run, _ = req("POST", f"/cases/{cid}/investigate", {"mode": "rules"}, tok=tok["staff"])
    res = (run or {}).get("result") or {} if st == 200 else {}
    rec = res.get("recommended_action") or {}
    chk("điều tra Quy tắc CF-1001", st == 200 and rec.get("type") == "collect_remaining" and rec.get("amount") == 5_500_000,
        f"{time.time() - t:.1f} s · {rec.get('type')} {rec.get('amount')}")
    hs = [c for c in c2 if c["code"].startswith("HS-")][:3]
    st, b, _ = req("POST", "/agent-batches", {"case_ids": [c["id"] for c in hs], "mode": "rules"}, tok=tok["staff2"])
    bid = b.get("id") if st == 202 and isinstance(b, dict) else None
    chk("tạo lô điều tra hàng loạt (3 hồ sơ staff2)", bool(bid), st)
    if bid:
        end = time.time() + 240
        while time.time() < end:
            _, bb, _ = req("GET", f"/agent-batches/{bid}", tok=tok["staff2"])
            if bb.get("status") in ("done", "failed", "cancelled"):
                break
            time.sleep(3)
        chk("lô chạy xong", bb.get("status") == "done" and bb.get("done_count") == len(hs),
            f"{bb.get('status')} {bb.get('done_count')}/{bb.get('total')}")

    # ---- phát hành yêu cầu thanh toán ⇒ cổng khách (tầng 1, 2) ⇒ thanh toán mock
    pid = res.get("proposal_id")
    st, p, _ = req("GET", f"/proposals/{pid}", tok=tok["staff"]) if pid else (0, {}, {})
    if pid and isinstance(p, dict) and p.get("status") == "PENDING_APPROVAL":
        st_admin, _, _ = req("POST", f"/proposals/{pid}/approve", {"note": "[TEST] deploy_check"}, tok=tok["admin"])
        chk("quản trị hệ thống KHÔNG duyệt được (K15)", st_admin == 403, st_admin)
        st, p, _ = req("POST", f"/proposals/{pid}/approve", {"note": "[TEST] deploy_check"}, tok=tok["manager"])
    chk("duyệt đề xuất thu (Kế toán trưởng)", isinstance(p, dict) and p.get("status") == "APPROVED", st)
    st, pr, _ = req("POST", "/payment-requests", {"proposal_id": pid}, tok=tok["staff"])
    code = pr.get("verify_code") if st == 201 and isinstance(pr, dict) else None
    chk("phát hành yêu cầu thanh toán (mã chỉ trả 1 lần)", bool(code), st)
    if code:
        ip = {"X-Forwarded-For": "198.51.100.200"}
        st, v, _ = req("POST", "/public/verify", {"code": code}, headers=ip)
        chk("tầng 1: mã thật ⇒ VALID", st == 200 and v.get("ket_qua") == "VALID",
            f"{v.get('ket_qua')} · {v.get('so_tien')} · {v.get('so_hoa_don')}" if st == 200 else st)
        st, o, _ = req("POST", "/public/verify/otp/request", {"code": code}, headers=ip)
        otp = o.get("otp_mo_phong") if st == 200 and isinstance(o, dict) else None
        chk("tầng 2: xin OTP (mô phỏng SMS)", bool(otp), st)
        if otp:
            st, c, _ = req("POST", "/public/verify/otp/confirm", {"code": code, "otp": otp}, headers=ip)
            ptok = c.get("token") or c.get("access_token") if st == 200 and isinstance(c, dict) else None
            chk("tầng 2: xác nhận OTP ⇒ token", bool(ptok), st)
            if ptok:
                st, cd, _ = req("GET", "/public/case-detail", tok=ptok, headers=ip)
                chk("tầng 2: chi tiết hồ sơ cho khách", st == 200 and cd.get("con_phai_tra") == 5_500_000,
                    cd.get("con_phai_tra") if st == 200 else st)
        st, pay, _ = req("POST", "/public/pay", {"code": code, "ket_qua": "success"}, headers=ip)
        chk("thanh toán MoMo Mock công khai", st == 200 and pay.get("trang_thai") == "SUCCEEDED", st)
        st, v2, _ = req("POST", "/public/verify", {"code": code}, headers=ip)
        chk("tra lại ⇒ ALREADY_PAID", st == 200 and v2.get("ket_qua") == "ALREADY_PAID", v2.get("ket_qua") if st == 200 else st)
    print("TỔNG:", "ĐẠT HẾT" if ok_all else "CÓ MỤC HỎNG")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
