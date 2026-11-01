"""Names a question mentions that are values in the shop's data (a product, a group, a channel, a payment method,
a customer group, a staff member, a supplier, a customer), shown to the LLM so that it filters on them.

The model sometimes drops the filter of a chat question ("dthu cua vu heo nuong sa te thang 12" answered with the
whole month's revenue, "đơn bán tại quầy" with every channel). Matching is on unaccented whole words, the longest
name wins over a name it contains ("Cà phê sữa (M)" over the group "Cà phê").
"""
import re

from .helpers import unaccent

# (standard table, column, minimum characters, minimum words): short labels only where values are few ("sỉ")
_COLS = [("lines", "product_name", 4, 1), ("lines", "group", 4, 1), ("orders", "channel", 2, 1),
         ("orders", "payment_method", 2, 1), ("orders", "customer_group", 2, 1), ("orders", "staff", 4, 1),
         ("orders", "staff_name", 4, 2),
         ("purchases", "supplier", 4, 1), ("repairs", "mechanic", 4, 2), ("orders", "customer_name", 4, 2)]
_SHORT = {"lines": "L", "orders": "O", "purchases": "N", "repairs": "R"}
_MAX_VALUES = 20000


_PHONE = re.compile(r"[\s\-–(]*(?:\+?84|0)[\d .]{8,13}\)?\s*$")  # "Ông Hiếu Anh - 0907 123 456"


def _norm(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", unaccent(_PHONE.sub("", str(s))).lower()).split())


def vocab(sem):
    """{(table letter, column): [(normalised, value)]} of the distinct values worth matching."""
    out = {}
    for table, col, chars, words in _COLS:
        df = sem.get(table) if sem else None
        if df is None or col not in df:
            continue
        vals = df[col].dropna().astype(str).str.strip().unique()[:_MAX_VALUES]
        pairs = [(n, v) for v in vals for n in [_norm(v)] if len(n) >= chars and len(n.split()) >= words]
        if pairs:
            out[(_SHORT[table], col)] = pairs
    return out


def find(question, voc):
    """[(table letter, column, value)] named in the question, longest names first, at most 8."""
    u = f" {_norm(question)} "
    hits = [(t, c, v, n) for (t, c), pairs in (voc or {}).items() for n, v in pairs if f" {n} " in u]
    hits = [h for h in hits if not any(h[3] != o[3] and f" {h[3]} " in f" {o[3]} " for o in hits)]
    hits.sort(key=lambda h: -len(h[3]))
    seen, out = set(), []
    for t, c, v, _ in hits:
        if (t, c, v) not in seen:
            seen.add((t, c, v))
            out.append((t, c, v))
    return out[:8]


_NEAR_WORDS = 3  # a product name is "near" the question when 3+ consecutive words of it appear there


def near(question, voc, min_words=_NEAR_WORDS):
    """Product names NOT written in the question whose longest run of consecutive words found in it has at least
    min_words words: [(value, shared run)], longest runs first, at most 3. "Kệ điện thoại để bàn" asked, "Giá đỡ
    điện thoại để bàn" sold: the customer's word for the product differs, the rest of the name is there."""
    u = f" {_norm(question)} "
    out = []
    for n, v in (voc or {}).get(("L", "product_name")) or []:
        toks = n.split()
        if f" {n} " in u or len(toks) < min_words:
            continue
        best = ""
        for i in range(len(toks)):
            for j in range(len(toks), i + min_words - 1, -1):
                run = " ".join(toks[i:j])
                if len(run.split()) > len(best.split()) and f" {run} " in u:
                    best = run
                    break
        if best:
            out.append((-len(best.split()), v, best))
    out.sort()
    return [(v, run) for _, v, run in out[:3]]


def hint_text(question, voc):
    hits = find(question, voc)
    parts = []
    if hits:
        parts.append("Names in the question that are values in the data (the question is about them: filter on them):\n"
                     + "\n".join(f"- {t}.{c} == {v!r}" for t, c, v in hits))
    if not any(t == "L" and c == "product_name" for t, c, _ in hits):
        close = near(question, voc)
        if close:
            parts.append("No product is named exactly as in the question; these product names share a run of words "
                         "with it (the customer may call the product by another word - take the one that fits, do "
                         "not search by a looser fuzzy match):\n"
                         + "\n".join(f"- L.product_name == {v!r} (shares '{run}')" for v, run in close))
    return "\n".join(parts)
