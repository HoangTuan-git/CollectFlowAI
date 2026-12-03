"""Biểu tượng SVG đơn giản cho bản minh hoạ (người, máy tính, cú, khiên, ổ khoá…). Vẽ bằng hình cơ bản, không chữ.

Mỗi hàm nhận một `Svg` (svgkit) và toạ độ tâm, ghi thẳng phần tử vào sơ đồ.
"""
from svgkit import Svg

FONT_MH = "Be Vietnam Pro, Segoe UI, Arial, sans-serif"
WSCALE_MH = 1.12          # Be Vietnam Pro rộng hơn Segoe UI ~10%: ước lượng rộng tay để kiểm tràn an toàn

INK = "#0F172A"
GREY = "#64748B"
LINE = "#CBD5E1"
# 4 màu chủ đạo (đậm, nhạt)
BLUE = ("#1D4ED8", "#DBEAFE")     # con người dùng hệ thống, khách hàng
PINK = ("#BE185D", "#FCE7F3")     # AI
TEAL = ("#0F766E", "#CCFBF1")     # GlauxFlow, máy kiểm, an toàn
ORANGE = ("#C2410C", "#FFEDD5")   # con người quyết định
SKIN = "#F1D3B5"
BEAK = "#F59E0B"


def defs(s: Svg):
    """Đầu mũi tên theo màu (đặt id riêng mh*, không đụng marker của svgkit)."""
    out = []
    for mid, col in (("mhb", BLUE[0]), ("mhp", PINK[0]), ("mht", TEAL[0]), ("mho", ORANGE[0]), ("mhg", GREY)):
        out.append(f'<marker id="{mid}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4" markerHeight="4" '
                   f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>')
    s.raw("<defs>" + "".join(out) + "</defs>")


MARK = {BLUE[0]: "mhb", PINK[0]: "mhp", TEAL[0]: "mht", ORANGE[0]: "mho", GREY: "mhg"}


def arrow(s: Svg, pts, color, sw=5, both=False, dash=None):
    d = " ".join(f"{x},{y}" for x, y in pts)
    m = MARK[color]
    extra = f' marker-end="url(#{m})"'
    if both:
        extra += f' marker-start="url(#{m})"'
    if dash:
        extra += f' stroke-dasharray="{dash}"'
    s.raw(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" '
          f'stroke-linejoin="round"{extra}/>')


def step(s: Svg, cx, cy, n, color, r=22):
    """Số bước lớn: vòng tròn đặc, số trắng."""
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r + 3}" fill="#FFFFFF"/>')
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>')
    s.text(cx, cy + r * 0.36, str(n), r * 1.05, True, "#FFFFFF", "middle", check=False)


# ------------------------------------------------------------------ người
def person(s: Svg, cx, cy, h, color, skin=SKIN):
    """Người bán thân, cao h, tâm (cx, cy)."""
    hr = h * 0.2
    hy = cy - h * 0.25
    bw = h * 0.36
    by = cy + h * 0.5
    ty = cy + h * 0.02
    s.raw(f'<path d="M{cx - bw},{by} L{cx - bw},{ty + bw * 0.75} A{bw},{bw * 0.75} 0 0 1 {cx + bw},{ty + bw * 0.75} '
          f'L{cx + bw},{by} Z" fill="{color}"/>')
    s.raw(f'<circle cx="{cx}" cy="{hy}" r="{hr}" fill="{skin}" stroke="{color}" stroke-width="{h * 0.03}"/>')


def check_badge(s: Svg, cx, cy, r, color):
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}" stroke="#FFFFFF" stroke-width="{r * 0.18}"/>')
    s.raw(f'<path d="M{cx - r * 0.45},{cy + r * 0.02} L{cx - r * 0.1},{cy + r * 0.36} L{cx + r * 0.5},{cy - r * 0.34}" '
          f'fill="none" stroke="#FFFFFF" stroke-width="{r * 0.24}" stroke-linecap="round" stroke-linejoin="round"/>')


