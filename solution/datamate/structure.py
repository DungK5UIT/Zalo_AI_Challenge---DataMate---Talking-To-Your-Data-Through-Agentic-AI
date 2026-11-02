"""--structure: a deterministic reader of the question's grammar (tiers 3–4 of Vietnamese), shown to the model as a few
"Question structure" lines. It only ADDS information, never rewrites the question; off by default (off = prompt unchanged).

    structure.lines(question) -> str (empty when nothing is sure)

What it reads (each a general rule of Vietnamese grammar or a rulebook section, never a shop / industry / question rule):
- answer kind from the question words: "có … không / chưa / phải không / đúng không" -> boolean; "lần lượt / mỗi loại /
  từng / cả hai / top N / liệt kê / những … nào" -> list; "ai / món nào / khách nào …" (singular) -> string; "ngày nào" ->
  date, "tháng nào" -> month; "% / phần trăm / tỉ lệ / tỉ trọng / chiếm / tăng trưởng" -> percent; "bao nhiêu / mấy / nhiêu" ->
  number (rulebook §9 formats);
- thresholds (rulebook §2 "quá N, hơn N, trên N: không gồm N; từ N trở lên: gồm N"; dictionary for ít nhất / tối thiểu /
  nhiều nhất / tối đa / không quá / chưa tới / ít hơn);
- comparison words (rulebook §1: chênh lệch / hơn kém / tăng giảm = asked period minus the compared one, negative when less;
  phần trăm thay đổi / tăng trưởng = relative to the compared period);
- negation ("không / chưa / chẳng / nỏ / hông + verb" = NOT), "hay" = or (between two things) / often (before a verb);
- hedges and politeness words that carry no meaning (dạ, ạ, nha, cho em hỏi, xem giúp …), so the model does not read them.
"""
import re

from .helpers import unaccent

_NOUN = r"(?:món|hàng|mặt hàng|sản phẩm|thuốc|khách|khách hàng|nhân viên|thợ|nhà cung cấp|ncc|nhóm|loại|xe|đơn|ngày|tháng|tuần|quý|năm|ca|kênh|hình thức|lô|chi nhánh|nguồn)"
_RAO = re.compile(r"^\s*(?:(?:dạ|ạ|ê|alo|ơi)[,!]?\s+|(?:anh|chị|em|e|a|c|shop|bạn|bác|cô|chú|ad|admin|mn|mng) ơi[,!]?\s+"
                  r"|cho (?:em|mình|tôi|anh|chị|hỏi|t|e|mik|mk) (?:hỏi|biết|xin)(?: chút| xíu| là|,)?\s+|(?:xem|check|kiểm tra|tính|tra|coi|xin) "
                  r"(?:giúp|giùm|dùm|jùm|zùm|gium|dum|jum|zum|hộ)(?: (?:em|mình|tôi|anh|chị|t|e|mik|mk))?(?: là|,)?\s+|giúp (?:em|mình|tôi)(?: xem)?\s+|(?:em|mình|tôi) "
                  r"(?:hỏi|muốn hỏi|muốn biết)(?: là|,)?\s+|làm ơn(?: cho hỏi)?\s+|nhờ (?:shop|bạn|anh|chị)(?: (?:xem|check|coi|kiểm tra|tính))?(?: giúp| giùm| dùm)?(?: xem)?\s+"
                  r"|xin hỏi\s+|cho hỏi\s+|hỏi (?:chút|xíu)[,:]?\s+)+", re.I)
