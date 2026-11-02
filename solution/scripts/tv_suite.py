"""Bộ thử độ bền tiếng Việt (work/PROMPT_TIENG_VIET.md, bước 1): ~20 hiện tượng × ~100 câu, dựng bằng LUẬT từ các câu
train viết chuẩn của 10 shop holdout, chia đều theo ngành; đáp án của câu biến thể = đáp án câu gốc (chỉ phép đổi chắc
chắn cùng nghĩa; không chắc thì bỏ câu). Kèm bộ "ổn định": N câu gốc × K cách nói (ghép ngẫu nhiên các tầng) để đo % câu
mà mọi cách nói ra cùng đáp án (không cần nhãn).

    python scripts/tv_suite.py build ../train/train ../work/tiengviet [--per-kind 100] [--stab 300] [--stab-k 4] [--seed 0]
    python scripts/tv_suite.py show ../work/tiengviet/suite [--n 10]

Mỗi hiện tượng là một luật CHUNG của tiếng Việt, nguồn ghi cạnh bảng (từ điển, ngữ pháp, hay mục rulebook của BTC).
Không luật nào theo shop, ngành, id câu hay đáp án; câu public không được đọc. Ngành của shop chỉ dùng để chia đều bộ thử
(work/shop_groups.json, công cụ đo — solution/ không đọc).
"""
import argparse
import json
import os
import random
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import hints, vilex  # noqa: E402

WORK = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work")
TONES = "̣̀́̃̉"          # huyền sắc ngã hỏi nặng (NFD)
_VNI_TONE = {"́": "1", "̀": "2", "̉": "3", "̃": "4", "̣": "5"}
_VNI_MOD = {"̂": "6", "̛": "7", "̆": "8"}
_TELEX_TONE = {"́": "s", "̀": "f", "̉": "r", "̃": "x", "̣": "j"}
PARTICLES = r"(?:ạ|nha|nhé|nhỉ|hả|hen|ha|với|giùm|dùm|vậy|thế|nè|ta|đi|giúp em|giúp mình|giúp tôi|cho em|cho mình|ạ nhỉ|với ạ)"
_TAIL = re.compile(r"((?:\s+" + PARTICLES + r")*)\s*([?.!…]*)\s*$", re.I)


# ----------------------------------------------------------------------------------------------- tiện ích chữ
def nfd(s):
    return unicodedata.normalize("NFD", s)


def nfc(s):
    return unicodedata.normalize("NFC", s)