# ------------------------------------------------------------------ thiết bị
def laptop(s: Svg, cx, cy, w, color):
    h = w * 0.6
    x0, y0 = cx - w / 2, cy - h / 2
    s.raw(f'<rect x="{x0 + w * 0.08}" y="{y0}" width="{w * 0.84}" height="{h * 0.8}" rx="{w * 0.04}" fill="{color}"/>')
    s.raw(f'<rect x="{x0 + w * 0.13}" y="{y0 + h * 0.08}" width="{w * 0.74}" height="{h * 0.62}" rx="{w * 0.02}" '
          f'fill="#FFFFFF"/>')
    for i, ww in enumerate((0.5, 0.36, 0.44)):
        s.raw(f'<rect x="{x0 + w * 0.2}" y="{y0 + h * (0.18 + i * 0.16)}" width="{w * ww}" height="{h * 0.07}" '
              f'rx="{h * 0.035}" fill="{LINE}"/>')
    s.raw(f'<path d="M{x0},{y0 + h * 0.86} L{x0 + w},{y0 + h * 0.86} L{x0 + w * 0.94},{y0 + h} L{x0 + w * 0.06},'
          f'{y0 + h} Z" fill="{color}"/>')


def phone(s: Svg, cx, cy, h, color):
    w = h * 0.55
    x0, y0 = cx - w / 2, cy - h / 2
    s.raw(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="{w * 0.16}" fill="{color}"/>')
    s.raw(f'<rect x="{x0 + w * 0.1}" y="{y0 + h * 0.1}" width="{w * 0.8}" height="{h * 0.74}" rx="{w * 0.06}" '
          f'fill="#FFFFFF"/>')
    s.raw(f'<circle cx="{cx}" cy="{y0 + h * 0.92}" r="{w * 0.06}" fill="#FFFFFF"/>')
    # mã QR tượng trưng
    q = w * 0.5
    qx, qy = cx - q / 2, y0 + h * 0.2
    s.raw(f'<rect x="{qx}" y="{qy}" width="{q}" height="{q}" fill="none" stroke="{INK}" stroke-width="{q * 0.08}"/>')
    for dx, dy in ((0.18, 0.18), (0.58, 0.18), (0.18, 0.58), (0.58, 0.58), (0.4, 0.4)):
        s.raw(f'<rect x="{qx + q * dx}" y="{qy + q * dy}" width="{q * 0.22}" height="{q * 0.22}" fill="{INK}"/>')
    s.raw(f'<rect x="{x0 + w * 0.2}" y="{y0 + h * 0.66}" width="{w * 0.6}" height="{h * 0.07}" rx="{h * 0.035}" '
          f'fill="{TEAL[0]}"/>')


# ------------------------------------------------------------------ cú Glaux
def owl(s: Svg, cx, cy, h, color, belly="#FFFFFF"):
    w = h * 0.78
    top = cy - h / 2
    # tai
    s.raw(f'<path d="M{cx - w * 0.42},{top + h * 0.3} L{cx - w * 0.36},{top} L{cx - w * 0.1},{top + h * 0.2} Z" '
          f'fill="{color}"/>')
    s.raw(f'<path d="M{cx + w * 0.42},{top + h * 0.3} L{cx + w * 0.36},{top} L{cx + w * 0.1},{top + h * 0.2} Z" '
          f'fill="{color}"/>')
    # thân
    s.raw(f'<ellipse cx="{cx}" cy="{cy + h * 0.06}" rx="{w / 2}" ry="{h * 0.44}" fill="{color}"/>')
    s.raw(f'<ellipse cx="{cx}" cy="{cy + h * 0.3}" rx="{w * 0.22}" ry="{h * 0.13}" fill="{belly}" opacity="0.35"/>')
    # mắt
    for sx in (-1, 1):
        ex = cx + sx * w * 0.2
        ey = cy - h * 0.08
        s.raw(f'<circle cx="{ex}" cy="{ey}" r="{w * 0.19}" fill="#FFFFFF"/>')
        s.raw(f'<circle cx="{ex}" cy="{ey}" r="{w * 0.09}" fill="{INK}"/>')
        s.raw(f'<circle cx="{ex + w * 0.03}" cy="{ey - w * 0.03}" r="{w * 0.03}" fill="#FFFFFF"/>')
    # mỏ
    s.raw(f'<path d="M{cx - w * 0.07},{cy + h * 0.06} L{cx + w * 0.07},{cy + h * 0.06} L{cx},{cy + h * 0.17} Z" '
          f'fill="{BEAK}"/>')


# ------------------------------------------------------------------ an toàn
def shield(s: Svg, cx, cy, h, color, tick=True):
    w = h * 0.4
    y0 = cy - h / 2
    s.raw(f'<path d="M{cx},{y0} L{cx + w},{y0 + h * 0.16} L{cx + w},{y0 + h * 0.5} Q{cx + w},{y0 + h * 0.84} {cx},'
          f'{y0 + h} Q{cx - w},{y0 + h * 0.84} {cx - w},{y0 + h * 0.5} L{cx - w},{y0 + h * 0.16} Z" fill="{color}"/>')
    if tick:
        s.raw(f'<path d="M{cx - w * 0.45},{cy + h * 0.02} L{cx - w * 0.08},{cy + h * 0.18} L{cx + w * 0.5},'
              f'{cy - h * 0.16}" fill="none" stroke="#FFFFFF" stroke-width="{h * 0.09}" stroke-linecap="round" '
              f'stroke-linejoin="round"/>')


def lock(s: Svg, cx, cy, h, color, body_fill=None):
    w = h * 0.78
    bh = h * 0.58
    by = cy + h / 2 - bh
    r = w * 0.3
    s.raw(f'<path d="M{cx - r},{by + 1} L{cx - r},{by - h * 0.1} A{r},{r} 0 0 1 {cx + r},{by - h * 0.1} L{cx + r},'
          f'{by + 1}" fill="none" stroke="{color}" stroke-width="{h * 0.11}"/>')
    s.raw(f'<rect x="{cx - w / 2}" y="{by}" width="{w}" height="{bh}" rx="{h * 0.08}" fill="{body_fill or color}"/>')
    s.raw(f'<circle cx="{cx}" cy="{by + bh * 0.42}" r="{h * 0.075}" fill="#FFFFFF"/>')
    s.raw(f'<rect x="{cx - h * 0.03}" y="{by + bh * 0.42}" width="{h * 0.06}" height="{bh * 0.32}" fill="#FFFFFF"/>')


def coin(s: Svg, cx, cy, r, color):
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{BEAK}" stroke="#B45309" stroke-width="{r * 0.1}"/>')
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r * 0.66}" fill="none" stroke="#FFFFFF" stroke-width="{r * 0.08}"/>')
    s.text(cx, cy + r * 0.36, "₫", r * 1.0, True, "#FFFFFF", "middle", check=False)


