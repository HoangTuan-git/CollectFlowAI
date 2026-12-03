import sys
from svgkit import Svg, PAL, INK2

s = Svg(1600, 900, "GlauxFlow — Kiến trúc tổng thể",
        "Người dùng và khách hàng vào qua Caddy HTTPS, frontend, api-gateway tới 11 service Python; mỗi service một CSDL "
        "Postgres; sự kiện qua Redis Streams; Neo4j cho kg-rag; chỉ llm-gateway gọi Gemini.")

s.text(30, 46, "GlauxFlow — Kiến trúc tổng thể (microservices)", 26, True)
s.text(30, 72, "AI Agent + Graph RAG hỗ trợ điều tra công nợ quá hạn · 11 service Python (FastAPI) · mỗi service sở hữu "
       "CSDL riêng · dữ liệu giả lập", 14, fill=INK2)
G = "#64748B"
s.text(30, 100, "NGƯỜI DÙNG", 12, True, G)
s.text(300, 100, "BIÊN — CỔNG VÀO", 12, True, G)
s.text(520, 100, "SERVICE (mạng Docker nội bộ)", 12, True, G)
s.text(1300, 100, "DỮ LIỆU & BÊN NGOÀI", 12, True, G)

# ---------------- người dùng
f, st = PAL["user"]
s.rect(30, 112, 230, 170, f, st)
s.text(42, 136, "Người dùng nội bộ", 15, True)
s.text(42, 154, "trình duyệt · đăng nhập JWT", 12, fill=INK2)
for i, r in enumerate(("Nhân viên tài chính", "Kế toán trưởng", "Quản trị hệ thống")):
    y = 166 + i * 36
    s.rect(44, y, 202, 28, "#FFFFFF", st, rx=14, sw=1.2)
    s.text(145, y + 19, r, 13, False, "#1E3A8A", "middle")
s.box(30, 310, 230, 120, "user", "Khách hàng", [
    "không có tài khoản",
    ("Trang công khai /verify:", {"bold": True}),
    "• tầng 1: tra mã yêu cầu thanh toán",
    "• tầng 2: mã + OTP, xem thư đã duyệt",
], tsize=15, step=18, dash="6 4")

# ---------------- biên
s.box(300, 112, 180, 80, "edge", "Caddy (HTTPS)", ["glauxflow.click :443", "cổng DUY NHẤT mở ra ngoài"], tsize=15)
s.box(300, 220, 180, 62, "edge", "frontend", ["React SPA · nginx"], tsize=15)
s.box(300, 310, 180, 160, "edge", "api-gateway", [
    "Caddy nội bộ :8080",
    "chỉ định tuyến /api/*",
    ("chặn /api/internal/* → 404", {"fill": "#B91C1C", "bold": True, "size": 11.5}),
    "công khai DUY NHẤT:",
    "đăng nhập + /api/public/",
    "verify · pay · case-detail",
], tsize=15, step=18)

s.line([(260, 150), (300, 150)])
s.line([(260, 365), (282, 365), (282, 178), (300, 178)])
s.line([(390, 192), (390, 220)])
s.line([(390, 282), (390, 310)])
s.text(398, 301, "/api/*", 11, fill=INK2)
s.line([(480, 392), (520, 392)])

# ---------------- service panel
f, st = PAL["panel"]
s.rect(520, 112, 720, 530, f, st, rx=12)
s.text(536, 136, "11 service FastAPI — mỗi service một CSDL + user Postgres riêng, tự kiểm JWT / token dịch vụ", 13, True)
C = [540, 780, 1020]
R = [150, 255, 360, 465]
W, H = 200, 78


def svc(c, r, group, name, l1, l2=None):
    lines = [l1] + ([l2] if l2 else [])
    s.box(C[c], R[r], W, H, group, name, lines, tsize=15, step=18)


svc(0, 0, "svc", "case", "hồ sơ, phản hồi, biên lai", "cổng đọc theo phạm vi hồ sơ")
svc(1, 0, "ai", "agent", "harness điều tra · 11 tool", "thư giải trình · lô chạy nền")
svc(2, 0, "ai", "kg-rag", "đoạn văn + đồ thị (bản chiếu)", "truy xuất Graph RAG")
# ledger có chip Rule Engine
s.box(C[0], R[1], W, H, "svc", "ledger", ["hoá đơn, giao dịch, số dư"], tsize=15, step=18)
fc, sc = PAL["code"]
s.rect(C[0] + 10, R[1] + 52, 180, 20, fc, sc, rx=10, sw=1.4)
s.text(C[0] + 100, R[1] + 66, "Rule Engine — MỘT bản", 12, True, "#115E59", "middle")
svc(1, 1, "svc", "approval", "đề xuất, phê duyệt", "hạn mức + Rule Engine")
svc(2, 1, "ai", "llm-gateway", "lối ra DUY NHẤT tới Gemini", "log, trần ngày, hạn mức AI")
svc(0, 2, "svc", "payment", "yêu cầu TT · MoMo Mock", "cổng xác minh mã + OTP")
svc(1, 2, "svc", "identity", "đăng nhập, JWT RS256 + JWKS", "token dịch vụ theo scope")
svc(2, 2, "svc", "document", "chính sách theo phiên bản", "tài liệu nghiệp vụ")
svc(0, 3, "svc", "customer", "khách hàng, hợp đồng", "nhập CSV")
svc(1, 3, "svc", "audit-report", "nhật ký kiểm toán", "thống kê, dashboard")
s.box(C[2], R[3], W, H, "note", "Sự kiện tiêu biểu", [
    "TT settled → ledger ghi sổ",
    "graph.upsert, chunk.* → kg-rag",
    "audit.recorded → audit-report",
], tsize=12, lsize=11, step=16, first=17, dash="5 3")

