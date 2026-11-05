"""Load one business package into cleaned DataFrames + a text profile for the LLM.

Cleaning done here (deterministic, so the LLM never has to):
- header row detection (some sheets have a group-title row above the real header);
- monthly sheets with the same header are concatenated, with a `_sheet` column;
- columns whose values are mostly money/quantity strings ("90k", "5tr520", "2 cái") become float;
- columns whose values are mostly dates ("1 thg 7 2025", "1/1" + year of the sheet) become datetime.
Raw text of converted columns is kept in `<col>__raw` so nothing is lost.
"""
import csv
import os
import pickle
import re
import sqlite3
import unicodedata

import numpy as np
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


_NUMLIKE = re.compile(r"^[\s\d.,:/\-+%đ]*(k|tr|vnd|d)?\s*$", re.I)


def _header_row(rows, scan=10):
    """The row naming the columns: most cells holding words (not numbers or dates — a CSV gives every cell as text,
    and an export's unnamed index column leaves the header one cell short of a record row); earliest on ties."""
    best, best_n = 0, -1
    for i, r in enumerate(rows[:scan]):
        n = sum(1 for v in r if isinstance(v, str) and v.strip() and not _NUMLIKE.match(v.strip()))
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


# matched on the unaccented lower-case header (_fold): "Mã KH" and "Ma KH", "SĐT" and "SDT", "Hạn" and "Han"
_ID_COL = re.compile(r"(^ma( |_|$)|^ma(kh|sp|hd|dh|nv|ncc|vach|hang|don)|imei|sdt|dien thoai|phone|ean|barcode|"
                     r"bien so|stt$|^id$|_id$)")
_DATE_COL = re.compile(r"(ngay|thoi gian|date|time|\bhan\b|han_)")


_FOOTER = re.compile(r"^\s*(tổng cộng|tổng tháng|tổng số|tổng|cộng|ghi chú\s*:)", re.I)
# Subtotal rows can sit in any column ("Tổng ngày 01/04" under the customer column): only these exact shapes,
# so a product called "Tổng hợp vitamin" is kept.
_SUBTOTAL = re.compile(r"^\s*(tổng|cộng)\s*(cộng|ngày|tháng|tuần|năm|quý|số|kết|toàn bộ)?\s*([\d/.\-]+\s*)?:?\s*$|"
                       r"^\s*(tổng|cộng)\s+(ngày|tháng|tuần|năm|quý)\b", re.I)
# The same rows typed without accents ("Tong cong", "cong ngay 01/01", "ghi chu: ..."), matched on the unaccented
# lower-case text. Unaccented "tong" / "cong" is also "Tổng hợp", "Công ty", a customer "Tong Nam Huong" (Tống Nam
# Hương): only whole shapes (keyword words, then a date / number, a ':' or a bracket) count, "cong" alone never
# does, and the row must also be sparse (a total leaves most of the usually filled cells blank; a sale does not).
_U_WORDS = r"(cong|thang|ngay|tuan|nam|quy|so|ket|toan bo|tien|doanh thu|doanh so|ca|don|sl|so luong)"
_U_SHAPE = rf"((\s+{_U_WORDS})*\s*([\d/.\-]+\s*)*(:.*|\(.*\))?|\s*:.*)$"
_U_FOOTER = re.compile(rf"^\s*(tong{_U_SHAPE}|cong(\s+{_U_WORDS})+\s*([\d/.\-]+\s*)*(:.*|\(.*\))?$|cong\s*[\d:].*$|"
                       r"ghi chu\s*:)")
_U_SUBTOTAL = re.compile(rf"^\s*(tong|cong)\s+{_U_WORDS}\s*([\d/.\-]+\s*)*:?\s*$|^\s*tong\s*([\d/.\-]+\s*)?:?\s*$|"
                         r"^\s*(tong|cong)\s+(ngay|thang|tuan|nam|quy)\b")


def _fold(s):
    """NFC, lower case, without diacritics (đ -> d): how a footer typed without accents reads."""
    s = unicodedata.normalize("NFD", unicodedata.normalize("NFC", s).lower()).replace("đ", "d")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _footer_cell(v, first_cols):
    """"accented" / "plain" when the cell is a sheet's total / note label, else None. Accented text keeps the
    accented shapes ("Công ty" is not "Cộng"); text written without any accent is matched on the unaccented ones."""
    if not isinstance(v, str) or v.lstrip()[:1].lower() not in ("t", "c", "g"):  # Tổng / Cộng / Ghi chú, any spelling
        return None
    nfc = unicodedata.normalize("NFC", v)
    u = _fold(nfc)
    if u != nfc.lower():
        return "accented" if (_FOOTER if first_cols else _SUBTOTAL).match(nfc) else None
    return "plain" if (_U_FOOTER if first_cols else _U_SUBTOTAL).match(u) else None


_SUMMABLE = re.compile(r"tien|tong|gia|phi|amount|total|price|thanh toan|doanh|\bsl\b|so luong|qty|quantity")
_MONEY_HEADER = re.compile(r"tien|tong|doanh thu|doanh so|amount|total|gia tri|phai tra|phai thu|thanh toan|revenue")


def _filled(df):
    """(filled cells, columns filled on >= 75% of the rows: total rows themselves leave these blank)."""
    filled = pd.DataFrame({c: df[c].notna() & (df[c].ne("") if df[c].dtype == object else True) for c in df.columns},
                          index=df.index)
    return filled, [c for c in df.columns if filled[c].mean() >= 0.75]