# ------------------------------------------------------------------ giấy tờ
def folder(s: Svg, cx, cy, w, color):
    h = w * 0.72
    x0, y0 = cx - w / 2, cy - h / 2
    s.raw(f'<path d="M{x0},{y0 + h * 0.12} L{x0 + w * 0.36},{y0 + h * 0.12} L{x0 + w * 0.44},{y0 + h * 0.24} '
          f'L{x0 + w},{y0 + h * 0.24} L{x0 + w},{y0 + h} L{x0},{y0 + h} Z" fill="{color}" opacity="0.55"/>')
    s.raw(f'<rect x="{x0 + w * 0.1}" y="{y0}" width="{w * 0.7}" height="{h * 0.7}" rx="{w * 0.03}" fill="#FFFFFF" '
          f'stroke="{LINE}" stroke-width="2"/>')
    for i in range(3):
        s.raw(f'<rect x="{x0 + w * 0.18}" y="{y0 + h * (0.1 + i * 0.13)}" width="{w * (0.5 - i * 0.08)}" '
              f'height="{h * 0.06}" rx="{h * 0.03}" fill="{LINE}"/>')
    s.raw(f'<path d="M{x0},{y0 + h * 0.36} L{x0 + w},{y0 + h * 0.36} L{x0 + w * 0.95},{y0 + h} L{x0 + w * 0.05},'
          f'{y0 + h} Z" fill="{color}"/>')