# badge B1 trên agent
fw, sw_ = PAL["warn"]
s.rect(C[1] + W - 34, R[0] - 10, 40, 20, fw, sw_, rx=10, sw=1.4)
s.text(C[1] + W - 14, R[0] + 4, "B1", 11, True, sw_, "middle", check=False)

# ---------------- lời gọi đồng bộ (đánh số)
y0 = R[0] + 39
s.line([(C[1], y0), (C[0] + W, y0)]); s.badge(760, y0, 1)
s.line([(640, R[0] + H), (640, R[1])]); s.badge(658, R[0] + H + 13, 2)
s.line([(880, R[0] + H), (880, R[1])]); s.badge(898, R[0] + H + 13, 3)
y1 = R[1] + 39
s.line([(C[1], y1), (C[0] + W, y1)]); s.badge(760, y1, 4)
s.line([(880, R[1] + H), (880, R[2])]); s.badge(898, R[1] + H + 13, 5)
s.line([(640, R[2]), (640, R[1] + H)]); s.badge(658, R[1] + H + 13, 6)
s.line([(C[1] + W, y0), (C[2], y0)]); s.badge(1000, y0, 7)
s.line([(1120, R[0] + H), (1120, R[1])]); s.badge(1138, R[0] + H + 13, 8)
s.line([(C[1] + W, R[0] + 66), (1000, R[0] + 66), (1000, R[1] + 60), (C[2], R[1] + 60)]); s.badge(1000, 247, 9)
s.line([(C[2] + W, y1), (1300, y1)], color="#BE185D", marker="aa"); s.badge(1270, y1, 10, "#BE185D")
s.line([(C[2] + W, y0), (1300, y0)], color="#6D28D9", marker="ad")
s.text(1252, y0 - 6, "Bolt", 11, fill="#6D28D9")
s.line([(1240, 410), (1300, 410)], color="#6D28D9", marker="ad")
s.text(1250, 403, "SQL", 11, fill="#6D28D9")

# ---------------- bus sự kiện
fd, sd = PAL["data"]
s.rect(540, 560, 680, 54, "#F5F3FF", sd, rx=8, dash="7 4")
s.text(552, 581, "Redis Streams — outbox ghi CÙNG giao dịch → stream của từng service → inbox chống lặp", 13, True, "#4C1D95")
s.text(552, 602, "Mọi service phát sự kiện · bên nhận: kg-rag, ledger, case, audit-report (bất đồng bộ, ít nhất một lần)", 12,
       fill="#4C1D95")
s.line([(640, R[3] + H), (640, 560)], color="#6D28D9", dash="6 4", marker="ad")
s.line([(880, 560), (880, R[3] + H)], color="#6D28D9", dash="6 4", marker="ad")
s.line([(1120, R[3] + H), (1120, 560)], color="#6D28D9", dash="6 4", head=False)
s.line([(1220, 587), (1300, 587)], color="#6D28D9", dash="6 4", marker="ad")
s.text(532, 633, "Không vẽ để gọn: ledger → payment, case (đầu vào snapshot) · payment → agent (thư đã duyệt) · "
       "case → llm-gateway (trích ảnh biên lai)", 11, fill="#64748B", italic=True)

# ---------------- dữ liệu & bên ngoài
s.box(1300, 150, 270, 78, "data", "Neo4j 5.26", ["Knowledge Graph (bản chiếu, không tiền)", "+ vector index — chỉ kg-rag"],
      tsize=15)
s.box(1300, 255, 270, 78, "ai", "Google Gemini API (Internet)", ["chỉ llm-gateway gọi — khoá DUY NHẤT", "2.5-flash · embedding-001 (768 chiều)"],
      tsize=15, dash="6 4")
s.box(1300, 365, 270, 96, "data", "PostgreSQL 16", ["11 database, mỗi service 1 user", "nguồn đúng của mọi số liệu",
                                                 "không đọc DB của service khác"], tsize=15)
s.box(1300, 552, 270, 70, "data", "Redis 7 — Streams", ["broker sự kiện: ack + giao lại"], tsize=15)

