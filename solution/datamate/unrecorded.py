"""Questions about something the shop's files do not record (rulebook §7: "shop không ghi loại thông tin câu hỏi
cần thì không trả lời được"): customer gender or street, or a personal quality nobody writes down ("khách khó
tính nhất", "nhân viên thân thiện nhất"). Every such train question is unanswerable; the model instead computes
something from other columns. Decided from the question text and the shop's columns, before the LLM.
"""
import re

import pandas as pd

from .helpers import unaccent

# question pattern, column-name pattern that would record it (None: no column can), what is missing
_KINDS = [
    (re.compile(r"\bkhach (hang )?(nu|nam)\b|gioi tinh|\b(khach|nguoi) (dan ong|phu nu|dan ba)\b"),
     re.compile(r"gioitinh|gender|^phai$|^nu$"), "customer gender"),
    (re.compile(r"\b(o|tai|nha o|khach) duong [a-z]|\bdia chi\b|"
                r"\bkhach (hang )?(o|song o|nha o) (?!lai\b)[a-z]"),
     re.compile(r"diachi|addr|address|^duong$"), "customer address"),
    # gross profit needs the cost written on the sales lines; the rulebook forbids rebuilding it from purchases
    (re.compile(r"\blaix? gop|loi nhuan gop|\blai rong|\bloi nhat|(lai|loi) (cao|nhieu) nhat|cho loi|lai that"),
     re.compile(r"giavon|^cost|costprice"), "the cost of goods sold"),
    (re.compile(r"\bchat luong (tot |cao |kem |te )?nhat\b|\b(tot|kem) nhat ve chat luong|\bngon nhat\b"),
     re.compile(r"chatluong|danhgia|rating|review|sao$"), "product quality"),
    # "kho tinh theo gia von" is stock valued at cost, not "khó tính"
    (re.compile(r"trung thuc|kho tinh nhat|(khach|nguoi|ai) (hay |rat )?kho tinh|than thien|le phep|chu dao|"
                r"nhiet tinh|vui ve|de thuong|tot bung|lich su|tu te|de chiu|kho chiu|hai long nhat|"
                r"lanh nghe|tay nghe|tan tam|quy men|hay khen|duoc khen"),
     None, "a personal quality"),
    # advice from outside knowledge (dose, pregnancy), never in a shop's files
    (re.compile(r"\bnen uong\b|\blieu (dung|luong)\b|\bmoi lan (uong )?(may|bao nhieu) (vien|goi|ml|thia|giot|ong)\b|\bba bau\b|"
                r"\b(phu nu )?mang thai\b|\bcho con bu\b"),
     None, "advice that is not shop data"),
]


def _key(c):
    return re.sub(r"[^a-z0-9]", "", unaccent(str(c)).lower())


def recorded(tables, min_filled=0.05):
    """Column-name keys of the shop that hold data (an all-blank column records nothing)."""
    out = set()
    for df in tables.values():
        for c in df.columns:
            if str(c).endswith("__raw"):
                continue
            s = df[c]
            filled = s.notna() & (s.astype(str).str.strip() != "")
            if len(s) and filled.mean() >= min_filled:
                out.add(_key(c))
    return out


def missing(question, cols):
    """What the question needs that the shop does not record, or None."""
    u = unaccent(question).lower()
    for q_pat, col_pat, what in _KINDS:
        if q_pat.search(u) and (col_pat is None or not any(col_pat.search(c) for c in cols)):
            return what
    return None


# ---- periods outside the data (rulebook §7: "kỳ nằm hoàn toàn ngoài khoảng ngày có dữ liệu") ----
_PURCHASE = re.compile(r"nhap hang|tien nhap|gia nhap|nhap vao|nhap ve|phieu nhap|nha cung cap|\bncc\b|"
                       r"\b(cat|danh|lay) hang\b")
_CALL = re.compile(r"^H\.(day|days|month|month_no_year|quarter|year|today|yesterday|this_month|last_month|this_week|"
                   r"last_week|last_n_days|year_to_date|prev_month_same_days|up_to)\([^()]*\)$")


def side_absent(sem, name):
    """True only when semantic.build found no `name` table in the shop's files (status "absent"). A table that
    exists but failed to read ("error: ...") or was never tried is not evidence that the shop does not record it."""
    return bool(sem) and (sem.get("status") or {}).get(name) == "absent"


def data_ranges(sem):
    """{standard table: (first day, last day)} from its ts column, for the tables that have rows."""
    out = {}
    for k in ("lines", "orders", "repairs", "purchases"):
        df = sem.get(k) if sem else None
        if df is not None and "ts" in df:
            ts = pd.to_datetime(df["ts"], errors="coerce").dropna()
            if len(ts):
                out[k] = (ts.min().normalize(), ts.max().normalize())
    return out


def out_of_range(question, as_of, ranges):
    """A period of the question that lies wholly outside the days the shop has data for, or None."""
    from . import helpers as H
    from .hints import time_hints
    u = unaccent(question).lower()
    keys = ("purchases",) if _PURCHASE.search(u) else ("lines", "orders", "repairs")
    rng = next((ranges[k] for k in keys if k in ranges), None)
    if rng is None:
        return None
    first, last = rng[0], rng[1] + pd.Timedelta(days=1)
    for phrase, expr in time_hints(question):
        call = expr.split("  (")[0].strip()
        if not _CALL.match(call):
            continue
        try:
            s, e = eval(call, {"H": H, "AS_OF": pd.Timestamp(as_of)})  # our own H expressions only
        except Exception:  # an unusual phrase: no claim
            continue
        if e <= first or s >= last:
            return f"data for '{phrase}' ({s.date()} to {(e - pd.Timedelta(days=1)).date()}): its data runs " \
                   f"from {first.date()} to {rng[1].date()}"
    return None