def paper(s: Svg, x0, y0, w, h, color, lines=4, fill="#FFFFFF"):
    f = w * 0.22
    s.raw(f'<path d="M{x0},{y0} L{x0 + w - f},{y0} L{x0 + w},{y0 + f} L{x0 + w},{y0 + h} L{x0},{y0 + h} Z" '
          f'fill="{fill}" stroke="{color}" stroke-width="{max(2, w * 0.035)}" stroke-linejoin="round"/>')
    s.raw(f'<path d="M{x0 + w - f},{y0} L{x0 + w - f},{y0 + f} L{x0 + w},{y0 + f}" fill="none" stroke="{color}" '
          f'stroke-width="{max(2, w * 0.035)}" stroke-linejoin="round"/>')
    for i in range(lines):
        ww = w * (0.62 if i % 3 == 2 else 0.74) - (f if i == 0 else 0)
        s.raw(f'<rect x="{x0 + w * 0.13}" y="{y0 + h * 0.2 + i * h * 0.15}" width="{ww}" height="{h * 0.055}" '
              f'rx="{h * 0.027}" fill="{LINE}"/>')


def doc_stack(s: Svg, cx, cy, h, color):
    """Chồng 3 tờ giấy, tờ sau lệch lên-phải; cả chồng nằm gọn trong khung cao h."""
    ph = h * 0.82
    pw = ph * 0.76
    d = h * 0.09
    for i in range(3):
        k = 2 - i                       # 2 = tờ xa nhất
        paper(s, cx - pw / 2 - d + k * d, cy - h / 2 + k * d * -1 + 2 * d, pw, ph, color,
              lines=4 if k == 0 else 0)


def invoice(s: Svg, cx, cy, h, color):
    w = h * 0.7
    x0, y0 = cx - w / 2, cy - h / 2
    n = 6
    zz = " ".join(f"L{x0 + w - k * w / n},{y0 + h - (h * 0.05 if k % 2 else 0)}" for k in range(n + 1))
    s.raw(f'<path d="M{x0},{y0} L{x0 + w},{y0} L{x0 + w},{y0 + h} {zz} Z" fill="#FFFFFF" stroke="{color}" '
          f'stroke-width="{max(2, w * 0.04)}" stroke-linejoin="round"/>')
    for i in range(3):
        s.raw(f'<rect x="{x0 + w * 0.15}" y="{y0 + h * (0.16 + i * 0.15)}" width="{w * (0.7 - (i == 1) * 0.2)}" '
              f'height="{h * 0.06}" rx="{h * 0.03}" fill="{LINE}"/>')
    s.raw(f'<rect x="{x0 + w * 0.15}" y="{y0 + h * 0.7}" width="{w * 0.7}" height="{h * 0.08}" rx="{h * 0.03}" '
          f'fill="{color}"/>')


