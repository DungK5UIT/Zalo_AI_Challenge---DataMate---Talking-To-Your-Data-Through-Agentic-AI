"""--vilex2: tầng 1–2 của tiếng Việt mà bảng chữ --vilex (vilex.py) chưa lo, bật riêng, mặc định tắt (tắt = prompt y hệt --vilex).

    lex = vilex2.load(split_dir)           # a Lexicon2 wrapping vilex.load(split_dir)
    r = lex.rewrite(question)              # same keys as vilex.Lexicon.rewrite: text, changes [(word, new, kind)], ambiguous

Trước khi chạy bảng chữ cũ, câu đi qua (mỗi bước là một hiện tượng chung của tiếng Việt, nguồn ghi cạnh bảng):
1. Unicode tổ hợp (NFD) → dựng sẵn (NFC): cùng chữ, mã khác (bộ gõ cũ / macOS).
2. Gõ VNI sót (dấu thành chữ số: tie6n2 = tiền, d9o7n = đơn): giải mã khi ra một chữ có trong từ vựng.
3. Kiểu đặt dấu cũ / mới (hủy / huỷ, hòa / hoà) và i / y (tỷ / tỉ, quí / quý): quy về cách viết có trong từ vựng (quy tắc chính
   tả, cả hai đều đúng — chỉ để chữ khớp từ vựng và gợi ý).
4. Chen tiếng Anh thông dụng của người bán (revenue, order, cancel, total, best seller…) → nghĩa tiếng Việt (từ điển Anh–Việt);
   chữ hai nghĩa (sale) chỉ bị nghi, không thay.
5. Số nói bằng chữ (ba triệu ba trăm nghìn, hai mươi, ba chục, một tá, hai triệu rưỡi) và tiền lóng (5 lít / xị = 500.000,
   2 tỏi = 2 tỉ) → chữ số, để dòng "Amounts" của gợi ý đọc được (hints.money_amounts đã đọc k / tr / củ / triệu).
6. Thêm vài từ địa phương chưa có trong vilex.py (coi giúp, lẹ, mướn, xài, hư, ổng, bả, tụi).
"""
import re
import unicodedata

from . import structure, vilex

_TONE_MARK = {"1": "́", "2": "̀", "3": "̉", "4": "̃", "5": "̣"}
_VNI_MOD = {"6": {"a": "â", "e": "ê", "o": "ô"}, "7": {"o": "ơ", "u": "ư"}, "8": {"a": "ă"}}
_VNI_SHAPE = re.compile(r"[a-zđ]+(?:[1-9][a-zđ]*)+")
_TONES = "̣̀́̃̉"


def _place_tone(t, mark):
    """Put the tone mark on the right vowel of a syllable written without it (the rule telex_decode uses)."""
    m = list(re.finditer(r"[aeiouyâêôăơư]", t))
    if not m:
        return None
    mod = [x for x in m if x.group() in "âêôăơư"]
    if mod:
        pos = mod[-1].start()
    elif re.search(r"[aeiouy][^aeiouy]+$", t) or len(m) == 1:
        pos = m[-1].start()
    else:
        pos = m[-2].start()
    return unicodedata.normalize("NFC", t[:pos + 1] + mark + t[pos + 1:])


def vni_decode(w):
    """tie6n2 -> tiền, thang1 / tha1ng -> tháng, d9o7n -> đơn; None when the token is not VNI-shaped or decodes to nothing
    (a product code such as D12, PCB40, 8x8x18 fails the shape or the vocabulary check made by the caller)."""
    t = w.lower()
    if not _VNI_SHAPE.fullmatch(t) or len(t) < 3:
        return None
    out, tone = "", None
    for ch in t:
        if ch in "678":
            if not out or out[-1] not in _VNI_MOD[ch]:
                return None
            out = out[:-1] + _VNI_MOD[ch][out[-1]]
        elif ch == "9":
            if not out or out[-1] != "d":
                return None
            out = out[:-1] + "đ"
        elif ch in "12345":
            if tone is not None:
                return None
            tone = _TONE_MARK[ch]
        else:
            out += ch
    if tone is None:
        return unicodedata.normalize("NFC", out) if out != t else None
    return _place_tone(out, tone)


# oa / oe / uy without a final consonant, after a consonant other than q: the tone may sit on either letter
_DAU = re.compile(r"(?<![qQ\W])(?:(o)([" + _TONES + r"])([ae])|(o)([ae])([" + _TONES + r"])|(u)([" + _TONES + r"])(y)"
                  r"|(u)(y)([" + _TONES + r"]))(?![^\W\d_̀-ͯ])")
