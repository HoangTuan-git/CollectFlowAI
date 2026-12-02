"""Đặt lại dữ liệu demo của CẢ CỤM (D15 M6 — thay backend/scripts/reset_demo.py của monolith).

    python scripts/reset_demo.py                       # reset + dựng lại đồ thị, KHÔNG embed (0 lượt Gemini)
    python scripts/reset_demo.py --embed --toi-da-luot 4   # thêm embed đoạn văn (TỐN ≤ 4 lượt Gemini, qua llm-gateway)
    python scripts/reset_demo.py --khong-gia-lap        # chỉ 12 hồ sơ demo CF-, KHÔNG nạp lại bộ giả lập ~100 hồ sơ

1. `POST /internal/admin/reset-demo` của từng service sở hữu dữ liệu, theo thứ tự phụ thuộc (customer → ledger → case →
   document → approval → payment) bằng token dịch vụ scope `demo:reset` (CHỈ client agent có). Service đích còn kiểm
   `DEMO_RESET_ENABLED=on`. Tài khoản demo (identity) giữ nguyên. K7: reset của từng service xoá CẢ bộ giả lập
   (mã KH-S/HD-S/INV-S/…-S, kèm sự kiện xoá đồ thị) ⇒ eval (cùng route) luôn chạy trên đúng 12 hồ sơ demo.
1b. (mặc định, K7) nạp lại bộ giả lập ~100 hồ sơ bằng `sim_load.py` — đi đường người dùng qua api-gateway (nhập CSV, mở
   hồ sơ, phản hồi, tài liệu). 0 lượt Gemini. Tắt bằng `--khong-gia-lap`.
2. (tuỳ chọn) embed đoạn văn chưa có vector — admin gọi kg-rag qua api-gateway, có trần lượt.
3. CHỜ sự kiện của bước 1 được xử lý xong (đồ thị đứng yên: hai lần đối soát liên tiếp cùng số đếm) — dựng lại khi sự
   kiện còn chảy làm hai luồng ghi chồng nhau (lỗi tìm ra khi thử prod M6). Đối soát KHỚP ⇒ xong; LỆCH ⇒ dựng lại Knowledge
   Graph từ ảnh chụp của mọi service rồi đối soát lại (kg-rag, qua api-gateway). Không gọi Gemini.

Chạy trong container agent (cần GATEWAY_URL, DEMO_PASSWORD, IDENTITY_URL, SVC_CLIENT_SECRET của agent). Không in mật khẩu,
token. Mã thoát 0 ⇔ đồ thị KHỚP.
"""
import argparse
import os
import sys
import time
from pathlib import Path

AGENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT))

RESET_URLS = {name: f"http://{name}:8000/api/internal/admin/reset-demo"
              for name in ("customer", "ledger", "case", "document", "approval", "payment")}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", action="store_true", help="embed đoạn văn chưa có vector (TỐN lượt Gemini)")
    ap.add_argument("--toi-da-luot", type=int, default=4, help="trần lượt Gemini cho bước embed (mặc định 4)")
    ap.add_argument("--cho-toi-da", type=float, default=240.0, help="giây chờ tối đa cho đồ thị đứng yên")
    ap.add_argument("--khong-gia-lap", action="store_true", help="không nạp lại bộ dữ liệu giả lập ~100 hồ sơ (K7)")
    args = ap.parse_args()

    from agent_service import api
    from agent_service.agent.eval.gateway_env import GatewayEnv
    from agent_service.config import settings

    pw = os.environ.get("DEMO_PASSWORD", "")
    if not pw or not settings.gateway_url:
        print("DỪNG: cần GATEWAY_URL và DEMO_PASSWORD.", file=sys.stderr)
        return 2
    env = GatewayEnv(settings.gateway_url, pw, reset_urls=RESET_URLS, service_token=api.eval_token)
    t0 = time.time()
    env.reset()
    print(f"Reset dữ liệu demo: {', '.join(RESET_URLS)} ({time.time() - t0:.1f} s).")
    sim_ok = True
    if not args.khong_gia_lap:
        sim = _sim_load()
        try:
            # reset định kỳ (prod): hoá đơn giám khảo tự nhập mà chưa mở hồ sơ KHÔNG được chặn việc nạp lại bộ giả lập
            st = sim.load_via_gateway(env.c, pw, allow_other=True)
            sim_ok = not st["lech_ky_vong"]
        except sim.SimError as e:
            print(f"Nạp bộ giả lập LỖI: {e}", file=sys.stderr)
            sim_ok = False

    def check() -> dict | None:
        r = env.c.get("/admin/graph/check", headers=env.admin, timeout=300)
        if r.status_code == 503:
            return None
        r.raise_for_status()
        return r.json()

    def wait_quiet() -> dict | None:
        """Chờ tới khi hai lần đối soát liên tiếp (cách 3 s) cho cùng số đếm thực tế — consumer đã xử lý hết sự kiện."""
        end, prev = time.time() + args.cho_toi_da, None
        while True:
            time.sleep(3)
            cur = check()
            if cur is None or (prev is not None and cur["actual"] == prev["actual"]) or time.time() > end:
                return cur
            prev = cur

    if args.embed:
        r = env.c.post("/admin/graph/embed-pending", headers=env.admin, json={"max_calls": args.toi_da_luot},
                       timeout=900)
        out = r.json() if r.status_code < 400 else {"loi": r.status_code}
        print(f"Embed: {out.get('embedded')} đoạn, còn chờ {out.get('pending')}"
              + (f" — dừng: {out['stopped']}" if out.get("stopped") else "")
              + (f" — lỗi {out['loi']}" if out.get("loi") else ""))
    else:
        print("Bỏ qua embed (0 lượt Gemini): truy xuất dùng dự phòng từ khoá cho tới lần embed sau.")

    t1 = time.time()
    chk = wait_quiet()
    if chk is None:
        print("Chưa cấu hình Neo4j: bỏ qua đồ thị.")
        return 0 if sim_ok else 1
    how = "theo sự kiện"
    if not chk["ok"]:
        r = env.c.post("/admin/graph/rebuild", headers=env.admin, timeout=900)
        if r.status_code >= 400:
            print(f"Dựng lại đồ thị lỗi {r.status_code}.", file=sys.stderr)
            return 1
        chk, how = wait_quiet(), "dựng lại từ ảnh chụp"
    print(f"Đồ thị đứng yên sau {time.time() - t1:.0f} s ({how}).")
    nodes, edges = sum(chk["actual"]["nodes"].values()), sum(chk["actual"]["edges"].values())
    print(f"Đồ thị: {nodes} nút, {edges} cạnh — {'KHỚP' if chk['ok'] else 'LỆCH ' + str(chk['diff'])}.")
    return 0 if chk["ok"] and sim_ok else 1


def _sim_load():
    """sim_load.py: trong container nằm cạnh file này (Dockerfile agent COPY); trong repo ở <gốc>/scripts/."""
    import importlib.util
    here = Path(__file__).resolve()
    for p in (here.with_name("sim_load.py"), here.parents[3] / "scripts" / "sim_load.py"):
        if p.exists():
            spec = importlib.util.spec_from_file_location("sim_load", p)
            mod = importlib.util.module_from_spec(spec)
            sys.modules["sim_load"] = mod
            spec.loader.exec_module(mod)
            return mod
    raise SystemExit("Không thấy sim_load.py (chạy với --khong-gia-lap để bỏ bộ giả lập).")


if __name__ == "__main__":
    sys.exit(main())
