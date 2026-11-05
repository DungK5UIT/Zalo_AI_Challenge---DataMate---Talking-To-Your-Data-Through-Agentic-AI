"""Xưởng v2: "sổ oái oăm" — information-preserving distortions applied to a projection folder AFTER the writer.

Each quirk rewrites the data tables (CSV / XLSX; SQLite is left alone) the way real shop exports and hand-kept books
look, without removing anything an answer needs: footer / subtotal rows that are sums of the rows above, a header
repeated by a paginated export, title lines above the header, mixed but unambiguous day-first date formats, money
written as text, English / abbreviated column names (README renamed with them), free-text note rows, blank rows,
product names in other case / spacing, an unnamed index column, unrelated extra files, a README of one or two lines.

    apply(path, ["total_rows", "money_text"], rng) -> {"quirks": [...], "notes": [...]}

Deterministic in rng. The loader audit (pilot.ProjectionChecker) decides whether the frozen solution still reads the
book; a quirk that breaks it is a solution bug (code channel), never a reason to change the oracle.
"""
import csv
import random
import re
import unicodedata
from pathlib import Path

QUIRKS = ["total_rows", "subtotal_rows", "repeated_header", "title_rows", "date_mix", "money_text", "header_rename",
          "note_rows", "blank_rows", "name_case", "index_col", "extra_files", "readme_thin"]


