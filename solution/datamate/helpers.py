"""Helpers exposed to LLM-generated code as `H`. Periods follow the default rulebook time rules.

Every period is a half-open pair (start, end): start <= t < end, so datetime columns with hours work.
"""
import re
import unicodedata

import pandas as pd

DAY = pd.Timedelta(days=1)


class Period(tuple):
    """(start, end) that also forgives being used as its start day.

    Generated code often treats H.today(AS_OF) as a date (`.date()`, `+ pd.Timedelta(days=1)`, `H.up_to(...)`);
    those uses act on `start`, so they mean what the code intended instead of raising.
    """

    def __new__(cls, start, end):
        return super().__new__(cls, (pd.Timestamp(start), pd.Timestamp(end)))

    @property
    def start(self):
        return self[0]

    @property
    def end(self):
        return self[1]

    def __add__(self, other):
        if isinstance(other, (pd.Timedelta, pd.DateOffset)):
            return self[0] + other
        return tuple.__add__(self, other)

    def __sub__(self, other):
        if isinstance(other, (pd.Timedelta, pd.DateOffset)):
            return self[0] - other
        return NotImplemented

    def __getattr__(self, name):  # .date(), .year, .strftime(...), .replace(...) -> those of the start day
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(self[0], name)


def _ts(d):
    """A day given as a date, a string or a Period (its start)."""
    return pd.Timestamp(d[0] if isinstance(d, tuple) else d)


def _balance_day(d):
    """The day a balance is taken at: a date, or the LAST day of a Period (H.up_to("2026-07-22") -> 22/07)."""
    return (pd.Timestamp(d[1]) - DAY).normalize() if isinstance(d, tuple) else _ts(d).normalize()


def day(d):
    """The single day d."""
    d = _ts(d).normalize()
    return Period(d, d + DAY)


def days(d1, d2):
    """From d1 to d2, both included."""
    return Period(_ts(d1).normalize(), _ts(d2).normalize() + DAY)


def month(y, m):
    """Whole calendar month m/y."""
    s = pd.Timestamp(int(y), int(m), 1)
    return Period(s, s + pd.offsets.MonthBegin(1))


def month_no_year(m, as_of):
    """'tháng M' without a year: this year unless that month starts after today, then last year."""
    as_of = _ts(as_of)
    y = as_of.year if pd.Timestamp(as_of.year, int(m), 1) <= as_of else as_of.year - 1
    return month(y, m)


def quarter(y, q):
    s = pd.Timestamp(int(y), 3 * (int(q) - 1) + 1, 1)
    return Period(s, s + pd.offsets.MonthBegin(3))


def year(y):
    return Period(pd.Timestamp(int(y), 1, 1), pd.Timestamp(int(y) + 1, 1, 1))


def today(as_of):
    return day(as_of)


def yesterday(as_of):
    return day(_ts(as_of) - DAY)


def this_month(as_of):
    """Day 1 of the as-of month up to and including today."""
    a = _ts(as_of).normalize()
    return Period(a.replace(day=1), a + DAY)


def prev_month_same_days(as_of):
    """For 'tháng này so với tháng trước': day 1 of last month to the same day number (capped at month end)."""
    a = _ts(as_of).normalize()
    s = (a.replace(day=1) - DAY).replace(day=1)
    last = s + pd.offsets.MonthEnd(0)
    e = s.replace(day=min(a.day, last.day))
    return Period(s, e + DAY)


def last_month(as_of):
    a = _ts(as_of)
    p = a.replace(day=1) - DAY
    return month(p.year, p.month)


def this_week(as_of):
    """Monday of the week containing today, up to and including today."""
    a = _ts(as_of).normalize()
    return Period(a - pd.Timedelta(days=a.weekday()), a + DAY)


def last_week(as_of):
    """The whole previous Monday..Sunday week."""
    s, _ = this_week(as_of)
    return Period(s - pd.Timedelta(days=7), s)


def last_n_days(n, as_of):
    """N consecutive days ending today (today included)."""
    a = _ts(as_of).normalize()
    return Period(a - pd.Timedelta(days=int(n) - 1), a + DAY)


def next_n_days(n, d):
    """N consecutive days starting on day d (d included): 'N ngày kể từ D'."""
    a = _ts(d).normalize()
    return Period(a, a + pd.Timedelta(days=int(n)))