def _sum_rows(df, already, filled, dense):
    """Unlabelled total rows: a row that leaves most of the sheet's usually filled cells blank and whose money cell
    equals the sum of the money cells of the >= 2 record rows above it (since the previous total, or since the top
    of the sheet). `already` = rows found by their label; they end a block and are not summed."""
    out = np.zeros(len(df), dtype=bool)
    money = [c for c in df.columns if _MONEY_HEADER.search(_fold(str(c)))]
    if len(df) < 3 or not money:
        return pd.Series(out, index=df.index)
    lab = np.asarray(already, dtype=bool)
    for c in money:
        others = [d for d in dense if d != c]
        if len(others) < 2:
            continue
        sparse = (filled[others].mean(axis=1) < 0.5).to_numpy() & filled[c].to_numpy()
        if not (sparse & ~lab).any():  # a machine export: every row is a record, nothing to check
            continue
        vals = df[c].map(to_num) if df[c].dtype == object else pd.to_numeric(df[c], errors="coerce")
        if vals.notna().mean() < 0.5:
            continue
        block = grand = 0.0
        n_block = n_grand = 0
        for i, v in enumerate(vals.to_numpy(dtype=float, na_value=np.nan)):
            if lab[i] or out[i]:
                block, n_block = 0.0, 0
                continue
            if v != v:
                continue
            if sparse[i] and v > 0 and ((n_block >= 2 and abs(v - block) <= max(1.0, 1e-9 * abs(block))) or
                                        (n_grand >= 2 and abs(v - grand) <= max(1.0, 1e-9 * abs(grand)))):
                out[i] = True
                block, n_block = 0.0, 0
                continue
            block, n_block, grand, n_grand = block + v, n_block + 1, grand + v, n_grand + 1
    return pd.Series(out, index=df.index)


def _drop_footer_rows(df):
    """Hand-kept sheets end days/months with 'Tổng ngày' / 'Tổng tháng' / 'Ghi chú: ...' rows (or 'Tong cong'
    without accents, or an unlabelled row holding the sum of the rows above); they are not records."""
    accented = pd.Series(False, index=df.index)
    plain = pd.Series(False, index=df.index)
    for i, c in enumerate(df.columns):
        if df[c].dtype != object or re.search(r"ghi chu|note", _fold(str(c))):
            continue
        kind = df[c].map(lambda v, first=i < 3: _footer_cell(v, first))
        accented |= kind.eq("accented")
        plain |= kind.eq("plain")
    filled, dense = _filled(df)
    summable = [c for c in df.columns if _SUMMABLE.search(_fold(str(c)))]
    if plain.any():  # "Cong ngay 06/12" + three money cells fills exactly half of an order list's usual cells;
        # in a 3-column book (date, item, amount) the label + its sum fill 2/3: a label whose only other cells are
        # sums is a total too (a customer "Tong Nam Huong" always comes with a code, a date or goods)
        nonsum = [c for c in df.columns if c not in summable]
        plain &= (filled[dense].mean(axis=1).le(0.5) if dense else False) | filled[nonsum].sum(axis=1).le(1)
    bad = accented | plain
    if len(dense) >= 3 and summable:  # a row holding nothing but money / quantity cells (no code, date, name, status)
        other = [c for c in df.columns if c not in summable]  # is a day's or a page's sum, labelled or not
        bad |= filled[summable].any(axis=1) & ~filled[other].any(axis=1) if other else False
    if len(dense) >= 3:  # a free-text line alone on a row ("*** hết trang ***", "(chuyển sang sổ mới)") is no record
        lone = filled.sum(axis=1).eq(1)
        if lone.any():
            first = filled.to_numpy().argmax(axis=1)
            text = pd.Series([df.iat[i, j] for i, j in enumerate(first)], index=df.index)
            bad |= lone & text.map(lambda v: isinstance(v, str) and bool(re.search(r"[^\w]", v.strip()))
                                   and not re.fullmatch(r"[\w.\-/]+", v.strip()))
    bad |= _sum_rows(df, bad, filled, dense)
    return df[~bad]


def _drop_repeated_headers(df):
    cols = [c for c in df.columns]
    hit = sum((df[c].astype(str).str.strip() == c) for c in cols)
    return df[hit < max(2, len(cols) // 2)].copy()


def _convert(df, default_year):
    df = _drop_footer_rows(_drop_repeated_headers(df))
    for c in list(df.columns):
        s = df[c]
        if pd.api.types.is_numeric_dtype(s) and _DATE_COL.search(_fold(c)):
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
        if real.sum() >= 0.2 * len(sample) or (_DATE_COL.search(_fold(c)) and (texty.any() or serials.mean() >= _CONVERT_MIN)):
            dates = sample.map(lambda v: to_date(v, default_year, serial=True))
            if dates.notna().mean() >= _CONVERT_MIN:
                df[c + "__raw"] = s
                df[c] = pd.to_datetime(s.map(lambda v: to_date(v, default_year, serial=True)))
                continue
        if _ID_COL.search(_fold(c)) or sample.map(lambda v: isinstance(v, str) and (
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


def _csv_rows(path):
    """Rows of a CSV as lists of str / None. Ragged rows are kept (an export's title lines above the header have
    one cell; pandas refuses such a file in every encoding)."""
    for enc in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            raw = pd.read_csv(path, header=None, dtype=object, encoding=enc, keep_default_na=False, na_values=[""])
            return raw.where(raw.notna(), None).values.tolist()
        except UnicodeDecodeError:
            continue
        except pd.errors.ParserError:
            break
    for enc in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            with open(path, encoding=enc, newline="") as f:
                rows = [[c if c != "" else None for c in r] for r in csv.reader(f)]
            width = max((len(r) for r in rows), default=0)
            return [r + [None] * (width - len(r)) for r in rows]
        except UnicodeDecodeError:
            continue
    return []


def _read_csv(path):
    rows = _csv_rows(path)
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