_IY = re.compile(r"^(qu|k|l|m|s|t|h)([yýỳỷỹỵiíìỉĩị])$")
_Y2I = {"y": "i", "ý": "í", "ỳ": "ì", "ỷ": "ỉ", "ỹ": "ĩ", "ỵ": "ị"}
_I2Y = {v: k for k, v in _Y2I.items()}


def tone_variant(w):
    """The same syllable with the tone on the other letter of oa / oe / uy (hủy <-> huỷ), or None."""
    d = unicodedata.normalize("NFD", w)
    o = _DAU.sub(lambda m: "".join(x for x in (m.group(i) for i in (1, 3, 2, 4, 6, 5, 7, 9, 8, 10, 12, 11)) if x), d)
    o = unicodedata.normalize("NFC", o)
    return o if o != w else None


def iy_variant(w):
    """quí <-> quý, tỷ <-> tỉ, kĩ <-> kỹ, or None."""
    m = _IY.match(w)
    if not m:
        return None
    c = m.group(2)
    return m.group(1) + (_Y2I.get(c) or _I2Y.get(c))


ENGLISH = {  # từ điển Anh–Việt; nghĩa buôn bán theo rulebook (revenue = doanh thu §1, best seller = bán chạy nhất §3)
    "revenue": "doanh thu", "revenues": "doanh thu", "order": "đơn hàng", "orders": "đơn hàng", "cancel": "huỷ",
    "bill": "đơn hàng", "bills": "đơn hàng",
    "cancelled": "huỷ", "canceled": "huỷ", "total": "tổng", "check": "kiểm tra", "customer": "khách hàng",
    "customers": "khách hàng", "staff": "nhân viên", "product": "sản phẩm", "products": "sản phẩm", "discount": "giảm giá",
    "stock": "tồn kho", "profit": "lợi nhuận", "list": "liệt kê", "quantity": "số lượng", "supplier": "nhà cung cấp",
    "suppliers": "nhà cung cấp", "expiry": "hạn dùng", "expired": "hết hạn", "cash": "tiền mặt", "banking": "chuyển khoản",
    "transfer": "chuyển khoản", "ship": "giao hàng", "shipping": "giao hàng", "best seller": "bán chạy nhất",
    "bestseller": "bán chạy nhất", "price": "giá", "return": "trả hàng", "refund": "hoàn tiền", "debt": "nợ",
    "sale": "giảm giá|bán", "sales": "bán hàng|doanh thu",
}
DIALECT2 = [  # từ điển phương ngữ Nam / Trung; chỉ cặp một nghĩa (kiếm = tìm bị bỏ vì "kiếm được" = thu được)
    (re.compile(r"\bcoi(?=\s+(?:giúp|giùm|dùm|hộ|thử|lại|xem|sao|coi)\b)", re.I), "xem"),
    (re.compile(r"\blẹ\b", re.I), "nhanh"), (re.compile(r"\bmướn\b", re.I), "thuê"), (re.compile(r"\bxài\b", re.I), "dùng"),
    (re.compile(r"\bhư\b", re.I), "hỏng"), (re.compile(r"\bổng\b", re.I), "ông ấy"), (re.compile(r"\bbả\b", re.I), "bà ấy"),
    (re.compile(r"\btụi\b", re.I), "bọn"),
]

# ---- số bằng chữ (ngữ pháp số đếm) và tiền lóng (từ điển tiếng lóng)
_DIGIT = {"không": 0, "một": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7, "tám": 8,
          "chín": 9, "mốt": 1}
_SCALE = {"nghìn": 1000, "ngàn": 1000, "triệu": 1_000_000, "tỉ": 1_000_000_000, "tỷ": 1_000_000_000}
_UNIT = {"chục": 10, "tá": 12}
_SLANG = {"k": 1000, "lít": 100_000, "xị": 100_000, "củ": 1_000_000, "tr": 1_000_000, "triệu": 1_000_000, "nghìn": 1000,
          "ngàn": 1000, "tỏi": 1_000_000_000, "tỉ": 1_000_000_000, "tỷ": 1_000_000_000}