def year_to_date(as_of):
    a = _ts(as_of).normalize()
    return Period(pd.Timestamp(a.year, 1, 1), a + DAY)


def up_to(d):
    """Everything from the start of the data to the end of day d (for balances: debt, stock)."""
    return Period(pd.Timestamp("1900-01-01"), _ts(d).normalize() + DAY)


def tet(lunar_year, cal):
    """Tết window of lunar year Y: 23 tháng Chạp (lunar Y-1) .. mùng 10 tháng Giêng (lunar Y), from calendar.csv."""
    c = cal
    leap = c["lunar_leap"].astype(str).str.lower().isin(["true", "1"])
    start = c[(c.lunar_year == lunar_year - 1) & (c.lunar_month == 12) & (c.lunar_day == 23) & ~leap]["date"]
    end = c[(c.lunar_year == lunar_year) & (c.lunar_month == 1) & (c.lunar_day == 10) & ~leap]["date"]
    return Period(pd.Timestamp(start.iloc[0]), pd.Timestamp(end.iloc[0]) + DAY)


def before(period):
    """The same number of days right before a period (e.g. 'so với trước Tết')."""
    s, e = period
    return Period(s - (e - s), s)


def prev_period(period):
    return before(period)


def in_period(series, period):
    """Boolean mask: datetime series inside the half-open period. Also takes (period_a, period_b): from the start
    of the first to the end of the second, as code writes (H.month(2025, 1), H.month(2025, 3))."""
    s, e = period
    s = s.start if isinstance(s, Period) else s
    e = e.end if isinstance(e, Period) else e
    return (series >= s) & (series < e)


def norm(s):
    """Lowercase, NFC, collapse spaces: for comparing names/statuses written differently. Works on a Series too."""
    if isinstance(s, (pd.Series, pd.Index)):
        return s.map(norm)
    if s is None or (isinstance(s, float) and s != s):
        return ""
    s = unicodedata.normalize("NFC", str(s)).lower().strip()
    return " ".join(s.split())


def unaccent(s):
    """Remove Vietnamese diacritics (for matching names typed without accents). Works on a Series too."""
    if isinstance(s, (pd.Series, pd.Index)):
        return s.map(unaccent)
    s = unicodedata.normalize("NFD", norm(s)).replace("đ", "d")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def pct_change(new, old):
    """Percent change new vs old, rounded to 2 decimals."""
    return round((new - old) / old * 100, 2)


def pct(part, whole=1):
    """part / whole as a percentage, 2 decimals; pct(ratio) alone = ratio * 100."""
    return round(part / whole * 100, 2)


_CANCELLED = re.compile(r"\bhuy\b|cancel|khong giao duoc|giao (that bai|khong thanh cong)|that bai|tu choi|failed")
_RETURNED = re.compile(r"tra hang|hang tra|tra lai|khach tra|doi tra|hoan tra|hoan hang|hoan tien|return|refund|"
                       r"mang tra|tra may")


_REPAID = re.compile(r"tra (het|no|gop|truoc|du|tien|lai tien)|tra .{0,6}(no|gop)\b")


def order_status(s):
    """'cancelled' / 'returned' / 'ok' for a status value written any way ("Không giao được" is a cancelled
    order, "Hoàn trả" a return, "Đã hoàn thành" ok); blank -> 'ok'. Works on a Series too."""
    if isinstance(s, (pd.Series, pd.Index)):
        return s.map(order_status)
    k = unaccent(s)
    if _CANCELLED.search(k):
        return "cancelled"
    if _RETURNED.search(k) and not (_REPAID.search(k) and not re.search(r"tra hang|tra lai hang|mang tra|tra may|hoan", k)):
        return "returned"  # "khách trả hết rồi" / "trả nợ" is a repaid debt, not goods brought back
    return "ok"


def is_sale(s):
    """True for orders that count in revenue / order counts / quantities sold (not cancelled, not returned)."""
    return order_status(s) == "ok"


