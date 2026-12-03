"""Bộ ghép SVG tối giản (không thư viện ngoài) + kiểm chữ tràn hộp / chồng chữ bằng ước lượng độ rộng."""
from xml.sax.saxutils import escape

FONT = "Segoe UI, Arial, sans-serif"
INK = "#0F172A"
INK2 = "#334155"
PAL = {
    "user": ("#DBEAFE", "#1D4ED8"),
    "edge": ("#E2E8F0", "#475569"),
    "svc": ("#DCFCE7", "#15803D"),
    "ai": ("#FCE7F3", "#BE185D"),
    "data": ("#EDE9FE", "#6D28D9"),
    "code": ("#CCFBF1", "#0F766E"),
    "human": ("#FEF3C7", "#B45309"),
    "warn": ("#FEE2E2", "#B91C1C"),
    "note": ("#FFFFFF", "#64748B"),
    "panel": ("#F8FAFC", "#94A3B8"),
}


def char_w(c: str) -> float:
    if c == " ":
        return 0.28
    if c in "iljI.,:;!|'’`()[]/\\·•":
        return 0.30
    if c in "mwMW—":
        return 0.86
    if c.isdigit():
        return 0.56
    if c.isupper():
        return 0.66
    if c.isalpha():
        return 0.54
    return 0.58


def text_w(s: str, size: float, bold: bool = False) -> float:
    return sum(char_w(c) for c in s) * size * (1.07 if bold else 1.0)


class Svg:
    def __init__(self, w, h, title, desc, font=FONT, wscale=1.0):
        self.w, self.h = w, h
        self.font, self.wscale = font, wscale   # wscale > 1: ước lượng chữ rộng hơn (phông rộng như Be Vietnam Pro)
        self.el: list[str] = []
        self.texts: list[tuple] = []     # (x0, y0, x1, y1, s)
        self.problems: list[str] = []
        self.title, self.desc = title, desc

    # ---------------------------------------------------------------- primitives
    def rect(self, x, y, w, h, fill, stroke, rx=8, dash=None, sw=1.6):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=12, bold=False, fill=INK, anchor="start", italic=False, check=True):
        w = text_w(s, size, bold) * self.wscale
        x0 = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
        if check:
            self.texts.append((x0, y - size * 0.80, x0 + w, y + size * 0.22, s))
        attrs = f'x="{x}" y="{y}" font-size="{size}"'
        if bold:
            attrs += ' font-weight="700"'
        if italic:
            attrs += ' font-style="italic"'
        if anchor != "start":
            attrs += f' text-anchor="{anchor}"'
        if fill != INK:
            attrs += f' fill="{fill}"'
        self.el.append(f"<text {attrs}>{escape(s)}</text>")
        return x0, x0 + w

    def box(self, x, y, w, h, group, title, lines=(), tsize=14, lsize=12, step=18, pad=10, dash=None,
            first=None, center=False, line_fill=INK2, title_fill=None, rx=8):
        fill, stroke = PAL[group]
        self.rect(x, y, w, h, fill, stroke, rx=rx, dash=dash)
        ty = y + (first if first is not None else tsize + 8)
        tx = x + w / 2 if center else x + pad
        anc = "middle" if center else "start"
        self._fit(x, y, w, h, title, tsize, True, pad, ty)
        self.text(tx, ty, title, tsize, True, title_fill or INK, anc)
        ly = ty + step + (2 if title else 0)
        for ln in lines:
            if isinstance(ln, tuple):
                s, opt = ln
            else:
                s, opt = ln, {}
            sz = opt.get("size", lsize)
            self._fit(x, y, w, h, s, sz, opt.get("bold", False), pad, ly)
            self.text(tx, ly, s, sz, opt.get("bold", False), opt.get("fill", line_fill), anc)
            ly += step
        return ly

    def _fit(self, x, y, w, h, s, size, bold, pad, base):
        tw = text_w(s, size, bold) * self.wscale
        if tw > w - 2 * pad + 2:
            self.problems.append(f"TRÀN NGANG ({tw:.0f} > {w - 2 * pad}): {s!r}")
        if base + size * 0.25 > y + h:
            self.problems.append(f"TRÀN DỌC (đáy {base + size * 0.25:.0f} > {y + h}): {s!r}")

    def line(self, pts, color=INK2, dash=None, head=True, tail=False, sw=1.8, marker="a"):
        d = " ".join(f"{px},{py}" for px, py in pts)
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        if head:
            extra += f' marker-end="url(#{marker})"'
        if tail:
            extra += f' marker-start="url(#{marker}s)"'
        self.el.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round"{extra}/>')

    def badge(self, cx, cy, n, color=INK2):
        self.el.append(f'<circle cx="{cx}" cy="{cy}" r="10" fill="#FFFFFF" stroke="{color}" stroke-width="1.6"/>')
        self.text(cx, cy + 4, str(n), 11, True, color, "middle", check=False)

    def raw(self, s):
        self.el.append(s)

    # ---------------------------------------------------------------- output + checks
    def overlaps(self):
        out = []
        t = self.texts
        for i in range(len(t)):
            for j in range(i + 1, len(t)):
                a, b = t[i], t[j]
                if a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1:
                    out.append(f"CHỒNG: {a[4]!r} <> {b[4]!r}")
        for a in t:
            if a[0] < 0 or a[2] > self.w or a[1] < 0 or a[3] > self.h:
                out.append(f"RA NGOÀI KHUNG: {a[4]!r}")
        return out

    def render(self):
        defs = []
        for mid, col in (("a", INK2), ("ad", "#6D28D9"), ("ar", "#B91C1C"), ("aa", "#BE185D")):
            defs.append(f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                        f'orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>')
            defs.append(f'<marker id="{mid}s" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" '
                        f'orient="auto"><path d="M10,0 L0,5 L10,10 z" fill="{col}"/></marker>')
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
                f'font-family="{self.font}" fill="{INK}" role="img" aria-labelledby="t d">\n'
                f'<title id="t">{escape(self.title)}</title>\n<desc id="d">{escape(self.desc)}</desc>\n'
                f'<defs>{"".join(defs)}</defs>\n'
                f'<rect x="0" y="0" width="{self.w}" height="{self.h}" fill="#FFFFFF"/>\n')
        return head + "\n".join(self.el) + "\n</svg>\n"