_SLANG_OK = {"tỏi": 1_000_000_000, "tỉ": 1_000_000_000, "tỷ": 1_000_000_000}
_NUMW = set(_DIGIT) | set(_SCALE) | set(_UNIT) | {"trăm", "mười", "mươi", "lẻ", "linh", "rưỡi"}
# one number word before a classifier / unit noun ("hộp mười vỉ x tám viên", "ba tháng"): Vietnamese grammar puts the count
# right before the classifier. Left out: một (also the article "a"), năm (also "year"), tư / chín / lăm / mốt (other readings)
_SINGLE = {"hai", "ba", "bốn", "sáu", "bảy", "tám", "mười"}
_CLASSIFIER = {"vỉ", "viên", "gói", "hộp", "chai", "lon", "thùng", "lốc", "túi", "hũ", "bịch", "lọ", "tuýp", "ống", "ly", "cốc",
               "tô", "đĩa", "phần", "suất", "cái", "chiếc", "con", "cây", "bao", "kg", "g", "ml", "lít", "m", "m3", "tấn", "tạ",
               "yến", "lạng", "cân", "ngày", "tuần", "tháng", "quý", "lần", "đơn", "người", "khách", "loại", "món", "mặt",
               "sản", "hàng", "đợt", "ca", "tấm", "cuộn", "thanh", "mét", "khối", "xe", "size", "cỡ", "bộ", "cặp", "đôi", "lượt"}
_MONTHISH = {"tháng", "quý", "mùng", "mồng", "ngày", "thứ", "năm", "tuần", "số", "loại", "size", "nhóm", "top"}


def words_to_int(ws):
    """['ba', 'triệu', 'ba', 'trăm', 'nghìn'] -> 3300000; ['hai', 'mươi', 'mốt'] -> 21; ['trăm', 'rưỡi'] -> 150;
    ['một', 'tá'] -> 12; None when the words do not form a number."""
    total, group, last = 0, 0, None
    tail = ("mốt", "tư", "lăm")                     # only after mươi / mười
    pending = False                                 # a digit right after "trăm": tens only if "mươi" follows
    for w in ws:
        if pending and w != "mươi":
            return None                               # "một trăm năm": 105 or 150? not sure
        pending = False
        if w in tail:
            if last not in ("mươi", "mười"):
                return None
            group += _DIGIT[w]
        elif w in _DIGIT:
            if last in ("mươi", "mười", "lẻ", "linh"):
                group += _DIGIT[w]                    # hai mươi ba, mười hai, lẻ năm
            elif last is None or last in _SCALE:
                group = _DIGIT[w]                     # a new group: ba (triệu) ba (trăm)
            elif last == "trăm":
                group += _DIGIT[w]                    # một trăm hai (mươi)
                pending = True
            else:
                return None                           # "hai ba" (a few)
        elif w == "mười":
            if last is not None and last not in _SCALE and last != "trăm":
                return None
            group += 10
        elif w == "mươi":
            if last not in _DIGIT or last in tail or group % 10 == 0:
                return None
            group = group - group % 10 + (group % 10) * 10
        elif w in ("lẻ", "linh"):
            if last != "trăm":
                return None
        elif w == "trăm":
            if last is None:
                group = 100                           # trăm rưỡi
            elif last in _DIGIT and last not in tail and group < 10:
                group *= 100
            else:
                return None
        elif w in _SCALE:
            if last in _SCALE or last in ("lẻ", "linh"):
                return None
            total += (group if last is not None else 1) * _SCALE[w]
            group = 0
        elif w in _UNIT:
            if last not in _DIGIT or last in tail or group >= 10:
                return None
            group *= _UNIT[w]
        elif w == "rưỡi":
            if last in _SCALE:
                total += _SCALE[last] // 2
            elif last == "trăm":
                group += 50
            elif last in ("mươi", "chục"):
                group += 5
            else:
                return None
        else:
            return None
        last = w
    return None if pending else total + group


def _fmt(n):
    return f"{n:,}".replace(",", ".") if n >= 1000 else str(n)