def install_period_comparisons():
    """Let generated code compare a datetime Series with a Period the way it means: `col <= H.today(AS_OF)` is
    "up to the end of today", `col == yesterday` is "during yesterday", `col.between(p1, p2)` spans both periods.
    Called once in the executor's child process (it patches pandas there only)."""
    S = pd.Series
    if getattr(S, "_period_aware", False):
        return
    lt, le, gt, ge, eq, ne, between = S.__lt__, S.__le__, S.__gt__, S.__ge__, S.__eq__, S.__ne__, S.between
    rules = {
        "__lt__": lambda s, p: lt(s, p.start), "__ge__": lambda s, p: ge(s, p.start),
        "__le__": lambda s, p: lt(s, p.end), "__gt__": lambda s, p: ge(s, p.end),
        "__eq__": lambda s, p: ge(s, p.start) & lt(s, p.end), "__ne__": lambda s, p: ~(ge(s, p.start) & lt(s, p.end)),
    }
    originals = {"__lt__": lt, "__le__": le, "__gt__": gt, "__ge__": ge, "__eq__": eq, "__ne__": ne}

    def wrap(name):
        def op(self, other):
            if isinstance(other, Period):
                return rules[name](self, other)
            return originals[name](self, other)
        return op

    for name in rules:
        setattr(S, name, wrap(name))

    def period_between(self, left, right, inclusive="both"):
        left = left.start if isinstance(left, Period) else left
        right = right.end - pd.Timedelta(1, "ns") if isinstance(right, Period) else right
        return between(self, left, right, inclusive=inclusive)

    S.between = period_between
    S._period_aware = True


_NOT_DEBT = re.compile(r"\bcod\b|giao hang thu tien|thu ho|san|shopee|lazada|tiktok|tmdt|marketplace")


def _debt_orders(O):
    """Orders that can carry customer debt (§4): not cancelled, not COD, not sold on a marketplace."""
    o = O[O["status"] != "cancelled"].copy()
    for c in ("payment_method", "channel"):
        if c in o:
            o = o[~o[c].map(unaccent).str.contains(_NOT_DEBT, na=False)]
    return o


def debt_at(O, P, d):
    """Debt per order at the end of day d (§4): order_total minus every payment up to the end of d, for orders
    placed up to d; only orders still owing (> 0). Columns: order_id, ts, customer_key, customer_name, owed,
    age (days since the order date: 0 for an order placed on d). Needs O.order_total and the payments P."""
    end = _balance_day(d) + DAY
    o = _debt_orders(O)
    o = o[o["ts"] < end]
    paid = P[P["ts"] < end].groupby("order_id")["amount"].sum()
    o["owed"] = o["order_total"] - o["order_id"].astype(str).map(paid).fillna(0)
    o = o[o["owed"] > 0.5]
    o["age"] = (end - DAY - o["ts"].dt.normalize()).dt.days
    cols = [c for c in ("order_id", "ts", "customer_key", "customer_name", "owed", "age") if c in o]
    return o[cols].reset_index(drop=True)


def debt_flows(O, P, period):
    """Per debt order: new_debt = part of an order placed in the period left unpaid on its purchase day;
    repaid = payments made after the purchase day, dated in the period (any order, also earlier ones and
    returned ones). Columns: order_id, customer_key, customer_name, new_debt, repaid (§4)."""
    s, e = period
    s = s.start if isinstance(s, Period) else s
    e = e.end if isinstance(e, Period) else e
    o = _debt_orders(O).copy()
    o["order_id"] = o["order_id"].astype(str)
    p = P.merge(o[["order_id", "ts"]].rename(columns={"ts": "ots"}), on="order_id")
    same_day = p["ts"].dt.normalize() == p["ots"].dt.normalize()
    paid_on_day = p[same_day].groupby("order_id")["amount"].sum()
    o["new_debt"] = (o["order_total"] - o["order_id"].map(paid_on_day).fillna(0)).clip(lower=0)
    o.loc[~((o["ts"] >= s) & (o["ts"] < e)), "new_debt"] = 0
    later = p[~same_day & (p["ts"] >= s) & (p["ts"] < e)].groupby("order_id")["amount"].sum()
    o["repaid"] = o["order_id"].map(later).fillna(0)
    o = o[(o["new_debt"] > 0) | (o["repaid"] > 0)]
    cols = [c for c in ("order_id", "customer_key", "customer_name", "new_debt", "repaid") if c in o]
    return o[cols].reset_index(drop=True)


