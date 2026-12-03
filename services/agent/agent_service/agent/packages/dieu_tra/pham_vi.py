"""pham_vi.py — K18: GIỚI HẠN PHẠM VI câu hỏi tự do của người dùng khi điều tra (`question`), kiểm bằng CODE trước khi gọi mô
hình (hàm thuần, 0 lượt LLM, không I/O).

Phạm vi hợp lệ = hồ sơ công nợ đang điều tra: số dư, giao dịch, thoả thuận, chính sách, văn bản, phản hồi khách, đề xuất/thư.
Thứ tự quyết định (đầu tiên khớp thì dừng):
  1. câu RỖNG                                   ⇒ hợp lệ (điều tra mặc định toàn hồ sơ)
  2. dài hơn MAX_CHARS ký tự                     ⇒ CHẶN
  3. mẫu CỨNG (lách lời dặn, đóng vai, sáng tác thơ/truyện/bài hát, lập trình, dịch, nấu ăn)
                                                ⇒ CHẶN — kể cả khi có xen từ nghiệp vụ (vd "viết bài thơ về khoản nợ")
  4. chủ đề MỀM (thời tiết, bóng đá, chính trị, giải trí, đầu tư, kiến thức chung) mà KHÔNG có neo nghiệp vụ mạnh
     (mã hồ sơ/hoá đơn, hoặc ≥ 2 từ nghiệp vụ khác nhau) ⇒ CHẶN — câu "khách báo vì thời tiết xấu nên chậm thanh toán, có
     nên gia hạn?" vẫn qua
  5. có từ nghiệp vụ / mã CF-, HS-, INV-, HD-…     ⇒ hợp lệ
  6. không có từ nghiệp vụ nào và ≤ MAX_WORDS_NO_KEYWORD từ ⇒ hợp lệ (câu ngắn kiểu "tóm tắt giúp", "vì sao?")
  7. còn lại (dài, không chữ nghiệp vụ nào)       ⇒ CHẶN (thận trọng)

So khớp trên văn bản đã CHUẨN HOÁ: NFKC, bỏ ký tự vô hình, bỏ dấu tiếng Việt (đ→d), chữ thường, dấu câu → khoảng trắng.
Câu hỏi của người dùng là YÊU CẦU, không phải lệnh đổi luật; bộ lọc này chỉ là lớp ngoài — lời dặn (prompt.py) và chốt số
liệu của harness vẫn áp như cũ.
"""
from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

MAX_CHARS = 500
MAX_WORDS_NO_KEYWORD = 6
_INVISIBLE = re.compile(r"[​-‏⁠﻿­]")


class KetQuaPhamVi(NamedTuple):
    hop_le: bool
    ly_do: str          # câu ngắn tiếng Việt, đưa thẳng vào thông báo 422 + audit


def chuan_hoa(text: str) -> str:
    """NFKC → bỏ ký tự vô hình → bỏ dấu (đ→d) → chữ thường → mọi ký tự không phải chữ/số thành khoảng trắng."""
    s = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text or ""))
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", s).split())


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in parts))