_RAO_TAIL = re.compile(r"(?:\s+(?:ạ|nha|nhé|nhỉ|hả|hen|ha|với|giùm|dùm|jùm|zùm|dum|jum|zum|vậy|thế|nè|ta|đi|giúp em|giúp mình|giúp tôi|cho em|cho mình|z|dị|dzậy|dậy|ấy nhỉ|ý nhỉ|ạ nhỉ|với ạ|nha shop|ạ shop|ko|hông|hok|chứ))+\s*[?.!…]*\s*$", re.I)
_YESNO = re.compile(r"\b(?:có|đã|còn|vẫn)\b.*\b(?:không|chưa|hông|hok|hem|nỏ|k|ko|chăng)\s*[?.!…]*$|\b(?:phải không|đúng không|có phải|có đúng là|đúng hông|phải hông|đúng k|phải k)\b", re.I)
_YESNO_WORDS = ("không", "chưa", "hông", "hok", "hem", "nỏ", "k", "ko", "chăng")
_LIST = re.compile(r"\b(?:lần lượt|mỗi (?:loại|bên|tháng|ngày|kênh|nhóm|hình thức|ca|người|khách|mặt hàng|sản phẩm|món|cái)|từng (?:loại|tháng|ngày|kênh|nhóm|người|khách|mặt hàng|sản phẩm|món|cái|bên|đợt)|cả hai|cả ba|cả \d|top\s*\d+|\d+ " + _NOUN + r"[^?]{0,40}\bnhất\b|liệt kê|những " + _NOUN + r" (?:nào|gì)|các " + _NOUN + r" (?:nào|gì)|kê ra|danh sách)", re.I)
_TABLE = re.compile(r"\b(?:kèm|cùng với|và số|và tổng|và doanh thu|và số tiền|bảng)\b", re.I)
_STRING = re.compile(r"\b(?:ai|" + _NOUN + r" (?:nào|gì|chi|mô))\b", re.I)
_DATE = re.compile(r"\b(?:ngày|hôm|bữa) (?:nào|mô)\b", re.I)
_MONTH = re.compile(r"\btháng (?:nào|mô)\b", re.I)
_PERCENT = re.compile(r"%|\bphần trăm\b|\btỉ lệ\b|\btỷ lệ\b|\btỉ trọng\b|\btỷ trọng\b|\bchiếm\b|\btăng trưởng\b|\bphần trăm thay đổi\b", re.I)
_NUMBER = re.compile(r"\b(?:bao nhiêu|mấy|nhiêu|bn|bnhiu|bnhiêu|là mấy)\b", re.I)
_N = r"(\d[\d.,]*(?:\s?%|\s?(?!tr[ởo]\b)[^\W\d_]+)?)"      # the number and (at most) one unit word after it
_THRESH = [
    (re.compile(r"\b(?:từ|tu) " + _N + r" (?:trở lên|tro len)\b", re.I), ">= {} (includes {})"),
    (re.compile(r"\b(?:ít nhất|tối thiểu|it nhat|toi thieu) " + _N, re.I), ">= {} (includes {})"),
    (re.compile(r"\b(?:từ|tu) " + _N + r" (?:trở xuống|tro xuong)\b", re.I), "<= {} (includes {})"),
    (re.compile(r"\b(?:không quá|nhiều nhất|tối đa|khong qua|toi da) " + _N, re.I), "<= {} (includes {})"),
    (re.compile(r"\b(?:trên|hơn|quá|vượt|tren|hon|qua|vuot|nhiều hơn|lớn hơn|cao hơn) " + _N, re.I), "> {} (strictly more, {} itself excluded)"),
    (re.compile(r"\b(?:dưới|ít hơn|chưa tới|chưa đến|chưa đủ|thấp hơn|nhỏ hơn|duoi|it hon|chua toi|chua den) " + _N, re.I), "< {} (strictly less, {} itself excluded)"),
    (re.compile(r"\b(?:đúng|vừa đúng|chính xác|bằng) " + _N, re.I), "== {} (exactly)"),
]
_COMPARE = re.compile(r"\b(?:chênh lệch|chênh|hơn hay kém|hơn hoặc kém|hơn kém|hơn / kém|tăng hay giảm|tăng hoặc giảm|tăng giảm|thay đổi|tăng trưởng|nhiều hơn hay ít hơn|cao hơn hay thấp hơn)\b", re.I)
_SO_VOI = re.compile(r"\bso với\b|\bso sánh với\b|\bso\b", re.I)
_NEG = re.compile(r"\b(không|chưa|chẳng|chả|nỏ|hông|hổng|hok|ko|k) (?!quá\b|đến\b|tới\b|kể\b|tính\b|gồm\b|phải\b)(bán|mua|trả|thanh toán|có|còn|ghi|đặt|giao|nhập|về|hết|đủ|thuộc|dùng|kê|lấy|ai|cái nào|món nào|lần nào|bao giờ|từng|hề)\b", re.I)
_HAY = re.compile(r"\bhay\b", re.I)
_HAY_VERB = re.compile(r"\bhay (?:mua|đổi|huỷ|hủy|trả|đến|ghé|gọi|đặt|lấy|bán|nợ|thiếu|quên|dùng|chọn|hỏi|tới|về|đi|ăn|uống|thanh toán|chuyển)\b", re.I)