def installments_at(G, P, d):
    """Instalments at the end of day d of the contracts signed by then, one row per instalment: order_id,
    customer_key, customer_name, k, due, amount, paid (instalment payments up to d, applied to the earliest
    instalments first), unpaid, due_by (due on or before d: 'tới hạn'), overdue (due strictly before d and not
    fully paid: 'quá hạn'; due on d is not)."""
    end = _balance_day(d) + DAY
    repaid = P[(P["ts"] < end) & (P.get("kind", "repay") == "repay")].groupby("order_id")["amount"].sum()
    g = G[G["ts"] < end].sort_values(["order_id", "k"]).copy()  # contracts signed by then
    before = g.groupby("order_id")["amount"].cumsum() - g["amount"]
    left = g["order_id"].map(repaid).fillna(0) - before
    g["paid"] = left.clip(lower=0).clip(upper=g["amount"])
    g["unpaid"] = g["amount"] - g["paid"]
    g["due_by"] = g["due"] < end
    g["overdue"] = (g["due"] < end - DAY) & (g["unpaid"] > 0.5)
    return g.reset_index(drop=True)


# Northern and Southern words for the same food (§8: names of one thing are one thing): a question asks for
# "Mực rán", "Cháo ngao", "Má lợn" where the menu says "Mực chiên", "Cháo nghêu", "Má heo". Mapped before
# accents go ("lợn" and "lon" (can) only differ by them), then the forms typed without accents that stay unambiguous.
_REGIONAL = [(re.compile(p), r) for p, r in (
    (r"\blợn\b", "heo"), (r"\brán\b", "chiên"), (r"\bngao\b", "nghêu"), (r"\bđậu phụ\b", "đậu hũ"),
    (r"\bph[oô] m[aá]t\b", "phô mai"), (r"\bvừng\b", "mè"), (r"\blạc\b", "đậu phộng"), (r"\bdứa\b", "thơm"),
    (r"\bngô\b", "bắp"), (r"\bhoa quả\b", "trái cây"), (r"\bcá (tràu|quả)\b", "cá lóc"), (r"\bcốc sạc\b", "củ sạc"),
    (r"\bgăng tay\b", "bao tay"), (r"\btất chân\b", "bao chân"))]
_REGIONAL_PLAIN = [(re.compile(p), r) for p, r in (
    (r"\bran\b", "chien"), (r"\bngao\b", "ngheu"), (r"\bpho mat\b", "pho mai"), (r"\bdau phu\b", "dau hu"),
    (r"\bhoa qua\b", "trai cay"), (r"\bca trau\b", "ca loc"), (r"\bcoc sac\b", "cu sac"), (r"\bgang tay\b", "bao tay"),
    (r"\btat chan\b", "bao chan"))]


def name_key(v):
    """Comparable form of a name (§8: spellings of one thing are one thing): case, spaces, punctuation and
    missing accents ignored; Northern / Southern food words made one."""
    if v is None or (isinstance(v, float) and v != v):
        return None
    s = unicodedata.normalize("NFC", str(v)).lower()
    for p, r in _REGIONAL:
        s = p.sub(r, s)
    s = " ".join(re.sub(r"[^\w\s]", " ", unaccent(s)).split())
    for p, r in _REGIONAL_PLAIN:
        s = p.sub(r, s)
    return s or None


def find_names(names, text):
    """The names (from a column such as L.product_name) that the question text mentions, longest first, by
    name_key; e.g. find_names(L.product_name.unique(), "dthu tra sua o long (M) thang 4") ->
    ['Trà sữa ô long (M)']."""
    t = " " + (name_key(text) or "") + " "
    pool = [n for n in pd.unique(pd.Series(list(names)).dropna()) if name_key(n)]
    hits = {n for n in pool if " " + name_key(n) + " " in t}
    if not hits and pool and all(re.fullmatch(r"[A-Za-z]{1,6}[-_]?\d{2,}[A-Za-z0-9-]*", str(n)) for n in pool):
        raise ValueError("find_names got product codes (%s, ...), which a question never spells: match on "
                         "L.product_name.unique() and take the key of that name, e.g. name = H.find_names("
                         "L.product_name.unique(), words)[0]; key = L.loc[L.product_name == name, 'product_key']"
                         ".iloc[0]" % ", ".join(map(str, pool[:2])))
    return sorted(hits, key=lambda n: -len(name_key(n)))