def unaccent(s):
    return "".join(c for c in nfd(s) if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")


def has_dia(w):
    return unaccent(w) != w


def _cap_like(tok, first):
    """A word written with a capital letter that is not the first word: part of a name (product, customer, street)."""
    return tok[:1].isupper() and not first


def _tokens(q):
    """[(start, end, text)] of the \\w+ tokens."""
    return [(m.start(), m.end(), m.group()) for m in re.finditer(r"\w+", q)]


def near_name(q, start, end):
    """True when the span touches a capitalised mid-sentence word (a name) or is itself one. A word after '.', '!',
    '?', ';' or ':' starts a sentence: its capital does not make it a name."""
    toks = _tokens(q)
    first = [i == 0 or bool(re.search(r"[.!?;:]", q[toks[i - 1][1]:s])) for i, (s, e, t) in enumerate(toks)]
    for i, (s, e, t) in enumerate(toks):
        if e <= start:
            continue
        if s >= end:
            return _cap_like(t, first[i])
        if _cap_like(t, first[i]):
            return True
        if i and _cap_like(toks[i - 1][2], first[i - 1]) and toks[i - 1][1] >= start - 1:
            return True
    return False


def _match_case(src, rep):
    return rep[:1].upper() + rep[1:] if src[:1].isupper() else rep


def sub_pairs(q, pairs, rng=None, max_pairs=None, guard=True):
    """Replace whole-word matches of each (phrase, replacement | [replacements]); longest phrases first. `max_pairs`
    (with rng): at most that many DIFFERENT entries, picked at random among the ones that match. Returns (text, n)."""
    hits = []
    for a, b in pairs:
        pat = re.compile(r"(?<![\w])" + a + r"(?![\w])", re.I)
        if pat.search(q):
            hits.append((a, b, pat))
    if max_pairs is not None and len(hits) > max_pairs:
        hits = rng.sample(hits, max_pairs)
    n = 0
    for a, b, pat in hits:
        def rep(m):
            nonlocal n
            if guard and near_name(q, m.start(), m.end()):
                return m.group(0)
            r = rng.choice(b) if isinstance(b, (list, tuple)) else b
            r = m.expand(r) if "\\" in r else r
            n += 1
            return _match_case(m.group(0), r)
        q = pat.sub(rep, q)
    return q, n


def split_tail(q):
    """(body, particles, punctuation) — the trailing lời rào and '?' kept apart so a rewrite stays grammatical."""
    m = _TAIL.search(q)
    return q[:m.start()], m.group(1), m.group(2)


# ----------------------------------------------------------------------------------------------- số bằng chữ
_DIG = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _three(n, inner):
    """0..999 in words; inner = a lower group of a bigger number ("không trăm lẻ năm")."""
    tr, ch, dv = n // 100, (n // 10) % 10, n % 10
    out = []
    if tr or inner:
        out += [_DIG[tr], "trăm"]
    if ch == 0:
        if dv:
            out += (["lẻ"] if (tr or inner) else []) + [_DIG[dv]]
    elif ch == 1:
        out += ["mười"] + (["lăm"] if dv == 5 else [_DIG[dv]] if dv else [])
    else:
        out += [_DIG[ch], "mươi"] + (["mốt"] if dv == 1 else ["lăm"] if dv == 5 else [_DIG[dv]] if dv else [])
    return out


def num_words(n):
    """Số đọc bằng chữ theo ngữ pháp chuẩn (mười lăm, hai mươi mốt, một trăm lẻ năm, hai triệu không trăm lẻ năm nghìn)."""
    if n == 0:
        return "không"
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    units = ["", "nghìn", "triệu", "tỉ"]
    out = []
    for i in range(len(groups) - 1, -1, -1):
        if groups[i]:
            out += _three(groups[i], i < len(groups) - 1) + ([units[i]] if units[i] else [])
    return " ".join(out)


def num_words_colloquial(n, rng):
    """Cách nói thường ngày khi có: 'ba chục' (chục = mười, từ điển), 'một tá' (tá = 12), 'hai triệu rưỡi' (rưỡi = nửa đơn
    vị, từ điển). Không có thì cách chuẩn."""
    opts = [num_words(n)]
    if 20 <= n <= 90 and n % 10 == 0:
        opts.append(f"{_DIG[n // 10]} chục")
    if n == 12:
        opts.append("một tá")
    if n >= 1_500_000 and n % 1_000_000 == 500_000:
        opts.append(f"{num_words(n // 1_000_000)} triệu rưỡi")
    return rng.choice(opts)


# a number in the question that is a count or an amount (not a date / month / year / time / size / unit value)
_NUM = re.compile(r"(?<![\w/.,:\-])(\d{1,3}(?:\.\d{3})+|\d+)(\s*(?:đồng|đ|vnđ|vnd))?(?![\w/:\-]|[.,]\d|\s*(?:%|phần trăm|h\b|giờ|ml|kg|g\b|l\b|cm|m\b))")
_NUM_BEFORE = re.compile(r"(?:tháng|quý|ngày|năm|th|q|mùng|mồng|lúc|giờ|tuần|size|tết|top|khoảng|nhóm|phi|số|loại|mã|cỡ)\s*$", re.I)


def number_spans(q):
    """[(start, end, value, has_money_unit)] of the numbers a speaker could say in words (not in a date, a month, a
    year, a time, a size, a product name)."""
    out = []
    for m in _NUM.finditer(q):
        num, unit = m.group(1), m.group(2)
        pre = q[:m.start()]
        if _NUM_BEFORE.search(pre) or near_name(q, m.start(), m.start() + len(num)):
            continue
        if "." not in num and len(num) == 4 and num[:2] in ("19", "20"):
            continue                                                  # a year
        v = int(num.replace(".", ""))
        if "." in num and v % 1000:
            continue
        out.append((m.start(), m.end(), v, bool(unit)))
    return out


def t_so_bang_chu(q, rng):
    """Tầng 2: số đếm / số tiền nói bằng chữ (ngữ pháp số đếm; chục, tá, rưỡi theo từ điển)."""
    spans = [s for s in number_spans(q) if s[2] <= 999 or s[3] or s[2] >= 1000 and s[2] % 1000 == 0]
    if not spans:
        return None
    for s, e, v, unit in reversed(spans):
        w = num_words_colloquial(v, rng) + (" đồng" if unit else "")
        q = q[:s] + w + q[e:]
    return q


def t_tien_long(q, rng):
    """Tầng 2: tiền lóng — k (nghìn), lít / xị (trăm nghìn), tr / củ / triệu, 'Ntr5' (N,5 triệu), tỏi (tỉ): cách nói
    tiền thông dụng (từ điển tiếng lóng; vilex.py ABBR cùng bảng)."""
    spans = [s for s in number_spans(q) if s[2] >= 1000 and s[2] % 1000 == 0]
    if not spans:
        return None
    for s, e, v, unit in reversed(spans):
        opts = []
        if v < 1_000_000:
            opts.append(f"{v // 1000}k")
            if v % 100_000 == 0:
                opts += [f"{v // 100_000} lít", f"{v // 100_000} xị"]
        elif v < 1_000_000_000:
            if v % 1_000_000 == 0:
                opts += [f"{v // 1_000_000} củ", f"{v // 1_000_000}tr", f"{v // 1_000_000} triệu"]
            elif v % 100_000 == 0:
                opts.append(f"{v // 1_000_000}tr{(v % 1_000_000) // 100_000}")
        elif v % 1_000_000_000 == 0:
            opts.append(f"{v // 1_000_000_000} tỏi")
        if not opts:
            return None
        q = q[:s] + rng.choice(opts) + q[e:]
    return q


# ----------------------------------------------------------------------------------------------- tầng 1: chữ viết
def t_bo_dau(q, rng):
    """Tầng 1: bỏ dấu cả câu."""
    u = unaccent(q)
    return u if u != q else None


def _accented_words(q):
    toks = _tokens(q)
    return [(i, s, e, t) for i, (s, e, t) in enumerate(toks) if has_dia(t) and not _cap_like(t, i == 0)
            and not re.search(r"\d", t)]


def telex(w):
    """Chữ gõ telex mà máy không bỏ dấu (work/vi_lex/make_variants.py): tiền -> tieenf, được -> dduwowcj."""
    out, tone = "", ""
    for ch in nfd(w):
        if ch in _TELEX_TONE:
            tone = _TELEX_TONE[ch]
        elif ch == "̂":
            out += out[-1]
        elif ch in ("̆", "̛"):
            out += "w"
        elif ch in "đĐ":
            out += "dd"
        else:
            out += ch
    return nfc(out + tone)


def vni(w):
    """Chữ gõ VNI mà máy không bỏ dấu: dấu mũ 6, móc 7, trăng 8, đ 9 ngay sau chữ; thanh 1–5 cuối tiếng: tiền -> tie6n2."""
    out, tone = "", ""
    for ch in nfd(w):
        if ch in _VNI_TONE:
            tone = _VNI_TONE[ch]
        elif ch in _VNI_MOD:
            out += _VNI_MOD[ch]
        elif ch in "đĐ":
            out += "d9" if ch == "đ" else "D9"
        else:
            out += ch
    return out + tone


def _retype(q, rng, fn, k=2):
    ws = _accented_words(q)
    if not ws:
        return None
    for _, s, e, t in sorted(rng.sample(ws, min(k, len(ws))), key=lambda x: -x[1]):
        q = q[:s] + fn(t) + q[e:]
    return q


def t_telex(q, rng):
    """Tầng 1: hai chữ gõ telex sót (dấu thành chữ cái)."""
    return _retype(q, rng, telex)


def t_vni(q, rng):
    """Tầng 1: hai chữ gõ VNI sót (dấu thành chữ số)."""
    return _retype(q, rng, vni)


# oa / oe / uy không có âm cuối, sau phụ âm khác q (ua sau phụ âm là nguyên âm đôi "của", dấu luôn trên u: không đụng)
_DAU = re.compile(r"(?<![qQ\W])(?:(o)([" + TONES + r"])([ae])|(o)([ae])([" + TONES + r"])|(u)([" + TONES + r"])(y)"
                  r"|(u)(y)([" + TONES + r"]))(?![^\W\d_̀-ͯ])")


def t_dau_cu_moi(q, rng):
    """Tầng 1: hai kiểu đặt dấu thanh của tiếng oa / oe / uy không có âm cuối (hoà / hòa, thuỷ / thủy, khoẻ / khỏe):
    kiểu cũ đặt trên o / u, kiểu mới trên âm chính. Đổi mỗi tiếng sang kiểu kia (quy tắc chính tả, cả hai được chấp nhận)."""
    def rep(m):
        g = [x for x in m.groups() if x is not None]
        return g[0] + g[2] + g[1]                       # dấu đổi chỗ với chữ cái đứng cạnh

    def tok(m):                                          # từng chữ, bỏ qua tên riêng (Hoà Phát giữ nguyên)
        if near_name(q, m.start(), m.end()):
            return m.group(0)
        return nfc(_DAU.sub(rep, nfd(m.group(0))))
    out = re.sub(r"\w+", tok, q)
    return out if out != q else None


_IY_Y = re.compile(r"(?<![\w])(qu|k|l|m|s|t|h)([yýỳỷỹỵ])(?![\w])", re.I)
_IY_I = {"tỉ": "tỷ", "tí": "tý", "kì": "kỳ", "kí": "ký", "kĩ": "kỹ", "lí": "lý", "mĩ": "mỹ", "sĩ": "sỹ", "quí": "quý",
         "quĩ": "quỹ", "qui": "quy"}
_Y2I = {"y": "i", "ý": "í", "ỳ": "ì", "ỷ": "ỉ", "ỹ": "ĩ", "ỵ": "ị"}


def t_i_y(q, rng):
    """Tầng 1: i / y sau phụ âm (quý / quí, kỹ / kĩ, tỉ / tỷ, lý / lí): hai cách viết đều được dùng (chuẩn 1984 ưa 'i';
    báo chí ưa 'y'). Đổi mỗi tiếng sang cách kia; không đụng tên riêng viết hoa."""
    def rep(m):
        if near_name(q, m.start(), m.end()):
            return m.group(0)
        return m.group(1) + _Y2I[m.group(2).lower()]
    out = _IY_Y.sub(rep, q)
    if out == q:
        out, _ = sub_pairs(q, [(a, b) for a, b in _IY_I.items()])
    return out if out != q else None


def t_nfd(q, rng):
    """Tầng 1: Unicode tổ hợp (NFD) — nhìn giống hệt, mã khác (bộ gõ cũ / macOS)."""
    d = nfd(q)
    return d if d != q else None


ENGLISH = [  # chen tiếng Anh thông dụng của người bán hàng (từ điển Anh–Việt; revenue = doanh thu §1, best seller = bán chạy nhất §3)
    ("tổng doanh thu", "total revenue"), ("doanh thu", "revenue"), ("tổng cộng", "total"), ("đơn hàng", "order"),
    ("bị huỷ", "bị cancel"), ("khách hàng", "customer"), ("nhân viên", "staff"), ("sản phẩm", "product"),
    ("nào bán chạy nhất", "nào là best seller"), ("bán chạy nhất", "best seller"), ("giảm giá", "discount"),
    ("kiểm tra", "check"), ("xem giúp", "check giúp"), ("tồn kho", "stock"), ("lợi nhuận", "profit"),
    ("liệt kê", "list"), ("số lượng", "quantity"), ("nhà cung cấp", "supplier"), ("hạn sử dụng", "expiry"),
    ("hạn dùng", "expiry"), ("tiền mặt", "cash"), ("chuyển khoản", "banking"), ("giao hàng", "ship"),
]


def t_chen_tieng_anh(q, rng):
    """Tầng 1: chen 1–2 từ tiếng Anh thông dụng (check / total / revenue / order / best seller / cancel…)."""
    out, n = sub_pairs(q, ENGLISH, rng, max_pairs=2)
    return out if n else None


# ----------------------------------------------------------------------------------------------- tầng 2: từ ngữ
TRUNG = [  # phương ngữ Trung Bộ (Huế, Quảng, Nghệ): từ điển phương ngữ; bảng DIALECT của vilex.py cùng cặp
    ("hôm nay", "bữa ni"), ("hôm qua", "bữa qua"), ("bây giờ", "chừ"), ("tháng này", "tháng ni"), ("tuần này", "tuần ni"),
    ("năm nay", "năm ni"), ("này", "ni"), ("cái gì", "cấy chi"), ("gì", "chi"), ("như vậy", "như rứa"), ("vậy", "rứa"),
    ("nào", "mô"), ("đâu", "mô"), ("tại sao", "răng"), ("làm", "mần"), ("kia", "tê"), ("đó", "nớ"),
    ("thấy", "chộ"), ("thế này", "ri"), ("cái", "cấy"),
    # "nỏ" chỉ là phó từ phủ định (nỏ bán = không bán), không phải tiểu từ hỏi cuối câu "có ... không?"
    (r"không(?=\s+(?:bán|mua|có|được|ghi|tính|trả|giao|nhập|kê|còn|hết|đủ|ai|phải|bị|thuộc|thu|nợ|dùng|xuất|đạt|bao giờ|từng|hề)\b)", "nỏ"),
]
NAM = [  # phương ngữ Nam Bộ: từ điển phương ngữ Nam Bộ; lời = lãi (rulebook §3 "hàng lời nhất" = tổng lãi gộp)
    ("hôm nay", "bữa nay"), ("hôm qua", "bữa qua"), ("không", "hông"), ("vào", "vô"), ("nghìn", "ngàn"),
    ("xem", "coi"), ("lãi", "lời"), ("tôi", "tui"), ("thật", "thiệt"), ("này", "nầy"), ("nhanh", "lẹ"), ("về", "dìa"),
    ("hỏng", "hư"), ("thuê", "mướn"), ("dùng", "xài"), ("tìm", "kiếm"), ("bố", "ba"), ("mẹ", "má"),
    # "mắc" chỉ = đắt tiền; "đắt" còn nghĩa "đắt hàng" (bán chạy) nên chỉ đổi khi rõ là giá
    (r"(?<=giá )đắt", "mắc"), (r"đắt(?= tiền)", "mắc"),
]
BAC = [  # tiếng Bắc so với dạng Nam / Trung trong câu: cùng từ điển trên, chiều ngược; lãi = lời (rulebook §3)
    ("vậy", "thế"), ("lời", "lãi"), ("ngàn", "nghìn"), (r"mắc(?= (?:nhất|hơn|quá|tiền|rẻ)\b)", "đắt"), ("coi", "xem"), ("bữa nay", "hôm nay"),
    ("hông", "không"), ("vô", "vào"), ("xài", "dùng"), ("kiếm", "tìm"), ("lẹ", "nhanh"), ("mướn", "thuê"),
    ("dìa", "về"), ("tui", "tôi"), ("thiệt", "thật"), ("nầy", "này"), ("ly", "cốc"), ("chén", "bát"), ("muỗng", "thìa"),
    ("trái", "quả"), ("bông", "hoa"), ("heo", "lợn"), ("dơ", "bẩn"), ("rầy", "mắng"), ("quẹo", "rẽ"), ("ổng", "ông ấy"),
    ("bả", "bà ấy"), ("tụi", "bọn"),
]
HAN_VIET = [  # Hán-Việt -> thuần Việt, chỉ cặp rulebook coi cùng nghĩa: §1 (tiền bán = doanh thu), §3 (hàng = mặt hàng;
    # khách), §4 (công nợ / nợ), §5 (tiền nhập hàng = tổng tiền các phiếu nhập), thanh toán = trả tiền (từ điển)
    ("tổng giá trị các phiếu nhập hàng", "tổng tiền nhập hàng"), ("doanh thu", "tiền bán"), ("sản phẩm", "hàng"),
    ("khách hàng", "khách"), ("lãi gộp", "lời gộp"), ("công nợ", "nợ"), ("thanh toán", "trả tiền"),
    ("giá trị trung bình một đơn", "trung bình mỗi đơn bao nhiêu tiền"),
]


def _dialect(table, min_hits=1):
    def f(q, rng):
        out, n = sub_pairs(q, table)
        return out if n >= min_hits and out != q else None
    return f


t_trung = _dialect(TRUNG)
t_nam = _dialect(NAM)
t_bac = _dialect(BAC)
t_han_viet = _dialect(HAN_VIET)

# ----------------------------------------------------------------------------------------------- tầng 3: ngữ pháp
_TIME = (r"(?:(?:trong|vào|tính|ở)\s+)?(?:(?:tính\s+)?đến\s+hết\s+ngày\s+\d{1,2}/\d{1,2}/\d{4}|ngày\s+\d{1,2}/\d{1,2}/\d{4}"
         r"|tháng\s+\d{1,2}(?:/\d{4}|\s+năm\s+\d{4})?|quý\s+[1-4](?:/\d{4}|\s+năm\s+\d{4})?|tháng này|tháng trước|tháng rồi"
         r"|tuần này|tuần trước|tuần rồi|hôm nay|hôm qua|năm nay|năm ngoái|(?:dịp |mùa )?tết\s+\d{4}|\d+\s+ngày gần (?:nhất|đây)"
         r"|từ đầu năm(?: tới nay| đến nay)?)")
_LEAD = re.compile(r"^\s*(" + _TIME + r")\s*,?\s+(?=\w)", re.I)
_TRAIL = re.compile(r"\s+(" + _TIME + r")\s*$", re.I)


def _lower_first(s):
    return s[:1].lower() + s[1:]


def _upper_first(s):
    return s[:1].upper() + s[1:]


def t_dao_trat_tu(q, rng):
    """Tầng 3: trạng ngữ thời gian đứng đầu câu dời ra cuối (hoặc ngược lại): 'Tháng này món gì chạy nhất' <-> 'Món gì
    chạy nhất tháng này' — ngữ pháp tiếng Việt cho trạng ngữ đứng đầu hay cuối câu, nghĩa không đổi."""
    body, parts, punct = split_tail(q)
    m = _LEAD.match(body)
    if m:
        rest = body[m.end():]
        phrase = re.sub(r"^(?:trong|vào|ở)\s+", "", m.group(1), flags=re.I)
        out = _upper_first(rest.strip()) + " " + _lower_first(phrase)
    else:
        m = _TRAIL.search(body)
        if not m:
            return None
        phrase = m.group(1)
        out = _upper_first(_lower_first(phrase)) + " " + _lower_first(body[:m.start()].strip())
    return out + parts + punct


_SUBJ = re.compile(r"(?<![\w])(cửa hàng|cửa tiệm|shop|quán|tiệm|nhà thuốc|bên em|bên mình|bên tôi|mình|em|tôi|chúng tôi)"
                   r"(?:\s+(?:của\s+)?(?:mình|em|tôi|anh|chị))?\s+(?=(?:có|bán|đã|đang|còn|bị|thu|nhập|giao|mua|nợ|lời|lãi"
                   r"|xuất|được|cần|hết|tồn|trả|huỷ|hủy|đạt|kiếm|lỗ|phải|từng|chưa|không)\b)", re.I)


def t_bo_chu_ngu(q, rng):
    """Tầng 3: bỏ chủ ngữ ('cửa hàng', 'shop', 'mình'…) trước động từ — câu hỏi tiếng Việt thường nói trống chủ ngữ;
    dữ liệu chỉ có một shop nên nghĩa không đổi."""
    if not _SUBJ.search(q):
        return None
    out = _SUBJ.sub("", q, count=1)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return _upper_first(out) if q[:1].isupper() else out


_NOUN_Q = r"(món|hàng|mặt hàng|sản phẩm|thuốc|khách|khách hàng|nhân viên|ngày|tháng|nhóm|loại|cái|đơn|nhà cung cấp)"
TU_HOI = [  # từ hỏi cùng nghĩa (ngữ pháp): bao nhiêu / mấy / nhiêu (số lượng); gì / nào (lựa chọn sau danh từ)
    (r"là bao nhiêu", ["là mấy", "là nhiêu"]), (r"bao nhiêu", ["mấy", "nhiêu"]),
    (_NOUN_Q + r" gì", r"\1 nào"), (_NOUN_Q + r" nào", r"\1 gì"),
]
_MAY_Q = re.compile(r"(?<![\w])mấy(?=\s+(?:đơn|khách|viên|mặt hàng|món|sản phẩm|hàng|phần trăm|%|tiền|người|lượt|phiếu|lô|cái|chai|lon|hộp|thùng|ngày nào|lần))", re.I)


def t_tu_hoi(q, rng):
    """Tầng 3: đổi từ hỏi (bao nhiêu / mấy / nhiêu; gì / nào)."""
    out, n = sub_pairs(q, TU_HOI, rng, max_pairs=2)
    if not n and _MAY_Q.search(q):
        out = _MAY_Q.sub(lambda m: _match_case(m.group(0), "bao nhiêu"), q)
        n = 1
    return out if n and out != q else None


_N = r"(\d[\d.]*(?:\s*(?:đồng|đ|k|nghìn|triệu|tr))?)"
_NU = r"(\d[\d.]*(?:\s*(?:đồng|đ|k|nghìn|triệu|tr))?(?:\s+[^\W\d_]+){0,2}?)"     # số + tối đa 2 chữ, ít nhất có thể
_STOP = r"(?!(?:là|trong|chiếm|thì|so|của|ở|và|hay|hoặc|với|nhỉ|ạ|vậy|không|nào|gì|mỗi|một|tính|từ|đến|tới|kể)\b)"
_NG = r"(\d[\d.]*(?:\s*(?:đồng|đ|k|nghìn|triệu|tr))?(?:\s+" + _STOP + r"[^\W\d_]+){0,2})"   # số + danh từ đi kèm, nhiều nhất có thể
MOC = [  # mốc: rulebook §2 "quá N, hơn N, trên N: không gồm N; từ N trở lên: gồm N"; ít nhất / nhiều nhất / chưa tới / ít
    # hơn / từ N trở xuống: nghĩa từ điển (ít nhất N = N trở lên; chưa tới N = dưới N; không quá N = N trở xuống)
    (r"từ " + _NU + r" trở lên", [r"ít nhất \1", r"tối thiểu \1"]), (r"ít nhất " + _NG, r"từ \1 trở lên"),
    (r"trên " + _N, [r"hơn \1", r"quá \1"]), (r"hơn " + _N, [r"trên \1", r"quá \1"]), (r"quá " + _N, [r"hơn \1", r"trên \1"]),
    (r"dưới " + _N, [r"ít hơn \1", r"chưa tới \1"]), (r"không quá " + _NG, [r"từ \1 trở xuống", r"nhiều nhất \1"]),
]


def t_moc(q, rng):
    """Tầng 3: mốc gồm / không gồm nói cách khác (trên N = hơn N = quá N; từ N trở lên = ít nhất N; dưới N = ít hơn N)."""
    out, n = sub_pairs(q, MOC, rng, max_pairs=1, guard=False)
    return out if n and out != q else None


SO_SANH = [  # rulebook §1: "Chênh lệch, hơn / kém, tăng / giảm bao nhiêu (số) = kỳ hỏi − kỳ so"; "Phần trăm thay đổi,
    # tăng trưởng: so với kỳ trước" — hơn hay kém X mấy % và tăng hay giảm so với X mấy % cùng là phần trăm thay đổi so với X
    (r"chênh lệch (?:nhau )?bao nhiêu(?!\s*(?:%|phần trăm))", ["hơn kém nhau bao nhiêu", "hơn hay kém bao nhiêu", "chênh nhau bao nhiêu"]),
    (r"hơn (?:hay|hoặc) kém (?:nhau )?bao nhiêu(?!\s*(?:%|phần trăm))", ["chênh lệch bao nhiêu", "chênh nhau bao nhiêu"]),
    (r"chênh lệch(?= bao nhiêu| mấy| nhiêu)(?!.*(?:%|phần trăm))", ["chênh", "hơn kém"]),
    (r"tăng (?:hay|hoặc) giảm (?:bao nhiêu|mấy|nhiêu)(?!\s*(?:%|phần trăm))", ["chênh lệch bao nhiêu", "hơn kém bao nhiêu"]),
    (r"hơn (?:hay|hoặc) kém(?= \w)(?! (?:bao nhiêu|mấy|nhiêu|nhau))", ["tăng hay giảm so với", "tăng hoặc giảm so với"]),
    (r"(?<=so với )(\w[^,:?]*?), ([^,:?]*?) tăng (?:hay|hoặc) giảm", [r"\1, \2 hơn hay kém"]),
]


def t_so_sanh(q, rng):
    """Tầng 3: cách nói so sánh (chênh lệch = hơn / kém = chênh; hơn hay kém X = tăng hay giảm so với X)."""
    out, n = sub_pairs(q, SO_SANH, rng, max_pairs=1)
    return out if n and out != q else None


# ----------------------------------------------------------------------------------------------- tầng 4: nói chuyện
PREFIX = ["Dạ cho em hỏi, ", "Ê ", "Cho mình hỏi ", "Check giùm ", "Xem giúp em ", "Anh ơi, ", "Chị ơi, ", "Shop ơi ",
          "Cho em hỏi là ", "Nhờ bạn xem giúp ", "Làm ơn cho hỏi ", "Em hỏi chút: "]
SUFFIX = [" ạ", " nha", " nhé", " với", " giúp em với", " ha", " nhỉ", " với ạ", " giùm em", " nha shop", " vậy", " ta"]
_RAO_HEAD = re.compile(r"^\s*(?:(?:dạ|ạ|ê|alo|ơi)[,!]?\s+|(?:anh|chị|em|shop|bạn|bác|cô|chú) ơi[,!]?\s+"
                       r"|cho (?:em|mình|tôi|anh|chị|hỏi) hỏi(?: chút| xíu| là|,)?\s+|(?:xem|check|kiểm tra|tính|tra|coi|xin) "
                       r"(?:giúp|giùm|dùm|hộ)(?: (?:em|mình|tôi|anh|chị))?(?: là|,)?\s+|giúp (?:em|mình|tôi)(?: xem)?\s+|(?:em|mình|tôi) "
                       r"(?:hỏi|muốn hỏi|muốn biết)(?: là|,)?\s+|làm ơn(?: cho hỏi)?\s+|nhờ (?:shop|bạn|anh|chị)(?: xem)?(?: giúp)?\s+"
                       r"|xin hỏi\s+|cho hỏi\s+|hỏi (?:chút|xíu)[,:]?\s+|cho (?:em|mình|tôi) (?:biết|xin)(?: là|,)?\s+)+", re.I)


def t_them_rao(q, rng):
    """Tầng 4: thêm lời rào đầu / cuối câu (dạ, ạ, nha, ê, cho em hỏi, xem giúp, check giùm)."""
    body, parts, punct = split_tail(q)
    if _RAO_HEAD.match(body):
        return None
    pre = rng.choice(PREFIX)
    suf = rng.choice(SUFFIX) if not parts else ""
    return pre + _lower_first(body.strip()) + parts + suf + (punct or "?")


def t_bo_rao(q, rng):
    """Tầng 4: bỏ lời rào có sẵn ở đầu / cuối câu (giữ '?')."""
    body, parts, punct = split_tail(q)
    m = _RAO_HEAD.match(body)
    core = body[m.end():] if m else body
    if not m and not parts.strip():
        return None
    out = _upper_first(core.strip()) + (punct or "?")
    return out if out != q else None


# ----------------------------------------------------------------------------------------------- tầng 5: nghĩa buôn bán
DONG_NGHIA = [  # đồng nghĩa có mục rulebook chứng minh (ghi cạnh)
    (r"bán chạy nhất", ["bán được nhiều nhất", "bán nhiều nhất", "hot nhất"]),                      # §3 Bán chạy
    (r"bán (?:được )?nhiều nhất", "bán chạy nhất"),                                                 # §3
    (r"bán được (?:tổng cộng )?bao nhiêu tiền", ["thu về bao nhiêu tiền", "doanh thu là bao nhiêu", "doanh thu bao nhiêu"]),  # §1
    (r"bán được nhiều tiền nhất", ["doanh thu cao nhất", "thu về nhiều tiền nhất"]),                 # §1
    (r"tuần rồi", "tuần trước"), (r"tuần trước", "tuần rồi"),                                        # §2 Tuần
    (r"tính đến hết ngày", "đến hết ngày"), (r"(?<!tính )đến hết ngày", "tính đến hết ngày"),         # §2
    (r"tính đến hôm nay", "đến hết hôm nay"), (r"đến hết hôm nay", "tính đến hôm nay"),             # §2
    (r"dịp tết", "tết"), (r"mùa tết", "tết"), (r"(?<!dịp )(?<!mùa )tết (\d{4})", [r"dịp Tết \1", r"mùa Tết \1"]),  # §2 Tết
    (r"tỉ lệ đơn (bị )?huỷ", r"phần trăm đơn \1huỷ"), (r"tỉ lệ huỷ đơn", "phần trăm đơn huỷ"),     # §1 Tỉ lệ đơn huỷ
    (r"bị huỷ", "ở trạng thái huỷ"), (r"ở trạng thái huỷ", "bị huỷ"),                               # §1 Đơn bị huỷ
    (r"trả nợ", "thu nợ"), (r"thu nợ", "trả nợ"),                                                    # §4 Trả nợ / thu nợ
    (r"(?:hàng|mặt hàng|sản phẩm) ế", "mặt hàng không bán được"),                                   # §5 ế
    (r"nhân viên bán giỏi nhất", "nhân viên có doanh thu cao nhất"),                                # §3
    (r"tổng giá trị các phiếu nhập hàng", "tổng tiền nhập hàng"), (r"tiền nhập hàng", "tổng tiền các phiếu nhập"),  # §5
    (r"khách lẻ", "khách vãng lai"), (r"khách vãng lai", "khách lẻ"),                                # §1 / §3
    (r"hàng lời nhất", "mặt hàng có tổng lãi gộp cao nhất"),                                        # §3 Hàng lời nhất
    (r"hạn sử dụng", "hạn dùng"), (r"hạn dùng", "hạn sử dụng"),                                      # §6 / từ điển
    (r"mặt hàng", ["món", "sản phẩm"]), (r"sản phẩm", ["mặt hàng", "món"]),                           # §3 Mặt hàng
    (r"hot nhất", "bán chạy nhất"),                                                                  # §3
    (r"phần trăm thay đổi", "tăng trưởng"), (r"tăng trưởng", "phần trăm thay đổi"),                 # §1
]


def t_dong_nghia(q, rng):
    """Tầng 5: nói cùng nghĩa buôn bán theo rulebook (bán chạy = bán được nhiều nhất; bán được bao nhiêu tiền = doanh thu…)."""
    out, n = sub_pairs(q, DONG_NGHIA, rng, max_pairs=1)
    return out if n and out != q else None


# ----------------------------------------------------------------------------------------------- bảng hiện tượng
# slug, tầng, tên, hàm, kiểm gợi ý bất biến (câu chỉ đổi hình thức: gợi ý thời gian / số tiền phải y nguyên)
KINDS = [
    ("bodau", 1, "bỏ dấu", t_bo_dau, False),
    ("telex", 1, "gõ sót telex", t_telex, False),
    ("vni", 1, "gõ sót VNI", t_vni, False),
    ("daucu", 1, "kiểu đặt dấu cũ/mới", t_dau_cu_moi, True),
    ("iy", 1, "i / y", t_i_y, True),
    ("nfd", 1, "Unicode NFD", t_nfd, False),
    ("english", 1, "chen tiếng Anh", t_chen_tieng_anh, False),
    ("trung", 2, "miền Trung", t_trung, False),
    ("nam", 2, "miền Nam", t_nam, False),
    ("bac", 2, "miền Bắc", t_bac, False),
    ("hanviet", 2, "Hán-Việt → thuần Việt", t_han_viet, False),
    ("sobangchu", 2, "số bằng chữ", t_so_bang_chu, False),
    ("tienlong", 2, "tiền lóng", t_tien_long, False),
    ("daotrattu", 3, "đảo trật tự", t_dao_trat_tu, True),
    ("bochungu", 3, "bỏ chủ ngữ", t_bo_chu_ngu, True),
    ("tuhoi", 3, "đổi từ hỏi", t_tu_hoi, True),
    ("moc", 3, "mốc gồm / không gồm", t_moc, False),
    ("sosanh", 3, "so sánh", t_so_sanh, True),
    ("themrao", 4, "thêm lời rào", t_them_rao, True),
    ("borao", 4, "bỏ lời rào", t_bo_rao, True),
    ("dongnghia", 5, "đồng nghĩa buôn bán", t_dong_nghia, False),
]
KIND = {k[0]: k for k in KINDS}


def hint_sig(q):
    p = hints._hint_parts(q)
    return (tuple(sorted(e for _, e in p["time"])), tuple(sorted(v for _, v in p["amounts"])))


def variant(slug, q, rng):
    """The variant of kind `slug` for question text q, or None when the rule does not apply or is not sure."""
    _, _, _, fn, check = KIND[slug]
    out = fn(q, rng)
    if out is None or out == q or not out.strip():
        return None
    if check and hint_sig(out) != hint_sig(q):
        return None
    return out


# ----------------------------------------------------------------------------------------------- câu gốc
STD_ASCII = {"ml", "kg", "g", "size", "top", "vnd", "m", "l", "xl", "xxl", "imei", "cod", "voucher", "combo", "ship",
             "online", "app", "k", "mg", "gb", "cm", "mm", "lít", "lit", "pro", "max", "plus", "mini", "ok"}


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def is_standard(q, lex):
    """Viết chuẩn: >= 4 chữ, bảng chữ (vilex) không sửa và không nghi chữ nào, và >= 60 % chữ thường (không kể tên riêng
    viết hoa, số) có dấu — câu không dấu / chat / địa phương bị loại, chữ thường không dấu lẻ tẻ (xem, ai, mang) thì không."""
    toks = _tokens(q)
    words = [t for i, (s, e, t) in enumerate(toks) if not re.search(r"\d", t) and len(t) >= 2 and not _cap_like(t, i == 0)]
    if len(words) < 4:
        return False
    r = lex.normalize(q)
    if r["changes"] or r["ambiguous"]:
        return False
    return sum(has_dia(t) for t in words) >= 0.6 * len(words)


def industries(path=os.path.join(WORK, "shop_groups.json")):
    with open(path, encoding="utf-8") as f:
        return {b: v["type"] for b, v in json.load(f)["train"].items()}


def holdout_shops(path=os.path.join(WORK, "e2_holdout.json")):
    with open(path, encoding="utf-8") as f:
        return sorted(json.load(f)["holdout"])


def sources(train_split, shops):
    lex = vilex.load(train_split)
    return [q for q in read_jsonl(os.path.join(train_split, "questions.jsonl"))
            if q["business_id"] in shops and is_standard(q["question"], lex)]


# ----------------------------------------------------------------------------------------------- dựng bộ
def balanced(rows, per_total, rng, key):
    """per_total rows spread evenly over key(row) groups: each group gives its share (or all it has), the rest is
    filled round-robin from the groups that still have rows. Order within a group is random (rng)."""
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    names = sorted(groups)
    for g in names:
        groups[g].sort(key=lambda r: r["id"])
        rng.shuffle(groups[g])
    share = per_total // max(1, len(names))
    out = []
    for g in names:
        out += groups[g][:share]
        groups[g] = groups[g][share:]
    while len(out) < per_total and any(groups.values()):
        for g in names:
            if groups[g] and len(out) < per_total:
                out.append(groups[g].pop(0))
    return out


def build_suite(src, ind, per_kind, seed):
    qs = []
    for slug, tier, name, fn, check in KINDS:
        rng = random.Random(f"{seed}:{slug}")
        cands = []
        for q in sorted(src, key=lambda x: x["id"]):
            v = variant(slug, q["question"], random.Random(f"{seed}:{slug}:{q['id']}"))
            if v:
                cands.append({**q, "variant": v})
        for c in balanced(cands, per_kind, rng, lambda r: ind[r["business_id"]]):
            qs.append({"id": f"{c['id']}__{slug}", "business_id": c["business_id"], "as_of_date": c["as_of_date"],
                       "question": c["variant"], "original_id": c["id"], "original": c["question"], "kind": slug,
                       "tier": tier, "industry": ind[c["business_id"]]})
    return qs


def compose(q, slugs, seed):
    out = q
    for s in slugs:
        out = variant(s, out, random.Random(f"{seed}:{s}:{out}"))
        if out is None:
            return None
    return out


def build_stab(src, ind, n_orig, k, seed):
    """n_orig originals (even over industries) × (original + k rewordings); a rewording = 1 or 2 kinds of different
    tiers, grammar / talk / meaning tiers applied before the character tiers."""
    rng = random.Random(f"{seed}:stab")
    origs = balanced(sorted(src, key=lambda x: x["id"]), n_orig, rng, lambda r: ind[r["business_id"]])
    slugs = [k_[0] for k_ in KINDS]
    qs = []
    for q in origs:
        r = random.Random(f"{seed}:stab:{q['id']}")
        seen, vars_ = {q["question"]}, []
        tries = 0
        while len(vars_) < k and tries < 60:
            tries += 1
            n = r.choice((1, 2, 2))
            pick = r.sample(slugs, n)
            pick.sort(key=lambda s: -KIND[s][1])                     # tầng 5 -> 1: chữ viết đổi sau cùng
            if n == 2 and KIND[pick[0]][1] == KIND[pick[1]][1]:
                continue
            v = compose(q["question"], pick, seed)
            if v and v not in seen:
                seen.add(v)
                vars_.append((pick, v))
        rows = [([], q["question"])] + vars_
        for j, (pick, v) in enumerate(rows):
            qs.append({"id": f"{q['id']}__s{j}", "business_id": q["business_id"], "as_of_date": q["as_of_date"],
                       "question": v, "original_id": q["id"], "original": q["question"], "kinds": pick,
                       "industry": ind[q["business_id"]], "n_variants": len(vars_)})
    return qs


def write_split(out, qs, train_split, shops, rule):
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    answers = {a["id"]: a for a in read_jsonl(os.path.join(train_split, "answers.jsonl"))}
    write_jsonl(os.path.join(out, "questions.jsonl"), qs)
    write_jsonl(os.path.join(out, "answers.jsonl"), [{**answers[q["original_id"]], "id": q["id"]} for q in qs])
    for name in ("rulebook.md", "calendar.csv"):
        shutil.copy(os.path.join(train_split, name), out)
    for b in shops:
        dst = os.path.join(out, "data", b)
        if not os.path.exists(dst):
            shutil.copytree(os.path.join(train_split, "data", b), dst)
    with open(os.path.join(out, "ids.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"rule": rule, "ids": [q["id"] for q in qs]}, f, indent=0)


def stats(qs, ind_names):
    """Số câu mỗi hiện tượng × ngành (markdown)."""
    tab = defaultdict(Counter)
    for q in qs:
        tab[q["kind"]][q["industry"]] += 1
    head = "| tầng | hiện tượng | n | " + " | ".join(ind_names) + " |"
    lines = [head, "|" + "---|" * (3 + len(ind_names))]
    for slug, tier, name, _, _ in KINDS:
        c = tab[slug]
        lines.append(f"| {tier} | {slug} ({name}) | {sum(c.values())} | " + " | ".join(str(c[i]) for i in ind_names) + " |")
    lines.append(f"| | **tất cả** | {len(qs)} | " + " | ".join(str(sum(tab[k][i] for k in tab)) for i in ind_names) + " |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "show"])
    ap.add_argument("split_or_suite")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--per-kind", type=int, default=100)
    ap.add_argument("--stab", type=int, default=300)
    ap.add_argument("--stab-k", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=10)
    args = ap.parse_args(argv)
    if args.cmd == "show":
        qs = read_jsonl(os.path.join(args.split_or_suite, "questions.jsonl"))
        for slug, tier, name, _, _ in KINDS:
            rows = [q for q in qs if q.get("kind") == slug][:args.n]
            print(f"\n## tầng {tier} · {slug} ({name}) — {sum(q.get('kind') == slug for q in qs)} câu")
            for q in rows:
                print(f"- [{q['industry']}] {q['original']}\n    -> {q['question']}")
        return 0
    shops = holdout_shops()
    ind = industries()
    src = sources(args.split_or_suite, shops)
    ind_names = sorted({ind[b] for b in shops})
    print(f"câu gốc viết chuẩn của {len(shops)} shop holdout: {len(src)}  "
          + " · ".join(f"{i} {sum(ind[q['business_id']] == i for q in src)}" for i in ind_names))
    suite = build_suite(src, ind, args.per_kind, args.seed)
    stab = build_stab(src, ind, args.stab, args.stab_k, args.seed)
    rule = f"tv_suite.py build --per-kind {args.per_kind} --stab {args.stab} --stab-k {args.stab_k} --seed {args.seed} over {shops}"
    write_split(os.path.join(args.out, "suite"), suite, args.split_or_suite, shops, rule)
    write_split(os.path.join(args.out, "stab"), stab, args.split_or_suite, shops, rule)
    n_var = Counter(q["n_variants"] for q in stab if q["id"].endswith("__s0"))
    md = (f"# Bộ thử độ bền tiếng Việt\n\n`{rule}`\n\nCâu gốc viết chuẩn: {len(src)} ("
          + ", ".join(f"{i} {sum(ind[q['business_id']] == i for q in src)}" for i in ind_names)
          + f").\n\n## suite ({len(suite)} câu)\n\n{stats(suite, ind_names)}\n\n## stab ({len(stab)} câu)\n\n"
          f"{len(n_var)} nhóm; câu gốc: {sum(n_var.values())}; số cách nói mỗi câu: "
          + ", ".join(f"{k} cách × {v} câu" for k, v in sorted(n_var.items())) + "\n")
    with open(os.path.join(args.out, "SUITE.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    with open(os.path.join(args.out, "suite_ids.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"rule": rule, "suite": [q["id"] for q in suite], "stab": [q["id"] for q in stab]}, f, indent=0)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