def rewrite_numbers(q):
    """Number phrases and slang money amounts written as digits. Returns (text, [(phrase, digits, kind)])."""
    toks = re.findall(r"\w+|[^\w\s]+|\s+", q)
    idx = [i for i, t in enumerate(toks) if re.match(r"\w", t)]
    low = [toks[i].lower() for i in idx]
    changes, out = [], list(toks)
    k = 0
    while k < len(idx):
        w = low[k]
        prev = low[k - 1] if k else None
        # "2 tỏi", "3 tỉ đồng", "5 chục", "một tá": a digit token + a unit (+ rưỡi). k / tr / củ / triệu / nghìn: hints read
        # them; lít / xị: litres in a shop, vilex.py's ABBR already guesses them; tỉ / tỷ only before đồng / trở / là / end
        # (not "tỉ lệ", not "2 tỷ/5ml" of a drug name); never a number of a date or a year
        if (re.fullmatch(r"\d+", w) and k + 1 < len(idx) and (low[k + 1] in _SLANG_OK or low[k + 1] in _UNIT)
                and prev not in _MONTHISH and not (len(w) == 4 and w[:2] in ("19", "20"))
                and not re.search(r"/\s*$", "".join(toks[:idx[k]])) and toks[idx[k] + 1:idx[k] + 2] != ["/"]):
            unit = _SLANG_OK.get(low[k + 1]) or _UNIT[low[k + 1]]
            after = low[k + 2] if k + 2 < len(idx) else None
            gap = "".join(toks[idx[k + 1] + 1:idx[k + 2]]) if k + 2 < len(idx) else "".join(toks[idx[k + 1] + 1:])
            if low[k + 1] in ("tỉ", "tỷ") and (after not in (None, "đồng", "đ", "vnd", "vnđ", "trở", "là", "thì", "rưỡi",
                                                                "hay", "hoặc", "chưa", "không", "chứ") or "/" in gap):
                k += 1
                continue
            v = float(w) * unit
            end = k + 1
            if k + 2 < len(idx) and low[k + 2] == "rưỡi":
                v += unit / 2
                end = k + 2
            if v == int(v):
                phrase = "".join(toks[idx[k]:idx[end] + 1])
                out[idx[k]] = _fmt(int(v))
                for j in range(idx[k] + 1, idx[end] + 1):
                    out[j] = ""
                changes.append((phrase, _fmt(int(v)), "tiền lóng"))
                k = end + 1
                continue
        if w in _NUMW and prev not in _MONTHISH and not (toks[idx[k]][:1].isupper() and k > 0):
            end = k
            while end + 1 < len(idx) and low[end + 1] in _NUMW and not toks[idx[end + 1]][:1].isupper():
                end += 1
            ws = low[k:end + 1]
            if (len(ws) == 1 and w in _SINGLE and k + 1 < len(idx) and low[k + 1] in _CLASSIFIER
                    and not toks[idx[k + 1]][:1].isupper()):
                out[idx[k]] = str(_DIGIT.get(w, 10))
                changes.append((toks[idx[k]], out[idx[k]], "số bằng chữ"))
                k += 1
                continue
            if len(ws) >= 2:
                v = words_to_int(ws)
                if v is not None and not (len(ws) == 1 and v < 100):
                    phrase = "".join(toks[idx[k]:idx[end] + 1])
                    out[idx[k]] = _fmt(v)
                    for j in range(idx[k] + 1, idx[end] + 1):
                        out[j] = ""
                    changes.append((phrase, _fmt(v), "số bằng chữ"))
                    k = end + 1
                    continue
        k += 1
    text = re.sub(r"\s+", " ", "".join(out)).strip() if changes else q
    return text, changes


