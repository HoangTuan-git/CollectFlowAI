import sys
from svgkit import Svg, PAL, INK2

NB = "   "
s = Svg(1600, 1000, "GlauxFlow — Luồng AI Agent và Graph RAG",
        "Một lượt điều tra: intake cô lập, vòng agent có harness kiểm bằng code, Graph RAG neo đồ thị, đề xuất qua Rule "
        "Engine tới người duyệt rồi phát hành, thư giải trình điền bằng code rồi nhân viên duyệt.")

s.text(30, 44, "GlauxFlow — Luồng AI Agent + Graph RAG (một lượt điều tra hồ sơ)", 26, True)
s.text(30, 70, "Ranh giới: AI chỉ đọc và đề xuất · code kiểm tất định (harness, Rule Engine, chốt số) · con người quyết "
       "định mọi việc về tiền", 14, fill=INK2)
RED = "#B91C1C"
ROSE = "#BE185D"
TEAL = "#115E59"

# =============================== (1) INTAKE
s.text(30, 112, "(1) Intake cô lập", 15, True)
s.box(30, 125, 300, 62, "warn", "Phản hồi thô của khách", [
    "email, cổng khách, ghi chú — KHÔNG ĐÁNG TIN"], tsize=13, step=19, title_fill="#991B1B")
s.line([(180, 187), (180, 205)])
s.box(30, 205, 300, 120, "ai", "Intake — 1 lượt LLM KHÔNG tool", [
    "prompt cố định, không có quyền gì",
    "(chế độ Quy tắc: regex tiếng Việt)",
    "→ JSON: intent, số tiền / mã GD khách",
    "khai, ngày, summary ≤ 30 từ, quote",
], tsize=13, step=18)
s.line([(180, 325), (180, 345)])
s.box(30, 345, 300, 100, "code", "Kiểm bằng code", [
    "Pydantic; hỏng ⇒ thử lại 1 lần, vẫn",
    "hỏng ⇒ OTHER + cần chứng từ",
    "quote phải là đoạn NGUYÊN VĂN",
    "→ case-service ghi ý định (D14)",
], tsize=13, step=18, title_fill=TEAL)
s.line([(180, 445), (180, 465)])
s.box(30, 465, 300, 80, "edge", "Agent chỉ nhận JSON intake", [
    "qua inspect_timeline — KHÔNG thấy văn",
    "bản thô; ý định chỉ đẩy về thận trọng",
], tsize=13, step=18)
s.line([(330, 505), (380, 505)])

# =============================== (2) AGENT LOOP
fa, sa = PAL["ai"]
s.rect(360, 90, 650, 460, "#FFF7FB", sa, rx=12, dash="8 4")
s.text(376, 112, "(2) Vòng agent — agent-service (gói dieu_tra, 11 tool)", 15, True)
s.box(380, 128, 230, 96, "ai", "LLM — Gemini 2.5 Flash", [
    "qua llm-gateway: log, hạn mức AI,",
    "trần ngày · temperature 0",
    ("chỉ ĐỀ XUẤT lời gọi tool", {"bold": True, "fill": ROSE}),
], tsize=14, step=18)
s.box(680, 128, 310, 172, "code", "Harness — kiểm bằng CODE", [
    "• kiểm tham số tool, trần số lần gọi",
    "• chống gọi lặp; hạn 80 s / lượt chạy",
    "• tool ĐỌC liền nhau chạy SONG SONG",
    "• tool GHI là rào chắn (chạy tuần tự)",
    "• chốt số liệu: số không có trong dữ",
    NB + "liệu tool ⇒ gắn nhãn / thay câu",
    "• chốt trích dẫn; câu thoái hoá ⇒ viết lại",
], tsize=14, step=18, title_fill=TEAL)
s.line([(610, 156), (680, 156)])
s.text(622, 150, "lời gọi", 11, fill=INK2)
s.line([(680, 200), (610, 200)])
s.text(622, 216, "kết quả", 11, fill=INK2)
s.text(622, 182, "lặp ≤ N", 11, True, ROSE)
s.box(380, 238, 230, 62, "code", "Kết quả do code dựng", [
    "guardrail lấy nguyên từ check_rules",
], tsize=13, lsize=11.5, step=18, title_fill=TEAL)

