"""Thêm (KHÔNG ghi đè, KHÔNG in) các bí mật D15 còn thiếu vào một tệp .env: mật khẩu DB từng service + bí mật client dịch vụ.
Chỉ kiểm TÊN khoá đã có hay chưa; giá trị cũ không bị đọc ra màn hình. Dùng: python scripts/ensure_env_keys.py infrastructure/.env"""
import re
import secrets
import sys

KEYS = [f"{s.upper()}_DB_PASSWORD" for s in
        "identity customer ledger case approval payment document kgrag agent llm report".split()] + \
       [f"SVC_SECRET_{c}" for c in "CASE LEDGER CUSTOMER LLM_GATEWAY DOCUMENT KG_RAG APPROVAL PAYMENT AGENT".split()]


def main(path: str) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        text = open(path, encoding="utf-8").read()
    except FileNotFoundError:
        text = ""
    have = set(re.findall(r"^([A-Z0-9_]+)=", text, re.M))
    missing = [k for k in KEYS if k not in have]
    if missing:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            if text and not text.endswith("\n"):
                f.write("\n")
            f.write("# D15 microservices — sinh tự động bởi scripts/ensure_env_keys.py\n")
            for k in missing:
                f.write(f"{k}={secrets.token_urlsafe(24)}\n")
    print(f"{path}: thêm {len(missing)} khoá ({', '.join(missing) or 'không thiếu'}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