def stock_all(L, N, day, K=None):
    """Stock of EVERY product at the end of `day` (H.stock_at for each product_key seen in L, N or K): columns
    product_key, product_code, product_name, stock (base units; negative = more sold than recorded in)."""
    frames = [f for f in (L, N, K) if f is not None and "product_key" in f]
    rows = []
    for key in pd.unique(pd.concat([f["product_key"] for f in frames]).dropna()) if frames else []:
        info = next((f[f["product_key"] == key].iloc[0] for f in frames if (f["product_key"] == key).any()), None)
        rows.append({"product_key": key, "product_code": info.get("product_code") if info is not None else None,
                     "product_name": info.get("product_name") if info is not None else None,
                     "stock": stock_at(L, N, key, day, K)})
    return pd.DataFrame(rows, columns=["product_key", "product_code", "product_name", "stock"])


def purchase_spend(N, period):
    """Money spent on purchases in the period: slips dated in it, cancelled slips left out; the slip total when
    the shop records one (counted once per slip), else the sum of the line amounts."""
    n = N[~N["cancelled"] & in_period(N["ts"], period)]
    if "purchase_total" in n and n["purchase_total"].notna().any():
        return float(n.drop_duplicates("purchase_id")["purchase_total"].sum()) if "purchase_id" in n else float(
            n["purchase_total"].sum())
    return float(n["amount"].sum())


def product_key_of(key, *frames):
    """`key` itself when it is a product_key of one of the frames; else the product_key of the first row whose
    product_name or product_code equals it (so a name returned by H.find_names works as a key)."""
    frames = [f for f in frames if f is not None and "product_key" in f]
    if any(f["product_key"].eq(key).any() for f in frames):
        return key
    for col in ("product_name", "product_code"):
        for f in frames:
            if col in f:
                hit = f.loc[f[col].eq(key), "product_key"]
                if len(hit):
                    return hit.iloc[0]
    return key


def unsold(L, period, U=None):
    """Products with no counted sale in the period ('mặt hàng ế / không bán được cái nào / không ai mua'): one
    row per product (product_key, product_name) of the catalog - U (every product with a conversion row) when
    given, else every product ever sold - with no counted line in the period. Cancelled / returned lines are
    not sales. Checked on 27 training questions over 5 shops (27/27)."""
    counted = L[L["counts"]] if "counts" in L else L
    sold = set(counted.loc[in_period(counted["ts"], period), "product_key"])
    if U is not None and len(U) and "product_key" in U:
        cat = U.drop_duplicates("product_key")[["product_key", "product_name"]]
    else:
        cat = counted.drop_duplicates("product_key")[["product_key", "product_name"]]
    out = cat[~cat["product_key"].isin(sold)].sort_values("product_name")
    return out.reset_index(drop=True)


def expenses(E, period):
    """Total of the expense book in the period (E: ts, amount); 0.0 when E is None."""
    if E is None or not len(E):
        return 0.0
    return float(pd.to_numeric(E.loc[in_period(E["ts"], period), "amount"], errors="coerce").fillna(0).sum())


def avg_purchase_price(N, product_key, period):
    """Average purchase price of one product in the period, per purchase unit, weighted by quantity
    (rulebook: not a mean of prices), rounded to the đồng like every average of money; None when it was not
    bought then. `product_key` may also be the product's name."""
    product_key = product_key_of(product_key, N)
    n = N[~N["cancelled"] & in_period(N["ts"], period) & N["product_key"].eq(product_key)]
    q = n["qty"].sum()
    return int(round(n["amount"].sum() / q)) if q else None