# công cụ
s.box(380, 330, 290, 190, "svc", "Tool ĐỌC — 9 (JWT người dùng)", [], tsize=13, first=20)
tl = [
    ("load_case · inspect_payments", None),
    ("inspect_agreements · inspect_timeline", None),
    ("inspect_receipts → case-service", None),
    ("check_rules → case → ledger", "code"),
    ("retrieve_policy → Graph RAG", "ai"),
    ("search_case_documents → Graph RAG", "ai"),
    ("query_case_graph → kg-rag (đồ thị)", "ai"),
    ("dự phòng: từ khoá document / KG-lite", None),
]
for i, (t, chip) in enumerate(tl):
    y = 370 + i * 18
    if chip:
        f, st = PAL[chip]
        s.rect(386, y - 13, 278, 17, f, st, rx=4, sw=1)
    s.text(392, y, t, 12, fill=INK2 if not chip else ("#115E59" if chip == "code" else "#9D174D"), bold=bool(chip) and chip == "code")
fc, sc = PAL["code"]
s.text(392, 512, "Rule Engine chỉ tính từ dữ liệu đã xác minh", 11.5, False, TEAL, italic=True)

s.box(690, 330, 300, 190, "svc", "Tool GHI — 2 (≤ 1 lần / lượt)", [
    ("create_case_proposal · submit_for_approval", {"bold": True, "size": 11.5}),
    "Code chặn TRƯỚC khi tạo đề xuất:",
    "• thu tiền ⇒ phải đã rà văn bản hồ sơ",
    "• khác Rule Engine ⇒ chỉ hướng thận",
    NB + "trọng + dẫn văn bản làm căn cứ",
    "• cấm lấy số tiền từ biên lai",
    ("KHÔNG tool đổi tiền / duyệt / phát hành", {"bold": True, "fill": RED, "size": 12}),
], tsize=13, step=19, first=20)
# harness -> tools
s.line([(760, 300), (760, 314), (525, 314), (525, 330)])
s.line([(900, 300), (900, 330)])
# tool đọc <-> graph rag
s.line([(520, 520), (520, 562)], tail=True)
s.text(530, 542, "truy xuất (JWT người dùng, as_of)", 11, fill=INK2)

# =============================== (4) ĐỀ XUẤT -> NGƯỜI DUYỆT -> PHÁT HÀNH
fh, shh = PAL["human"]
s.rect(1040, 90, 530, 450, "#FFFBEB", shh, rx=12, dash="8 4")
s.text(1056, 112, "(4) Đề xuất → CON NGƯỜI duyệt → phát hành", 15, True)
s.box(1055, 125, 500, 72, "svc", "approval-service — đề xuất DRAFT, gửi duyệt", [
    "Rule Engine check-action lúc TẠO và lúc GỬI (snapshot mới)",
    "BLOCK ⇒ không gửi được · route duyệt chặn X-Agent-Run-Id",
], tsize=13, step=18)
s.line([(1305, 197), (1305, 215)])
s.box(1055, 215, 500, 92, "human", "NGƯỜI DUYỆT — nhân viên tài chính / kế toán trưởng", [
    "vai trò + hạn mức lấy TƯƠI từ identity (admin không duyệt)",
    "Rule Engine check-approval lúc duyệt; vượt hạn mức ⇒ BLOCK",
    "lưu người duyệt, thời điểm, chính sách (id + phiên bản), căn cứ",
], tsize=13, step=18, title_fill="#92400E")
s.line([(1305, 307), (1305, 325)])
s.box(1055, 325, 500, 92, "human", "Nhân viên bấm PHÁT HÀNH → payment-service", [
    "chỉ khi APPROVED · Rule Engine kiểm lại ngay lúc phát hành",
    "không trùng yêu cầu ISSUED/PENDING của cùng hoá đơn",
    "→ mã xác minh trả MỘT lần (DB chỉ lưu HMAC của mã)",
], tsize=13, step=18, title_fill="#92400E")
s.line([(1305, 417), (1305, 435)])
s.box(1055, 435, 500, 92, "svc", "Khách trả qua MoMo Mock → IPN idempotent", [
    "payment_request.settled → ledger ghi giao dịch SUCCESS (sự kiện)",
    "số dư = nghĩa vụ − SUCCESS đã xác minh − điều chỉnh đã duyệt",
    "chỉ ledger tính số dư; lời khách / biên lai không bao giờ là tiền",
], tsize=13, step=18)
# tool ghi -> approval
s.line([(990, 400), (1025, 400), (1025, 160), (1055, 160)])