def _u(s):
    s = unicodedata.normalize("NFD", str(s).replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def _is_money(h):
    u = _u(h)
    if re.search(r"\b(ma|stt|so luong|sl|he so|gio|ngay|thoi gian|ty le|%|phuong thuc|hinh thuc|pttt|httt|trang thai)\b", u):
        return False
    return bool(re.search(r"tien|gia|thanh toan|amount|total|price|phi|tong", u))


def _is_date(h):
    u = _u(h)
    return bool(re.search(r"ngay|thoi gian|date|time", u)) and not re.search(r"\bgio\b|so ngay|hsd|han", u)


def _is_name(h):
    u = _u(h)
    return bool(re.search(r"ten hang|^hang$|mat hang|san pham|^mon|item|product|ten sp", u))


def _num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    if isinstance(v, str) and re.fullmatch(r"-?\d+", v.strip()):  # "52.000" is fifty-two thousand (VN), never 52.0
        return int(v)
    return None


# ------------------------------------------------------------------ table model: header index + rows (lists)

def _header_index(rows):
    for i, r in enumerate(rows[:6]):
        if sum(1 for c in r if c not in (None, "")) >= 3:
            return i
    return 0


def _money_text(v, rng):
    v = int(v)
    opts = [f"{v:,}".replace(",", ".") + "đ", f"{v:,}".replace(",", ".") + " VND", f"{v:,}".replace(",", ".")]
    if v and v % 1000 == 0:
        opts.append(f"{v // 1000}k")
    if v >= 1_000_000 and v % 10_000 == 0:
        opts.append((f"{v / 1e6:.3f}".rstrip("0").rstrip(".")).replace(".", ",") + "tr")
    return rng.choice(opts)


def _date_text(s, rng):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        d, mo, y = m.groups()
        return rng.choice([f"{y}-{mo}-{d}", f"{int(d)}-{int(mo)}-{y}", f"{d}/{mo}/{y}"])
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(:\d{2})?", s)
    if m:
        y, mo, d, hh, mi, sec = m.groups()
        sec = sec or ""                       # keep the seconds: the order's moment must not change
        return rng.choice([f"{d}/{mo}/{y} {hh}:{mi}{sec}", f"{y}-{mo}-{d}T{hh}:{mi}{sec}", f"{d}-{mo}-{y} {hh}:{mi}{sec}"])
    return s


RENAME = {"tên hàng": ["Item", "Ten SP", "Product name"], "số lượng": ["Qty", "SL", "So luong"], "sl": ["Qty", "Quantity"],
          "thành tiền": ["T.Tiền", "Amount", "Thanh tien"], "đơn giá": ["ĐG", "Unit price", "Don gia"], "giá": ["ĐG", "Price"],
          "trạng thái": ["Status", "TT đơn", "Trang thai"], "tình trạng": ["Status", "Tinh trang"],
          "ngày": ["Date", "Ngay"], "thời gian": ["Datetime", "Thoi gian", "Created at"],
          "mã hóa đơn": ["Invoice", "So HD", "Ma HD"], "mã đơn": ["Order ID", "Ma don"], "khách": ["Customer", "Ten KH"],
          "tên khách hàng": ["Customer", "Ten KH"], "kênh bán": ["Channel", "Kenh"], "nhân viên": ["Staff", "NV ban"],
          "phương thức thanh toán": ["Payment", "PTTT", "HTTT"], "thanh toán": ["Payment", "TT"], "đvt": ["Unit", "DVT"],
          "mã hàng": ["SKU", "Ma SP"], "tổng tiền đơn": ["Order total", "Tong don"]}


def _table_quirks(rows, quirks, rng, renames):
    if not rows:
        return rows
    hi = _header_index(rows)
    head, body, pre = list(rows[hi]), [list(r) for r in rows[hi + 1:]], [list(r) for r in rows[:hi]]
    width = len(head)
    money = [i for i, h in enumerate(head) if h and _is_money(h)]
    dates = [i for i, h in enumerate(head) if h and _is_date(h)]
    names = [i for i, h in enumerate(head) if h and _is_name(h)]
    footer = []
    while body and sum(1 for c in body[-1] if c not in (None, "")) <= 2 and body[-1] and _num(body[-1][0]) is None \
            and not any(_num(c) is not None for c in body[-1][1:2]):
        footer.insert(0, body.pop())          # a writer's own footer stays last
    pad = lambda r: (r + [None] * width)[:width]
    if "name_case" in quirks:
        # the variant depends on the row's content: an exported duplicate row stays an exact duplicate (§8)
        salt = rng.random()
        for r in body:
            pick = random.Random(f"{salt}|{r}")
            for i in names:
                if isinstance(r[i], str) and pick.random() < .15:
                    r[i] = pick.choice([r[i].upper(), r[i].lower(), r[i] + "  ", " " + r[i], re.sub(r" ", "  ", r[i], count=1)])
    if "date_mix" in quirks:
        for r in body:
            for i in dates:
                if isinstance(r[i], str) and rng.random() < .35:
                    r[i] = _date_text(r[i], rng)
    sums = {i: sum(_num(r[i]) or 0 for r in body) for i in money}
    if "subtotal_rows" in quirks and dates:
        di, out, cur, acc = dates[0], [], None, {i: 0 for i in money}
        for r in body:
            key = str(r[di])[:10] if r[di] not in (None, "") else cur
            if cur is not None and key != cur and any(acc.values()):
                sub = [None] * width
                sub[0] = rng.choice([f"Cộng ngày {cur}", f"Cong ngay {cur}", "Cộng", None])
                for i in money:
                    sub[i] = acc[i]
                out.append(sub)
                acc = {i: 0 for i in money}
            cur = key
            for i in money:
                acc[i] += _num(r[i]) or 0
            out.append(r)
        body = out
    if "money_text" in quirks:
        for r in body:
            for i in money:
                v = _num(r[i])
                if v is not None and float(v).is_integer() and rng.random() < .4:
                    r[i] = _money_text(v, rng)
    if "note_rows" in quirks and len(body) > 20:
        for k in sorted(rng.sample(range(5, len(body)), min(4, len(body) // 40 + 1)), reverse=True):
            note = [None] * width
            note[0] = rng.choice(["Ghi chú: chiều mất điện, ghi bù sau", "ghi chu: kiem kho cuoi ngay", "*** hết trang ***",
                                  "(chuyển sang sổ mới)"])
            body.insert(k, note)
    if "blank_rows" in quirks and len(body) > 10:
        for k in sorted(rng.sample(range(1, len(body)), min(5, len(body) // 30 + 1)), reverse=True):
            body.insert(k, [None] * width)
    if "repeated_header" in quirks and len(body) > 60:
        step = rng.choice([40, 50, 100])
        out = []
        for j, r in enumerate(body):
            if j and j % step == 0:
                out.append(list(head))
            out.append(r)
        body = out
    if "total_rows" in quirks and money:
        tot = [None] * width
        tot[0] = rng.choice(["Tổng cộng", "TỔNG CỘNG", "Tong cong", "TONG", "Cộng", None])
        for i in money:
            tot[i] = sums[i]
        body.append(tot)
    if "header_rename" in quirks:
        for i, h in enumerate(head):  # one spelling per column name for the whole book (monthly sheets stay one table)
            key = str(h or "").strip().lower()
            if h in renames:
                if renames[h] and renames[h] not in head:
                    head[i] = renames[h]
            elif key in RENAME:
                new = rng.choice(RENAME[key]) if rng.random() < .8 else None
                renames[h] = new
                if new and new not in head:
                    head[i] = new
    exact_dups = any(body[j] == body[j - 1] and any(c not in (None, "") for c in body[j]) for j in range(1, len(body)))
    if "index_col" in quirks and not exact_dups:  # numbering would turn an export's duplicate rows (§8) into records
        head = [None] + head
        body = [[None if all(c in (None, "") for c in r) else j + 1] + r for j, r in enumerate(body)]
        footer = [[None] + r for r in footer]
        pre = [[None] + r for r in pre]
    if "title_rows" in quirks and not pre:
        pre = [[rng.choice(["BÁO CÁO BÁN HÀNG", "SO BAN HANG", "Danh sách đơn hàng xuất từ phần mềm"])],
               [rng.choice(["Cửa hàng: chi nhánh 1", "Người lập: chủ tiệm", "Ngày xuất: cuối kỳ"])], []]
    return pre + [head] + [pad(r) if len(r) <= width else r for r in body] + footer


def _rewrite_csv(p, quirks, rng, renames):
    with p.open(encoding="utf-8-sig", newline="") as f:
        rows = [list(r) for r in csv.reader(f)]
    rows = [[(c if c != "" else None) for c in r] for r in rows]
    rows = _table_quirks(rows, quirks, rng, renames)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow(["" if c is None else c for c in r])


def _rewrite_xlsx(p, quirks, rng, renames):
    from openpyxl import Workbook, load_workbook
    wb = load_workbook(p)
    out = Workbook()
    out.remove(out.active)
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        rows = _table_quirks(rows, quirks, rng, renames)
        o = out.create_sheet(ws.title)
        for r in rows:
            o.append(list(r))
    if "extra_files" in quirks:
        x = out.create_sheet(rng.choice(["Ghi chu", "Danh ba NCC"]))
        x.append(["Tên", "Số điện thoại", "Ghi chú"])
        x.append(["Cty Thiên An", "0909 123 456", "giao thứ 3"])
        x.append(["Anh Tư chở hàng", "0912 000 111", "gọi trước 1 ngày"])
    out.save(p)


def _readme(path, quirks, renames, rng):
    p = path / "README.md"
    if not p.exists():
        return
    text = p.read_text(encoding="utf-8")
    for old, new in renames.items():
        if new:
            text = text.replace(f"**{old}**", f"**{new}**")
    if "total_rows" in quirks or "subtotal_rows" in quirks:
        pass                                   # real books rarely say so: the reader must notice sum rows itself
    if "readme_thin" in quirks:
        lines = text.splitlines()
        title = lines[0] if lines else "# Dữ liệu"
        intro = next((l for l in lines[1:] if l.strip() and not l.startswith("#")), "")
        keep, conv = [], False
        for l in lines:  # conventions an answer needs: the year of a monthly sheet, the unit conversions
            if re.search(r"năm là năm của sheet|năm lấy theo tên sheet", l):
                keep.append(l)
            if re.search(r"Quy đổi đơn vị", l):
                conv = True
                keep.append(l)
                continue
            if conv:
                if re.match(r"^\s+[-*]", l):
                    keep.append(l)
                else:
                    conv = False
        text = "\n".join([title, "", intro.split(".")[0] + ".", ""] + keep) + "\n"
    p.write_text(text, encoding="utf-8")


def apply(path, quirks, rng):
    """Apply the quirks in place to a projection folder; returns what was done."""
    path = Path(path)
    unknown = set(quirks) - set(QUIRKS)
    if unknown:
        raise KeyError(f"unknown quirks: {sorted(unknown)}")
    renames, touched = {}, []
    for p in sorted(path.iterdir()):
        if p.suffix.lower() == ".csv":
            _rewrite_csv(p, quirks, rng, renames)
            touched.append(p.name)
        elif p.suffix.lower() == ".xlsx":
            _rewrite_xlsx(p, quirks, rng, renames)
            touched.append(p.name)
    if "extra_files" in quirks and not any(p.suffix.lower() == ".xlsx" for p in path.iterdir()):
        with (path / rng.choice(["danh_ba_khach.csv", "ghi_chu_kho.csv"])).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Tên", "Số điện thoại", "Ghi chú"])
            w.writerow(["Chị Hoa", "0909 123 456", "hay mua sỉ"])
            w.writerow(["Anh Tư", "0912 000 111", "gọi trước"])
    _readme(path, quirks, renames, rng)
    return {"quirks": list(quirks), "files": touched, "renames": renames}
