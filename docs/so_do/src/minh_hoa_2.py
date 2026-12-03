"""Bản minh hoạ 2 — Trợ lý AI điều tra một hồ sơ (cho người không chuyên, ít chữ).

Chạy: python minh_hoa_2.py ../minh_hoa_ai.svg   (in ra lỗi tràn/chồng chữ nếu có)
"""
import sys
from svgkit import Svg
from hinh import (FONT_MH, WSCALE_MH, INK, GREY, PINK, TEAL, ORANGE, defs, arrow, step, person, check_badge,
                  owl, shield, coin, book, chat, paper, magnifier, network, sparkle)

s = Svg(1600, 900, "Trợ lý AI điều tra một hồ sơ",
        "Năm bước: đọc lời khách, tra cứu dữ liệu, tìm văn bản liên quan, kiểm tra quy tắc, viết đề xuất và thư giải "
        "trình. Người duyệt ra quyết định cuối. AI đọc và đề xuất, máy kiểm số liệu, con người quyết định.",
        font=FONT_MH, wscale=WSCALE_MH)
defs(s)
P = s.problems


def label(x, y, txt, size=22, bold=True, fill=INK, anchor="middle", room=None):
    x0, x1 = s.text(x, y, txt, size, bold, fill, anchor)
    if room and (x0 < room[0] or x1 > room[1]):
        P.append(f"TRÀN ({x0:.0f}..{x1:.0f} ngoài {room}): {txt!r}")


# ------------------------------------------------------------ tiêu đề
s.text(60, 80, "Trợ lý AI điều tra một hồ sơ", 40, True)
s.text(60, 118, "Từ lời khách đến đề xuất có căn cứ", 22, False, GREY)

# ------------------------------------------------------------ khung "Trợ lý AI" bao 5 bước
s.rect(50, 160, 1250, 440, "#FFFFFF", PINK[0], rx=26, dash="10 8", sw=2.5)
owl(s, 94, 196, 46, PINK[0])
s.text(126, 208, "Trợ lý AI", 26, True, PINK[0])

CY0, CH, CW = 270, 200, 190
XS = [175, 425, 675, 925, 1175, 1445]
KIND = [PINK, TEAL, PINK, TEAL, PINK, ORANGE]
for i, (cx, col) in enumerate(zip(XS, KIND)):
    s.rect(cx - CW / 2, CY0, CW, CH, col[1], col[0], rx=22, sw=3 if i == 5 else 2.5)
    if i < 5:
        step(s, cx, CY0, i + 1, col[0])
    if i < 5:
        arrow(s, [(cx + CW / 2 + 6, CY0 + CH / 2), (XS[i + 1] - CW / 2 - 8, CY0 + CH / 2)], GREY, sw=4)

mid = CY0 + CH / 2
# ① Đọc lời khách
chat(s, 175, mid - 8, 124, PINK[0])
# ② Tra cứu dữ liệu: sổ sách + giao dịch
book(s, 408, mid - 12, 100, "#475569")
coin(s, 466, mid + 44, 26, TEAL[0])
# ③ Tìm căn cứ: tài liệu nối thành mạng + kính lúp (Graph RAG)
nodes = [(628, 322), (718, 314), (622, 418), (675, 368)]
network(s, nodes, [(0, 3), (1, 3), (2, 3), (0, 1), (0, 2)], PINK[0], r=8)
for x, y in nodes[:3]:
    paper(s, x - 17, y - 22, 34, 44, PINK[0], lines=3)
magnifier(s, 708, 392, 28, PINK[0])
# ④ Kiểm tra quy tắc
shield(s, 925, mid, 120, TEAL[0])
# ⑤ Đề xuất + thư giải trình
paper(s, 1132, mid - 66, 86, 120, PINK[0], lines=5)
sparkle(s, 1222, mid - 50, 20, PINK[0])
# Người duyệt
person(s, 1438, mid - 4, 124, ORANGE[0])
check_badge(s, 1486, mid + 40, 26, ORANGE[0])

LY = 518
labels = [("Đọc lời khách",), ("Tra cứu dữ liệu",), ("Tìm căn cứ",), ("Kiểm tra quy tắc",), ("Đề xuất", "+ thư giải trình"),
          ("Người duyệt",)]
for cx, ls in zip(XS, labels):
    room = (cx - 124, cx + 124) if cx < 1300 else (1320, 1580)
    for k, t in enumerate(ls):
        label(cx, LY + k * 30, t, room=room)
label(675, LY + 32, "Tìm văn bản liên quan", 18, False, PINK[0], room=(551, 799))
label(1445, LY + 32, "quyết định cuối", 18, False, ORANGE[0], room=(1320, 1580))

# ------------------------------------------------------------ dải dưới: ai làm gì
TW, TH, TY = 440, 120, 680
tiles = [
    (100, PINK, "AI đọc & đề xuất", [1, 3, 5]),
    (580, TEAL, "Máy kiểm số liệu", [2, 4]),
    (1060, ORANGE, "Con người quyết định", []),
]
for x, col, txt, nums in tiles:
    s.rect(x, TY, TW, TH, col[1], col[0], rx=20, sw=2.5)
    if col is PINK:
        owl(s, x + 52, TY + 60, 64, PINK[0])
    elif col is TEAL:
        shield(s, x + 52, TY + 60, 64, TEAL[0])
    else:
        person(s, x + 50, TY + 58, 70, ORANGE[0])
    label(x + 100, TY + 54, txt, 26, anchor="start", room=(x + 96, x + TW - 16))
    for k, n in enumerate(nums):
        step(s, x + 118 + k * 44, TY + 88, n, col[0], r=15)
    if not nums:
        check_badge(s, x + 118, TY + 88, 15, ORANGE[0])

probs = s.problems + s.overlaps()
open(sys.argv[1], "w", encoding="utf-8", newline="\n").write(s.render())
print("\n".join(probs) or "OK: khong tran, khong chong")
