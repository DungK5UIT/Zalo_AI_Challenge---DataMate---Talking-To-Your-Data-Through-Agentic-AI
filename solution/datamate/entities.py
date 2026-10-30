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


def hint_text(question, voc):
    hits = find(question, voc)
    if not hits:
        return ""
    return ("Names in the question that are values in the data (the question is about them: filter on them):\n"
            + "\n".join(f"- {t}.{c} == {v!r}" for t, c, v in hits))
