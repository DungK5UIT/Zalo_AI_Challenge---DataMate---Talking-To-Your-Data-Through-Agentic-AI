"""Helpers exposed to LLM-generated code as `H`. Periods follow the default rulebook time rules.

Every period is a half-open pair (start, end): start <= t < end, so datetime columns with hours work.
"""
import unicodedata

import pandas as pd

DAY = pd.Timedelta(days=1)


def day(d):
    """The single day d."""
    d = pd.Timestamp(d).normalize()
    return d, d + DAY


def days(d1, d2):
    """From d1 to d2, both included."""
    return pd.Timestamp(d1).normalize(), pd.Timestamp(d2).normalize() + DAY


def month(y, m):
    """Whole calendar month m/y."""
    s = pd.Timestamp(int(y), int(m), 1)
    return s, s + pd.offsets.MonthBegin(1)


def month_no_year(m, as_of):
    """'tháng M' without a year: this year unless that month starts after today, then last year."""
    as_of = pd.Timestamp(as_of)
    y = as_of.year if pd.Timestamp(as_of.year, int(m), 1) <= as_of else as_of.year - 1
    return month(y, m)


def quarter(y, q):
    s = pd.Timestamp(int(y), 3 * (int(q) - 1) + 1, 1)
    return s, s + pd.offsets.MonthBegin(3)


def year(y):
    return pd.Timestamp(int(y), 1, 1), pd.Timestamp(int(y) + 1, 1, 1)


def today(as_of):
    return day(as_of)


def yesterday(as_of):
    return day(pd.Timestamp(as_of) - DAY)


def this_month(as_of):
    """Day 1 of the as-of month up to and including today."""
    a = pd.Timestamp(as_of).normalize()
    return a.replace(day=1), a + DAY


def prev_month_same_days(as_of):
    """For 'tháng này so với tháng trước': day 1 of last month to the same day number (capped at month end)."""
    a = pd.Timestamp(as_of).normalize()
    s = (a.replace(day=1) - DAY).replace(day=1)
    last = s + pd.offsets.MonthEnd(0)
    e = s.replace(day=min(a.day, last.day))
    return s, e + DAY


def last_month(as_of):
    a = pd.Timestamp(as_of)
    p = a.replace(day=1) - DAY
    return month(p.year, p.month)


def this_week(as_of):
    """Monday of the week containing today, up to and including today."""
    a = pd.Timestamp(as_of).normalize()
    return a - pd.Timedelta(days=a.weekday()), a + DAY


def last_week(as_of):
    """The whole previous Monday..Sunday week."""
    s, _ = this_week(as_of)
    return s - pd.Timedelta(days=7), s


def last_n_days(n, as_of):
    """N consecutive days ending today (today included)."""
    a = pd.Timestamp(as_of).normalize()
    return a - pd.Timedelta(days=int(n) - 1), a + DAY


def next_n_days(n, d):
    """N consecutive days starting on day d (d included): 'N ngày kể từ D'."""
    a = pd.Timestamp(d).normalize()
    return a, a + pd.Timedelta(days=int(n))


def year_to_date(as_of):
    a = pd.Timestamp(as_of).normalize()
    return pd.Timestamp(a.year, 1, 1), a + DAY


def up_to(d):
    """Everything from the start of the data to the end of day d (for balances: debt, stock)."""
    return pd.Timestamp("1900-01-01"), pd.Timestamp(d).normalize() + DAY


def tet(lunar_year, cal):
    """Tết window of lunar year Y: 23 tháng Chạp (lunar Y-1) .. mùng 10 tháng Giêng (lunar Y), from calendar.csv."""
    c = cal
    leap = c["lunar_leap"].astype(str).str.lower().isin(["true", "1"])
    start = c[(c.lunar_year == lunar_year - 1) & (c.lunar_month == 12) & (c.lunar_day == 23) & ~leap]["date"]
    end = c[(c.lunar_year == lunar_year) & (c.lunar_month == 1) & (c.lunar_day == 10) & ~leap]["date"]
    return pd.Timestamp(start.iloc[0]), pd.Timestamp(end.iloc[0]) + DAY


def before(period):
    """The same number of days right before a period (e.g. 'so với trước Tết')."""
    s, e = period
    return s - (e - s), s


def prev_period(period):
    return before(period)


def in_period(series, period):
    """Boolean mask: datetime series inside the half-open period."""
    s, e = period
    return (series >= s) & (series < e)


def norm(s):
    """Lowercase, NFC, collapse spaces: for comparing names/statuses written differently."""
    if s is None or (isinstance(s, float) and s != s):
        return ""
    s = unicodedata.normalize("NFC", str(s)).lower().strip()
    return " ".join(s.split())


def unaccent(s):
    """Remove Vietnamese diacritics (for matching names typed without accents in the question)."""
    s = unicodedata.normalize("NFD", norm(s)).replace("đ", "d")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def pct_change(new, old):
    """Percent change new vs old, rounded to 2 decimals."""
    return round((new - old) / old * 100, 2)


def pct(part, whole):
    return round(part / whole * 100, 2)