class Lexicon2:
    """Order: NFC and VNI first (vilex.py would not read them), then vilex.py's own pass (chat / dialect / typo words),
    then the rest on ITS output (so a Vietnamese word put in for an English one is not re-accented by the old pass)."""

    def __init__(self, lex):
        self.lex = lex
        self.words = lex.words

    def known(self, w):
        return self.words.get(w, 0) >= 2

    @staticmethod
    def _toks(t):
        return re.findall(r"\w+|[^\w\s]+|\s+", t)

    def pre(self, q):
        """Steps 1–2: NFC, VNI. Returns (text, changes)."""
        changes = []
        t = unicodedata.normalize("NFC", q)
        if t != q:
            changes.append(("(Unicode tổ hợp)", "(dựng sẵn)", "unicode"))
        toks = self._toks(t)
        for i, tok in enumerate(toks):
            if re.match(r"\w", tok) and re.search(r"\d", tok) and not tok.isdigit():
                d = vni_decode(tok.lower())
                if d:                                                     # "huy3" -> hủy -> the vocabulary's huỷ
                    d = next((x for x in (d, tone_variant(d), iy_variant(d)) if x and self.known(x)), None)
                if d:
                    changes.append((tok, d, "gõ sót VNI"))
                    toks[i] = d
        return "".join(toks), changes

    @staticmethod
    def _hedge_span(t):
        """(end of the opening hedge, start of the closing hedge) of t: politeness words carry no meaning, so a chat / English
        / dialect word inside them is left as typed (rewriting "check giùm" to "kiểm tra giùm" only unsettles the model)."""
        head = structure._RAO.match(t)
        tail = structure._RAO_TAIL.search(t)
        return (head.end() if head else 0), (tail.start() if tail else len(t))

    def post(self, t):
        """Steps 3–6 on vilex.py's output: tone placement / i-y, English words, extra dialect, numbers. Returns
        (text, changes, ambiguous)."""
        changes, amb = [], []
        toks = self._toks(t)
        h_end, t_start = self._hedge_span(t)
        pos = 0
        for i, tok in enumerate(toks):
            start, pos = pos, pos + len(tok)
            if not re.match(r"\w", tok) or re.search(r"\d", tok):
                continue
            in_hedge = start < h_end or pos > t_start
            w = tok.lower()
            if tok[:1].isupper() and any(re.match(r"\w", x) for x in toks[:i]):
                continue                                                  # a name
            if vilex.has_dia(w):
                if not self.known(w):
                    for fn, kind in ((tone_variant, "kiểu đặt dấu"), (iy_variant, "i/y")):
                        v = fn(w)
                        if v and self.known(v):
                            changes.append((tok, v, kind))
                            toks[i] = v
                            break
                continue
            v = iy_variant(w)                                             # qui -> quy
            if v and self.known(v) and not self.known(w):
                changes.append((tok, v, "i/y"))
                toks[i] = v
                continue
            nxt = next((j for j in range(i + 1, len(toks)) if re.match(r"\w", toks[j])), None)
            if w == "best" and nxt is not None and toks[nxt].lower() == "seller":
                toks[i], toks[nxt] = "bán chạy nhất", ""
                changes.append(("best seller", "bán chạy nhất", "tiếng Anh"))
            elif w in ENGLISH and not self.known(w) and not in_hedge:
                std = ENGLISH[w]
                if "|" in std:
                    amb.append((tok, std.split("|")))
                else:
                    changes.append((tok, std, "tiếng Anh"))
                    toks[i] = std
        for i, tok in enumerate(toks):                                   # "tung ben" -> "từng bên" (both unknown as typed)
            nxt = next((j for j in range(i + 1, len(toks)) if re.match(r"\w", toks[j])), None)
            if (nxt is None or not re.match(r"[^\W\d_]+$", tok) or not re.match(r"[^\W\d_]+$", toks[nxt])
                    or vilex.has_dia(tok) or vilex.has_dia(toks[nxt]) or tok[:1].isupper() or toks[nxt][:1].isupper()):
                continue
            a, b = tok.lower(), toks[nxt].lower()
            if self.known(a) or self.known(b) or a in vilex.ABBR or b in vilex.ABBR:
                continue
            cand = self.lex.bi.get((vilex.skeleton(a), vilex.skeleton(b)))
            if not cand:
                continue
            pairs = [(x, y) for (x, y) in cand if vilex.strip(x) == a and vilex.strip(y) == b]
            if len(pairs) == 1 and len({(x, y) for (x, y) in cand if vilex.strip(x) == a}) == 1:
                x, y = pairs[0]
                changes.append((f"{tok} {toks[nxt]}", f"{x} {y}", "bỏ dấu (cụm)"))
                toks[i], toks[nxt] = x, y
        t = "".join(toks)
        h_end, t_start = self._hedge_span(t)
        for pat, std in DIALECT2:
            def rep(m):
                if m.start() < h_end or m.end() > t_start:
                    return m.group(0)                                     # inside a hedge: left as typed
                changes.append((m.group(0), std, "địa phương"))
                return std
            t = pat.sub(rep, t)
        t, num = rewrite_numbers(t)
        changes += num
        return re.sub(r"\s+", " ", t).strip() if changes else t, changes, amb

    # plain words whose readings change what is asked (each vs all): shown as ambiguous, never picked by frequency
    PLAIN_AMBIGUOUS = {"moi": ["mỗi", "mọi", "mới"]}

    def normalize(self, q):
        t, c1 = self.pre(q)
        r = self.lex.normalize(t)
        keep = []
        for tok, new, kind in r["changes"]:
            alts = self.PLAIN_AMBIGUOUS.get(tok.lower())
            if alts and new in alts:                                      # the old pass guessed one reading: undo it
                r["text"] = re.sub(r"(?<!\w)" + re.escape(new) + r"(?!\w)", tok, r["text"], count=1)
                r["ambiguous"].append((tok, alts))
            else:
                keep.append((tok, new, kind))
        r["changes"] = keep
        t2, c2, amb = self.post(r["text"])
        return {"text": t2, "changes": c1 + r["changes"] + c2, "ambiguous": r["ambiguous"] + amb}

    def rewrite(self, q):
        r = self.normalize(q)
        if not r["changes"]:
            r["text"] = q
        return r


def load(split_dir, vocab_path=vilex.VOCAB_PATH):
    return Lexicon2(vilex.load(split_dir, vocab_path))
