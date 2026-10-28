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
    # "tháng trước" / "cùng kỳ năm trước" next to a named month is relative to THAT month, not to today
    named = [tuple(map(int, re.findall(r"\d+", e))) for _, _, e in found if e.startswith("H.month(")]
    if named:
        y, mo = named[0]
        py, pm = (y, mo - 1) if mo > 1 else (y - 1, 12)
        for m in re.finditer(r"\b(?:thang|th)\s+(?:truoc|roi|lien truoc|ngay truoc)(?:\s+do)?\b", u):
            add(m, f"H.month({py}, {pm})  (the month before {mo}/{y})")
        for m in re.finditer(r"\bcung ky (?:nam|nam truoc|nam ngoai|nam roi)\b", u):
            add(m, f"H.month({y - 1}, {mo})  (same month one year earlier)")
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


_TOPICS = [
    (r"cong no|con no|ghi no|tra no|thu no|mua chiu|no them|dang no|no bao|khach no|so no|no qua han",
     "Debt (rulebook §4): call H.debt_at(O, P, day) or H.debt_flows(O, P, period) with the FULL O and P (never "
     "pre-filter them), then filter the result rows (customer_key, age). Repayments = debt_flows(...).repaid, "
     "not all payments."),
    (r"nhap hang|tien nhap|gia nhap|nhap vao|phieu nhap|nha cung cap|\bncc\b",
     "Purchases: use N. Spend = H.purchase_spend(N, period); average purchase price = "
     "H.avg_purchase_price(N, product_key, period) with the product_key found by H.find_names on N.product_name."),
    (r"giao hang|dot giao|luot giao|chuyen giao|lan giao",
     "Deliveries: use D. Count = D[H.in_period(D.ts, period)][['order_id', 'round']].drop_duplicates() rows."),
    (r"hoat chat", "Active ingredient: L.active_ingredient == the ingredient exactly (combinations excluded)."),
    (r"ke don", "Prescription drugs: L.prescription (True); every other product is non-prescription."),
    (r"\bsize\b|sua (bot )?so \d|\bso \d\b",
     'Size / milk number: if L has a `size` column (from the catalog) use it: a product with it blank has no '
     'size, even if its name holds a number; a share of a size or brand is over the units of ALL diaper '
     'products of the period. Without that column, sizes are in the name: "(M)" / "(L)" (regex=False).'),
    (r"voucher|dung diem|diem thanh vien|tru diem|phi ship|phi giao|tien ship",
     "Vouchers / points / shipping fees: rows of X (product_name 'Voucher', 'Dùng <n> điểm', 'Phí ship'), "
     "answered as POSITIVE money, by the invoice date, only invoices whose order counts (O.counts)."),
    (r"thanh vien moi|dang ky moi|khach moi dang ky",
     "New members of a month: customers in the customer list whose registration date is in that month, "
     "bought or not (raw customer table in T)."),
    (r"\bca (sang|chieu)\b",
     "Shift: H.shift_mask(O.ts, 'morning') = 06:00-13:59, 'afternoon' = 14:00-21:59, by order time; revenue of "
     "a shift = counted orders of the period in that shift."),
    (r"\b(may|bao nhieu|bn|bnhiu|nhieu|nhiu|tong cong|tong so)\s+(ly|lon|chai|hop|goi|bich|bao|vien|vi|tuyp|thung|"
     r"cay|kg|tam|bo|cai|chiec|may)\b",
     "Counting in a unit word ('mấy ly', 'bao nhiêu lon'): sum qty_base only over lines whose base_unit (or unit "
     "when there is no base_unit) is that unit; goods sold in other units (toppings in 'phần', cakes in 'cái') "
     "are not counted."),
    (r"trung thanh nhat", "Most loyal customer: the customer_key with the most DISTINCT days with a counted "
     "order in the period."),
    (r"khach sop|sop nhat", "Biggest spender ('khách sộp'): highest average revenue per counted order, only "
     "customers with >= 3 counted orders in the period."),
    (r"doi y nhat", "Customer who changes their mind most: the most cancelled orders in the period."),
    (r"ua chuong nhat", "Most popular product: present in the most distinct counted orders in the period."),
    (r"cham chi nhat", "Most hard-working staff: the most distinct days with at least one order they handled "
     "(warranty slips included)."),
    (r"dat khach nhat", "Busiest day: the day with the most counted orders in the period."),
    (r"cao diem|khung gio|gio nao", "Peak hour: the whole hour (h:00 to before h+1:00) of the order time with "
     "the most counted orders; answer the starting hour h as type number."),
    (r"nha cung cap chinh|ncc chinh", "Main supplier: the most non-cancelled purchase slips (distinct "
     "purchase_id) in the period, not the most money."),
    (r"\b(moi|cac|1|mot)\s+(ngay\s+)?(thu\s+(hai|ba|tu|nam|sau|bay|[2-7])|chu nhat)\b",
     "Average per weekday X: divide by the NUMBER of weekday-X days in the period, days without orders "
     "included."),
    (r"\bdoi gia|\btang gia|\blen gia",
     "Price-increase effect: D = the day of the increase (first time it reached that price, per PR). Compare "
     "qty_base of the product in H.next_n_days(N, D) with H.before(that period) (N days right before D), both "
     "with counts True: H.pct_change(after, before)."),
    (r"\bgia\b.{0,40}\bngay\b|\bngay\b.{0,60}\b(gia|don gia)\b",
     "Price on day D: unit_price on the product's sales lines of orders on H.day(D), per base unit (unit_price "
     "* qty / qty_base), before line discount, lines of cancelled and returned orders included."),
]
_TOPICS = [(re.compile(p), t) for p, t in _TOPICS]


def topic_hints(question):
    """Recipes for question kinds the model tends to compute its own way (debt, purchases, drugs, size, price)."""
    u = unaccent(question)
    out = [t for p, t in _TOPICS if p.search(u)]
    if any(t.startswith("Price-increase") for t in out):  # its "ngày D" is the change day, not a price question
        out = [t for t in out if not t.startswith("Price on day")]
    return out


def hint_text(question):
    out = []
    h = time_hints(question)
    if h:
        out.append("Time phrases found in the question (build every period with these H calls, never type dates "
                   "by hand):\n" + "\n".join(f'- "{p}" -> {e}' for p, e in h))
    t = topic_hints(question)
    if t:
        out.append("How to compute this kind of question:\n" + "\n".join(f"- {x}" for x in t))
    return "\n\n".join(out)