_REL = re.compile(r"\bphần trăm thay đổi\b|\btăng trưởng\b|\bbao nhiêu (?:phần trăm|%)\b|\bmấy (?:phần trăm|%)", re.I)


def _answer_kind(q, u):
    """(kind, why) from the question words, or (None, None) when not sure."""
    core = _RAO_TAIL.sub("?", q)                       # "… không ạ?" -> "… không?" so the yes / no pattern sees the end
    if _YESNO.search(core) and not _NUMBER.search(q):
        return "boolean", "the question is yes / no (có … không / chưa / phải không)"
    if _LIST.search(q) or _LIST.search(u):
        tail = (" with a table only when the question asks a name AND its figures side by side (rulebook §9)"
                if _TABLE.search(q) else "")
        return "list", "the question asks several values or a ranking (lần lượt / mỗi … / từng / top N / liệt kê / những … nào)" + tail
    if _DATE.search(q):
        return "date (YYYY-MM-DD)", "the question asks which day (ngày nào)"
    if _MONTH.search(q):
        return "date (YYYY-MM)", "the question asks which month (tháng nào)"
    if _PERCENT.search(q):
        return "percent (a number such as 12.4, no % sign, 2 decimals)", "the question asks a share or a percentage"
    if _STRING.search(q):
        return "string (one name exactly as in the data)", "the question asks who / which one (ai / … nào)"
    if _NUMBER.search(q) or _NUMBER.search(u):
        return "number", "the question asks how many / how much (bao nhiêu / mấy / nhiêu)"
    return None, None


def _thresholds(q):
    out, spans = [], []
    for pat, fmt in _THRESH:
        for m in pat.finditer(q):
            if any(m.start() < e and s < m.end() for s, e in spans):
                continue
            n = m.group(1).strip()
            if re.match(r"\d{1,2}/\d", n) or re.fullmatch(r"(?:19|20)\d\d", re.sub(r"\D", "", n) or ""):
                continue                                   # a date / a year, not a threshold
            spans.append((m.start(), m.end()))
            out.append((m.start(), f'"{m.group(0).strip()}" -> {fmt.format(n, n)}'))
    return [s for _, s in sorted(out)]                     # in the question's order


def hedges(q):
    """(leading hedge, trailing hedge) found in the question, '' when none."""
    head = _RAO.match(q)
    tail = _RAO_TAIL.search(q)
    return (head.group(0).strip() if head else ""), (tail.group(0).strip(" ?.!…") if tail else "")


def lines(question):
    """The "Question structure" block for the prompt, '' when nothing is sure."""
    q = question.strip()
    u = unaccent(q.lower())
    out = []
    kind, why = _answer_kind(q, u)
    if kind:
        out.append(f"- answer kind: {kind} — {why}")
    th = _thresholds(q)
    if th:
        out.append("- thresholds: " + "; ".join(th))
    if _COMPARE.search(q):
        m = _COMPARE.search(q)
        rel = _REL.search(q) is not None
        out.append(f'- comparison ("{m.group(0)}"): ' + ("percent change relative to the compared period" if rel
                   else "asked period minus the compared period, in the measure's own unit (percentage points when the "
                        "measure is a rate)")
                   + "; a decrease is a NEGATIVE number, never an absolute value"
                   + ("; the compared period is the one after 'so với'" if _SO_VOI.search(q) else ""))
    negs = [f'"{m.group(0)}"' for m in _NEG.finditer(q)]
    if negs:
        out.append("- negation: " + ", ".join(dict.fromkeys(negs)) + " = NOT (the thing did not happen / is not there)")
    if _HAY.search(q):
        out.append('- "hay": ' + ("often / usually (before a verb)" if _HAY_VERB.search(q) else "or (a choice between the two things around it)"))
    head, tail = hedges(q)
    if head or tail:
        out.append("- politeness words with no meaning for the answer: " + ", ".join(f'"{x}"' for x in (head, tail) if x))
    return "\n".join(out)
