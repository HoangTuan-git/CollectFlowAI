"""Bản minh hoạ 1 — GlauxFlow hoạt động thế nào (cho người không chuyên, ít chữ).

Chạy: python minh_hoa_1.py ../minh_hoa_tong_the.svg   (in ra lỗi tràn/chồng chữ nếu có)
"""
import sys
from svgkit import Svg
from hinh import (FONT_MH, WSCALE_MH, INK, GREY, BLUE, PINK, TEAL, ORANGE, defs, arrow, step, person, check_badge,
                  laptop, phone, owl, shield, lock, coin, folder, doc_stack, invoice, book, cloud)

s = Svg(1600, 900, "GlauxFlow hoạt động thế nào",
        "Nhân viên mở hồ sơ, Trợ lý AI điều tra và đề xuất, Kế toán trưởng duyệt, khách nhận yêu cầu có mã xác minh "
        "rồi tự kiểm mã trước khi thanh toán. AI không tự chuyển tiền.", font=FONT_MH, wscale=WSCALE_MH)
defs(s)
P = s.problems


def label(x, y, txt, size=22, bold=True, fill=INK, anchor="middle", room=None):
    """room = (x0, x1): vùng chữ được phép chiếm, kiểm tràn ngang."""
    x0, x1 = s.text(x, y, txt, size, bold, fill, anchor)
    if room and (x0 < room[0] or x1 > room[1]):
        P.append(f"TRÀN ({x0:.0f}..{x1:.0f} ngoài {room}): {txt!r}")


def card(x, y, w, h, col, sw=2.5):
    s.rect(x, y, w, h, col[1], col[0], rx=18, sw=sw)


# ------------------------------------------------------------ tiêu đề
s.text(60, 80, "GlauxFlow hoạt động thế nào", 40, True)
s.text(60, 118, "Năm bước từ hồ sơ nợ đến thanh toán an toàn", 22, False, GREY)

# ------------------------------------------------------------ trái: con người
LX = 150
COL = (25, 275)
# Nhân viên công nợ
person(s, LX - 30, 268, 110, BLUE[0])
laptop(s, LX + 42, 300, 92, BLUE[0])
label(LX, 365, "Nhân viên công nợ", room=COL)
# Kế toán trưởng (người duyệt)
person(s, LX, 470, 110, ORANGE[0])
check_badge(s, LX + 40, 500, 22, ORANGE[0])
label(LX, 560, "Kế toán trưởng", room=COL)
label(LX, 588, "người duyệt", 18, False, GREY, room=COL)
# Khách hàng
person(s, LX - 30, 690, 110, BLUE[0])
phone(s, LX + 45, 700, 96, BLUE[0])
label(LX, 790, "Khách hàng", room=COL)

# ------------------------------------------------------------ giữa: GlauxFlow
s.rect(440, 150, 710, 650, "#F8FAFC", TEAL[0], rx=26, sw=3)
owl(s, 492, 196, 62, TEAL[0])
s.text(536, 208, "GlauxFlow", 32, True, TEAL[0])

# hàng 1: Hồ sơ công nợ → Trợ lý AI
card(470, 240, 250, 130, BLUE)
folder(s, 540, 305, 96, BLUE[0])
label(605, 300, "Hồ sơ", 22, anchor="start", room=(600, 710))
label(605, 330, "công nợ", 22, anchor="start", room=(600, 710))

card(820, 240, 300, 130, PINK)
owl(s, 878, 305, 92, PINK[0])
label(932, 300, "Trợ lý AI", 24, anchor="start", room=(930, 1110))
label(932, 332, "điều tra, đề xuất", 18, False, PINK[0], anchor="start", room=(930, 1110))

# hàng 2: Kiểm tra quy tắc
card(470, 430, 650, 120, TEAL)
shield(s, 700, 490, 84, TEAL[0])
label(760, 499, "Kiểm tra quy tắc", 26, anchor="start", room=(755, 1110))

# hàng 3: Thanh toán an toàn
card(470, 610, 650, 160, TEAL)
coin(s, 690, 676, 34, TEAL[0])
lock(s, 724, 718, 52, TEAL[0])
label(780, 682, "Thanh toán an toàn", 26, anchor="start", room=(775, 1110))
label(780, 716, "kèm mã xác minh", 20, False, GREY, anchor="start", room=(775, 1110))

# mũi tên nội bộ (không đánh số: là phần của bước ② và sau bước ③)
arrow(s, [(970, 372), (970, 424)], PINK[0], sw=4)
arrow(s, [(795, 552), (795, 604)], TEAL[0], sw=4)

# nhãn nổi bật: AI không tự chuyển tiền
s.rect(560, 820, 470, 58, INK, INK, rx=29)
lock(s, 604, 849, 36, "#FBBF24", body_fill="#FBBF24")
label(830, 858, "AI không tự chuyển tiền", 24, True, "#FFFFFF", room=(630, 1020))

# ------------------------------------------------------------ các bước ①–⑤
GAP = (276, 438)
arrow(s, [(280, 290), (464, 290)], BLUE[0])
step(s, 357, 290, 1, BLUE[0])
label(357, 334, "Mở hồ sơ", 19, room=GAP)

arrow(s, [(722, 305), (814, 305)], PINK[0])
step(s, 768, 305, 2, PINK[0])

arrow(s, [(284, 490), (462, 490)], ORANGE[0], both=True)
step(s, 357, 490, 3, ORANGE[0])
label(357, 534, "Duyệt đề xuất", 19, room=GAP)

arrow(s, [(464, 650), (282, 650)], TEAL[0])
step(s, 357, 650, 4, TEAL[0])
label(357, 694, "Yêu cầu có mã", 19, room=GAP)

arrow(s, [(280, 732), (464, 732)], BLUE[0])
step(s, 357, 732, 5, BLUE[0])
label(357, 774, "Kiểm mã", 19, room=GAP)
label(357, 800, "rồi trả tiền", 19, room=GAP)

# ------------------------------------------------------------ phải: dữ liệu và AI bên ngoài
RX = 1400
COLR = (1270, 1560)
arrow(s, [(1156, 300), (1290, 300)], GREY, sw=3, both=True, dash="8 8")
arrow(s, [(1156, 490), (1290, 490)], GREY, sw=3, both=True, dash="8 8")
arrow(s, [(1156, 680), (1290, 680)], GREY, sw=3, both=True, dash="8 8")

book(s, RX - 40, 292, 96, "#475569")
invoice(s, RX + 58, 300, 92, "#475569")
label(RX, 384, "Kho dữ liệu", room=COLR)
label(RX, 412, "sổ, hoá đơn, giao dịch", 18, False, GREY, room=COLR)

doc_stack(s, RX + 10, 490, 110, "#475569")
label(RX, 584, "Tài liệu & chính sách", room=COLR)

cloud(s, RX + 10, 680, 160, PINK[0])
label(RX, 778, "AI Gemini", room=COLR)

probs = s.problems + s.overlaps()
open(sys.argv[1], "w", encoding="utf-8", newline="\n").write(s.render())
print("\n".join(probs) or "OK: khong tran, khong chong")
