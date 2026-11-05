"""Parsers for the messy cell formats found in shop files ("5tr520", "90k", "1.500đ", "1 thg 7 2025", "2 cái")."""
import datetime as dt
import math
import re

import pandas as pd

_CURRENCY = re.compile(r"\s*(vnđ|vnd|đồng|dong|₫|đ)$|(?<=\d)\s*d$")  # "50.000 dong", "50000d" typed without accents
_TR = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s*(tr|triệu|trieu|m)\s*(\d*)$")
_METRE = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s+m[23]?$")
_K = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s*(k|nghìn|nghin|ngàn|ngan)$")
_THOUSANDS = re.compile(r"^-?\d{1,3}([.,]\d{3})+$")
_LEAD_NUM = re.compile(r"^(-?\d+(?:[.,]\d+)?)\s+[^\W\d_].*$")  # "2 cái", "1 bao 25kg"; not "51C-750.95"


def _plain_number(s):
    """'1.500' -> 1500, '92,286.0000' -> 92286.0, '1,5' -> 1.5, '18.6' -> 18.6"""
    if _THOUSANDS.match(s):
        return float(re.sub(r"[.,]", "", s))
    if "," in s and "." in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
        return float(s)
    return float(s.replace(",", "."))


def to_num(v):
    """Parse a number/money/quantity cell. Returns float or None."""
    if v is None:
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and math.isnan(v)) else float(v)
    s = str(v).strip().lower().replace(" ", " ")
    if not s:
        return None
    s = _CURRENCY.sub("", s).strip()
    try:
        return _plain_number(s.replace(" ", ""))
    except ValueError:
        pass
    m = _METRE.match(s)
    if m:  # "3 m3", "1 m": a quantity in metres, not "3m" = 3 million
        return _plain_number(m.group(1))
    m = _TR.match(s.replace(" ", ""))
    if m:  # in "3,045tr" / "1.5tr" the separator is a decimal point
        base = float(m.group(1).replace(",", ".")) * 1_000_000
        tail = m.group(3)
        if tail:
            base += int(tail.ljust(3, "0")[:3]) * 1000
        return base
    m = _K.match(s.replace(" ", ""))
    if m:
        return float(m.group(1).replace(",", ".")) * 1000
    m = _LEAD_NUM.match(s)  # "2 cái", "5 viên"
    if m:
        try:
            return _plain_number(m.group(1))
        except ValueError:
            return None
    return None


_VI_MONTH = re.compile(r"^(\d{1,2})\s*(?:thg|tháng|thang|th)\s*(\d{1,2})(?:[\s,/]*(\d{4}))?$")
_DMY = re.compile(r"^(\d{1,2})([/\-.])(\d{1,2})(?:\2(\d{2,4}))?(?:[ tT]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$")
_YMD = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ tT]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?")


_EXCEL_EPOCH = pd.Timestamp("1899-12-30")


def to_date(v, default_year=None, serial=False):
    """Parse a date/datetime cell (day-first). With serial=True, numbers 20000..80000 are Excel day serials."""
    if v is None:
        return None
    if serial and isinstance(v, str) and re.fullmatch(r"\d{5}(\.0+)?", v.strip()):
        v = float(v)
    if serial and isinstance(v, (int, float)) and not isinstance(v, bool) and 20000 <= v <= 80000:
        return _EXCEL_EPOCH + pd.Timedelta(days=float(v))
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v
    if isinstance(v, (dt.datetime, dt.date)):
        return pd.Timestamp(v)
    if isinstance(v, float) and math.isnan(v):
        return None
    s = str(v).strip().lower()
    if not s:
        return None
    try:
        m = _YMD.match(s)
        if m:
            y, mo, d, hh, mi, ss = m.groups()
            return pd.Timestamp(int(y), int(mo), int(d), int(hh or 0), int(mi or 0), int(ss or 0))
        m = _DMY.match(s)
        if m:
            d, sep, mo, y, hh, mi, ss = m.groups()
            if y is None:
                if default_year is None or sep == ".":
                    return None
                y = default_year
            y = int(y)
            if y < 100:
                y += 2000
            return pd.Timestamp(y, int(mo), int(d), int(hh or 0), int(mi or 0), int(ss or 0))
        m = _VI_MONTH.match(s)
        if m:
            d, mo, y = m.groups()
            y = int(y) if y else default_year
            if y is None:
                return None
            return pd.Timestamp(int(y), int(mo), int(d))
    except ValueError:
        return None
    return None
