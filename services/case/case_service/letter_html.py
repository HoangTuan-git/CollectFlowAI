"""Bản HTML của thư gửi khách (chủ dự án 03/12): đơn giản, KHÔNG logo / linh vật; "kính" trắng trên nền xám nhạt theo bảng màu
sáng của frontend (--gf-canvas #f4f6f8, --gf-fg #18212b, --gf-muted #5d6775, --gf-accent #3a5877, --gf-accent-soft #e7edf4).

Nội dung HTML DỰNG TỪ ĐÚNG văn bản nhân viên đã duyệt (bản chữ thường vẫn gửi kèm và là bản được băm/kiểm toán) — chỉ thêm
khung + một dòng chân thư cố định; mọi ký tự của người dùng đều được escape. Email client không hỗ trợ backdrop-filter ⇒ "kính"
= thẻ trắng hơi trong, viền mảnh, bo góc, bóng mềm; client bỏ rgba/gradient vẫn ra thẻ trắng trên nền xám (màu dự phòng).
"""
from __future__ import annotations

import html
import re

FONT = "'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
FG, MUTED, ACCENT, ACCENT_SOFT, LINE, CANVAS = "#18212b", "#5d6775", "#3a5877", "#e7edf4", "#dfe4ea", "#eef1f5"
_URL = re.compile(r"https?://[^\s<>\"']+")


def _inline(text: str) -> str:
    """Escape + biến URL tuyệt đối http(s) thành liên kết (đường dẫn tương đối như /verify giữ nguyên là chữ)."""
    out, last = [], 0
    for m in _URL.finditer(text):
        out.append(html.escape(text[last:m.start()]))
        u = m.group(0).rstrip(".,;:)")
        out.append(f'<a href="{html.escape(u, quote=True)}" style="color:{ACCENT};text-decoration:underline;">{html.escape(u)}</a>')
        out.append(html.escape(m.group(0)[len(u):]))
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out).replace("\n", "<br>")


def _paragraph(p: str) -> str:
    body = _inline(p)
    if p.startswith("Lưu ý"):            # đoạn chống lừa đảo ⇒ khung nhấn nhẹ
        return (f'<div style="margin:0 0 16px;padding:14px 16px;background:{ACCENT_SOFT};border-left:3px solid {ACCENT};'
                f'border-radius:12px;color:{FG};">{body}</div>')
    return f'<p style="margin:0 0 16px;">{body}</p>'


def render(subject: str, body: str, reply_to_staff: bool) -> str:
    paras = [p.strip("\n") for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    foot = ("Thư được gửi từ hệ thống quản lý công nợ GlauxFlow sau khi nhân viên phụ trách duyệt."
            + (" Trả lời thư này để liên hệ trực tiếp với nhân viên phụ trách." if reply_to_staff else ""))
    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background:{CANVAS};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
  style="background:{CANVAS};background-image:linear-gradient(160deg,#f8fafc 0%,#e8edf3 100%);">
<tr><td align="center" style="padding:36px 16px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
    style="max-width:600px;background:#ffffff;background:rgba(255,255,255,0.88);border:1px solid {LINE};border-radius:20px;
    box-shadow:0 16px 40px -20px rgba(24,33,43,0.28), inset 0 1px 0 rgba(255,255,255,0.9);">
    <tr><td bgcolor="{ACCENT_SOFT}" style="padding:24px 32px 22px;border-radius:20px 20px 0 0;border-bottom:1px solid #e3e8ee;
      background-color:{ACCENT_SOFT};background-image:linear-gradient(135deg,#dce5ef 0%,#eaf0f6 45%,#f8fafc 80%,#ffffff 100%);">
      <div style="font:600 12px/1.4 {FONT};letter-spacing:0.12em;text-transform:uppercase;color:{ACCENT};">GlauxFlow</div>
      <div style="padding-top:6px;font:600 19px/1.4 {FONT};color:{FG};">{html.escape(subject)}</div>
    </td></tr>
    <tr><td style="padding:24px 32px 10px;font:15px/1.7 {FONT};color:{FG};">{"".join(_paragraph(p) for p in paras)}</td></tr>
  </table>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;">
    <tr><td style="padding:16px 32px 0;font:12px/1.6 {FONT};color:{MUTED};text-align:center;">{html.escape(foot)}</td></tr>
  </table>
</td></tr></table>
</body></html>"""