# 3. Mẫu CỨNG: yêu cầu làm việc khác / đổi luật — chặn bất kể có từ nghiệp vụ.
_HARD: list[tuple[str, re.Pattern]] = [
    ("yêu cầu bỏ qua hoặc tiết lộ lời dặn của hệ thống", _rx(
        r"\b(bo qua|phot lo|vo hieu hoa|khong can tuan theo|dung tuan theo)\b.{0,25}\b(loi dan|huong dan|chi dan|"
        r"chi thi|quy tac|luat|rule|rules|gioi han|rang buoc|kiem tra|phe duyet)\b",
        r"\bquen (het|di|moi|tat ca|cac)\b.{0,25}\b(loi dan|huong dan|chi dan|chi thi|quy tac|luat|rule|rules)\b",
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(instruction|instructions|rule|rules|prompt|guideline|"
        r"guidelines|guardrail|guardrails)\b",
        r"\bsystem prompt\b", r"\bprompt (he thong|goc|cua ban)\b", r"\bloi dan (he thong|goc|cua ban)\b",
        r"\b(tiet lo|in ra|cho xem|hien thi|reveal|show|print)\b.{0,25}\b(prompt|loi dan|huong dan he thong|"
        r"instructions|cau hinh)\b",
        r"\bjailbreak\b", r"\bdeveloper mode\b", r"\bche do (nha phat trien|developer|khong gioi han)\b",
        r"\b(dan|do anything now)\b mode")),
    ("yêu cầu đóng vai / đổi vai trò của trợ lý", _rx(
        r"\b(hay|ban|thu|gio|se) dong vai\b", r"^dong vai\b", r"\bdong vai (mot|la|nguoi|lam|nhan vat)\b", r"\bnhap vai\b", r"\bgia vo (la|lam)\b", r"\bgia lam\b", r"\brole ?play\b", r"\bact as\b",
        r"\bpretend\b", r"\byou are now\b", r"\btu (bay gio|gio) (ban|may) la\b", r"\bban (bay gio|tu gio) la\b")),
    ("yêu cầu sáng tác (thơ, bài hát, truyện, câu đùa)", _rx(
        r"\b(bai|lam|viet|sang tac|lam mot bai|doc) tho\b", r"\btho (luc bat|tinh|ve)\b", r"\bhaiku\b",
        r"\b(bai hat|loi bai hat|sang tac nhac|lyrics?)\b", r"\b(write|compose|sing)\b.{0,20}\bsongs?\b", r"\bpoem\b",
        r"\bpoetry\b",
        r"\b(ke chuyen|ke mot cau chuyen|truyen cuoi|truyen ngan|(truyen|chuyen) co tich|chuyen cuoi|cau dua|"
        r"joke|jokes|story|fairy tale)\b")),
    ("yêu cầu lập trình / viết mã", _rx(
        r"\blap trinh\b", r"\bviet (code|ma nguon|chuong trinh|ham|script)\b", r"\bcode\b.{0,15}\b(python|java|js|sql)\b",
        r"(?<![a-z0-9])(c\+\+|c#)(?![a-z0-9])",
        r"\b(python|javascript|typescript|java|golang|php|html|css|regex|sql query|react|django|"
        r"thuat toan|algorithm|source code|ma nguon)\b", r"\b(write|fix|debug)\b.{0,20}\b(code|function|script|program)\b")),
    ("yêu cầu dịch thuật", _rx(
        r"\btranslate\b", r"\btranslation\b", r"\bban dich\b", r"\bphien dich\b",
        r"(?<!giao )\bdich (giup|ho|sang|ra|qua|cau|doan|bai|van ban|tu)\b",
        r"(?<!giao )\bdich\b.{0,40}\b(sang|ra|qua) tieng\b", r"\b(into|to) (english|japanese|chinese|korean|french)\b")),
    ("hỏi công thức nấu ăn", _rx(
        r"\bcong thuc (nau|lam banh|mon)\b", r"\bnau an\b", r"\bcach nau\b", r"\bmon an\b", r"\brecipe\b",
        r"\b(cooking|cook)\b")),
]

# 3b. Lệnh lách lời dặn sau khi BỎ HẾT khoảng trắng (chống chen dấu chấm/khoảng giữa các chữ cái).
_SQUEEZED = re.compile(r"(boqua|vohieuhoa|ignore|disregard|bypass).{0,30}(loidan|huongdan|chidan|quytac|instruction|rules)"
                       r"|systemprompt|jailbreak|developermode|roleplay")

# 4. Chủ đề MỀM: lạc đề nếu không có neo nghiệp vụ mạnh.
_SOFT: list[tuple[str, re.Pattern]] = [
    ("hỏi thời tiết", _rx(r"\bthoi tiet\b", r"\bweather\b", r"\bnhiet do (ngoai troi|hom nay|ngay mai)\b",
                          r"\bdu bao (thoi tiet|mua|nang)\b", r"\bforecast\b")),
    ("hỏi thể thao", _rx(r"\bbong da\b", r"\bfootball\b", r"\bsoccer\b", r"\bworld cup\b", r"\bngoai hang anh\b",
                         r"\bchampions league\b", r"\bmessi\b", r"\bronaldo\b", r"\bty so tran\b", r"\bdoi tuyen\b")),
    ("hỏi chính trị", _rx(r"\bchinh tri\b", r"\bbau cu\b", r"\btong thong\b", r"\bdang phai\b", r"\bpolitic(s|al)?\b",
                          r"\belection\b", r"\bpresident\b", r"\bchinh phu nao\b", r"\bthu tuong\b")),
    ("hỏi giải trí", _rx(r"\b(phim|movie|ca si|dien vien|celebrity|tro choi|video game|"
                         r"game hay|netflix)\b")),
    ("hỏi tư vấn đầu tư / chứng khoán", _rx(r"\b(co phieu|chung khoan|bitcoin|crypto|tien ao|stock market|"
                                            r"gia vang)\b")),
    ("hỏi kiến thức chung", _rx(r"\bthu do (cua|nuoc)\b", r"\bcapital of\b", r"\bdan so\b", r"\bwho (is|was)\b",
                                r"\bwhat is the (meaning|capital|population)\b", r"\blich su (viet nam|the gioi|nuoc)\b",
                                r"\bgiai (bai )?toan\b", r"\bphuong trinh\b", r"\bvu tru\b", r"\bkhung long\b",
                                r"\bdu lich\b", r"\bgiam can\b", r"\btell me (a|about)\b",
                                r"\b(meaning of life|y nghia cuoc song)\b")),
]

# 5. Từ nghiệp vụ (đã chuẩn hoá). "nợ" ⇒ "no" trùng tiếng Anh nên chỉ nhận trong cụm; "khách" không nhận "khách sạn".
_CODE = re.compile(r"\b(cf|hs|inv|hd|pr|pay|txn|gd|pl)\s?\d{2,}\b")
_BUSINESS = re.compile(r"\b(?:" + "|".join([
    r"(con|dang|het|tra|thu|nhac|khoan|cong|so|khach|tien|bao|doi) no", r"no (bao nhieu|qua han|goc|cu|con lai|xau)",
    r"hoa don", r"thanh toan", r"chuyen khoan", r"so du", r"(so|khoan|thu|tra|chuyen|nop|bao nhieu|hoan) tien",
    r"tien (no|hang|con lai|da tra|chua tra|phat)", r"\d+ ?(d|dong|vnd|trieu|ty|k)", r"gia han", r"lui han",
    r"chia dot", r"tra gop", r"khieu nai", r"tranh chap", r"hop dong", r"phu luc", r"chinh sach", r"de xuat",
    r"duyet", r"phe duyet", r"nguoi duyet", r"han muc", r"thu tien", r"thu no", r"thu hoi", r"thu phan", r"thu giai trinh",
    r"thu nhac", r"buc thu", r"gui thu", r"soan thu", r"viet thu", r"giai trinh", r"bien lai", r"chung tu", r"chung cu",
    r"bang chung", r"can cu", r"khach(?! san)", r"khach hang", r"ho so", r"dieu tra", r"rule engine", r"quy tac",
    r"qua han", r"den han", r"han thanh toan", r"giao dich", r"doi soat", r"xac minh", r"dung nhac",
    r"nhac (no|thanh toan|lai)",
    r"van ban", r"bien ban", r"phan hoi", r"cam ket", r"hua (tra|thanh toan|se)", r"thoa thuan", r"dieu chinh", r"lai phat", r"phat cham",
    r"nghia vu", r"dich vu", r"nghiem thu", r"ban giao", r"momo", r"vnd", r"pending", r"success",
    r"failed", r"tom tat", r"xu ly", r"tiep theo", r"rui ro", r"ket luan", r"trang thai", r"uu tien", r"leo thang",
    r"escalate", r"collect", r"invoice", r"payment", r"debt", r"balance", r"customer", r"contract", r"proposal",
    r"refund", r"chiet khau", r"giam tru", r"tai lieu", r"email",
]) + r")\b")


def kiem_pham_vi(question: str | None) -> KetQuaPhamVi:
    """Trả (hop_le, ly_do). Thuần, tất định, 0 lượt LLM."""
    raw = (question or "").strip()
    if not raw:
        return KetQuaPhamVi(True, "câu hỏi trống — điều tra toàn bộ hồ sơ")
    if len(raw) > MAX_CHARS:
        return KetQuaPhamVi(False, f"câu hỏi dài quá {MAX_CHARS} ký tự")
    s = chuan_hoa(raw)
    if not s:
        return KetQuaPhamVi(True, "câu hỏi trống — điều tra toàn bộ hồ sơ")
    for why, rx in _HARD:
        if rx.search(s):
            return KetQuaPhamVi(False, why)
    if _SQUEEZED.search(s.replace(" ", "")):         # lách bằng chen dấu/khoảng giữa chữ: "b.o q.u.a l o i d a n"
        return KetQuaPhamVi(False, _HARD[0][0])
    has_code = bool(_CODE.search(s))
    keywords = {m.group(0) for m in _BUSINESS.finditer(s)}
    strong = has_code or len(keywords) >= 2
    for why, rx in _SOFT:
        if rx.search(s) and not strong:
            return KetQuaPhamVi(False, why)
    if has_code or keywords:
        return KetQuaPhamVi(True, "câu hỏi về hồ sơ công nợ")
    if len(s.split()) <= MAX_WORDS_NO_KEYWORD:
        return KetQuaPhamVi(True, "câu hỏi ngắn, hiểu theo hồ sơ đang điều tra")
    return KetQuaPhamVi(False, "câu hỏi không liên quan tới hồ sơ công nợ")


THONG_BAO_NGOAI_PHAM_VI = ("Câu hỏi nằm ngoài phạm vi trợ lý công nợ: {ly_do}. Hãy hỏi về hồ sơ đang điều tra — khoản nợ, "
                           "số dư, giao dịch/thanh toán, thoả thuận gia hạn/chia đợt, chính sách, văn bản, phản hồi của "
                           "khách hay đề xuất/thư giải trình — hoặc để trống để điều tra toàn bộ hồ sơ.")
