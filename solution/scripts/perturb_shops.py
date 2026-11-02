"""Strange-shop yardstick (T1): rewrite held-out shops the way another shop's export could look, answers unchanged.

    python scripts/perturb_shops.py build --src ../train/train --out ../work/la [--shops biz_104,...] [--kinds ...]
    python scripts/perturb_shops.py check --la ../work/la --src ../train/train --programs ../runs/s14m_ho
           [--per-shop 25] [--workers 3]

build writes <out>/data/<shop>__<kind>/ plus questions.jsonl / answers.jsonl (ids `<id>__<kind>`, same labels),
calendar.csv and rulebook.md, so <out> is a split predict.py reads as is. Kinds (each one alone):
- cols:  column names -> synonyms ("Thành tiền" -> "giá trị dòng", "SoLuong" -> "Qty"), then accents dropped;
         the README is rewritten with the new names (its descriptions stay);
- fmt:   CSV -> XLSX, XLSX -> CSV (a workbook of monthly sheets -> one CSV per month, a workbook of different lists
         -> one CSV per sheet), SQLite -> XLSX (one sheet per table); README file names follow;
- order: columns shuffled in every table, sheets renamed (year/month kept) and reordered;
- money: money cells written as text ("120k", "1tr250", "1.250.500đ", "1,250,000 VND"), line quantities with
         their unit ("3 thùng") where the table has a unit column.
The rewrite only changes how values are written, never what they are: every label stays true.
check runs the right programs of an old run (one valid sample scored +1 per question, --per-shop at most) on the
original and on each rewritten shop through loader + semantic + executor, and reports per kind how many still give
the original answer: a drop is the loader / role layer breaking (C1-C3), not the model.
Evaluation only: never train on work/la; it is train data (do not commit it).
"""
import argparse
import csv
import datetime as dt
import glob
import json
import os
import pickle
import random
import re
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datamate import executor, loader, semantic  # noqa: E402
from datamate.agent import normalise, vote_key  # noqa: E402
from datamate.parse import to_num  # noqa: E402
from datamate.roles import readme_columns  # noqa: E402
from datamate.score import score  # noqa: E402

HOLDOUT = "biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130"
KINDS = ("cols", "fmt", "order", "money")


# ---------------------------------------------------------------- raw read / write (values kept as written)

class Book:
    """One source file as written: kind ('xlsx' | 'csv' | 'sqlite') and [(sheet or table, rows)]."""

    def __init__(self, name, kind, sheets):
        self.name, self.kind, self.sheets = name, kind, sheets


def _cell(v):
    if v is None or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


def read_book(path):
    fn = os.path.basename(path)
    low = fn.lower()
    if low.endswith((".xlsx", ".xlsm", ".xls")):
        xl = pd.ExcelFile(path, engine="calamine")
        sheets = []
        for sh in xl.sheet_names:
            raw = xl.parse(sh, header=None, dtype=object)
            sheets.append((sh, [[_cell(v) for v in r] for r in raw.values.tolist()]))
        return Book(fn, "xlsx", sheets)
    if low.endswith(".csv"):
        for enc in ("utf-8-sig", "cp1258", "latin-1"):
            try:
                with open(path, encoding=enc, newline="") as f:
                    rows = [[v if v != "" else None for v in r] for r in csv.reader(f)]
                return Book(fn, "csv", [(None, rows)])
            except UnicodeDecodeError:
                continue
        raise ValueError(f"cannot decode {path}")
    if low.endswith((".sqlite", ".db", ".sqlite3")):
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            names = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by rowid")]
            sheets = []
            for t in names:
                cur = con.execute(f'select * from "{t}"')
                sheets.append((t, [[d[0] for d in cur.description]] + [list(r) for r in cur.fetchall()]))
            return Book(fn, "sqlite", sheets)
        finally:
            con.close()
    return None