# ---------------- B1
s.box(30, 492, 450, 150, "warn", "B1 — Agent KHÔNG có đường ghi tiền", [
    "• Tool của agent chỉ ĐỌC hoặc tạo / gửi ĐỀ XUẤT (approval).",
    "• Gọi service bằng JWT người dùng; không scope ghi tiền.",
    "• Route duyệt từ chối mọi lời gọi mang X-Agent-Run-Id.",
    "• Chỉ payment có scope ghi giao dịch vào ledger; phát hành",
    "   chỉ khi APPROVED + Rule Engine kiểm lại ngay lúc đó.",
], tsize=14, step=19, title_fill="#991B1B")

# ---------------- chú giải
s.rect(30, 656, 450, 232, "#FFFFFF", "#CBD5E1", rx=10)
s.text(44, 678, "Chú giải", 13, True)
items = [("user", "Người dùng / khách hàng"), ("edge", "Biên — cổng vào"), ("svc", "Service nghiệp vụ"),
         ("ai", "Thành phần AI (LLM, agent, RAG)"), ("data", "Dữ liệu / broker"), ("code", "Code kiểm tất định"),
         ("warn", "Bất biến an toàn tiền")]
for i, (g, lab) in enumerate(items):
    col, row = i // 4, i % 4
    x, y = 44 + col * 222, 692 + row * 24
    f, st = PAL[g]
    s.rect(x, y, 26, 16, f, st, rx=4, sw=1.4)
    s.text(x + 34, y + 13, lab, 12)
s.rect(266, 764, 26, 16, "#FFFFFF", "#64748B", rx=4, sw=1.4, dash="4 3")
s.text(300, 777, "Viền đứt: ngoài / ghi chú", 12)
s.line([(44, 806), (100, 806)])
s.badge(72, 806, "n")
s.text(110, 802, "Gọi đồng bộ HTTP: JWT người dùng (chuyển", 12)
s.text(110, 818, "tiếp) hoặc token dịch vụ theo scope", 12)
s.line([(44, 850), (100, 850)], color="#6D28D9", dash="6 4", marker="ad")
s.text(110, 846, "Sự kiện bất đồng bộ qua Redis Streams", 12)
s.text(110, 862, "(outbox → stream → inbox)", 12)

# ---------------- bảng lời gọi
s.rect(496, 656, 610, 232, "#FFFFFF", "#CBD5E1", rx=10)
s.text(510, 678, "Lời gọi đồng bộ chính (số trên mũi tên)", 13, True)
rows = [
    "agent → case: tool đọc hồ sơ, sổ, biên lai (case kiểm phạm vi, sai ⇒ 404)",
    "case → ledger: số dư, check_rules → Rule Engine (token dịch vụ)",
    "agent → approval: create_case_proposal / submit_for_approval",
    "approval → ledger: Rule Engine lúc tạo, gửi và DUYỆT (snapshot mới)",
    "approval → identity: vai trò + hạn mức TƯƠI của người duyệt",
    "payment → ledger: Rule Engine lúc PHÁT HÀNH yêu cầu thanh toán",
    "agent → kg-rag: truy xuất Graph RAG, đồ thị hồ sơ (JWT người dùng)",
    "kg-rag → llm-gateway: embedding câu hỏi và đoạn văn",
    "agent → llm-gateway: intake, vòng agent, diễn đạt thư giải trình",
    "llm-gateway → Gemini API qua Internet (log từng lượt gọi)",
]
for i, r in enumerate(rows):
    y = 700 + i * 18.5
    s.badge(522, y - 4, i + 1, "#BE185D" if i == 9 else INK2)
    s.text(540, y, r, 12)

# ---------------- triển khai
s.rect(1122, 656, 448, 232, "#FFFFFF", "#CBD5E1", rx=10)
s.text(1136, 678, "Triển khai (góc phụ)", 13, True)
s.box(1136, 690, 200, 82, "edge", "GitHub Actions — CI", ["test đơn vị · build frontend", "cụm Docker + eval Quy tắc",
                                                         "không bí mật, 0 lượt Gemini"], tsize=13, lsize=11.5, step=16, first=18)
s.box(1356, 690, 200, 82, "edge", "Release → GHCR", ["push main hoặc tag v*", "build 12 image, đẩy lên", "ghcr.io (tag sha-…)"],
      tsize=13, lsize=11.5, step=16, first=18)
s.box(1136, 796, 420, 82, "edge", "VPS — Docker Compose (prod + ghcr)", [
    "pull image rồi up: KHÔNG build trên máy chủ",
    "bí mật (.env.prod) CHỈ nằm trên VPS · chỉ Caddy mở 80/443",
    "18 container · reset dữ liệu demo định kỳ",
], tsize=13, lsize=11.5, step=16, first=18)
s.line([(1456, 772), (1456, 796)])
s.text(1464, 789, "kéo image", 11, fill=INK2)

probs = s.problems + s.overlaps()
open(sys.argv[1], "w", encoding="utf-8").write(s.render())
print("\n".join(probs) or "OK: không tràn, không chồng")