_JOB_CANON = [  # repair-book job words (rulebook "Sửa xe"): canonical job <- spellings, unaccented
    ("vá", r"^va( xe| ruot| lop| sam| banh)?$"),
    ("ruột", r"^(thay )?ruot( xe| moi)?$|^thay ruot"),
    ("nhớt láp", r"^(thay )?(nhot|dau) lap$|^lap$"),
    ("nhớt", r"^(thay )?nhot(?! lap)( .*)?$"),  # "nhớt", "nhớt máy", "nhớt castrol power1": engine oil
    ("sửa điện", r"^(sua|lam) dien$"),
    ("bảo dưỡng", r"^bao duong( tong quat| xe)?$|^bd(tq)?$|^bao tri$"),
    ("vệ sinh nồi", r"^(ve sinh|vs|lam) noi$|^ve sinh ly hop$"),
    ("rửa", r"^rua( xe)?$"),
    ("bóng đèn", r"^(thay )?(bong )?den( pha)?$|^thay bong$"),
    ("ắc quy", r"^(thay )?(ac quy|binh)( \w+)?$"),
    ("lốp", r"^(thay )?(lop|vo)( xe| truoc| sau)?$"),
    ("bugi", r"^(thay )?bu ?gi$"),
    ("phanh", r"^(thay |lam )?(phanh|thang|bo thang|ma phanh|bo)( truoc| sau)?$"),
    ("xích", r"^(thay |tang |chinh |can )?(xich|nhong sen dia|sen|(bo )?nhong xich|nhong sen)$"),
    ("curoa", r"^(thay )?(day )?cu ?roa$"),
    ("lọc gió", r"^(thay )?loc gio$"),
    ("nhớt", r"^(thay )?(castrol|motul|shell|yamalube|honda|liqui)( .*)?$"),  # an oil brand written alone
    ("nước mát", r"^(thay )?nuoc (lam )?mat$"),
    ("vệ sinh kim phun", r"^(ve sinh|vs|rua) kim phun$"),
    ("lốp", r"^(thay )?vo \w+$"),
    ("sửa điện", r"^dien$"),
]
_JOB_CANON = [(c, re.compile(p)) for c, p in _JOB_CANON]


def job_items(cell):
    """The jobs written in one 'Làm gì' cell, canonical: "bh vá, bảo dưỡng" -> ["vá", "bảo dưỡng"] (a leading
    'bh' / 'bảo hành' marks the warranty, it is not a job; unknown words stay as written, lower-case)."""
    if not isinstance(cell, str):
        return []
    out = []
    for raw in re.split(r"[,;+/]| va | và ", cell.lower()):
        w = unaccent(raw).strip()
        w = re.sub(r"^(bh|bao hanh)\s*", "", w).strip()
        if not w:
            continue
        canon = next((c for c, p in _JOB_CANON if p.match(w)), raw.strip())
        if canon not in out:
            out.append(canon)
    return out


def job_mask(R, job, warranty=False):
    """Slips of the repair book whose jobs include `job` (rulebook "Sửa xe": 'ruột' alone = a new tube, not a
    patch; 'nhớt' alone = engine oil, not gear oil; 'sửa điện' excludes bulbs and batteries). Warranty slips do
    not count as doing the job unless warranty=True. job: "vá", "ruột", "nhớt", "nhớt láp", "sửa điện",
    "bảo dưỡng", "vệ sinh nồi", "rửa", ... (accents optional)."""
    want = unaccent(str(job)).lower().strip()
    want = next((c for c, p in _JOB_CANON if p.match(want)), None) or job
    m = R["jobs"].map(lambda v: want in job_items(v))
    if not warranty and "warranty" in R:
        m &= ~R["warranty"].fillna(False).astype(bool)
    return m


def imeis(series):
    """Set of IMEIs in a column where a line with two devices writes "a / b"."""
    out = set()
    for v in series.dropna():
        for part in re.split(r"\s*/\s*", str(v)):
            p = part.strip()
            if p:
                out.add(p)
    return out


def shift_mask(ts, shift):
    """Rulebook shifts by order time: "morning" (ca sáng) 06:00-13:59, "afternoon" (ca chiều) 14:00-21:59."""
    h = pd.to_datetime(ts).dt.hour
    return h.between(6, 13) if shift == "morning" else h.between(14, 21)


# ---- stock (rulebook §5) ----
_COUNT_UNITS = "hop|thung|loc|vi|tui|goi|cay|cuon|bo|set|ket|bich|hu|lo|chai|xe|bao|kien|vien|cai|ong|mieng|lon|tuyp|tube|chiec|qua|trai"
_MEASURE_UNITS = {"ml", "mg", "g", "gr", "gam", "kg", "l", "lit", "m", "cm", "mm", "mcg", "iu", "yard"}
_NAME_PACK = re.compile(r"\b(%s) (\d+) ([a-z]+)(?: x (\d+) ?([a-z]+))?" % _COUNT_UNITS)