# =============================== (3) GRAPH RAG
fd, sd = PAL["data"]
s.rect(30, 562, 980, 326, "#FAF5FF", sd, rx=12)
s.text(46, 584, "(3) Graph RAG — kg-rag-service (dùng bởi retrieve_policy, search_case_documents)", 15, True)
s.text(46, 606, "NẠP — bất đồng bộ, từ sự kiện của các service", 12, True, "#6D28D9")
X = [46, 221, 396, 571]
BW = 162
ing = [
    ("data", "Sự kiện outbox", ["graph.upsert (mọi service)", "chunk.source_* (văn bản)", "→ kg-rag, inbox chống lặp"]),
    ("code", "Tách đoạn", ["≤ 1.200 ký tự, theo Điều/§", "giữ mục, trang; MENTIONS", "mã INV- / HĐ- trong đoạn"]),
    ("ai", "Embedding", ["gemini-embedding-001", "768 chiều · llm-gateway", "theo lô (embed-pending)"]),
    ("data", "Neo4j", ["nút + cạnh có nguồn (src)", "Chunk.embedding + vector", "index cosine · KHÔNG tiền"]),
]
for i, (g, t, ls) in enumerate(ing):
    s.box(X[i], 614, BW, 78, g, t, ls, tsize=13, lsize=11.5, step=16, first=18, pad=8)
s.line([(X[0] + BW, 653), (X[1], 653)], color="#6D28D9", dash="6 4", marker="ad")
s.line([(X[1] + BW, 653), (X[2], 653)])
s.line([(X[2] + BW, 653), (X[3], 653)])
s.text(46, 716, "TRUY XUẤT — mỗi lời gọi tool (đồng bộ)", 12, True, "#6D28D9")
ret = [
    ("code", "Kiểm phạm vi", ["case_ref → case-service", "không quyền ⇒ 404 + audit", "(JWT người dùng)"]),
    ("ai", "Vector search", ["embed câu hỏi (QUERY)", "top-N = max(50, 10·k)", "cosine ≥ 0,55"]),
    ("code", "Lọc bằng code", ["đoạn active · đúng loại", "hiệu lực tại as_of", "chỉ nút người dùng thấy"]),
    ("code", "Neo đồ thị", ["BFS có hướng từ DebtCase", "≤ 6 bước; văn bản phải", "nối được tới hồ sơ này"]),
]
for i, (g, t, ls) in enumerate(ret):
    s.box(X[i], 724, BW, 78, g, t, ls, tsize=13, lsize=11.5, step=16, first=18, pad=8)
    if i:
        s.line([(X[i - 1] + BW, 763), (X[i], 763)])
s.line([(652, 692), (652, 724)], color="#6D28D9", marker="ad")
s.box(46, 814, 687, 64, "note", "Điểm = cosine + thưởng khoảng cách đồ thị + nhắc mã", [
    "thưởng: ≤ 2 bước +0,10 · ≤ 4 bước +0,06 · ≤ 6 bước +0,03 · mã trong câu hỏi khớp đoạn +0,10",
    "→ top-k (chính sách 3, văn bản 4) kèm đường đi + nhãn “không đáng tin”; không đạt ⇒ khong_co_can_cu",
], tsize=12.5, lsize=11.5, step=16, first=18)

# sơ đồ neo đồ thị
s.text(752, 606, "Neo đồ thị (ANCHOR_STEPS, có hướng)", 12, True, "#6D28D9")
NW, NH = 112, 26


def node(x, y, t, g="data"):
    f, st = PAL[g]
    s.rect(x, y, NW, NH, f, st, rx=13, sw=1.3)
    s.text(x + NW / 2, y + 17, t, 11.5, g != "data" or t == "DebtCase", "#4C1D95" if g == "data" else "#0F172A", "middle")


