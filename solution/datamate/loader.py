"""Load one business package into cleaned DataFrames + a text profile for the LLM.

Cleaning done here (deterministic, so the LLM never has to):
- header row detection (some sheets have a group-title row above the real header);
- monthly sheets with the same header are concatenated, with a `_sheet` column;
- columns whose values are mostly money/quantity strings ("90k", "5tr520", "2 cái") become float;
- columns whose values are mostly dates ("1 thg 7 2025", "1/1" + year of the sheet) become datetime.
Raw text of converted columns is kept in `<col>__raw` so nothing is lost.
"""
import os
import pickle
import re
import sqlite3
import unicodedata

import pandas as pd

from .parse import to_date, to_num

_YEAR_IN_NAME = re.compile(r"(20\d\d)")
_CONVERT_MIN = 0.9  # share of non-null values that must parse before a column is converted


def _nfc(s):
    """NFC text without the spaces around it (" ORD000002" in one file, "ORD000002" in another)."""
    return unicodedata.normalize("NFC", s).strip() if isinstance(s, str) else s


def _fix_filename(fn):
    """Zip extraction on Windows can leave UTF-8 names decoded as cp437 ('Danh s├ích' -> 'Danh sách')."""
    try:
        return _nfc(fn.encode("cp437").decode("utf-8"))
    except (UnicodeEncodeError, UnicodeDecodeError):
        return _nfc(fn)


def _header_row(rows, scan=10):
    best, best_n = 0, -1
    for i, r in enumerate(rows[:scan]):
        n = sum(1 for v in r if isinstance(v, str) and v.strip())
        if n > best_n:
            best, best_n = i, n
    return best


def _frame_from_rows(rows):
    rows = [list(r) for r in rows]
    if not rows:
        return pd.DataFrame()
    h = _header_row(rows)
    header = []
    for j, v in enumerate(rows[h]):
        name = _nfc(str(v).strip()) if v is not None and str(v).strip() else f"col{j}"
        while name in header:
            name += "_"
        header.append(name)
    body = [r + [None] * (len(header) - len(r)) for r in rows[h + 1:]]
    df = pd.DataFrame([r[: len(header)] for r in body], columns=header)
    df = df.dropna(how="all")
    return df.loc[:, [c for c in df.columns if not (c.startswith("col") and df[c].isna().all())]]


_ID_COL = re.compile(r"(^mã|imei|sđt|điện thoại|phone|mã vạch|ean|barcode|biển số|stt$|^id$|_id$|^ma_)", re.I)
_DATE_COL = re.compile(r"(ngày|ngay|thời gian|thoi gian|date|time|hạn|han_)", re.I)


_FOOTER = re.compile(r"^\s*(tổng cộng|tổng tháng|tổng số|tổng|cộng|ghi chú\s*:)", re.I)
# Subtotal rows can sit in any column ("Tổng ngày 01/04" under the customer column): only these exact shapes,
# so a product called "Tổng hợp vitamin" is kept.
_SUBTOTAL = re.compile(r"^\s*(tổng|cộng)\s*(cộng|ngày|tháng|tuần|năm|quý|số|kết|toàn bộ)?\s*([\d/.\-]+\s*)?:?\s*$|"
                       r"^\s*(tổng|cộng)\s+(ngày|tháng|tuần|năm|quý)\b", re.I)


def _drop_footer_rows(df):
    """Hand-kept sheets end days/months with 'Tổng ngày' / 'Tổng tháng' / 'Ghi chú: ...' rows; they are not records."""
    bad = pd.Series(False, index=df.index)
    for i, c in enumerate(df.columns):
        if df[c].dtype != object or re.search(r"ghi chú|note", c, re.I):
            continue
        pat = _FOOTER if i < 3 else _SUBTOTAL
        bad |= df[c].map(lambda v, pat=pat: isinstance(v, str) and bool(pat.match(v)))
    return df[~bad]