def factors_from_name(name):
    """Pack sizes written in a product name: "hộp 3 vỉ x 10 viên" -> {"vi": 10, "hop": 30}; "hộp 24 gói" ->
    {"hop": 24}; "lốc 10 lọ x 10ml" -> {"loc": 10} (a measure such as 10ml is not a count). Keys unaccented."""
    out = {}
    if not isinstance(name, str):
        return out
    u = unaccent(name).lower()
    for m in _NAME_PACK.finditer(u):
        big, n1, mid, n2, small = m.group(1), int(m.group(2)), m.group(3), m.group(4), m.group(5)
        if mid in _MEASURE_UNITS:
            continue
        if n2 and small and small not in _MEASURE_UNITS:
            out.setdefault(mid, int(n2))
            out.setdefault(big, n1 * int(n2))
        else:
            out.setdefault(big, n1)
    return out


_BUNDLE = re.compile(r"\b1 ([^\W\d_]+(?: [^\W\d_]+)?) = ([\d.,]+) ([^\W\d_]+)")


def readme_bundles(readme, names):
    """Conversions written in README sentences that name the products: "Ống D32, Ống D50 bán theo bó, 1 bó = 10 cây"
    -> {(name, "bó"): 10.0} for every product name of `names` written in that sentence (unit as written, lowercased).
    A sentence that names no product gives nothing (the catalog list form "- X: 1 thùng = 24 lon" is read elsewhere)."""
    out = {}
    keyed = [(n, name_key(n)) for n in names if isinstance(n, str) and n.strip()]
    for line in str(readme).splitlines():
        for m in _BUNDLE.finditer(line):
            try:
                fac = float(m.group(2).replace(",", "."))
            except ValueError:
                continue
            lk = name_key(line)
            for n, k in keyed:
                if k and k in lk:
                    out.setdefault((n, norm(m.group(1))), fac)
    return out


_GROUP_RULES = [  # building-materials shops (README names the groups; the catalog has no group column)
    ("dụng cụ", r"\bbay\b|\bbạt\b|lưỡi cắt|\bthước\b|\bbúa\b|\bkìm\b|\bcưa\b|\bxẻng\b"),
    ("hoàn thiện", r"keo chà ron|keo dán gạch|thạch cao|\bron\b"),
    ("ống nước", r"ống pvc|ống nhựa|bồn nước|máy bơm|keo dán ống|\bvòi\b"),
    ("điện", r"\bđiện\b|\bled\b|\bcb\b|công tắc|ổ cắm|\bđèn\b|aptomat"),
    ("gas & nước", r"\bgas\b|nước khoáng|nước tinh khiết|nước kiềm|nước suối|bình nước"),
    ("sơn", r"\bsơn\b|bột trét|chống thấm"),
    ("xi măng", r"xi măng"),
    ("sắt thép", r"\bthép\b|\btôn\b|\bkẽm\b|\bđinh\b|lưới b40|\bsắt\b"),
    ("gạch", r"\bgạch\b|\bngói\b"),
    ("cát đá", r"\bcát\b|\bđá \d|\bđá mi|\bđá\b"),
]


_CAFE_RULES = [  # cafés (the training cafés' catalogs: matcha latte is 'trà', latte is 'cà phê')
    ("topping", r"^topping\b"),
    ("bánh", r"^bánh\b"),
    ("trà sữa", r"trà sữa|sữa tươi trân châu|hồng trà|ô long sữa|trân châu đường đen"),
    ("sinh tố", r"^sinh tố\b"),
    ("nước ép", r"^nước ép\b"),
    ("soda", r"^soda\b"),
    ("đá xay", r"^đá xay\b"),
    ("trà", r"^trà\b|matcha|^hồng trà"),
    ("cà phê", r"cà phê|cafe|coffee|cappuccino|latte|espresso|bạc xỉu|cold brew|americano|mocha"),
]
_GROUP_DOMAINS = [("building materials", _GROUP_RULES), ("café", _CAFE_RULES)]