L, Rr = 754, 886
node(L, 620, "DebtCase")
node(Rr, 620, "Document")
node(Rr, 676, "Chunk", "ai")
node(L, 676, "Invoice")
node(L, 732, "Contract")
node(L, 788, "PolicyDocument")
node(Rr, 788, "PolicyVersion")
node(Rr, 844, "Chunk", "ai")
C2 = "#6D28D9"
s.line([(L + NW, 633), (Rr, 633)], color=C2, marker="ad", sw=1.4)
s.line([(Rr + NW / 2, 646), (Rr + NW / 2, 676)], color=C2, marker="ad", sw=1.4)
s.line([(L + NW / 2, 646), (L + NW / 2, 676)], color=C2, marker="ad", sw=1.4)
s.line([(L + NW / 2, 702), (L + NW / 2, 732)], color=C2, marker="ad", sw=1.4)
s.line([(L + NW / 2, 758), (L + NW / 2, 788)], color=C2, marker="ad", sw=1.4)
s.line([(L + NW, 801), (Rr, 801)], color=C2, marker="ad", sw=1.4)
s.line([(Rr + NW / 2, 814), (Rr + NW / 2, 844)], color=C2, marker="ad", sw=1.4)
s.text(Rr + NW / 2, 718, "2 bước → +0,10", 11, True, ROSE, "middle")
s.text(Rr + NW / 2, 750, "chính sách: toàn kho,", 10.5, False, INK2, "middle")
s.text(Rr + NW / 2, 764, "gần hồ sơ được cộng", 10.5, False, INK2, "middle")
s.text(L + NW / 2, 832, "5 bước → +0,03", 11, True, ROSE, "middle")

# =============================== (5) THƯ GIẢI TRÌNH
s.rect(1040, 562, 530, 326, "#FFFFFF", "#94A3B8", rx=12)
s.text(1056, 584, "(5) Thư giải trình số dư → cổng khách", 15, True)
s.box(1055, 596, 500, 56, "code", "Điền MẪU bằng code từ dữ liệu tool (0 lượt LLM)", [
    "chỉ SUCCESS đã xác minh là “đã nhận”; còn lại = số dư Rule Engine"], tsize=13, step=19, title_fill=TEAL)
s.line([(1305, 652), (1305, 668)])
s.box(1055, 668, 500, 56, "ai", "LLM diễn đạt lại lời văn (1 lượt, chỉ nhận bản mẫu)", [
    "không thấy văn bản thô của khách · chế độ Quy tắc bỏ qua bước này"], tsize=13, step=19)
s.line([(1305, 724), (1305, 740)])
s.box(1055, 740, 500, 56, "code", "Code đối chiếu số tiền / ngày / mã (check_content)", [
    "lệch ⇒ dùng bản mẫu · thư không bao giờ chứa mã xác minh rõ"], tsize=13, step=19, title_fill=TEAL)
s.line([(1305, 796), (1305, 812)])
s.box(1055, 812, 500, 70, "human", "Nhân viên DUYỆT bản nháp: DRAFT → APPROVED", [
    "hệ thống KHÔNG tự gửi · agent không có tool chạm thư",
    "→ khách xem thư đã duyệt ở /verify tầng 2 (mã + OTP)"], tsize=13, step=17, title_fill="#92400E")
# kết quả lượt chạy -> thư
s.line([(1010, 535), (1025, 535), (1025, 624), (1055, 624)])

# =============================== CHÚ GIẢI
s.rect(30, 900, 1540, 90, "#FFFFFF", "#CBD5E1", rx=10)
s.text(44, 922, "Chú giải", 13, True)
items = [("ai", "AI — LLM đề xuất / diễn đạt"), ("code", "Code kiểm tất định"), ("human", "Con người quyết định"),
         ("svc", "Service nghiệp vụ"), ("data", "Dữ liệu / đồ thị"), ("warn", "Dữ liệu không đáng tin")]
for i, (g, lab) in enumerate(items):
    x = 130 + i * 240
    f, st = PAL[g]
    s.rect(x, 910, 26, 16, f, st, rx=4, sw=1.4)
    s.text(x + 34, 923, lab, 12.5)
s.line([(130, 956), (186, 956)])
s.text(196, 960, "luồng đồng bộ (HTTP)", 12.5)
s.line([(370, 956), (426, 956)], color="#6D28D9", dash="6 4", marker="ad")
s.text(436, 960, "sự kiện bất đồng bộ (Redis Streams)", 12.5)
s.rect(690, 948, 40, 16, "#FFFFFF", "#94A3B8", rx=4, sw=1.4, dash="6 3")
s.text(738, 960, "khung nét đứt = vùng AI / vùng con người", 12.5)
s.text(1010, 960, "Chế độ Quy tắc (baseline A): chuỗi tool cố định, 0 lượt LLM", 12.5, fill=INK2)
s.text(1010, 978, "intake bằng regex, chính sách tra bằng từ khoá", 12.5, fill=INK2)

probs = s.problems + s.overlaps()
open(sys.argv[1], "w", encoding="utf-8").write(s.render())
print("\n".join(probs) or "OK: không tràn, không chồng")
