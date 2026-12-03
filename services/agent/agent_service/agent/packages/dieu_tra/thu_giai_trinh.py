"""thu_giai_trinh.py — THƯ GIẢI TRÌNH SỐ DƯ gửi khách (bản nháp; nhân viên duyệt rồi TỰ gửi — hệ thống không gửi).

Hàm THUẦN (không I/O, 0 lượt LLM): điền mẫu bằng code từ DỮ LIỆU TOOL của lượt chạy (`ctx.outputs`: load_case,
inspect_payments, inspect_timeline, check_rules) + hành động cuối (`recommended_action.type`) + trạng thái guardrail.

Luật (AGENTS.md):
- MỌI con số / ngày / mã trong thư lấy từ dữ liệu tool; KHÔNG đọc lời văn LLM (answer, finding, reason của đề xuất).
  Mỗi giá trị đưa vào thư được ghi vào `can_cu` kèm nguồn ⇒ test kiểm được bằng code.
- Chỉ giao dịch SUCCESS ĐÃ XÁC MINH là "đã nhận" (B2). PENDING/UNKNOWN/SUCCESS chưa xác minh/FAILED và lời khách tự
  khai ⇒ câu riêng, KHÔNG trừ vào số còn lại (số còn lại = `evaluation.balance` của Rule Engine).
- Văn bản khách/hợp đồng là dữ liệu KHÔNG đáng tin: không chép nguyên văn phản hồi, lý do tranh chấp, ghi chú thoả
  thuận vào thư. Tên khách lấy từ hồ sơ và được lọc ký tự.
- Thiếu dữ liệu ⇒ bỏ câu đó; thiếu kết quả Rule Engine / chưa có hành động / bị BLOCK ⇒ `san_sang = False`, không soạn.
"""

from __future__ import annotations

import re
from datetime import date

DEFAULT_XAC_MINH_URL = "/verify"   # cổng xác minh tầng 1 (đặc tả P1); /xac-minh cũ tự chuyển hướng
CHU_KY = "Trân trọng,\nBộ phận Công nợ — GlauxFlow"
GHI_CHU_CHUNG = ("Bản nháp do hệ thống điền từ dữ liệu đã xác minh (không dùng AI). Nhân viên đọc, chỉnh nếu cần, duyệt "
                 "rồi bấm «Gửi email cho khách» — hệ thống KHÔNG tự gửi khi chưa có người duyệt.")
# P4: CHỖ GIỮ mã xác minh. DB chỉ có hash của mã ⇒ thư lưu KHÔNG BAO GIỜ chứa mã rõ; trình duyệt (khung "mã chỉ hiện một
# lần" của nhân viên, cổng tầng 2 của khách) thay đúng cụm này bằng mã đang có trong bộ nhớ trang (frontend fillVerifyCode).
MA_XAC_MINH_CHO = "mã xác minh sẽ có trong yêu cầu thanh toán gửi tới Quý khách"

_TEN_BAD = re.compile(r"[^\w\s.,()&'/-]", re.UNICODE)
_MA_BAD = re.compile(r"[^A-Za-z0-9._/-]")


def _tien(n) -> str:
    return f"{int(n):,}".replace(",", ".") + "đ"