def _group_by(rules, name, loose=False):
    """First rule whose pattern matches the name; `loose` also tries it unaccented (the books spell the same
    product 'Bạc xỉu (M)', 'Bac xiu (M)' and 'Bạc  xỉu (M)' before the aliases unify them) - only once the trade
    is known, since unaccented rules collide across trades ('ổ cắm' / 'trà đào cam sả')."""
    if not isinstance(name, str):
        return None
    s = " ".join(name.lower().split())
    u = unaccent(s)
    for g, pat in rules:
        if re.search(pat, s) or (loose and re.search(unaccent(pat), u)):
            return g
    return None


def group_from_name(name, domain=None):
    """Product group of an item from its name ("Dây điện Cadivi CV 1.5" -> "điện", "Matcha latte (M)" -> "trà"),
    None when no rule fits. Rule sets per trade, checked against the catalogs of the training shops of that
    trade (building materials 60/60, cafés 3 shops)."""
    for d, rules in _GROUP_DOMAINS:
        if domain in (None, d):
            g = _group_by(rules, name, loose=domain is not None)
            if g is not None:
                return g
    return None


def group_domain(names, min_cover=0.9):
    """(trade, {name: group}) of the rule set that covers at least `min_cover` of the product names, else None."""
    names = [n for n in names if isinstance(n, str) and n.strip()]
    if not names:
        return None
    for d, rules in _GROUP_DOMAINS:
        g = {n: _group_by(rules, n, loose=True) for n in names}
        if sum(v is not None for v in g.values()) >= min_cover * len(names):
            return d, g
    return None


def unit_factor(U, product_key, unit):
    """Base units in one `unit` of the product (U = conversion table: product_key, unit, factor), 1.0 for the
    base unit, None when unknown. Unit spelling: accents and case ignored."""
    if unit is None:
        return None
    want = unaccent(str(unit)).lower().strip()
    if U is not None and len(U):
        rows = U[(U["product_key"] == product_key_of(product_key, U))]
        hit = rows[rows["unit"].map(lambda v: unaccent(str(v)).lower().strip()) == want]
        if len(hit):
            return float(hit["factor"].iloc[0])
    return None


def split_units(qty_base, factor):
    """[whole big units, remaining base units] (rulebook §5 "tồn theo đơn vị lớn"): split_units(97, 6) -> [16, 1]."""
    if factor is None or not factor:
        return None
    whole = int(qty_base // factor)
    rem = qty_base - whole * factor
    rem = int(round(rem)) if abs(rem - round(rem)) < 1e-9 else round(float(rem), 2)
    return [whole, rem]


def _qty_in(df, product_key, end, after):
    if df is None or "product_key" not in df or "ts" not in df:
        return 0.0
    m = df["product_key"] == product_key
    if "cancelled" in df:
        m &= ~df["cancelled"].fillna(False).astype(bool)
    if "counts" in df:
        m &= df["counts"].fillna(False).astype(bool)
    m &= (df["ts"] >= end) if after else (df["ts"] < end)
    col = "qty_base" if "qty_base" in df else "qty"
    return float(pd.to_numeric(df.loc[m, col], errors="coerce").fillna(0).sum())


def stock_at(L, N, product_key, day, K=None):
    """Stock of one product at the END of `day`, in base units (rulebook §5). K is the shop's stock table:
    a snapshot (one row per product, stock at the end of the last day with data: that value minus purchases
    received after the day plus quantities sold after it) or a ledger (ts column, qty_base = balance after
    each movement: the last row up to the end of the day). Without K: purchases received up to the day (slip
    date, cancelled slips left out) minus quantities sold up to it (orders that count: not cancelled, not
    returned). A Period means its LAST day (H.up_to("2025-06-01") -> stock at the end of 01/06), as in debt_at."""
    end = _balance_day(day) + DAY
    product_key = product_key_of(product_key, L, N, K)
    if K is not None and "product_key" in K and (K["product_key"] == product_key).any():
        rows = K[K["product_key"] == product_key]
        if "ts" in K:  # a ledger: the balance after the last movement up to the end of the day
            rows = rows[rows["ts"] < end]
            return float(rows["qty_base"].iloc[-1]) if len(rows) else 0.0
        rep = float(rows["qty_base"].iloc[0])
        return rep - _qty_in(N, product_key, end, True) + _qty_in(L, product_key, end, True)
    return _qty_in(N, product_key, end, False) - _qty_in(L, product_key, end, False)
