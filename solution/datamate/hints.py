"""Time phrases of a question resolved to H periods, shown to the LLM as hints.

Questions are chat messages ("dthu bua qua", "th3/2026", "quý 1 năm 2025"); the model sometimes reads "bữa qua"
as today, forgets a period or types the dates of a quarter by hand. A regex pass over the unaccented question
finds the usual phrases and names the H call for each, so the model only has to use it.
"""
import re

from .helpers import unaccent

_Y = r"(\d{4}|\d{2})"


def _year(y):
    return int(y) + 2000 if len(y) == 2 else int(y)


def time_hints(question):
    """[(phrase as found, H expression)] in the order they appear."""
    u = unaccent(question)
    found, spans = [], []

    def add(m, expr):
        # a more specific pattern (run earlier) already covered this text
        if any(m.start() < e and s < m.end() for s, e in spans):
            return
        spans.append((m.start(), m.end()))
        found.append((m.start(), m.group(0).strip(), expr))

    d = r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})"
    for m in re.finditer(r"\btu\s+(?:ngay\s+)?" + d + r"\s+(?:den|toi|-)\s+(?:het\s+)?(?:ngay\s+)?" + d, u):
        g = [int(x) for x in m.groups()]
        add(m, f'H.days("{g[2]}-{g[1]:02d}-{g[0]:02d}", "{g[5]}-{g[4]:02d}-{g[3]:02d}")  (both days included)')
    for m in re.finditer(r"\b(?:ngay\s*)?" + d + r"\b", u):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        pre = u[max(0, m.start() - 25):m.start()]
        if re.search(r"(den|toi) het( ngay)?\s*$|tinh den( het)?( ngay)?\s*$", pre):
            add(m, f'H.up_to("{y}-{mo:02d}-{d:02d}")  (status at the end of that day)')
        else:
            add(m, f'H.day("{y}-{mo:02d}-{d:02d}")')
    for m in re.finditer(r"\bquy\s*(\d)\s*(?:/|-|\s+nam\s+)\s*" + _Y + r"\b", u):
        add(m, f"H.quarter({_year(m.group(2))}, {int(m.group(1))})")
    for m in re.finditer(r"\bquy\s*(\d)\b", u):
        add(m, f"quarter {m.group(1)} without a year: this year unless it starts after today, else last year")
    for m in re.finditer(r"\b(?:thang|th|t)\s*(\d{1,2})\s*(?:/|-|\.|\s+nam\s+)\s*" + _Y + r"\b", u):
        add(m, f"H.month({_year(m.group(2))}, {int(m.group(1))})")
    for m in re.finditer(r"(?<![/\d])\b(\d{1,2})\s*/\s*" + _Y + r"\b(?!\s*/)", u):
        if 1 <= int(m.group(1)) <= 12:
            add(m, f"H.month({_year(m.group(2))}, {int(m.group(1))})")
    simple = [
        (r"\b(tu dau nam|dau nam (toi|den) nay|tu 1/1 nam nay)\b", "H.year_to_date(AS_OF)"),
        (r"\bcung ky thang truoc\b", "H.prev_month_same_days(AS_OF)"),
        (r"\b(hom nay|hnay|bua nay|ngay hom nay)\b", "H.today(AS_OF)"),
        (r"\b(hom qua|hqua|bua qua|ngay hom qua)\b", "H.yesterday(AS_OF)"),
        (r"\btuan nay\b", "H.this_week(AS_OF)"),
        (r"\btuan (truoc|roi)\b", "H.last_week(AS_OF)"),
        (r"\b(thang nay|thang hien tai)\b", "H.this_month(AS_OF)"),
        (r"\bthang (truoc|roi)\b", "H.last_month(AS_OF)"),
        (r"\bnam nay\b", "H.year_to_date(AS_OF) (this year up to today)"),
        (r"\bnam (ngoai|truoc|roi)\b", "H.year(AS_OF.year - 1)"),
        (r"\b(dip tet|mua tet|tet)\b", "H.tet(lunar_year, CAL)"),
    ]
    for pat, expr in simple:
        for m in re.finditer(pat, u):
            add(m, expr)
    for m in re.finditer(r"\bnam\s+(\d{4})\b", u):
        add(m, f"H.year({m.group(1)})")
    for m in re.finditer(r"\b(\d+)\s*ngay\s*(gan (day|nhat)|qua|vua qua|cuoi)\b", u):
        add(m, f"H.last_n_days({m.group(1)}, AS_OF)")
    for m in re.finditer(r"\b(\d+)\s*ngay\s*(ke tu|tu)\b", u):
        add(m, f"H.next_n_days({m.group(1)}, <that day>)")
    for m in re.finditer(r"\bthang\s*(\d{1,2})\b(?!\s*(?:/|-|\.|\d))", u):
        add(m, f"H.month_no_year({int(m.group(1))}, AS_OF)")
    found.sort()
    out, seen = [], set()
    for _, phrase, expr in found:
        if (phrase, expr) not in seen:
            seen.add((phrase, expr))
            out.append((phrase, expr))
    return out


def hint_text(question):
    h = time_hints(question)
    if not h:
        return ""
    lines = "\n".join(f'- "{p}" -> {e}' for p, e in h)
    return ("Time phrases found in the question (build every period with these H calls, never type dates by "
            "hand):\n" + lines)