def _ngay(s) -> str | None:
    """'2026-11-05' / '2026-11-05T10:00:00' / date ⇒ '05/11/2026'; không đọc được ⇒ None (bỏ câu, không đoán)."""
    if isinstance(s, date):
        return s.strftime("%d/%m/%Y")
    try:
        return date.fromisoformat(str(s or "")[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return None


def _ten(s) -> str:
    """Tên khách từ hồ sơ: bỏ ký tự lạ, gộp khoảng trắng, tối đa 120 ký tự (dữ liệu nhập — không tin tuyệt đối)."""
    return " ".join(_TEN_BAD.sub(" ", str(s or "")).split())[:120]


def _ma(s) -> str:
    return _MA_BAD.sub("", str(s or ""))[:40]


def _so(x) -> int | None:
    return x if isinstance(x, int) and not isinstance(x, bool) and x >= 0 else None


def chua_san_sang(ly_do: str, loai: str | None = None) -> dict:
    return {"san_sang": False, "loai": loai, "tieu_de": "", "noi_dung": "", "can_cu": [], "ghi_chu": [ly_do],
            "tu_dong_gui": False}


class _Can:
    """Ghi lại từng giá trị đưa vào thư + nguồn trong dữ liệu tool."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def __call__(self, gia_tri: str, nguon: str) -> str:
        if not any(r["gia_tri"] == gia_tri and r["nguon"] == nguon for r in self.rows):
            self.rows.append({"gia_tri": gia_tri, "nguon": nguon})
        return gia_tri


def soan_thu(*, case: dict, outputs: dict, action: str | None, guard_status: str | None,
             xac_minh_url: str = DEFAULT_XAC_MINH_URL) -> dict:
    """Trả {san_sang, loai, tieu_de, noi_dung, can_cu:[{gia_tri, nguon}], ghi_chu:[...], tu_dong_gui: False}."""
    if not action:
        return chua_san_sang("Chưa đủ bằng chứng để soạn thư: lượt chạy chưa có hành động được đề xuất.")
    if guard_status == "BLOCK":
        return chua_san_sang("Chưa soạn thư: đề xuất bị Rule Engine chặn (BLOCK).", action)
    ev = (outputs.get("check_rules") or {}).get("evaluation") or {}
    if not ev:
        return chua_san_sang("Chưa đủ bằng chứng để soạn thư: chưa có kết quả Rule Engine (check_rules).", action)
    lc = outputs.get("load_case") or case or {}
    inv = lc.get("invoice") or (case or {}).get("invoice") or {}
    inv_no = _ma(inv.get("invoice_no"))
    if not inv_no:
        return chua_san_sang("Chưa đủ bằng chứng để soạn thư: thiếu mã hoá đơn.", action)

    can = _Can()
    flags = set(ev.get("flags") or [])
    ghi_chu = [GHI_CHU_CHUNG]
    pay = outputs.get("inspect_payments")
    tl = outputs.get("inspect_timeline")
    ma_hd = can(inv_no, "load_case.invoice.invoice_no")
    amt = _so(inv.get("amount"))
    han = _ngay(inv.get("due_date"))
    balance, paid, pending = _so(ev.get("balance")), _so(ev.get("paid_verified")), _so(ev.get("pending_amount"))

    def gioi_thieu(co_so_tien: bool) -> str:
        chi_tiet = []
        if co_so_tien and amt is not None:
            chi_tiet.append(can(_tien(amt), "load_case.invoice.amount"))
        if co_so_tien and han:
            chi_tiet.append("hạn " + can(han, "load_case.invoice.due_date"))
        return (f"GlauxFlow xin gửi Quý khách thông tin về hoá đơn {ma_hd}"
                + (f" ({', '.join(chi_tiet)})" if chi_tiet else "") + ".")

    def da_nhan() -> list[str]:
        """Chỉ SUCCESS đã xác minh (B2)."""
        if pay is None:
            if paid:
                ghi_chu.append("Lượt chạy chưa xem chi tiết giao dịch (inspect_payments): thư chỉ nêu tổng đã xác minh.")
                return [f"Chúng tôi đã nhận và xác minh tổng cộng {can(_tien(paid), 'check_rules.evaluation.paid_verified')}."]
            return []
        out = []
        for i, p in enumerate(pay.get("payments") or []):
            if p.get("status") != "SUCCESS" or not p.get("verified_at") or _so(p.get("amount")) is None:
                continue
            cau = f"Chúng tôi đã nhận {can(_tien(p['amount']), f'inspect_payments.payments[{i}].amount')}"
            d = _ngay(p.get("verified_at"))
            if d:
                cau += f" (xác nhận ngày {can(d, f'inspect_payments.payments[{i}].verified_at')}"
            ref = _ma(p.get("provider_ref"))
            if ref:
                cau += (", " if d else " (") + f"mã GD {can(ref, f'inspect_payments.payments[{i}].provider_ref')})"
            elif d:
                cau += ")"
            out.append(cau + ".")
        return out

    def chua_xac_nhan() -> list[str]:
        """PENDING/UNKNOWN/SUCCESS chưa xác minh/FAILED + lời khách khai: KHÔNG trừ vào số còn lại."""
        out = []
        if pay is None:
            if pending:
                out.append(f"Khoản {can(_tien(pending), 'check_rules.evaluation.pending_amount')} đang chờ ngân hàng "
                           "xác nhận; chúng tôi sẽ cập nhật khi có kết quả. Khoản này chưa được trừ vào số còn lại.")
        else:
            for i, p in enumerate(pay.get("payments") or []):
                st, a = p.get("status"), _so(p.get("amount"))
                if a is None or (st == "SUCCESS" and p.get("verified_at")):
                    continue
                ref = _ma(p.get("provider_ref"))
                ma = f" (mã GD {can(ref, f'inspect_payments.payments[{i}].provider_ref')})" if ref else ""
                tien = can(_tien(a), f"inspect_payments.payments[{i}].amount")
                if st == "FAILED":
                    out.append(f"Giao dịch {tien}{ma} không thành công nên chưa được ghi nhận.")
                else:
                    out.append(f"Khoản {tien}{ma} Quý khách đã chuyển hiện chưa được ngân hàng xác nhận; chúng tôi "
                               "sẽ cập nhật khi có kết quả. Khoản này chưa được trừ vào số còn lại.")
        if "CUSTOMER_CLAIMS_PAID" in flags and not out:
            khai = [(i, r) for i, r in enumerate((tl or {}).get("responses") or [])
                    if r.get("claims_paid") or "claims_paid" in (r.get("intents") or [])]
            d = _ngay(khai[-1][1].get("received_at")) if khai else None
            ngay = f" ngày {can(d, f'inspect_timeline.responses[{khai[-1][0]}].received_at')}" if d else ""
            out.append(f"Khoản Quý khách báo đã chuyển (thông tin Quý khách gửi{ngay}) chưa được ngân hàng xác nhận "
                       "trên hệ thống; chúng tôi sẽ cập nhật khi có kết quả. Khoản này chưa được trừ vào số còn lại.")
        return out

    def yeu_cau_mo() -> list[str]:
        out = []
        for i, r in enumerate((pay or {}).get("open_payment_requests") or []):
            a = _so(r.get("amount"))
            if a is not None:
                out.append(f"Yêu cầu thanh toán {can(_tien(a), f'inspect_payments.open_payment_requests[{i}].amount')} "
                           "đã gửi tới Quý khách đang chờ kết quả; xin Quý khách không thanh toán trùng.")
        if not out and "OPEN_PAYMENT_REQUEST" in flags:
            out.append("Đã có một yêu cầu thanh toán gửi tới Quý khách đang chờ kết quả; xin Quý khách không thanh toán trùng.")
        return out

    than: list[str] = []
    if action == "collect_remaining":
        loai = "thu_phan_con_lai"
        if balance is None or balance == 0:
            return chua_san_sang("Chưa đủ bằng chứng để soạn thư thu tiền: Rule Engine không trả số dư dương.", action)
        than += [gioi_thieu(True)] + da_nhan() + chua_xac_nhan()
        than.append(f"Số còn lại cần thanh toán là {can(_tien(balance), 'check_rules.evaluation.balance')}. Quý khách "
                    "vui lòng thanh toán theo yêu cầu thanh toán chính thức mà GlauxFlow sẽ gửi sau khi hồ sơ được duyệt.")
        ghi_chu.append("Chỉ gửi thư sau khi đề xuất thu được người có thẩm quyền duyệt và yêu cầu thanh toán đã phát hành.")
    elif action == "wait_verification":
        loai = "dang_xac_minh"
        than += [gioi_thieu(True)] + da_nhan() + chua_xac_nhan() + yeu_cau_mo()
        if balance is not None:
            than.append(f"Theo ghi nhận hiện tại, số còn lại là {can(_tien(balance), 'check_rules.evaluation.balance')} "
                        "(chưa trừ các khoản đang chờ xác nhận nêu trên).")
        than.append("Quý khách chưa cần thực hiện thêm thanh toán nào trong lúc chờ; chúng tôi sẽ thông báo lại ngay khi có "
                    "kết quả xác nhận.")
    elif action == "stop_reminder":
        if "PAID_IN_FULL" in flags or balance == 0:
            loai = "da_tra_du"
            than += [gioi_thieu(True)] + da_nhan()
            than.append(f"Hoá đơn {ma_hd} đã được thanh toán đủ; chúng tôi sẽ không gửi thêm nhắc thanh toán cho hoá đơn "
                        "này. GlauxFlow chân thành cảm ơn Quý khách.")
        elif "ACTIVE_EXTENSION" in flags and _ngay(ev.get("effective_due_date")):
            loai = "dang_gia_han"
            than.append(gioi_thieu(False))
            moi = can(_ngay(ev["effective_due_date"]), "check_rules.evaluation.effective_due_date")
            than.append(f"Theo thoả thuận gia hạn đã được duyệt, hạn thanh toán của hoá đơn {ma_hd} là ngày {moi}. "
                        "Chúng tôi sẽ không gửi nhắc thanh toán trước thời hạn này. Cảm ơn Quý khách đã hợp tác.")
        else:
            loai = "chua_den_han"
            than.append(gioi_thieu(False))
            d = _ngay(ev.get("effective_due_date")) or han
            nguon = "check_rules.evaluation.effective_due_date" if _ngay(ev.get("effective_due_date")) else "load_case.invoice.due_date"
            than.append(f"Hoá đơn {ma_hd} chưa đến hạn thanh toán" + (f" (hạn {can(d, nguon)})" if d else "")
                        + ". Thư này chỉ nhằm cung cấp thông tin; Quý khách chưa cần thực hiện thao tác nào.")
    elif action == "request_evidence":
        loai = "bo_sung_chung_tu"
        than += [gioi_thieu(False)] + da_nhan() + chua_xac_nhan()
        if flags & {"OPEN_DISPUTE", "CUSTOMER_DISPUTES"}:
            than.append("Chúng tôi đã ghi nhận ý kiến của Quý khách về hoá đơn này và đang rà soát.")
        than.append("Để xác minh, xin Quý khách vui lòng gửi bổ sung chứng từ liên quan (ví dụ: uỷ nhiệm chi hoặc biên lai "
                    "chuyển khoản, biên bản nghiệm thu, thư trao đổi). Trong thời gian xác minh, chúng tôi chưa yêu cầu "
                    "Quý khách thanh toán thêm khoản nào cho hoá đơn này.")
    elif action == "escalate_approval":
        loai = "dang_xem_xet"
        than.append(gioi_thieu(False))
        if flags & {"INSTALLMENT_REQUESTED", "CUSTOMER_REQUESTS_TERMS"}:
            than.append("Đề nghị của Quý khách về thời hạn/chia đợt thanh toán đang được cấp có thẩm quyền xem xét.")
        else:
            than.append("Hồ sơ của Quý khách đang được cấp có thẩm quyền xem xét.")
        than.append("Chúng tôi sẽ thông báo kết quả và lịch thanh toán (nếu có thay đổi) ngay khi có quyết định; hiện chưa có "
                    "số tiền hoặc thời hạn mới.")
    else:
        return chua_san_sang(f"Chưa có mẫu thư cho hành động {_ma(action)}.", action)

    ten = _ten((lc.get("customer") or {}).get("name") or ((case or {}).get("customer") or {}).get("name"))
    if ten:
        can(ten, "load_case.customer.name")
    url = (xac_minh_url or DEFAULT_XAC_MINH_URL).strip()
    if not url.startswith(("https://", "http://")):
        ghi_chu.append(f"Đường dẫn trang xác minh đang là đường dẫn tương đối ({url}); thay bằng địa chỉ đầy đủ của cổng "
                       "GlauxFlow trước khi gửi (cấu hình XAC_MINH_URL).")
    chong_lua_dao = ("Lưu ý phòng tránh lừa đảo: Quý khách chỉ thanh toán theo yêu cầu thanh toán chính thức của GlauxFlow "
                     f"có mã xác minh ({MA_XAC_MINH_CHO}). Trước khi thanh toán, "
                     f"Quý khách có thể kiểm tra mã tại {url}. Nếu nhận được hướng dẫn chuyển tiền không có mã xác minh "
                     "hoặc mã không khớp, xin đừng thanh toán và liên hệ ngay với chúng tôi.")
    noi_dung = "\n\n".join([f"Kính gửi Quý khách {ten}," if ten else "Kính gửi Quý khách,", " ".join(than), chong_lua_dao,
                            "Nếu cần trao đổi thêm, Quý khách vui lòng phản hồi thư này.", CHU_KY])
    return {"san_sang": True, "loai": loai, "tieu_de": f"GlauxFlow — thông tin hoá đơn {ma_hd}", "noi_dung": noi_dung,
            "can_cu": can.rows, "ghi_chu": ghi_chu, "tu_dong_gui": False}
