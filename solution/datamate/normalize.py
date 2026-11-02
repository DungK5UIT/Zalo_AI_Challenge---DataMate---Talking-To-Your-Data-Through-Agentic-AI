"""Spell out a chat-style Vietnamese question (N1): abbreviations, chat spellings, telex keystrokes left as letters.

    v = normalize.vocabulary(rulebook_text, readme_text)        # once per shop
    r = normalize.normalize("dthu thangs 3 cuwar hangf bnhiu", v)
    r["text"]      -> "doanh thu tháng 3 cửa hàng bao nhiêu"
    r["changes"]   -> [("dthu", "doanh thu"), ("thangs", "tháng"), ...]
    r["ambiguous"] -> [("k", "không / nghìn")]  (marked only, never rewritten)

Telex fixes are accepted only when the result is a word of the vocabulary (the split's rulebook,
the shop's README and the built-in list of common question words), so a product name ("Max", "Tiger", "Kids")
stays as written. Names that occur in the shop's files can be passed as `protect`. Nothing here reads labels or
ids; the original question is kept (the prompt shows both). No "nearest word" guessing: with a vocabulary this
small it turned real words into others (chiếm -> chiết, muối -> cuối, chẵn -> chín on train).
"""
import re
import unicodedata
from collections import Counter

_TONES = {"́": "s", "̀": "f", "̉": "r", "̃": "x", "̣": "j"}
_TONE_MARK = {v: k for k, v in _TONES.items()}

# common words of shop questions, so a word missing from a short README is still known
COMMON = """
tháng tiền hàng của cửa là số đơn bao nhiêu nhiều tổng tôi nhóm được vậy hôm nay qua nào biết giùm giúp nhất hết năm
giá khách lên xuống mấy ngày giảm tăng hỏi mỗi mọi vào sáng chiều tối này nhập về bình quân trung lệ phần trăm có không
bán mua trả nợ thu chi đầu cuối trước sau tuần quý kỳ cùng với và hay hoặc hơn kém thì sẽ đã đang còn tồn kho lô hạn
dùng thuốc ly chai hộp thùng gói lon kg cái viên vỉ bao bịch cây cuộn tấm bộ món phần dĩa tô đĩa xe giao chở ca nhân
viên thợ ai gì đâu đến từ trong ngoài theo cho xem coi tính lấy trừ cộng chia doanh thu lợi nhuận vốn lãi lỗ phí ship
huỷ hủy giao nhận chuyển khoản mặt tiền mặt ví điện thoại đặt kênh sàn shop quán tiệm sản phẩm mặt hàng loại đắt rẻ
cao thấp lớn nhỏ ít mới cũ chạy ế nhanh chậm top xếp hạng bằng khoảng chênh lệch tỉ tỷ lệ phần trăm triệu nghìn ngàn
đồng trăm một hai ba bốn năm sáu bảy tám chín mười lần lượt hiện tại bây giờ gần đây ngày hôm qua bữa nay rồi nữa luôn
thêm bớt đổi trả hàng khuyến mãi voucher giảm giá chiết khấu ngồi phòng lạnh mang đi tại chỗ size đá đường sữa trà
cà phê bánh nước bia ngọt mát nóng lạnh xi măng cát đá thép gạch sơn ống điện dây bóng đèn quạt máy đồ uống ăn
""".split()

# abbreviation -> spelled out (whole tokens of the lower-cased question; unaccented and accented spellings)
ABBREV = {
    "dthu": "doanh thu", "dthuu": "doanh thu", "hqua": "hôm qua", "hnay": "hôm nay", "hnai": "hôm nay",
    "bnhiu": "bao nhiêu", "bnhieu": "bao nhiêu", "bnh": "bao nhiêu", "bn": "bao nhiêu", "bnhiêu": "bao nhiêu",
    "nhìu": "nhiều", "dc": "được", "đc": "được", "dk": "được", "đk": "được", "ko": "không", "k0": "không",
    "hok": "không", "hông": "không", "hong": "không", "kô": "không", "j": "gì", "z": "vậy", "zậy": "vậy",
    "dzậy": "vậy", "zay": "vậy", "trc": "trước", "sl": "số lượng", "sp": "sản phẩm", "ncc": "nhà cung cấp",
    "đh": "đơn hàng", "dh": "đơn hàng", "hđ": "hoá đơn", "mí": "mấy", "mik": "mình", "mk": "mình", "bik": "biết",
    "bít": "biết", "ms": "mới", "vs": "với", "tg": "thời gian", "cty": "công ty", "nv": "nhân viên", "kq": "kết quả",
    "bth": "bình thường", "ck": "chuyển khoản", "tm": "tiền mặt", "thg": "tháng",
    # chat spellings with accents (a one-letter "nearest word" guess is wrong too often: chiếm -> chiết, muối -> cuối)
    "tền": "tiền", "tèn": "tiền", "đươc": "được", "kòn": "còn", "kủa": "của", "nượt": "lượt", "tíh": "tính",
    "mún": "muốn", "ngừi": "người", "nhứt": "nhất", "wa": "qua", "ik": "đi", "kua": "của",
}
# 'bao nhiu' / 'bao nheiu': the second word alone is ambiguous (nhiều / nhiêu)
BIGRAMS = {("bao", "nhiu"): "bao nhiêu", ("bao", "nheiu"): "bao nhiêu", ("bao", "nhieu"): "bao nhiêu",
           ("bao", "nhiêu"): None}