def book(s: Svg, cx, cy, w, color):
    h = w * 0.78
    x0, y0 = cx - w / 2, cy - h / 2
    s.raw(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="{w * 0.06}" fill="{color}"/>')
    s.raw(f'<rect x="{x0 + w * 0.14}" y="{y0 + h * 0.08}" width="{w * 0.8}" height="{h * 0.84}" rx="{w * 0.03}" '
          f'fill="#FFFFFF"/>')
    for i in range(4):
        y = y0 + h * (0.24 + i * 0.17)
        s.raw(f'<line x1="{x0 + w * 0.24}" y1="{y}" x2="{x0 + w * 0.86}" y2="{y}" stroke="{LINE}" stroke-width="{h * 0.04}"/>')
        s.raw(f'<line x1="{x0 + w * 0.66}" y1="{y - h * 0.08}" x2="{x0 + w * 0.66}" y2="{y + h * 0.02}" stroke="{LINE}" '
              f'stroke-width="{h * 0.03}"/>')


def cloud(s: Svg, cx, cy, w, color):
    h = w * 0.56
    f = color
    s.raw(f'<circle cx="{cx - w * 0.2}" cy="{cy + h * 0.06}" r="{h * 0.34}" fill="{f}"/>')
    s.raw(f'<circle cx="{cx + w * 0.04}" cy="{cy - h * 0.12}" r="{h * 0.46}" fill="{f}"/>')
    s.raw(f'<circle cx="{cx + w * 0.26}" cy="{cy + h * 0.08}" r="{h * 0.32}" fill="{f}"/>')
    s.raw(f'<rect x="{cx - w * 0.4}" y="{cy + h * 0.06}" width="{w * 0.8}" height="{h * 0.34}" rx="{h * 0.17}" fill="{f}"/>')
    sparkle(s, cx + w * 0.03, cy - h * 0.02, h * 0.34, "#FFFFFF")


def sparkle(s: Svg, cx, cy, r, color):
    k = r * 0.22
    s.raw(f'<path d="M{cx},{cy - r} Q{cx + k},{cy - k} {cx + r},{cy} Q{cx + k},{cy + k} {cx},{cy + r} '
          f'Q{cx - k},{cy + k} {cx - r},{cy} Q{cx - k},{cy - k} {cx},{cy - r} Z" fill="{color}"/>')


def chat(s: Svg, cx, cy, w, color, fill="#FFFFFF"):
    h = w * 0.62
    x0, y0 = cx - w / 2, cy - h / 2
    s.raw(f'<path d="M{x0 + h * 0.2},{y0} L{x0 + w - h * 0.2},{y0} Q{x0 + w},{y0} {x0 + w},{y0 + h * 0.2} '
          f'L{x0 + w},{y0 + h * 0.66} Q{x0 + w},{y0 + h * 0.86} {x0 + w - h * 0.2},{y0 + h * 0.86} '
          f'L{x0 + w * 0.36},{y0 + h * 0.86} L{x0 + w * 0.16},{y0 + h * 1.08} L{x0 + w * 0.2},{y0 + h * 0.86} '
          f'L{x0 + h * 0.2},{y0 + h * 0.86} Q{x0},{y0 + h * 0.86} {x0},{y0 + h * 0.66} L{x0},{y0 + h * 0.2} '
          f'Q{x0},{y0} {x0 + h * 0.2},{y0} Z" fill="{fill}" stroke="{color}" stroke-width="{w * 0.045}" '
          f'stroke-linejoin="round"/>')
    for i in (-1, 0, 1):
        s.raw(f'<circle cx="{cx + i * w * 0.2}" cy="{y0 + h * 0.43}" r="{w * 0.06}" fill="{color}"/>')


def magnifier(s: Svg, cx, cy, r, color):
    s.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" fill-opacity="0.55" stroke="{color}" '
          f'stroke-width="{r * 0.22}"/>')
    s.raw(f'<line x1="{cx + r * 0.72}" y1="{cy + r * 0.72}" x2="{cx + r * 1.6}" y2="{cy + r * 1.6}" stroke="{color}" '
          f'stroke-width="{r * 0.34}" stroke-linecap="round"/>')


def network(s: Svg, pts, edges, color, r=9):
    for a, b in edges:
        (x1, y1), (x2, y2) = pts[a], pts[b]
        s.raw(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{r * 0.45}"/>')
    for x, y in pts:
        s.raw(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#FFFFFF" stroke="{color}" stroke-width="{r * 0.45}"/>')