def _drop_repeated_headers(df):
    cols = [c for c in df.columns]
    hit = sum((df[c].astype(str).str.strip() == c) for c in cols)
    return df[hit < max(2, len(cols) // 2)].copy()


def _convert(df, default_year):
    df = _drop_footer_rows(_drop_repeated_headers(df))
    for c in list(df.columns):
        s = df[c]
        if pd.api.types.is_numeric_dtype(s) and _DATE_COL.search(c):
            nn = s.dropna()
            if len(nn) and nn.between(20000, 80000).mean() >= _CONVERT_MIN:
                df[c + "__raw"] = s
                df[c] = pd.to_datetime(s.map(lambda v: to_date(v, None, serial=True)))
            continue
        if s.dtype != object:
            continue
        nn = s.dropna()
        nn = nn[nn.astype(str).str.strip() != ""]
        if nn.empty:
            continue
        sample = nn.head(400)
        texty = sample.map(lambda v: not isinstance(v, (int, float)))
        real = sample[texty].map(lambda v: to_date(v, default_year)).notna()
        serials = sample.map(lambda v: to_date(v, None, serial=True) is not None and to_date(v, default_year) is None)
        if real.sum() >= 0.2 * len(sample) or (_DATE_COL.search(c) and (texty.any() or serials.mean() >= _CONVERT_MIN)):
            dates = sample.map(lambda v: to_date(v, default_year, serial=True))
            if dates.notna().mean() >= _CONVERT_MIN:
                df[c + "__raw"] = s
                df[c] = pd.to_datetime(s.map(lambda v: to_date(v, default_year, serial=True)))
                continue
        if _ID_COL.search(c) or sample.map(lambda v: isinstance(v, str) and (
                (bool(re.search(r"[a-zA-Z]{2}\d{3}", v)) and to_num(v) is None)  # "SP001" yes, "12tr460" no
                or (len(v) > 1 and v[:1] == "0" and v.isdigit()))).mean() > 0.3:
            df[c] = s.map(lambda v: _nfc(str(v)) or None if v is not None and not (isinstance(v, float) and v != v)
                          else None)
            continue  # codes, phone numbers, plates: keep as text
        nums = sample.map(to_num)
        if nums.notna().mean() >= _CONVERT_MIN:
            conv = s.map(to_num)
            if any(isinstance(v, str) for v in sample):
                df[c + "__raw"] = s
            df[c] = conv.astype(float)
        else:
            df[c] = s.map(_nfc)
    return df


def _read_excel(path):
    out = {}
    xl = pd.ExcelFile(path, engine="calamine")
    for sh in xl.sheet_names:
        raw = xl.parse(sh, header=None, dtype=object)
        rows = raw.where(raw.notna(), None).values.tolist()
        df = _frame_from_rows(rows)
        m = _YEAR_IN_NAME.search(sh) or _YEAR_IN_NAME.search(os.path.basename(path))
        out[_nfc(sh)] = _convert(df, int(m.group(1)) if m else None)
    return out


def _read_csv(path):
    for enc in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            raw = pd.read_csv(path, header=None, dtype=object, encoding=enc, keep_default_na=False, na_values=[""])
            break
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue
    rows = raw.where(raw.notna(), None).values.tolist()
    m = _YEAR_IN_NAME.search(os.path.basename(path))
    return _convert(_frame_from_rows(rows), int(m.group(1)) if m else None)


def _read_sqlite(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("select name from sqlite_master where type in ('table','view')")]
        return {n: _convert(pd.read_sql_query(f'select * from "{n}"', con), None) for n in names}
    finally:
        con.close()


def load_business(biz_dir):
    """Return {table_name: DataFrame}. Same-header sheets of one workbook are concatenated with `_sheet`."""
    tables = {}
    for fn in sorted(os.listdir(biz_dir)):
        path = os.path.join(biz_dir, fn)
        name = _fix_filename(fn)
        low = fn.lower()
        if low.endswith((".xlsx", ".xlsm", ".xls")):
            sheets = _read_excel(path)
            groups = {}
            for sh, df in sheets.items():
                key = tuple(c for c in df.columns if not c.endswith("__raw"))
                groups.setdefault(key, []).append((sh, df))
            for (key, members) in groups.items():
                if len(members) == 1 and len(sheets) == 1:
                    tables[name] = members[0][1]
                elif len(members) == 1:
                    tables[f"{name}::{members[0][0]}"] = members[0][1]
                else:  # whole workbook is one table split by month: keep the file name the README uses
                    tables[name if len(groups) == 1 else f"{name}::*"] = pd.concat(
                        [df.assign(_sheet=sh) for sh, df in members], ignore_index=True)
        elif low.endswith(".csv"):
            tables[name] = _read_csv(path)
        elif low.endswith((".sqlite", ".db", ".sqlite3")):
            for t, df in _read_sqlite(path).items():
                tables[f"{name}::{t}"] = df
    return _merge_split_files(tables)


def _merge_split_files(tables):
    """Concatenate files split by month/part (same columns, same name once digits are removed), with `_file`."""
    groups = {}
    for name, df in tables.items():
        stem = re.sub(r"[\d_]+", "", name.split("::")[0].rsplit(".", 1)[0])
        cols = tuple(c for c in df.columns if c not in ("_sheet",) and not c.endswith("__raw"))
        groups.setdefault((stem, cols), []).append(name)
    out = {}
    for (stem, _), names in groups.items():
        if len(names) == 1:
            out[names[0]] = tables[names[0]]
        else:
            file, _, sheet = names[0].partition("::")  # keep the sheet: README names it ("…_*.xlsx::BanHang")
            merged = re.sub(r"\d+", "*", file) + (f"::{sheet}" if sheet else "")
            out[merged] = pd.concat([tables[n].assign(_file=n) for n in names], ignore_index=True)
    return out


def _fmt(v):
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d %H:%M") if (v.hour or v.minute) else v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)[:40]


def profile(tables, max_values=4, sample_rows=3):
    """Compact schema description: per table, rows and per column dtype, null share, examples / range."""
    lines = []
    for name, df in tables.items():
        lines.append(f'### T["{name}"]  ({len(df)} rows)')
        for c in df.columns:
            if c.endswith("__raw"):
                continue
            s = df[c]
            nn = s.dropna()
            null = f", {100 * (1 - len(nn) / max(len(s), 1)):.0f}% null" if len(nn) < len(s) else ""
            if pd.api.types.is_datetime64_any_dtype(s):
                desc = f"datetime{null}, {_fmt(nn.min()) if len(nn) else ''} .. {_fmt(nn.max()) if len(nn) else ''}"
            elif pd.api.types.is_numeric_dtype(s):
                desc = f"number{null}, min {_fmt(nn.min()) if len(nn) else ''}, max {_fmt(nn.max()) if len(nn) else ''}"
            else:
                vc = nn.astype(str).value_counts()
                if len(vc) <= 15:
                    desc = f"text{null}, values: " + ", ".join(f"{_fmt(v)!r}×{n}" for v, n in vc.items())
                else:
                    ex = ", ".join(repr(_fmt(v)) for v in vc.index[:max_values])
                    desc = f"text{null}, {len(vc)} distinct, e.g. {ex}"
            raw = " (parsed from text; raw in __raw)" if c + "__raw" in df.columns else ""
            lines.append(f"- {c!r}: {desc}{raw}")
        if sample_rows and len(df):
            # a few real rows show the layout (e.g. order-level cells left blank on an order's later lines)
            cols = [c for c in df.columns if not c.endswith("__raw")]
            lines.append(f"first {min(sample_rows, len(df))} rows: " + " | ".join(cols))
            for row in df[cols].head(sample_rows).itertuples(index=False):
                lines.append("  " + " | ".join("" if pd.isna(v) else str(_fmt(v))[:30] for v in row))
    return "\n".join(lines)


def load_cached(biz_dir, cache_dir):
    """Load + clean once per business; cache as pickle in a writable dir (data dir is read-only)."""
    os.makedirs(cache_dir, exist_ok=True)
    pk = os.path.join(cache_dir, os.path.basename(os.path.normpath(biz_dir)) + ".pkl")
    if os.path.exists(pk):
        with open(pk, "rb") as f:
            return pk, pickle.load(f)
    tables = load_business(biz_dir)
    with open(pk, "wb") as f:
        pickle.dump(tables, f)
    return pk, tables