def _text(v):
    """How a CSV export writes a cell."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S") if (v.hour or v.minute or v.second) else v.strftime("%Y-%m-%d")
    if isinstance(v, (dt.date, dt.time)):
        return v.isoformat()
    return str(v)


_PLAIN = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")


def _typed(v):
    """A CSV text cell as a spreadsheet export types it (plain numbers become numbers; '0912…' stays text)."""
    if isinstance(v, str) and _PLAIN.match(v.strip()):
        return float(v) if "." in v else int(v)
    return v


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow([_text(v) for v in r])


def write_xlsx(path, sheets, typed=False):
    from openpyxl import Workbook
    wb = Workbook(write_only=True)
    for sh, rows in sheets:
        ws = wb.create_sheet(title=str(sh)[:31])
        for r in rows:
            ws.append([_typed(v) if typed else v for v in r])
    wb.save(path)


def write_sqlite(path, sheets):
    con = sqlite3.connect(path)
    try:
        for t, rows in sheets:
            cols = ", ".join(f'"{c}"' for c in rows[0])
            con.execute(f'create table "{t}" ({cols})')
            con.executemany(f'insert into "{t}" values ({", ".join("?" * len(rows[0]))})',
                            [list(r) + [None] * (len(rows[0]) - len(r)) for r in rows[1:]])
        con.commit()
    finally:
        con.close()


def write_book(dst_dir, book):
    path = os.path.join(dst_dir, book.name)
    if book.kind == "xlsx":
        write_xlsx(path, book.sheets)
    elif book.kind == "csv":
        write_csv(path, book.sheets[0][1])
    else:
        write_sqlite(path, book.sheets)


def header_index(book, rows):
    return 0 if book.kind == "sqlite" else loader._header_row(rows)


# ---------------------------------------------------------------- kind: cols

def strip_accents(s):
    s = unicodedata.normalize("NFD", s).replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFC", "".join(ch for ch in s if unicodedata.category(ch) != "Mn"))


# phrase -> synonym (accented, lower case); one pass, longest first, so a synonym is never replaced again
_SYN = {
    "thành tiền": "giá trị dòng", "tổng tiền": "tổng giá trị", "tổng bill": "cộng hoá đơn", "t.tiền": "giá trị",
    "số lượng": "lượng", "sl": "lượng", "đơn giá": "giá 1 đv", "giá nhập": "giá mua vào", "giá": "mức giá",
    "ngày": "thời điểm", "giờ": "lúc", "tên sp": "mặt hàng", "tên hàng": "mặt hàng", "tên sản phẩm": "mặt hàng",
    "sản phẩm": "mặt hàng", "hàng hóa": "mặt hàng", "hàng hoá": "mặt hàng", "product": "mặt hàng",
    "mã": "số hiệu", "khách hàng": "người mua", "khách": "người mua", "kh": "người mua",
    "đơn vị tính": "quy cách", "đvt": "quy cách", "đơn vị": "quy cách", "đv": "quy cách",
    "nhà cung cấp": "bên cung ứng", "ncc": "bên cung ứng", "trạng thái": "hiện trạng", "tình trạng": "hiện trạng",
    "xử lý": "hiện trạng", "phương thức tt": "cách trả", "phương thức": "cách trả", "kênh": "nguồn",
    "bán qua": "nguồn", "nhóm hàng": "phân loại", "nhóm": "phân loại", "tồn": "còn", "nợ": "dư nợ",
    "ghi chú": "chú thích", "chiết khấu": "khuyến mại", "giảm giá": "khuyến mại", "hạn": "thời hạn",
    "phiếu": "chứng từ", "hoá đơn": "bill", "hóa đơn": "bill", "hđ": "bill", "nhập": "mua vào",
    "thanh toán": "chi trả", "tiền": "khoản",
}
_SYN_RE = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(_SYN, key=len, reverse=True)) + r")(?!\w)")
# CamelCase / snake_case parts of unaccented export names (POS / sqlite style) -> English export names
_PARTS = [("SoLuong", "Qty"), ("ThanhTien", "LineAmount"), ("TongTien", "Total"), ("DonGia", "UnitPrice"),
          ("KhachHang", "Customer"), ("SanPham", "Item"), ("DonVi", "Uom"), ("NgayGio", "Timestamp"),
          ("TrangThai", "Status"), ("ThanhToan", "Payment"), ("NhaCungCap", "Vendor"), ("Ngay", "Date"),
          ("Ma", "Code"), ("Ten", "Name"), ("Gia", "Price"), ("Tong", "Total"), ("Tien", "Amount"), ("SL", "Qty"),
          ("Nhap", "In"), ("Ton", "Stock")]
_SNAKE = {"ma": "code", "ten": "name", "ngay": "date", "sl": "qty", "gia": "price", "tien": "amount",
          "kh": "cust", "sp": "item", "tong": "total"}


def new_column_name(name):
    s = str(name)
    if re.fullmatch(r"[A-Za-z0-9]+", s) and re.search(r"[a-z][A-Z]|^[A-Z][a-z]+[A-Z]", s):
        parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z]*|[a-z]+|\d+", s)
        out, i = [], 0
        while i < len(parts):
            for k, v in _PARTS:  # longest known run of parts starting here
                kp = re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z]*", k)
                if parts[i:i + len(kp)] == kp:
                    out.append(v)
                    i += len(kp)
                    break
            else:
                out.append(parts[i])
                i += 1
        return "".join(out)
    if re.fullmatch(r"[a-z0-9_]+", s) and "_" in s:
        return "_".join(_SNAKE.get(p, p) for p in s.split("_"))
    low = s.lower()
    low = _SYN_RE.sub(lambda m: _SYN[m.group(1)], low)
    out = strip_accents(low).strip()
    return out[:1].upper() + out[1:]


def column_map(books):
    """{old: new} over every header of a shop, one-to-one (the README names a column the same way everywhere)."""
    olds = []
    for b in books:
        for _, rows in b.sheets:
            if rows:
                h = header_index(b, rows)
                olds += [str(v).strip() for v in rows[h] if v is not None and str(v).strip()]
    olds = list(dict.fromkeys(olds))
    taken, out = set(olds), {}
    for o in olds:
        n = new_column_name(o)
        if n != o:
            base, k = n, 2
            while n in taken:
                n, k = f"{base} {k}", k + 1
            taken.add(n)
        out[o] = n
    return out


def rename_columns(books, readme):
    cmap = column_map(books)
    for b in books:
        for _, rows in b.sheets:
            if rows:
                h = header_index(b, rows)
                rows[h] = [cmap.get(str(v).strip(), v) if v is not None else v for v in rows[h]]
    changed = {o: n for o, n in cmap.items() if o != n}
    for o in sorted(changed, key=len, reverse=True):
        n = changed[o]
        readme = readme.replace(f"**{o}**", f"**{n}**").replace(f".{o}`", f".{n}`")
    return books, readme, {"columns_renamed": len(changed), "examples": dict(list(changed.items())[:6])}


# ---------------------------------------------------------------- kind: fmt

def _year_month(sheet):
    y = re.search(r"(20\d\d)", sheet or "")
    rest = re.sub(r"20\d\d", " ", sheet or "")
    m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", rest)
    return (y.group(1) if y else None), (int(m.group(1)) if m else None)


def change_format(books, readme):
    out, renames, notes = [], {}, []
    for b in books:
        stem, _ = os.path.splitext(b.name)
        if b.kind == "csv":
            nb = Book(stem + ".xlsx", "xlsx", [("Sheet1", b.sheets[0][1])])
            nb.typed = True
            out.append(nb)
            renames[b.name] = [nb.name]
        elif b.kind == "sqlite":
            out.append(Book(stem + ".xlsx", "xlsx", b.sheets))
            renames[b.name] = [stem + ".xlsx"]
        elif len(b.sheets) == 1:
            out.append(Book(stem + ".csv", "csv", [(None, b.sheets[0][1])]))
            renames[b.name] = [stem + ".csv"]
        else:
            hdr = {tuple(rows[loader._header_row(rows)]) if rows else () for _, rows in b.sheets}
            monthly = len(hdr) == 1 and all(_year_month(sh) != (None, None) for sh, _ in b.sheets)
            names = []
            for i, (sh, rows) in enumerate(b.sheets):
                if monthly:
                    y, m = _year_month(sh)
                    n = f"{stem}_{y or ''}_{m:02d}.csv" if m else f"{stem}_{y}_{i + 1:02d}.csv"
                else:
                    n = f"{sh}.csv"
                    renames[f"{b.name}::{sh}"] = [n]
                while n in names or any(n == o.name for o in out):
                    n = n[:-4] + "_.csv"
                names.append(n)
                out.append(Book(n, "csv", [(None, rows)]))
            renames[b.name] = [f"{stem}_<năm>_<tháng>.csv"] if monthly else names
            notes.append(f"{b.name}: {len(b.sheets)} sheets -> {'monthly' if monthly else 'one'} CSV each")
    lines = []
    for line in readme.splitlines():
        m = re.match(r"^- `([^`]+)` \((\w+)\)\s*$", line)
        if m and m.group(1) in renames:
            for n in renames[m.group(1)]:
                lines.append(f"- `{n}` ({n.rsplit('.', 1)[-1]})")
            continue
        m = re.match(r"^(## Cột trong )`([^`]+)`, sheet `([^`]+)`(.*)$", line)
        if m and f"{m.group(2)}::{m.group(3)}" in renames:
            lines.append(f"{m.group(1)}`{renames[m.group(2) + '::' + m.group(3)][0]}`{m.group(4)}")
            continue
        for o, ns in renames.items():
            if "::" not in o and len(ns) == 1:
                line = line.replace(f"`{o}`", f"`{ns[0]}`")
        lines.append(line)
    return out, "\n".join(lines) + ("\n" if readme.endswith("\n") else ""), {"files": renames, "notes": notes}


# ---------------------------------------------------------------- kind: order

def shuffle_order(books, readme, rnd):
    sheet_renames, perms = {}, {}
    for b in books:
        for si, (sh, rows) in enumerate(b.sheets):
            if not rows:
                continue
            h = header_index(b, rows)
            width = max(len(r) for r in rows[h:])
            # one order per header: monthly sheets / split files of one export keep the same column order
            key = (width, tuple(rows[h]))
            if key not in perms:
                perms[key] = list(range(width))
                rnd.shuffle(perms[key])
            perm = perms[key]
            for i in range(h, len(rows)):
                r = list(rows[i]) + [None] * (width - len(rows[i]))
                rows[i] = [r[j] for j in perm]
        if b.kind == "xlsx":
            renamed = []
            for i, (sh, rows) in enumerate(b.sheets):
                y, m = _year_month(sh)
                if y and m:
                    new = f"{y}-{m:02d}"
                elif len(b.sheets) == 1:
                    new = "Data"
                else:
                    new = f"Bảng {i + 1}"
                if new != sh:
                    sheet_renames[f"{b.name}::{sh}"] = new
                renamed.append((new, rows))
            rnd.shuffle(renamed)
            b.sheets = renamed
    for key, new in sheet_renames.items():
        f, _, sh = key.partition("::")
        readme = readme.replace(f"`{f}`, sheet `{sh}`", f"`{f}`, sheet `{new}`")
    return books, readme, {"sheets_renamed": len(sheet_renames)}


# ---------------------------------------------------------------- kind: money

_MONEY_DESC = re.compile(r"\b(tien|gia|doanh thu|thanh toan|tra|no|chi phi|phi|tong|von)\b")
_NOT_MONEY = re.compile(r"so ngay|\bngay\b|ty le|phan tram|%|so luong|he so|diem|so lan|thu tu|ma\b")
_MONEY_NAME = re.compile(r"(tien|gia|tong|thanhtoan|amount|price|total|cost|von|^no$|conno|sotienthu|trigia)")
_QTY_DESC = re.compile(r"^so luong(?!.*(quy doi|co ban|da doi))")
_UNIT_DESC = re.compile(r"^don vi (tinh|nhap|cua dong|ban)\b|^don vi$")


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and v != v) else float(v)
    if isinstance(v, str) and re.fullmatch(r"-?[\d.,]+", v.strip()):  # "2,100": read as the loader reads it
        return to_num(v)
    return None


def money_text(v, k):
    """One of four ways shops write an amount; parse.to_num reads each back to exactly v."""
    n = int(v)
    a, sign = abs(n), "-" if n < 0 else ""
    if n >= 1_000_000 and n % 1000 == 0 and k % 4 in (0, 1):  # "-1tr250" would read as -1e6 + 250k: positives only
        tail = f"{(n % 1_000_000) // 1000:03d}"
        return f"{n // 1_000_000}tr" + (tail.rstrip("0") if k % 4 == 1 else tail).replace("000", "")  # "1tr2", "1tr250"
    if a % 1000 == 0 and a < 1_000_000 and k % 4 in (0, 1, 2) and a:
        return f"{sign}{a // 1000}k"
    if k % 2:
        return f"{sign}{a:,} VND"
    return f"{sign}{a:,}".replace(",", ".") + "đ"


def _money_cols(header, desc, values_of):
    out = []
    for j, c in enumerate(header):
        if c is None:
            continue
        d = strip_accents(desc.get(str(c).strip(), "")).lower() if desc else ""
        key = re.sub(r"[^a-z]", "", strip_accents(str(c)).lower())
        named = (_MONEY_DESC.search(d) and not _NOT_MONEY.search(d)) if d else bool(_MONEY_NAME.search(key))
        if not named:
            continue
        nums = [x for x in (_num(v) for v in values_of(j)) if x is not None]
        if len(nums) < 5:
            continue
        whole = [x for x in nums if x.is_integer() and (x == 0 or abs(x) >= 1000)]
        big = sorted(abs(x) for x in nums)[len(nums) // 2] >= 1000
        if len(whole) >= 0.95 * len(nums) and big:
            out.append(j)
    return out


def rewrite_money(books, readme):
    described = readme_columns(readme)
    n_cols = n_cells = n_qty = 0
    for b in books:
        for sh, rows in b.sheets:
            if not rows:
                continue
            key = b.name if b.kind == "csv" or len(b.sheets) == 1 else f"{b.name}::{sh}"
            desc = described.get(key) or described.get(b.name) or {}
            h = header_index(b, rows)
            header = rows[h]
            body = range(h + 1, len(rows))
            cols = _money_cols(header, desc, lambda j: (rows[i][j] if j < len(rows[i]) else None for i in body))
            n_cols += len(cols)
            for i in body:
                for j in cols:
                    if j < len(rows[i]):
                        x = _num(rows[i][j])
                        if x is not None and x.is_integer():
                            rows[i][j] = money_text(x, i * 7 + j)
                            n_cells += 1
            dn = {j: strip_accents(desc.get(str(c).strip(), "")).lower() for j, c in enumerate(header) if c}
            qty = [j for j, d in dn.items() if _QTY_DESC.search(d)]
            unit = [j for j, d in dn.items() if _UNIT_DESC.search(d)]
            if len(qty) == 1 and len(unit) == 1:
                q, u = qty[0], unit[0]
                for i in body:
                    r = rows[i]
                    if max(q, u) < len(r) and isinstance(r[u], str) and re.match(r"^[^\W\d_]", r[u].strip()):
                        x = _num(r[q])
                        if x is not None:
                            r[q] = f"{int(x) if x.is_integer() else x} {r[u].strip()}"
                            n_qty += 1
    return books, readme, {"money_columns": n_cols, "money_cells": n_cells, "qty_cells": n_qty}


# ---------------------------------------------------------------- build

def build_shop(src_dir, dst_dir, kind, seed):
    with open(os.path.join(src_dir, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    books = []
    for fn in sorted(os.listdir(src_dir)):
        if fn == "README.md":
            continue
        b = read_book(os.path.join(src_dir, fn))
        if b is not None:
            b.name = loader._fix_filename(fn)
            books.append(b)
    if kind == "cols":
        books, readme, info = rename_columns(books, readme)
    elif kind == "fmt":
        books, readme, info = change_format(books, readme)
    elif kind == "order":
        books, readme, info = shuffle_order(books, readme, random.Random(seed))
    else:
        books, readme, info = rewrite_money(books, readme)
    os.makedirs(dst_dir, exist_ok=True)
    for b in books:
        if b.kind == "xlsx" and getattr(b, "typed", False):
            write_xlsx(os.path.join(dst_dir, b.name), b.sheets, typed=True)
        else:
            write_book(dst_dir, b)
    with open(os.path.join(dst_dir, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(readme)
    return info


def build(args):
    shops, kinds = args.shops.split(","), args.kinds.split(",")
    os.makedirs(os.path.join(args.out, "data"), exist_ok=True)
    for f in ("calendar.csv", "rulebook.md"):
        shutil.copy(os.path.join(args.src, f), args.out)
    with open(os.path.join(args.src, "questions.jsonl"), encoding="utf-8") as f:
        qs = [q for q in map(json.loads, filter(str.strip, f)) if q["business_id"] in shops]
    with open(os.path.join(args.src, "answers.jsonl"), encoding="utf-8") as f:
        ans = {a["id"]: a for a in map(json.loads, filter(str.strip, f))}
    rp = os.path.join(args.out, "perturb_report.json")
    report = {}
    if os.path.exists(rp):
        with open(rp, encoding="utf-8") as f:
            report = json.load(f)
    for s_i, shop in enumerate(shops):
        for k_i, kind in enumerate(kinds):
            name = f"{shop}__{kind}"
            dst = os.path.join(args.out, "data", name)
            if os.path.exists(dst):
                shutil.rmtree(dst)
            report[name] = build_shop(os.path.join(args.src, "data", shop), dst, kind, seed=1000 * s_i + k_i)
            print(name, json.dumps(report[name], ensure_ascii=False)[:300], flush=True)
    built = {d.split("__")[1] for d in os.listdir(os.path.join(args.out, "data")) if "__" in d}
    all_kinds = [k for k in KINDS if k in built]  # a re-build of one kind keeps the questions of the others
    with open(os.path.join(args.out, "questions.jsonl"), "w", encoding="utf-8", newline="\n") as fq, \
            open(os.path.join(args.out, "answers.jsonl"), "w", encoding="utf-8", newline="\n") as fa:
        for kind in all_kinds:
            for q in qs:
                fq.write(json.dumps(dict(q, id=f"{q['id']}__{kind}", business_id=f"{q['business_id']}__{kind}"),
                                    ensure_ascii=False) + "\n")
                if q["id"] in ans:
                    fa.write(json.dumps(dict(ans[q["id"]], id=f"{q['id']}__{kind}"), ensure_ascii=False) + "\n")
    with open(os.path.join(args.out, "perturb_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"{len(qs)} questions x {len(kinds)} kinds -> {args.out}")


# ---------------------------------------------------------------- check

def right_programs(run_dir, ref, per_shop, seed):
    """{shop: [(id, code, as_of)]}: the first valid sample of each question that scored +1 (at most per_shop)."""
    sys.path.insert(0, os.path.dirname(__file__))
    from ir_check_eval import valid_samples
    out = defaultdict(list)
    for f in sorted(glob.glob(os.path.join(run_dir, "logs", "q_*.json"))):
        with open(f, encoding="utf-8") as fh:
            log = json.load(fh)
        if log["id"] not in ref:
            continue
        for _, rec, code in valid_samples(log):
            if score(rec, ref[log["id"]]) == 1 and code:
                out[log["business_id"]].append((log["id"], code))
                break
    rnd = random.Random(seed)
    return {b: rnd.sample(v, min(per_shop, len(v))) for b, v in out.items()}


def prepare(biz_dir, td, tag):
    pkl, sem = os.path.join(td, tag + ".pkl"), os.path.join(td, tag + ".sem.pkl")
    tables = loader.load_business(biz_dir)
    with open(pkl, "wb") as f:
        pickle.dump(tables, f)
    with open(os.path.join(biz_dir, "README.md"), encoding="utf-8") as f:
        S = semantic.build(tables, f.read())
    with open(sem, "wb") as f:
        pickle.dump(S, f)
    return pkl, sem, sorted(k for k, v in S.items() if v is not None) if isinstance(S, dict) else []


def check(args):
    with open(os.path.join(args.src, "answers.jsonl"), encoding="utf-8") as f:
        ref = {a["id"]: a for a in map(json.loads, filter(str.strip, f))}
    with open(os.path.join(args.src, "questions.jsonl"), encoding="utf-8") as f:
        qs = {q["id"]: q for q in map(json.loads, filter(str.strip, f))}
    progs = right_programs(args.programs, ref, args.per_shop, args.seed)
    kinds = sorted({d.split("__")[1] for d in os.listdir(os.path.join(args.la, "data")) if "__" in d})
    cal = os.path.join(args.src, "calendar.csv")
    rows, details = defaultdict(lambda: defaultdict(int)), []
    with tempfile.TemporaryDirectory() as td, ThreadPoolExecutor(args.workers) as pool:
        for shop in sorted(progs):
            items = progs[shop]
            dirs = {"orig": os.path.join(args.src, "data", shop)}
            dirs.update({k: os.path.join(args.la, "data", f"{shop}__{k}") for k in kinds
                         if os.path.isdir(os.path.join(args.la, "data", f"{shop}__{k}"))})
            prepared = {}
            for k, d in dirs.items():
                try:
                    prepared[k] = prepare(d, td, f"{shop}__{k}")
                except Exception as e:  # a loader crash on a rewritten shop is a finding, not a script error
                    prepared[k] = None
                    print(f"{shop} {k}: load failed {type(e).__name__}: {e}", flush=True)

            def run_one(item, k):
                qid, code = item
                if prepared.get(k) is None:
                    return None, "load failed"
                pkl, sem, _ = prepared[k]
                ans, _, err = executor.run(code, pkl, cal, qs[qid]["as_of_date"], semantic_path=sem,
                                           question=qs[qid]["question"])
                return (normalise(ans) if not err else None), err

            jobs = {(qid, k): pool.submit(run_one, (qid, code), k) for qid, code in items for k in dirs}
            for qid, code in items:
                o_rec, o_err = jobs[(qid, "orig")].result()
                for k in dirs:
                    if k == "orig":
                        rows[k]["programs"] += 1
                        rows[k]["right"] += o_rec is not None and score(o_rec, ref[qid]) == 1
                        continue
                    rec, err = jobs[(qid, k)].result()
                    same = rec is not None and o_rec is not None and vote_key(rec) == vote_key(o_rec)
                    raw = 'T["' in code or "T['" in code
                    r = rows[k]
                    r["programs"] += 1
                    r["same"] += same
                    r["right"] += rec is not None and score(rec, ref[qid]) == 1
                    r["error"] += rec is None
                    r["raw_T"] += raw
                    r["raw_T_changed"] += raw and not same
                    if not same:
                        details.append({"shop": shop, "kind": k, "id": qid, "question": qs[qid]["question"],
                                        "orig": o_rec, "new": rec, "error": (err or "")[-400:], "raw_T": raw})
            print(f"{shop}: {len(items)} programs; " + ", ".join(
                f"{k} {sum(1 for d in details if d['shop'] == shop and d['kind'] == k)} changed" for k in kinds),
                flush=True)
    print(f"\n{'kind':<7}{'programs':>9}{'right':>7}{'same':>7}{'changed':>8}{'error':>7}{'uses T[]':>9}"
          f"{'T[] chg':>8}")
    for k in ["orig"] + kinds:
        r = rows[k]
        n = r["programs"] or 1
        if k == "orig":
            print(f"{k:<7}{r['programs']:>9}{r['right'] / n:>7.3f}")
            continue
        print(f"{k:<7}{r['programs']:>9}{r['right'] / n:>7.3f}{r['same'] / n:>7.3f}{n - r['same']:>8}"
              f"{r['error']:>7}{r['raw_T']:>9}{r['raw_T_changed']:>8}")
    if args.details:
        with open(args.details, "w", encoding="utf-8") as f:
            json.dump(details, f, ensure_ascii=False, indent=1, default=str)
        print(f"details -> {args.details}")


def _finals(run_dir):
    """{id: final record or None (abstain)} of a run (logs/<id>.json; submission.jsonl when logs are missing)."""
    out = {}
    for f in glob.glob(os.path.join(run_dir, "logs", "q_*.json")):
        with open(f, encoding="utf-8") as fh:
            lg = json.load(fh)
        fin = lg.get("final") or {"type": "abstain"}
        out[lg["id"]] = None if fin.get("type") == "abstain" else fin
    if not out and os.path.exists(os.path.join(run_dir, "submission.jsonl")):
        with open(os.path.join(run_dir, "submission.jsonl"), encoding="utf-8") as f:
            for r in map(json.loads, filter(str.strip, f)):
                out[r["id"]] = None if r.get("type") == "abstain" else r
    return out


def report(args):
    """Per kind: PA on the rewritten shops vs the same questions on the original shops (paired, SE over shops)."""
    sys.path.insert(0, os.path.dirname(__file__))
    from ir_revote import bootstrap_se
    from private_check import by_industry
    with open(os.path.join(args.src, "answers.jsonl"), encoding="utf-8") as f:
        ref = {a["id"]: a for a in map(json.loads, filter(str.strip, f))}
    with open(os.path.join(args.src, "questions.jsonl"), encoding="utf-8") as f:
        biz = {q["id"]: q["business_id"] for q in map(json.loads, filter(str.strip, f))}
    la, orig = _finals(args.la_run), _finals(args.orig_run)
    kinds = [k for k in KINDS if any(i.endswith("__" + k) for i in la)]
    print(f"strange run {args.la_run} ({len(la)} answers) vs original {args.orig_run} ({len(orig)})")
    print(f"{'kind':<7}{'n':>6}{'PA orig':>9}{'PA new':>8}{'delta':>9}{'± SE':>8}{'new>':>6}{'orig>':>6}{'R->W':>6}"
          f"{'abst':>6}  by industry (delta)")
    for k in kinds:
        ids = sorted(i[: -len(k) - 2] for i in la if i.endswith("__" + k) and i[: -len(k) - 2] in orig)
        ids = [i for i in ids if i in ref]
        if not ids:
            continue
        s0 = {i: score(orig[i], ref[i]) for i in ids}
        s1 = {i: score(la[f"{i}__{k}"], ref[i]) for i in ids}
        by_shop = defaultdict(list)
        for i in ids:
            by_shop[biz[i]].append(s1[i] - s0[i])
        n = len(ids)
        d = sum(s1[i] - s0[i] for i in ids) / n
        rw = sum(s0[i] == 1 and s1[i] < 1 for i in ids)
        ind = by_industry(ids, biz, args.groups)
        ind_txt = " · ".join(f"{g} {sum(s1[i] - s0[i] for i in q) / len(q):+.3f}" for g, q in ind.items())
        print(f"{k:<7}{n:>6}{sum(s0.values()) / n:>9.4f}{sum(s1.values()) / n:>8.4f}{d:>+9.4f}{bootstrap_se(by_shop):>8.4f}"
              f"{sum(s1[i] > s0[i] for i in ids):>6}{sum(s1[i] < s0[i] for i in ids):>6}{rw:>6}"
              f"{sum(la[f'{i}__{k}'] is None for i in ids):>6}  {ind_txt}")
        if args.per_shop:
            for b in sorted(by_shop):
                v = by_shop[b]
                print(f"    {b}: {sum(v) / len(v):+.3f} ({len(v)} q, {sum(x < 0 for x in v)} worse)")


def main(argv=None):
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--src", default=os.path.join(root, "train", "train"))
    b.add_argument("--out", default=os.path.join(root, "work", "la"))
    b.add_argument("--shops", default=HOLDOUT)
    b.add_argument("--kinds", default=",".join(KINDS))
    c = sub.add_parser("check")
    c.add_argument("--la", default=os.path.join(root, "work", "la"))
    c.add_argument("--src", default=os.path.join(root, "train", "train"))
    c.add_argument("--programs", default=os.path.join(root, "runs", "s14m_ho"))
    c.add_argument("--per-shop", type=int, default=25)
    c.add_argument("--seed", type=int, default=0)
    c.add_argument("--workers", type=int, default=3)
    c.add_argument("--details")
    r = sub.add_parser("report")
    r.add_argument("la_run", help="run on the rewritten shops (predict.py --split work/la)")
    r.add_argument("orig_run", help="run on the original shops with the same code and model")
    r.add_argument("--src", default=os.path.join(root, "train", "train"))
    r.add_argument("--groups", default=os.path.join(root, "work", "shop_groups.json"))
    r.add_argument("--per-shop", action="store_true")
    args = ap.parse_args(argv)
    {"build": build, "check": check, "report": report}[args.cmd](args)


if __name__ == "__main__":
    main()