# marked, never rewritten: the reading depends on the sentence or the shop
AMBIGUOUS = {
    "k": "không / nghìn", "kh": "khách hàng / không", "th": "tháng / thì", "tr": "triệu / trước", "củ": "triệu / củ",
    "mô": "nào / mô (đồ)", "v": "vậy / và", "r": "rồi / r (size)", "ng": "người / ngày", "dt": "doanh thu / điện thoại",
    "đt": "điện thoại / doanh thu", "hd": "hoá đơn / hạn dùng", "pt": "phần trăm / phương thức", "hk": "không / học kỳ",
    "nhiu": "nhiều / nhiêu",
}
# English words that telex would turn into a Vietnamese one ("max" -> "mã")
_ENGLISH = {"max", "fix", "mix", "box", "six", "tax", "gas", "plus", "kids", "for", "cool", "air", "order", "power",
            "clear", "tiger", "cos", "bus", "ex", "pos", "vs"}


def _tokens(text):
    return re.findall(r"\w+", unicodedata.normalize("NFC", text.lower()))


def split_tone(word):
    """('base with ê/ơ/ư/â/ă/ô/đ, no tone', tone letter or '')."""
    d = unicodedata.normalize("NFD", word)
    tone = "".join(_TONES.get(ch, "") for ch in d)
    base = unicodedata.normalize("NFC", "".join(ch for ch in d if ch not in _TONES))
    return base, tone[:1]


def vocabulary(*texts, common=True):
    """{(base, tone): (word, count)} of the Vietnamese words of these texts (+ the common list)."""
    c = Counter()
    for t in texts:
        if t:
            c.update(w for w in _tokens(t) if not w.isdigit())
    if common:
        c.update({w: 1 for w in COMMON})
    out = {}
    for w, n in c.items():
        k = split_tone(w)
        if k not in out or n > out[k][1]:
            out[k] = (w, n)
    return out


def telex(token):
    """(base, tone) of a token typed with telex keys left as letters ('cuwar' -> ('cưa', 'r')), or None."""
    if not re.fullmatch(r"[a-z]+", token):
        return None
    tone = ""
    s = token
    m = re.match(r"^(.*[aeiouy][a-z]*?)([sfrxj])$", s)
    if m:
        s, tone = m.group(1), m.group(2)
    t = s.replace("dd", "đ").replace("uow", "ươ").replace("uw", "ư").replace("ow", "ơ").replace("aw", "ă")
    t = t.replace("aa", "â").replace("ee", "ê").replace("oo", "ô").replace("w", "ư")
    if t == token or (t == s and not tone):
        return None
    return (t, tone) if re.fullmatch(r"[a-zđăâêôơư]+", t) else None


def _word(base, tone, vocab):
    hit = vocab.get((base, tone))
    return hit[0] if hit else None


def normalize(question, vocab, protect=()):
    """{'text', 'changes': [(from, to)], 'ambiguous': [(token, readings)]} for one question."""
    protect = {p.lower() for p in protect}
    toks = re.findall(r"\w+|\W+", unicodedata.normalize("NFC", question))
    words = [i for i, t in enumerate(toks) if re.match(r"\w", t)]
    changes, ambiguous, out = [], [], list(toks)
    skip = set()
    for n, i in enumerate(words):
        if i in skip:
            continue
        low = toks[i].lower()
        nxt = words[n + 1] if n + 1 < len(words) else None
        if nxt is not None and (low, toks[nxt].lower()) in BIGRAMS:
            new = BIGRAMS[(low, toks[nxt].lower())]
            if new:
                changes.append((f"{toks[i]} {toks[nxt]}", new))
                out[i] = new
                for j in range(i + 1, nxt + 1):  # the space and the second word
                    out[j] = ""
            skip.add(nxt)
            continue
        if low in protect or low.isdigit():
            continue
        prev = toks[i - 1] if i > 0 else ""
        if low in ("k", "tr", "m") and re.search(r"\d\s*$", prev):
            continue  # "50k", "2 tr": money, read by the parser
        if low in ABBREV:
            changes.append((toks[i], ABBREV[low]))
            out[i] = ABBREV[low]
            continue
        if low in AMBIGUOUS:
            ambiguous.append((toks[i], AMBIGUOUS[low]))
            continue
        if low in _ENGLISH:
            continue
        tx = telex(low)
        if tx and (low, "") not in vocab:
            w = _word(*tx, vocab)
            if w and w != low:
                changes.append((toks[i], w))
                out[i] = w
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    return {"text": text, "changes": changes, "ambiguous": ambiguous}
