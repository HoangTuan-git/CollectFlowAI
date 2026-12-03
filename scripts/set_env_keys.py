"""Ghi/cập nhật khoá trong tệp .env TỪ STDIN (dòng `KHOA=giatri`) — dùng cho workflow deploy (GitHub Secrets ⇒ VPS) mà
KHÔNG đưa bí mật lên dòng lệnh hay log. KHÔNG BAO GIỜ in giá trị: chỉ in tên khoá đã đổi.

    printf 'GEMINI_API_KEY=%s\\n' "$KEY" | python3 scripts/set_env_keys.py infrastructure/.env.prod

- Dòng có giá trị RỖNG ⇒ bỏ qua (secret chưa đặt trên GitHub thì giữ nguyên giá trị đang có trên máy chủ).
- Chỉ nhận tên khoá [A-Z0-9_]; giá trị không được chứa xuống dòng.
- Mã thoát 0. In `CHANGED=<khoá,…>` ở dòng cuối để bên gọi biết cần khởi động lại/seed gì (vd DEMO_PASSWORD).
"""
import os
import re
import sys
import tempfile

KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


def main(path: str) -> int:
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding="utf-8")
    updates: dict[str, str] = {}
    for raw in sys.stdin.read().splitlines():
        if not raw.strip() or raw.lstrip().startswith("#") or "=" not in raw:
            continue
        k, v = raw.split("=", 1)
        k, v = k.strip(), v.strip()
        if not KEY_RE.match(k):
            print(f"bỏ qua tên khoá không hợp lệ: {k[:20]!r}", file=sys.stderr)
            continue
        if v:
            updates[k] = v
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    changed = []
    for k, v in updates.items():
        line = f"{k}={v}"
        m = re.search(rf"^{k}=(.*)$", text, re.M)
        if m:
            if m.group(1) == v:
                continue
            text = text[:m.start()] + line + text[m.end():]
        else:
            text = (text.rstrip("\n") + "\n" if text else "") + line + "\n"
        changed.append(k)
    if changed:
        d = os.path.dirname(os.path.abspath(path))
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".env.tmp.")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)                       # thay nguyên tử, giữ quyền 600
    print(f"{path}: {'cập nhật ' + ', '.join(changed) if changed else 'không đổi khoá nào'}.")
    print("CHANGED=" + ",".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
