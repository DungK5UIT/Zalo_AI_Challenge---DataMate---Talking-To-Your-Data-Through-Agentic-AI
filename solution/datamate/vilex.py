"""Vietnamese chat / dialect / typo words spelled out (--vilex, off by default).

    lex = vilex.load(split_dir)            # once per run
    r = lex.normalize(question)            # {'text', 'changes': [(word, new, kind)], 'ambiguous': [(word, [readings])]}

Principles (draft measured in work/vi_lex/, see research.md): a correctly accented word is kept (except the dialect
table); abbreviations and dialect words resolve to their SALES meaning; an unaccented or mistyped word is matched by its
"skeleton" against a vocabulary, two readings are settled by the neighbouring word, and when still unsure it is only
flagged as ambiguous.

Vocabulary, built at run time from what the split itself ships plus a file built from train only:
- the split's rulebook.md and the README.md of its shops, and EXTRA (a hand-written phrase book): standard text,
  every word of it counts;
- datamate/vilex_vocab.json (scripts/build_vilex_vocab.py): the ACCENTED words and the pairs of accented words of
  the train questions. Test questions are never read to build the vocabulary.
"""
import glob
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict

VOCAB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vilex_vocab.json")
WORD = re.compile(r"[^\W\d_]+")


def strip(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")


def has_dia(w):
    return strip(w) != w.lower()


_TONE = {"s": "́", "f": "̀", "r": "̉", "x": "̃", "j": "̣"}


def telex_decode(w):
    """telex keys left as letters back to the word: tieenf -> tiền, mootj -> một, binhf -> bình, dduwowcj -> được"""
    t = w.lower()
    tone = None
    if len(t) < 3:
        return None
    if len(t) > 2 and t[-1] in _TONE and re.search(r"[aeiouyâêôăơư]", t[:-1]):
        tone, t = t[-1], t[:-1]
    for a, b in (("dd", "đ"), ("uow", "ươ"), ("uwow", "ươ"), ("aa", "â"), ("ee", "ê"), ("oo", "ô"), ("aw", "ă"),
                 ("ow", "ơ"), ("uw", "ư"), ("w", "ư")):
        t = t.replace(a, b)
    if tone:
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
        t = unicodedata.normalize("NFC", t[:pos + 1] + _TONE[tone] + t[pos + 1:])
    return t


def skeleton(w):
    w = strip(w)
    w = re.sub(r"(.)\1+", r"\1", w)                                   # stretched / doubled telex: hoom, nhaaa
    w = re.sub(r"(?<=[aeiouy])w", "", w)                              # telex ư / ơ / ă: tuwf, cuwar
    if len(w) > 2 and w[-1] in "sfrxj" and re.search(r"[aeiouy][a-z]?[a-z]?$", w[:-1]):
        w = w[:-1]                                                    # tone key left as a letter: tieenf, hangf
    w = re.sub(r"^w", "qu", w)
    w = w.replace("ck", "ch").replace("dz", "d").replace("z", "d")
    w = w.replace("f", "ph")
    w = re.sub(r"^j", "gi", w)
    w = re.sub(r"k(?!h)", "c", w)
    return w


NUM = re.compile(r"\d")


def _is_num(t):
    return bool(NUM.search(t or ""))


TIMEN = {"nay", "này", "ni", "nầy", "trước", "truoc", "trc", "rồi", "roi", "sau", "tới", "toi"}

# ---- abbreviations, resolved to their sales meaning: token -> [(meaning or None = keep, condition(prev, next) or None)]
# a meaning "a|b" is not replaced, only flagged as ambiguous
ABBR = {
    "k": [(None, lambda p, n: _is_num(p) or (p or "") in ("bao", "nhiêu", "nhieu", "mấy", "may")), ("không", None)],
    "ko": [("không", None)], "k0": [("không", None)],
    "hok": [("không", None)], "khum": [("không", None)],
    "hem": [("không", None)], "khg": [("không", None)], "khong": [("không", None)],
    "dc": [("được", None)], "đc": [("được", None)], "dk": [("được", None)], "đk": [("được", None)], "đx": [("được", None)],
    "bn": [("bao nhiêu", None)], "bnh": [("bao nhiêu", None)], "bnhiu": [("bao nhiêu", None)],
    "bnhieu": [("bao nhiêu", None)], "bnhiêu": [("bao nhiêu", None)], "bnhiêù": [("bao nhiêu", None)], "bao": [],
    "hnay": [("hôm nay", None)], "hnai": [("hôm nay", None)], "hn": [], "homnay": [("hôm nay", None)],
    "humnay": [("hôm nay", None)],
    "hqua": [("hôm qua", None)], "hq": [("hôm qua", None)], "homqua": [("hôm qua", None)], "humqua": [("hôm qua", None)],
    "hum": [("hôm", lambda p, n: n in ("nay", "qua", "ni", "trước", "truoc", "bữa", "kia")), ("không", None)],
    "bh": [("bây giờ", None)], "bgio": [("bây giờ", None)], "bayh": [("bây giờ", None)], "bâyh": [("bây giờ", None)],
    "trc": [("trước", None)], "ms": [("mới", None)], "vs": [("với", None)], "j": [("gì", None)], "ji": [("gì", None)],
    "z": [("vậy", None)], "dz": [("vậy", None)], "zậy": [("vậy", None)], "zạy": [("vậy", None)], "zay": [("vậy", None)],
    "dị": [("vậy", None)], "zị": [("vậy", None)], "dzị": [("vậy", None)],
    "dậy": [("vậy", lambda p, n: n is None or n in "?.!")],
    "v": [("vậy", lambda p, n: n is None or n in ("?", "!", ".", "nha", "nhé", "ta", "ạ")), ("và|với|vậy", None)],
    "mik": [("mình", None)], "mk": [("mình", None)], "mìn": [("mình", None)], "mềnh": [("mình", None)],
    "sp": [("sản phẩm", None)], "sl": [("số lượng", None)], "ncc": [("nhà cung cấp", None)], "nv": [("nhân viên", None)],
    "dthu": [("doanh thu", None)], "dthuu": [("doanh thu", None)], "dthoai": [("điện thoại", None)],
    "đth": [("điện thoại", None)],
    "dt": [("doanh thu|điện thoại", None)], "đt": [("điện thoại|doanh thu", None)],
    "ck": [("chuyển khoản", None)], "tm": [("tiền mặt", None)], "cod": [], "kh": [("khách hàng|không", None)],
    "hđ": [("hoá đơn|hạn dùng", None)], "hd": [("hoá đơn|hạn dùng", None)], "hsd": [("hạn sử dụng", None)],
    "đh": [("đơn hàng", None)], "dh": [("đơn hàng", None)], "cty": [("công ty", None)], "ngta": [("người ta", None)],
    "tr": [("triệu", lambda p, n: _is_num(p)), ("trước|triệu", None)], "củ": [("triệu", lambda p, n: _is_num(p))],
    "lít": [("trăm nghìn", lambda p, n: _is_num(p))], "xị": [("trăm nghìn", lambda p, n: _is_num(p))],
    "tỏi": [("tỉ", lambda p, n: _is_num(p))],
    "chai": [("triệu|chai", lambda p, n: _is_num(p) and n in ("tiền", "doanh", "thu"))],
    "th": [("tháng", lambda p, n: n in TIMEN or _is_num(n)), ("tháng|thì", None)],
    "thg": [("tháng", lambda p, n: n in TIMEN or _is_num(n)), ("tháng|thằng|thường", None)],
    "cx": [("cũng", None)], "cg": [("cũng", None)], "lun": [("luôn", None)], "nx": [("nữa", None)], "wa": [("qua", None)],
    "qa": [("qua", None)], "kua": [("của", None)], "cụa": [("của", None)], "kủa": [("của", None)], "cko": [("cho", None)],
    "kó": [("có", None)], "kac": [("các", None)], "kái": [("cái", None)], "dzô": [("vào", None)],
    "nhìu": [("nhiều", None)], "nhiu": [("nhiêu", lambda p, n: p in ("bao",)), ("nhiều", None)],
    "thui": [("thôi", None)], "gòi": [("rồi", None)], "rùi": [("rồi", None)], "ròi": [("rồi", None)],
    "rầu": [("rồi", None)],
    "seo": [("sao", None)], "tèn": [("tiền", None)], "tền": [("tiền", None)], "xiền": [("tiền", None)],
    "tìn": [("tiền", None)],
    "nượt": [("lượt", None)], "xửa": [("sửa", None)], "bik": [("biết", None)], "bít": [("biết", None)],
    "bt": [("biết|bình thường", None)],
    "tg": [("thời gian", None)], "tgian": [("thời gian", None)], "đơnn": [("đơn", None)], "mí": [("mấy", None)],
    "mấyy": [("mấy", None)],
    "nhứt": [("nhất", None)], "ik": [("đi", None)], "ng": [("người|ngày", None)], "ngàn": [("nghìn", None)],
    "ngan": [("nghìn", lambda p, n: _is_num(p))],
}
# ---- dialect: applied even to accented words (a dialect word is a real word)
MONEYW = {"tiêu", "tieu", "phí", "phi", "tiền", "tien", "ra", "bao", "bn", "bnhiu", "mấy", "hết", "het", "chi", "tháng",
          "thang"}
DIALECT = {
    "ni": [("này", lambda p, n: p in ("tháng", "thang", "tuần", "tuan", "th", "thg", "quý", "quy", "đợt", "kỳ", "ky")),
           ("nay", lambda p, n: p in ("năm", "nam", "bữa", "bua", "bựa", "hôm", "hom", "ngày", "ngay", "hum")),
           ("này", None)],
    "vô": [("vào", None)], "dô": [("vào", None)], "zô": [("vào", None)],
    "bựa ni": [("hôm nay", None)], "bữa ni": [("hôm nay", None)], "bữa nay": [("hôm nay", None)],
    "bua nay": [("hôm nay", None)],
    "bữa qua": [("hôm qua", None)], "bựa qua": [("hôm qua", None)], "bua qua": [("hôm qua", None)],
    "hum ni": [("hôm nay", None)],
    "nay": [("này", lambda p, n: (p or "") in ("tháng", "thang", "tuần", "tuan", "th", "thg")), ("nay", None)],
    "nì": [("này", None)], "nầy": [("này", None)], "rày": [("nay", None)], "bựa": [("bữa", None)],
    "nớ": [("đó", None)], "tê": [("kia", None)], "mô": [("nào", lambda p, n: p not in ("ở", "o")), ("đâu", None)],
    "răng": [("sao", None)], "rứa": [("vậy", None)], "ri": [("vậy", lambda p, n: n is None), ("thế này", None)],
    "chi": [(None, lambda p, n: (n or "") in MONEYW or (p or "") in MONEYW or (n or "").startswith("ph")), ("gì", None)],
    "mần": [("làm", None)], "chừ": [("bây giờ", None)], "dừ": [("bây giờ", None)], "hổm": [("hôm trước", None)],
    "dìa": [("về", None)], "hông": [("không", None)], "hổng": [("không", None)],
    "hôn": [("không", lambda p, n: n is None or n in "?.!")],
    "nỏ": [("không", None)], "chửa": [("chưa", None)], "nác": [("nước", None)], "cấy": [("cái", None)],
    "chộ": [("thấy", None)],
    "mắc": [("đắt", lambda p, n: (n or "") in ("nhất", "nhứt", "hơn", "quá", "nhì", "thứ")
             or (p or "") in ("món", "hàng", "mặt", "cái", "nào", "mô")), ("mắc|đắt", None)],
    "bạc": [("tiền", lambda p, n: (p or "") in ("thu", "được", "đc", "dc", "nhiêu", "mấy", "bao")
             or (n or "") in ("thu", "lời", "lãi"))],
    "giả": [("trả", lambda p, n: (n or "") in ("tiền", "nợ", "hàng", "lại"))], "thiệt": [("thật", None)],
    "nựa": [("nữa", None)], "cụng": [("cũng", None)], "miềng": [("mình", None)], "tui": [("tôi", None)],
    "hấn": [("nó", None)], "hắn": [("nó", None)], "nhóc": [("nhiều", lambda p, n: (p or "") in ("bán", "được", "đc"))],
    "mai mốt": [("sau này", None)], "lụm": [("mua", None)],
}
EXTRA = """
hôm nay hôm qua hôm kia bữa nay bữa qua tháng này tháng trước tháng rồi tuần này tuần trước tuần rồi năm nay năm ngoái
quý này đầu năm cuối tháng đầu tháng mấy ngày gần đây cùng kỳ năm ngoái ca sáng ca chiều ca tối
doanh thu tiền bán bán được thu được thu về lời lãi lãi gộp lời gộp lãi ròng lời ròng lời thật lãi thật lỗ vốn giá vốn
tiền vốn chi phí tiền chi chi ra tiền nhập nhập hàng phiếu nhập nhà cung cấp tiền mặt chuyển khoản trả nợ thu nợ còn nợ
khách nợ ghi nợ bán chịu mua chịu hạn trả trả góp tiền cọc phí ship giảm giá khuyến mãi voucher chiết khấu hoa hồng
quán ăn quán cà phê quán nước quán lời quán thu quán bán khách quán nợ quán quán tiệm cửa hàng shop nhà thuốc tiệm sửa xe tiệm điện thoại tạp hoá
đơn hàng hoá đơn số đơn mấy đơn bao nhiêu đơn khách hàng khách quen khách mới mấy khách lượt xe lượt khách phiếu sửa
món nào món gì mặt hàng sản phẩm bán chạy bán chạy nhất đắt nhất rẻ nhất nhiều nhất ít nhất cao nhất thấp nhất
tồn kho còn tồn hết hàng đứt hàng hàng ế hạn dùng hết hạn lô hàng đơn vị thùng hộp gói chai lon ly kg bao viên vỉ
trung bình mỗi ngày mỗi đơn mỗi tháng phần trăm tỉ lệ chiếm bao nhiêu tăng giảm so với hơn kém chênh lệch
trả hàng huỷ đơn đơn huỷ đơn trả đổi ý thợ nào nhân viên nào khách nào bao nhiêu tiền được bao nhiêu rồi chưa
từng bên từng loại từng kênh mỗi bên mỗi kênh
"""
NOUNP = ("món", "mon", "hàng", "hang", "thợ", "tho", "khách", "khach", "ngày", "ngay", "cái", "cai", "chi", "đơn", "don",
         "loại", "loai", "xe", "nhân", "nhan")
UNACC_DIAL = {
    "mo": [("nào", lambda p, n: (p or "") in NOUNP),
           ("đâu", lambda p, n: (p or "") in ("o", "ở", "đi", "di") or n is None or n in "?")],
    "rua": [("vậy", lambda p, n: n is None or n in ("?", "!", ".", "ha", "hè", "he", "nè"))],
    "rang": [("sao", lambda p, n: (p or "") in ("làm", "lam", "man", "mần") or n is None or n in "?")],
    "mac": [("đắt", lambda p, n: (n or "") in ("nhat", "nhất", "hon", "hơn", "qua", "quá"))],
    "chu": [("bây giờ", lambda p, n: (p or "") in ("toi", "tới", "den", "đến", "bay", "hồi", "hoi"))],
    "dia": [("về", lambda p, n: (p or "") in ("đi", "di", "chở", "cho", "mang"))],
    "hong": [("không", lambda p, n: (p or "") in ("có", "co", "được", "duoc", "dc", "đc", "bán", "ban", "còn", "con")
              or n is None or n in "?")],
}


def question_entries(questions):
    """The vocabulary a list of questions adds, in first-seen order: accented words ('word') and pairs of accented
    words ('a b'), each with its count (the content of vilex_vocab.json)."""
    out = Counter()
    for q in questions:
        ws = [w.lower() for w in WORD.findall(q)]
        for w in ws:
            if has_dia(w):
                out[w] += 1
        for a, b in zip(ws, ws[1:]):
            if has_dia(a) and has_dia(b):
                out[f"{a} {b}"] += 1
    return out


class Lexicon:
    def __init__(self, standard_texts=(), entries=None):
        """standard_texts: rulebook, READMEs (EXTRA is always added): every word counts. entries: question_entries()."""
        self.uni, self.bi = defaultdict(Counter), defaultdict(Counter)
        self.words = Counter()          # words seen in standard text or accented in questions: the real words
        for t in list(standard_texts) + [EXTRA * 5]:
            ws = [w.lower() for w in WORD.findall(t)]
            for w in ws:
                if has_dia(w) or len(w) > 1:
                    self._word(w, 1)
            for a, b in zip(ws, ws[1:]):
                self._pair(a, b, 1)
        for e, c in (entries or {}).items():
            if " " in e:
                self._pair(*e.split(" "), c)
            else:
                self._word(e, c)

    def _word(self, w, c):
        self.uni[skeleton(w)][w] += c
        self.words[w] += c

    def _pair(self, a, b, c):
        self.bi[(skeleton(a), skeleton(b))][(a, b)] += c
        self.uni[skeleton(a) + skeleton(b)]["\0" + a + " " + b] += c      # written as one word: homnay

    def _pick(self, cnt, plain):
        """the accented reading when it is clear: a single candidate, or >= 3 times the next one"""
        def ok(w):
            w = w.replace("\0", "")
            return w == plain or all(has_dia(x) or x in plain.split(" ") for x in w.split(" "))
        c = [(w, n) for w, n in cnt.most_common() if ok(w)]
        c = [(w, n) for w, n in c if not (w.startswith("\0") and len(plain) < 5)]
        if not c:
            return None, []
        if len(c) == 1 or c[0][1] >= 3 * c[1][1]:
            return c[0][0], []
        return None, [w.replace("\0", "") for w, _ in c[:3]]

    def normalize(self, q):
        toks = re.findall(r"\w+|[^\w\s]+|\s+", q)
        idx = [i for i, t in enumerate(toks) if re.match(r"\w", t)]
        low = [toks[i].lower() for i in idx]
        out = {i: toks[i] for i in idx}
        changes, amb = [], []
        alpha = [w for w in low if not _is_num(w) and len(w) > 1]
        accented = sum(has_dia(w) for w in alpha) >= 0.4 * max(1, len(alpha))   # an accented question: plain words are real
        k = 0
        while k < len(idx):
            w = low[k]
            p = low[k - 1] if k else None
            n = low[k + 1] if k + 1 < len(idx) else None
            if n is None:
                tail = "".join(toks[idx[k] + 1:]).strip()
                n = tail[:1] if tail else None
            i = idx[k]
            if _is_num(w) or (toks[i][:1].isupper() and k > 0 and not has_dia(w) and w not in ABBR and len(w) > 3
                               and not (telex_decode(w) and self.words.get(telex_decode(w), 0) >= 2
                                        and telex_decode(w) != w)):
                k += 1
                continue                                                # numbers, capitalised names
            # two unaccented words: lai gop -> lãi gộp
            if (not accented and k + 1 < len(idx) and not has_dia(w) and not has_dia(low[k + 1]) and w not in ABBR
                    and low[k + 1] not in ABBR and w not in UNACC_DIAL and low[k + 1] not in UNACC_DIAL
                    and w not in ("nay", "ni")):
                cand = self.bi.get((skeleton(w), skeleton(low[k + 1])))
                if cand:
                    best, _ = self._pick(Counter({f"{a} {b}": c for (a, b), c in cand.items()}), f"{w} {low[k + 1]}")
                    if best and best != f"{w} {low[k + 1]}" and has_dia(best):
                        a, b = best.split(" ")
                        changes.append((f"{toks[i]} {toks[idx[k + 1]]}", best, "bỏ dấu (cụm)"))
                        out[i] = a
                        out[idx[k + 1]] = b
                        k += 2
                        continue
            table = ABBR if w in ABBR else DIALECT if w in DIALECT else UNACC_DIAL if w in UNACC_DIAL else None
            if k + 1 < len(idx) and f"{w} {low[k + 1]}" in DIALECT:
                std = DIALECT[f"{w} {low[k + 1]}"][0][0]
                changes.append((f"{toks[i]} {toks[idx[k + 1]]}", std, "địa phương"))
                out[i] = std
                out[idx[k + 1]] = ""
                k += 2
                continue
            if table is not None:
                hit = False
                for std, cond in table[w]:
                    if cond is None or cond(p, n):
                        hit = True
                        if std is None:
                            break
                        if "|" in std:
                            amb.append((toks[i], std.split("|")))
                        elif std != w:
                            changes.append((toks[i], std, "viết tắt" if table is ABBR else "địa phương"))
                            out[i] = std
                        break
                if hit or table is not UNACC_DIAL:
                    k += 1
                    continue
            if has_dia(w) and len(w) > 1:
                if re.search(r"[sfrxj]$|(aa|ee|oo|dd)", w):
                    d = telex_decode(w)
                    if d and d != w and self.words.get(d, 0) >= 2:
                        changes.append((toks[i], d, "gõ sót telex"))
                        out[i] = d
                        k += 1
                        continue
                s = skeleton(w)
                cnt = self.uni.get(s)
                if cnt and w not in cnt and re.search(r"[sfrxjw]$|(.)\1", strip(w)):    # accented but mistyped: nayf
                    best, _ = self._pick(cnt, w)
                    if best and not best.startswith("\0"):
                        changes.append((toks[i], best, "gõ lệch"))
                        out[i] = best
                k += 1
                continue
            s = skeleton(w)
            cnt = self.uni.get(s)
            telexy = bool(re.search(r"(aa|ee|oo|dd)|[aeiouy][a-z]{0,2}[sfrxj]$|[aeiouy]w", strip(w)))
            if telexy:
                d = telex_decode(w)
                if d and d != w and self.words.get(d, 0) >= 2:
                    changes.append((toks[i], d, "gõ sót telex"))
                    out[i] = d
                    k += 1
                    continue
            if accented and not telexy:
                k += 1
                continue
            if cnt:
                best, alts = self._pick(cnt, w)
                if best and best.replace("\0", "") != w:
                    kind = "dính liền" if best.startswith("\0") else ("bỏ dấu" if strip(best) == w else "gõ lệch/teencode")
                    changes.append((toks[i], best.replace("\0", ""), kind))
                    out[i] = best.replace("\0", "")
                elif alts and len(w) > 1:
                    amb.append((toks[i], alts))
            k += 1
        text = "".join(out.get(j, t) for j, t in enumerate(toks))
        return {"text": re.sub(r"\s+", " ", text).strip(), "changes": changes, "ambiguous": amb}

    def rewrite(self, q):
        """normalize() for the prompt: 'text' is the question itself when no word changed."""
        r = self.normalize(q)
        if not r["changes"]:
            r["text"] = q
        return r


def split_texts(split_dir):
    """The standard text a split ships: its rulebook and the README of each shop (sorted by shop)."""
    out = []
    for p in [os.path.join(split_dir, "rulebook.md")] + sorted(glob.glob(os.path.join(split_dir, "data", "*", "README.md"))):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                out.append(f.read())
    return out


def load(split_dir, vocab_path=VOCAB_PATH):
    with open(vocab_path, encoding="utf-8") as f:
        entries = json.load(f)["entries"]
    return Lexicon(split_texts(split_dir), entries)
