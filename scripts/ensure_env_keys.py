"""Thêm hoặc điền khoá đang TRỐNG (KHÔNG ghi đè giá trị đã có, KHÔNG in) các bí mật D15 còn thiếu vào một tệp .env: mật khẩu DB từng service + bí mật client dịch vụ.
Chỉ kiểm TÊN khoá đã có hay chưa; giá trị cũ không bị đọc ra màn hình. Dùng: python scripts/ensure_env_keys.py infrastructure/.env"""
import re
import secrets
import sys

# Giá trị sinh bằng token_hex (0-9a-f): token_urlsafe có thể bắt đầu bằng "-" ⇒ `neo4j-admin set-initial-password -xyz`
# hiểu là tuỳ chọn, Neo4j KHÔNG đặt được mật khẩu (lỗi tìm ra khi thử prod M6). Hex an toàn cho URL DB, dòng lệnh, Neo4j.
KEYS = (["POSTGRES_SUPERUSER_PASSWORD", "APP_DB_PASSWORD", "NEO4J_PASSWORD"]
        + [f"{s.upper()}_DB_PASSWORD" for s in
           "identity customer ledger case approval payment document kgrag agent llm report".split()]
        + [f"SVC_SECRET_{c}" for c in "CASE LEDGER CUSTOMER LLM_GATEWAY DOCUMENT KG_RAG APPROVAL PAYMENT AGENT".split()]
        + ["VERIFY_SECRET"])   # đặc tả bản nộp P1: khoá HMAC băm mã xác minh / OTP


def main(path: str) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        text = open(path, encoding="utf-8").read()
    except FileNotFoundError:
        text = ""
    have = set(re.findall(r"^([A-Z0-9_]+)=", text, re.M))
    empty = [k for k in KEYS if re.search(rf"^{k}=[ \t]*$", text, re.M)]
    for k in empty:                     # dòng `KHOÁ=` để trống (vd sao từ .env.prod.example) ⇒ điền tại chỗ
        text = re.sub(rf"^{k}=[ \t]*$", lambda _m, k=k: f"{k}={secrets.token_hex(24)}", text, count=1, flags=re.M)
    if empty:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    missing = [k for k in KEYS if k not in have]
    if missing:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            if text and not text.endswith("\n"):
                f.write("\n")
            f.write("# D15 microservices — sinh tự động bởi scripts/ensure_env_keys.py\n")
            for k in missing:
                f.write(f"{k}={secrets.token_hex(24)}\n")
    print(f"{path}: điền {len(empty)} khoá trống, thêm {len(missing)} khoá ({', '.join(empty + missing) or 'không thiếu'}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
