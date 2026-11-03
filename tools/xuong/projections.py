"""P2 projections: a clean ledger -> one messy shop folder (data files + a short README in the train style).

Every kind writes `<out_dir>/<shop_id>__<kind>/` and returns what the folder still records, so a caller can mark
IRs that need a dropped field as unanswerable on that projection. Noise follows PROMPT_XUONG_v3 §1.3 and the
rulebook §8 (blank continuation cells, duplicated export rows, status in a note, synonyms / unaccented / English
column names, money written "120k", dates without the year inside a monthly sheet) and never removes information
needed to answer: when the status lives in a note, the README says so; duplicates are exact copies of one order.
Writers: csv (stdlib), openpyxl (xlsx), sqlite3. Deterministic in (book, kind, seed).
"""
import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import random
import sqlite3
import unicodedata

from .ledger import (SaleCreated, LineAdded, PaymentReceived, StockReceived, ExpenseRecorded)
from .periods import day

KINDS = ["excel_monthly_sheets", "csv_pos_lines", "csv_orders_only", "sqlite_multi_table", "handwritten_copy",
         "marketplace_export", "orders_plus_payments_split", "lines_plus_catalog_plus_purchases"]

STATUS = {  # one vocabulary per kind; every word is read by datamate.helpers.order_status / semantic.status_of
    "soft": {"done": "Hoàn thành", "shipping": "Đang giao", "returned": "Trả hàng", "cancelled": "Đã huỷ"},
    "pos": {"done": "Hoàn thành", "shipping": "Đang giao", "returned": "Đã trả hàng", "cancelled": "Đã huỷ"},
    "hand": {"done": "xong", "shipping": "đang giao", "returned": "khách trả lại", "cancelled": "huỷ"},
    "market": {"done": "Đã giao", "shipping": "Đang giao", "returned": "Trả hàng/Hoàn tiền", "cancelled": "Đã huỷ"},
    "en": {"done": "completed", "shipping": "shipping", "returned": "returned", "cancelled": "cancelled"},
}
WALK_IN = "Khách lẻ"


def _unaccent(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _dt(ts):
    return ts.replace("T", " ")


def _d(ts):
    return datetime.fromisoformat(ts).strftime("%d/%m/%Y")


def _t(ts):
    return datetime.fromisoformat(ts).strftime("%H:%M:%S")


def _rows(book):
    """One context per sold line: sale, line, product, order status, base quantity, order paid/debt at the end."""
    products, sales, statuses = {p.id: p for p in book.products}, book.sales(), book.statuses()
    paid = defaultdict(Decimal)
    for e in book.events:
        if isinstance(e, PaymentReceived) and day(e.ts) <= day(book.coverage_end):
            paid[e.sale_id] += Decimal(e.amount)
    lines_of = defaultdict(list)
    for e in book.events:
        if isinstance(e, LineAdded):
            lines_of[e.sale_id].append(e)
    out = []
    for sale in sorted(sales.values(), key=lambda s: (s.ts, s.id)):
        goods = sum((Decimal(l.amount) for l in lines_of[sale.id]), Decimal(0))
        shipping = Decimal(sale.total) - goods
        st = statuses[sale.id]
        for i, line in enumerate(lines_of[sale.id], 1):
            p = products[line.product]
            out.append({"sale": sale, "line": line, "product": p, "status": st, "line_no": i,
                        "qty_base": Decimal(line.qty) * book.factor(line), "unit_price": Decimal(line.amount) / Decimal(line.qty),
                        "goods": goods, "shipping": shipping,
                        "paid": Decimal(0) if st == "cancelled" else min(paid[sale.id], Decimal(sale.total)),
                        "debt": Decimal(0) if st == "cancelled" else max(Decimal(0), Decimal(sale.total) - paid[sale.id])})
    return out


def _num(v):
    """Decimal -> int when whole, else float (csv/xlsx/sqlite friendly)."""
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def _conversion_lines(book):
    """README list in the train style (`- X: 1 thùng = 24 lon`), read by datamate's conversion parser."""
    out = []
    for p in book.products:
        for unit, factor in p.conversions.items():
            out.append(f"  - {p.name}: 1 {unit} = {_num(Decimal(factor))} {p.base_unit}")
    return out


CUSTOMERS_BY_NAME = "customer codes not written: customers are identified by name (§3)"


def _customer_cols(book, meta, id_name, name_name, id_desc="mã khách (trống nếu khách lẻ)", name_desc="tên khách (Khách lẻ nếu không lưu)",
                   with_ids=True, walk_in=WALK_IN):
    """Customer columns as the shop records them: a code column for id shops, a name column always."""
    cols = []
    if "customer" not in book.recorded:
        return cols
    if meta["customer_mode"] == "ids" and with_ids:
        cols.append((id_name, id_desc, lambda r: r["sale"].customer or ""))
    cols.append((name_name, name_desc, lambda r: r["sale"].customer_name or (walk_in() if callable(walk_in) else walk_in)))
    return cols


def _optional_order_cols(book, names):
    """channel / payment / staff columns only when the ledger records them (truthful `recorded`)."""
    cols = []
    if "channel" in book.recorded and "channel" in names:
        cols.append((names["channel"], "kênh bán", lambda r: r["sale"].channel))
    if "payment" in book.recorded and "payment" in names:
        cols.append((names["payment"], "hình thức thanh toán của đơn", lambda r: r["sale"].payment))
    if "staff" in book.recorded and "staff" in names:
        cols.append((names["staff"], "mã nhân viên bán", lambda r: r["sale"].staff))
    return cols


def _readme(path, title, intro, files, conventions, book):
    """Train-style README: ## File, one `## Cột trong` section per file (or per sheet/table), ## Quy ước."""
    lines = [f"# {title}", "", intro, "", "## File"]
    seen = []
    for fname, sheet, cols in files:
        if fname not in seen:
            seen.append(fname)
            lines.append(f"- `{fname}` ({fname.rsplit('.', 1)[-1]})")
    for fname, sheet, cols in files:
        head = f"## Cột trong `{fname}`" + (f", sheet `{sheet}`" if sheet else "")
        lines += ["", head]
        lines += [f"- **{c}**: {desc}" for c, desc, _ in cols]
    lines += ["", "## Quy ước", f"- Dữ liệu có từ {_d(book.coverage_start)} đến hết {_d(book.coverage_end)}."]
    lines += conventions
    conv = _conversion_lines(book)
    if conv:
        lines += ["- **Quy đổi đơn vị**: số lượng ghi theo đơn vị của dòng:"] + conv
    (path / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_csv(path, cols, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _, _ in cols])
        for r in rows:
            w.writerow([_num(g(r)) for _, _, g in cols])


def _catalog_cols(book, with_group=True, with_cost=False, drug=True):
    cols = [("Mã hàng", "mã hàng", lambda p: p.id), ("Tên hàng", "tên", lambda p: p.name)]
    if with_group and "group" in book.recorded:
        cols.append(("Nhóm hàng", "nhóm hàng", lambda p: p.group))
    cols.append(("Đơn vị cơ bản", "đơn vị cơ bản", lambda p: p.base_unit))
    if drug and "active_ingredient" in book.recorded:
        cols.append(("Hoạt chất", "hoạt chất của thuốc (trống: không phải thuốc)", lambda p: p.active_ingredient))
    return cols


def _conversion_table_cols():
    return [("Mã hàng", "mã hàng", lambda r: r[0]), ("Đơn vị lớn", "đơn vị lớn (thùng, hộp, lốc...)", lambda r: r[1]),
            ("Hệ số", "hệ số: số đơn vị cơ bản trong 1 đơn vị lớn", lambda r: r[2])]


def _conversion_rows(book):
    return [(p.id, u, _num(Decimal(f))) for p in book.products for u, f in p.conversions.items()]


def _lost(book, kept):
    return sorted(set(book.recorded) - set(kept))


# ----------------------------------------------------------------------------------------------- kinds

def excel_monthly_sheets(book, meta, path, rng):
    """Hand-kept Excel book: one sheet per month, a title row above the header, dates without the year (§8:
    the year is the sheet's), status words of a shopkeeper. Catalogue with codes and big-unit factors."""
    from openpyxl import Workbook
    rows = _rows(book)
    cols = [("Ngày", "ngày bán (ngày/tháng; năm là năm của sheet)", lambda r: datetime.fromisoformat(r["sale"].ts).strftime("%d/%m"))]
    if meta["records_hour"]:
        cols.append(("Giờ", "giờ đặt đơn", lambda r: _t(r["sale"].ts)))
    cols.append(("Số HĐ", "mã đơn", lambda r: r["sale"].id))
    cols += _customer_cols(book, meta, "Mã KH", "Khách")
    cols += [("Hàng", "tên hàng", lambda r: r["product"].name), ("ĐVT", "đơn vị tính", lambda r: r["line"].unit),
             ("SL", "số lượng", lambda r: int(Decimal(r["line"].qty))), ("Giá", "đơn giá", lambda r: _num(r["unit_price"])),
             ("Tiền", "thành tiền sau giảm", lambda r: int(Decimal(r["line"].amount))),
             ("Tình trạng", "trạng thái đơn", lambda r: STATUS["soft"][r["status"]])]
    cols += _optional_order_cols(book, {"channel": "Kênh", "payment": "Thanh toán", "staff": "NV"})
    wb = Workbook()
    wb.remove(wb.active)
    by_month = defaultdict(list)
    for r in rows:
        by_month[r["sale"].ts[:7]].append(r)
    for ym in sorted(by_month):
        y, m = ym.split("-")
        ws = wb.create_sheet(f"Thang {m} {y}")
        ws.append([f"SỔ BÁN HÀNG THÁNG {m}/{y}"])
        ws.append([c for c, _, _ in cols])
        for r in by_month[ym]:
            ws.append([g(r) for _, _, g in cols])
        ws.append([f"Tổng tháng {m}", None, None])   # footer row, dropped by the loader
    wb.save(path / "SoBanHang.xlsx")
    cat_cols = _catalog_cols(book) + [("Đơn vị lớn", "đơn vị lớn (trống nếu không có)", None),
                                      ("Hệ số", "hệ số: số đơn vị cơ bản trong 1 đơn vị lớn", None)]
    wb2 = Workbook()
    ws = wb2.active
    ws.title = "DanhMuc"
    ws.append([c for c, _, _ in cat_cols])
    for p in book.products:
        base = [g(p) for _, _, g in cat_cols[:-2]]
        for u, f in (p.conversions.items() or [(None, None)]):
            ws.append(base + [u, _num(Decimal(f)) if f else None])
    wb2.save(path / "DanhMuc.xlsx")
    _readme(path, f"Dữ liệu {meta['shop_id']}", "Sổ bán hàng chủ tiệm tự ghi trên Excel, mỗi tháng một sheet (tên sheet ghi tháng và năm), "
            "mỗi dòng một mặt hàng khách mua; thông tin đơn ghi ở mọi dòng của đơn. Danh mục hàng ở file riêng, mỗi đơn vị lớn một dòng.",
            [("SoBanHang.xlsx", None, cols), ("DanhMuc.xlsx", None, cat_cols)],
            ["- **Ngày**: chỉ ghi ngày/tháng; năm lấy theo tên sheet.", "- Dòng **Tổng tháng** cuối sheet là dòng cộng, không phải dòng bán."], book)
    kept = {"sales", "product", "group", "base_unit", "customer", "channel", "payment", "staff", "shift", "active_ingredient"}
    return kept, ["cost / purchases / expenses / payments are not in a hand-kept sales book"]


def csv_pos_lines(book, meta, path, rng):
    """POS software export, one row per line; order-level cells blank on continuation rows and a few exact
    duplicate rows of one order (§8). Codes, base quantities and line cost are written like a real export."""
    rows = _rows(book)
    order_cols = [("Mã hóa đơn", "mã đơn", lambda r: r["sale"].id), ("Thời gian", "thời điểm đặt đơn", lambda r: _dt(r["sale"].ts)),
                  ("Trạng thái", "trạng thái đơn", lambda r: STATUS["pos"][r["status"]])]
    order_cols += _customer_cols(book, meta, "Mã khách hàng", "Tên khách hàng")
    order_cols += _optional_order_cols(book, {"channel": "Kênh bán", "payment": "Phương thức thanh toán", "staff": "Nhân viên"})
    order_cols.append(("Tổng tiền đơn", "số khách phải trả cho cả đơn (đã gồm phí giao)", lambda r: int(Decimal(r["sale"].total))))
    line_cols = [("STT", "số thứ tự dòng trong đơn", lambda r: r["line_no"]), ("Mã hàng", "mã hàng", lambda r: r["product"].id),
                 ("Tên hàng", "tên hàng", lambda r: r["product"].name)]
    if "group" in book.recorded:
        line_cols.append(("Nhóm hàng", "nhóm hàng", lambda r: r["product"].group))
    line_cols += [("ĐVT", "đơn vị tính", lambda r: r["line"].unit), ("Số lượng", "số lượng", lambda r: _num(Decimal(r["line"].qty))),
                  ("SL quy đổi", "số lượng đã đổi ra đơn vị cơ bản", lambda r: _num(r["qty_base"])),
                  ("Đơn giá", "đơn giá", lambda r: _num(r["unit_price"])), ("Thành tiền", "thành tiền sau giảm", lambda r: int(Decimal(r["line"].amount)))]
    if "cost" in book.recorded:
        line_cols.append(("Giá vốn", "giá vốn một đơn vị bán", lambda r: _num(Decimal(r["line"].cost))))
    cols = order_cols + line_cols
    out, seen = [], set()
    for r in rows:
        values = [_num(g(r)) for _, _, g in cols]
        if r["sale"].id in seen:   # §8 blank continuation cells: order-level cells only on the order's first line
            values = ["" if i and i < len(order_cols) else v for i, v in enumerate(values)]
        seen.add(r["sale"].id)
        out.append(values)
        if rng.random() < 0.02:    # §8 export error: the same line of the same order twice, identical in every cell
            out.append(list(values))
    with (path / "ChiTietBanHang.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _, _ in cols])
        w.writerows(out)
    cat_cols = _catalog_cols(book)   # the export's product list: codes, groups and the base unit of each product (§10)
    _write_csv(path / "DanhMucHang.csv", cat_cols, book.products)
    _readme(path, f"Dữ liệu {meta['shop_id']}", "File CSV phần mềm bán hàng xuất ra: mỗi dòng một dòng hàng. Thông tin đơn (trạng thái, khách, "
            "kênh, thanh toán, tổng tiền) chỉ ghi ở dòng đầu của đơn, các dòng sau của cùng đơn để trống. Phần mềm có thể xuất trùng một dòng. "
            "Danh mục hàng xuất kèm.",
            [("ChiTietBanHang.csv", None, cols), ("DanhMucHang.csv", None, cat_cols)],
            ["- Ô trống ở các dòng sau của một đơn giống ô đó ở dòng đầu đơn.", "- Hai dòng giống nhau mọi ô của cùng một đơn là lỗi xuất file, tính một lần."], book)
    kept = {"sales", "product", "group", "base_unit", "customer", "channel", "payment", "staff", "shift", "cost", "active_ingredient"}
    return kept, ["purchases / expenses / payments books are not part of this export"]


def csv_orders_only(book, meta, path, rng):
    """Order list without lines (like a bill register): revenue = goods total of the order (§1); product,
    quantity and cost questions are unanswerable on this projection."""
    rows = _rows(book)
    first = {}
    for r in rows:
        first.setdefault(r["sale"].id, r)
    cols = [("Mã bill", "mã đơn", lambda r: r["sale"].id),
            ("Ngày giao dịch", "thời điểm đặt đơn" if meta["records_hour"] else "ngày bán",
             lambda r: _dt(r["sale"].ts) if meta["records_hour"] else _d(r["sale"].ts)),
            ("Status", "trạng thái đơn", lambda r: STATUS["en"][r["status"]])]
    cols += _customer_cols(book, meta, "Mã KH", "Bên mua")
    cols += _optional_order_cols(book, {"channel": "Nguồn đơn", "payment": "Hình thức TT", "staff": "Người bán"})
    cols += [("Tien hang", "tiền hàng của đơn: cộng thành tiền các mặt hàng, chưa gồm phí giao", lambda r: _num(r["goods"])),
             ("Phí giao", "phí giao hàng của đơn (0 nếu không giao)", lambda r: _num(r["shipping"])),
             ("TongTien", "số khách phải trả cho cả đơn (gồm phí giao)", lambda r: int(Decimal(r["sale"].total)))]
    # no paid / unpaid columns: end-of-data balances have no dates, the loader would read them as payments on the
    # order day and answer dated debt questions the book cannot support (§4, §7)
    _write_csv(path / "danh_sach_hoa_don.csv", cols, list(first.values()))
    _readme(path, f"Dữ liệu {meta['shop_id']}", "Danh sách hoá đơn, một file CSV: mỗi dòng một đơn hàng, không có chi tiết mặt hàng trong đơn.",
            [("danh_sach_hoa_don.csv", None, cols)], ["- **Status**: completed hoàn thành, shipping đang giao, returned trả hàng, cancelled huỷ."], book)
    # "payments" is NOT kept: paid / unpaid are end-of-data balances without dates, so dated debt flows (§4) are not answerable
    kept = {"sales", "customer", "channel", "payment", "staff", "shift"}
    return kept, ["no product lines: product / group / base_unit / cost / qty questions are unanswerable here",
                  "paid/unpaid columns carry no payment dates: debt_added / debt_repaid unanswerable"]


def sqlite_multi_table(book, meta, path, rng):
    """POS database: orders, order lines, products, customers (id shops), unit conversions, payments."""
    rows = _rows(book)
    first = {}
    for r in rows:
        first.setdefault(r["sale"].id, r)
    o_cols = [("MaDonHang", "mã đơn", lambda r: r["sale"].id), ("ThoiGian", "thời điểm đặt đơn", lambda r: _dt(r["sale"].ts)),
              ("TrangThai", "trạng thái đơn", lambda r: STATUS["soft"][r["status"]])]
    if meta["customer_mode"] == "ids":
        o_cols.append(("MaKhachHang", "mã khách (trống nếu khách lẻ)", lambda r: r["sale"].customer or None))
    elif meta["customer_mode"] == "names":
        o_cols.append(("TenKhachHang", "tên khách (trống nếu khách lẻ)", lambda r: r["sale"].customer_name or None))
    o_cols += _optional_order_cols(book, {"channel": "KenhBan", "payment": "HinhThucThanhToan", "staff": "MaNhanVien"})
    o_cols += [("TienHang", "tiền hàng của đơn: cộng thành tiền các dòng", lambda r: _num(r["goods"])),
               ("PhiGiao", "phí giao hàng của đơn", lambda r: _num(r["shipping"])),
               ("TongThanhToan", "số khách phải trả cho cả đơn", lambda r: int(Decimal(r["sale"].total)))]
    l_cols = [("MaDonHang", "mã đơn", lambda r: r["sale"].id), ("STT", "số thứ tự dòng trong đơn", lambda r: r["line_no"]),
              ("MaHang", "mã hàng", lambda r: r["product"].id), ("SoLuong", "số lượng", lambda r: _num(Decimal(r["line"].qty))),
              ("DonViTinh", "đơn vị tính", lambda r: r["line"].unit), ("SLQuyDoi", "số lượng đã đổi ra đơn vị cơ bản", lambda r: _num(r["qty_base"])),
              ("DonGia", "đơn giá", lambda r: _num(r["unit_price"])), ("TriGia", "thành tiền của dòng (đã trừ giảm giá dòng)", lambda r: int(Decimal(r["line"].amount)))]
    if "cost" in book.recorded:
        l_cols.append(("GiaVonLucBan", "giá vốn một đơn vị bán", lambda r: _num(Decimal(r["line"].cost))))
    p_cols = [("MaHang", "mã hàng", lambda p: p.id), ("TenHang", "tên", lambda p: p.name)]
    if "group" in book.recorded:
        p_cols.append(("NhomHang", "nhóm hàng", lambda p: p.group))
    p_cols.append(("DonViCoBan", "đơn vị cơ bản", lambda p: p.base_unit))
    if "active_ingredient" in book.recorded:
        p_cols.append(("HoatChat", "hoạt chất (trống: không phải thuốc)", lambda p: p.active_ingredient))
    tables = [("don_hang", o_cols, list(first.values())), ("chi_tiet_don", l_cols, rows), ("san_pham", p_cols, book.products),
              ("quy_doi", [("MaHang", "mã hàng", lambda r: r[0]), ("DonViLon", "đơn vị lớn", lambda r: r[1]),
                           ("HeSo", "hệ số: số đơn vị cơ bản trong 1 đơn vị lớn", lambda r: r[2])], _conversion_rows(book))]
    if meta["customer_mode"] == "ids":
        c_cols = [("MaKhachHang", "mã khách", lambda c: c[0]), ("TenKhachHang", "tên", lambda c: c[1])]
        if "customer_group" in book.recorded:
            c_cols.append(("NhomKhach", "nhóm khách", lambda c: c[2]))
        tables.append(("khach_hang", c_cols, meta["customers"]))
    if "payments" in book.recorded:
        pays = [e for e in book.events if isinstance(e, PaymentReceived)]
        tables.append(("thanh_toan", [("MaPhieuThu", "mã phiếu thu", lambda e: e.id), ("MaDonHang", "mã đơn", lambda e: e.sale_id),
                                      ("ThoiGianThu", "thời điểm thu", lambda e: _dt(e.ts)), ("SoTienThu", "số tiền trả lần đó", lambda e: int(Decimal(e.amount)))], pays))
    db = path / "pos.sqlite"
    con = sqlite3.connect(db)
    try:
        for name, cols, data in tables:
            con.execute(f'create table "{name}" ({", ".join(chr(34) + c + chr(34) for c, _, _ in cols)})')
            con.executemany(f'insert into "{name}" values ({", ".join("?" * len(cols))})',
                            [[_num(g(d)) for _, _, g in cols] for d in data])
        con.commit()
    finally:
        con.close()
    _readme(path, f"Dữ liệu {meta['shop_id']}", "File máy POS xuất ra, một file SQLite nhiều bảng; mỗi bảng mô tả dưới đây như một sheet. "
            "Mã đơn nối `don_hang` với `chi_tiet_don`; mã hàng nối với `san_pham` và `quy_doi`. Ngày giờ dạng text.",
            [("pos.sqlite", name, cols) for name, cols, _ in tables],
            ["- **Công nợ**: mỗi lần khách trả tiền cho một đơn là một dòng `thanh_toan`; `don_hang.TongThanhToan` là số khách phải trả cho cả đơn."
             if "payments" in book.recorded else "- Tiệm không giữ sổ thu tiền.",
             "- **Quy đổi đơn vị**: số lượng ghi theo đơn vị của dòng, hệ số ở bảng `quy_doi`; đơn vị không có dòng quy đổi là đơn vị cơ bản."], book)
    kept = {"sales", "product", "group", "base_unit", "customer", "customer_group", "channel", "payment", "staff", "shift", "cost", "payments", "active_ingredient"}
    return kept, ["purchase and expense books are not in this POS database"]


def _noisy_name(rng, name):
    """A shopkeeper's spelling: sometimes lowercase, sometimes without accents (one product however written, §8)."""
    r = rng.random()
    if r < 0.15:
        return name.lower()
    if r < 0.25:
        return _unaccent(name)
    if r < 0.30:
        return name.upper()
    return name


def _hand_money(rng, amount):
    """"120k", "1tr2", "1tr250" or a plain number, all read by datamate.parse.to_num."""
    a = int(amount)
    r = rng.random()
    if r < 0.5 or a % 1000:
        return a if rng.random() < 0.7 else f"{a:,}".replace(",", ".")
    if a < 1_000_000:
        return f"{a // 1000}k"
    millions, rest = divmod(a, 1_000_000)
    tail = f"{rest // 1000:03d}".rstrip("0")
    return f"{millions}tr{tail}"


def handwritten_copy(book, meta, path, rng):
    """A notebook typed into a CSV: free-form money, quantities with the unit, names with inconsistent casing or
    accents, status only in the note ("khách trả lại 1 hộp", "huỷ"), a few rows copied twice (§8). Customers by
    name only. A small product list gives the codes and base units."""
    rows = _rows(book)
    cols = [("Ngày", "ngày bán", lambda r: _d(r["sale"].ts))]
    if meta["records_hour"]:
        cols.append(("Giờ", "giờ đặt đơn", lambda r: _t(r["sale"].ts)))
    cols.append(("Số đơn", "mã đơn", lambda r: r["sale"].id))
    cols += _customer_cols(book, meta, "", "Khách", with_ids=False, walk_in=lambda: rng.choice([WALK_IN, WALK_IN, "kl", "khách lẻ"]))
    cols += [("Hàng", "tên hàng", lambda r: _noisy_name(rng, r["product"].name)), ("SL", "số lượng", lambda r: _hand_qty(rng, r)),
             ("ĐV", "đơn vị tính", lambda r: r["line"].unit), ("Tiền", "thành tiền của dòng", lambda r: _hand_money(rng, r["line"].amount))]
    if "payment" in book.recorded:
        cols.append(("Thanh toán", "hình thức thanh toán của đơn", lambda r: r["sale"].payment))
    cols.append(("Ghi chú", "ghi chú; đơn huỷ hay khách trả hàng ghi ở đây (trống: đơn hoàn thành)", lambda r: _hand_note(rng, r)))
    out = []
    for r in rows:
        values = [_num(g(r)) for _, _, g in cols]
        out.append(values)
        if rng.random() < 0.02:
            out.append(list(values))   # §8 copied twice, identical
    with (path / "so_tay.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _, _ in cols])
        w.writerows(out)
    cat_cols = _catalog_cols(book)
    _write_csv(path / "danh_muc.csv", cat_cols, book.products)
    _readme(path, f"Dữ liệu {meta['shop_id']}", "Sổ tay chủ tiệm chép lại thành CSV: mỗi dòng một món khách mua, các dòng cùng **Số đơn** là một đơn. "
            "Tiền ghi kiểu đời thường (120k, 1tr2), tên hàng viết không thống nhất (hoa/thường, có dấu/không dấu). Không có cột trạng thái: đơn huỷ hay "
            "khách trả hàng ghi ở **Ghi chú**. Một dòng có thể bị chép hai lần.",
            [("so_tay.csv", None, cols), ("danh_muc.csv", None, cat_cols)],
            ["- **Ghi chú** ghi `huỷ` là đơn huỷ; ghi `khách trả lại ...` là đơn trả hàng (kể cả trả một phần); ghi `đang giao` là đơn đang giao.",
             "- Khách lẻ ghi `Khách lẻ` hoặc `kl`."], book)
    kept = {"sales", "product", "group", "base_unit", "payment", "shift", "active_ingredient"}
    if "customer" in book.recorded:
        kept.add("customer")
    notes = ["cost / staff / channel / purchases / expenses / payments not in a notebook"]
    if meta["customer_mode"] == "ids":
        # §3: a book without customer codes identifies customers by the name written on the order; the answer for THIS
        # book is name-based (two codes with one name are one customer here). The checker re-keys the ledger by name.
        notes.append(CUSTOMERS_BY_NAME)
    return kept, notes


def _hand_qty(rng, r):
    q = _num(Decimal(r["line"].qty))
    return f"{q} {r['line'].unit}" if rng.random() < 0.2 else q


def _hand_note(rng, r):
    st = r["status"]
    if st == "cancelled":
        return rng.choice(["huỷ", "khách huỷ", "huỷ đơn"])
    if st == "returned":
        return rng.choice([f"khách trả lại 1 {r['line'].unit}", "khách trả lại", "trả hàng"])
    if st == "shipping":
        return "đang giao"
    return rng.choice(["", "", "", "", "khách quen", "lấy thêm túi"])


def marketplace_export(book, meta, path, rng):
    """Order export in the style of an e-commerce seller centre (mixed Vietnamese / English headers, status
    words of the platform), one row per line, order fields repeated. No product groups or cost in this export."""
    rows = _rows(book)
    cols = [("Mã đơn hàng", "mã đơn", lambda r: r["sale"].id), ("Ngày đặt hàng", "thời điểm đặt đơn", lambda r: _dt(r["sale"].ts)),
            ("Trạng Thái Đơn Hàng", "trạng thái đơn", lambda r: STATUS["market"][r["status"]])]
    cols += _customer_cols(book, meta, "Customer ID", "Người Mua", name_desc="tên khách (Khách lẻ nếu không lưu)")
    cols += _optional_order_cols(book, {"channel": "Kênh", "payment": "Phương thức thanh toán", "staff": "Nhân viên xử lý"})
    cols += [("SKU phân loại hàng", "mã hàng", lambda r: r["product"].id), ("Tên sản phẩm", "tên hàng", lambda r: r["product"].name),
             ("Unit", "đơn vị tính", lambda r: r["line"].unit), ("Số lượng", "số lượng", lambda r: _num(Decimal(r["line"].qty))),
             ("Giá gốc", "đơn giá", lambda r: _num(r["unit_price"])),
             ("Tổng giá bán (sản phẩm)", "thành tiền sau giảm của dòng", lambda r: int(Decimal(r["line"].amount))),
             ("Phí vận chuyển", "phí giao hàng của đơn", lambda r: _num(r["shipping"])),
             ("Tổng số tiền người mua thanh toán", "số khách phải trả cho cả đơn (gồm phí giao)", lambda r: int(Decimal(r["sale"].total)))]
    _write_csv(path / "Order.all.csv", cols, rows)
    _readme(path, f"Dữ liệu {meta['shop_id']}", "File đơn hàng xuất từ kênh người bán (sàn), mỗi dòng một sản phẩm trong đơn, thông tin đơn lặp lại ở mọi dòng. "
            "Đơn của mọi kênh bán đều được gom vào file này.",
            [("Order.all.csv", None, cols)],
            ["- **Trạng Thái Đơn Hàng**: `Đã giao` hoàn thành, `Đang giao`, `Đã huỷ`, `Trả hàng/Hoàn tiền` (đơn trả hàng, kể cả trả một phần)."], book)
    kept = {"sales", "product", "customer", "channel", "payment", "staff", "shift"}
    return kept, ["group / cost / purchases / expenses / payments are not in a marketplace export",
                  "no product list: base_unit only implied by the line unit + README conversions (dropped from recorded_fields)"]


def orders_plus_payments_split(book, meta, path, rng):
    """Order headers, order lines and a separate collections file (one row per payment), linked by order code."""
    rows = _rows(book)
    first = {}
    for r in rows:
        first.setdefault(r["sale"].id, r)
    o_cols = [("Mã chứng từ", "mã đơn", lambda r: r["sale"].id),
              ("NgayBan", "thời điểm đặt đơn" if meta["records_hour"] else "ngày bán",
               lambda r: _dt(r["sale"].ts) if meta["records_hour"] else _d(r["sale"].ts)),
              ("Xử lý", "trạng thái đơn", lambda r: STATUS["en"][r["status"]])]
    o_cols += _customer_cols(book, meta, "Số KH", "Khách hàng")
    o_cols += _optional_order_cols(book, {"channel": "Bán qua", "payment": "Phương thức TT", "staff": "NV bán"})
    o_cols.append(("Tổng bill", "số khách phải trả cho cả đơn (gồm phí giao)", lambda r: int(Decimal(r["sale"].total))))
    l_cols = [("Ma don", "mã đơn", lambda r: r["sale"].id), ("Thứ tự", "số thứ tự dòng trong đơn", lambda r: r["line_no"]),
              ("ID SP", "mã hàng", lambda r: r["product"].id), ("Sản phẩm", "tên hàng", lambda r: r["product"].name),
              ("Đơn vị (tính)", "đơn vị tính", lambda r: r["line"].unit), ("SL", "số lượng", lambda r: _num(Decimal(r["line"].qty))),
              ("Giá đơn vị", "đơn giá", lambda r: _num(r["unit_price"])), ("T.Tiền", "thành tiền sau giảm", lambda r: int(Decimal(r["line"].amount)))]
    if "cost" in book.recorded:
        l_cols.append(("Giá vốn", "giá vốn một đơn vị bán", lambda r: _num(Decimal(r["line"].cost))))
    _write_csv(path / "don_hang.csv", o_cols, list(first.values()))
    _write_csv(path / "chi_tiet_don.csv", l_cols, rows)
    files = [("don_hang.csv", None, o_cols), ("chi_tiet_don.csv", None, l_cols)]
    conventions = ["- **Xử lý**: completed hoàn thành, shipping đang giao, returned trả hàng, cancelled huỷ."]
    if "payments" in book.recorded:
        pays = [e for e in book.events if isinstance(e, PaymentReceived)]
        p_cols = [("Mã phiếu thu", "mã phiếu thu", lambda e: e.id), ("Số HĐ", "mã đơn", lambda e: e.sale_id),
                  ("Thời gian thu", "thời điểm thu", lambda e: _dt(e.ts)), ("Tiền", "số tiền", lambda e: int(Decimal(e.amount)))]
        _write_csv(path / "thanh_toan.csv", p_cols, pays)
        files.append(("thanh_toan.csv", None, p_cols))
        conventions.append("- **Công nợ**: mỗi lần khách trả tiền cho một đơn là một dòng `thanh_toan.csv`, **Tiền** là số tiền trả lần đó; **Tổng bill** là số khách phải trả cho cả đơn.")
    _readme(path, f"Dữ liệu {meta['shop_id']}", "Dữ liệu bán hàng của tiệm, vài file CSV nối với nhau qua mã đơn: file đơn, file chi tiết đơn"
            + (" và file thu tiền." if "payments" in book.recorded else "."), files, conventions, book)
    kept = {"sales", "product", "customer", "channel", "payment", "staff", "shift", "cost", "payments"}
    return kept, ["no product list: group / active_ingredient / base_unit not written; purchases / expenses absent"]


def lines_plus_catalog_plus_purchases(book, meta, path, rng):
    """Sales lines by product code only + product list + unit conversions + purchase slips + expense book."""
    rows = _rows(book)
    cols = [("Mã HĐ", "mã đơn", lambda r: r["sale"].id),
            ("Ngày bán", "thời điểm đặt đơn" if meta["records_hour"] else "ngày bán",
             lambda r: _dt(r["sale"].ts) if meta["records_hour"] else _d(r["sale"].ts)),
            ("Trạng thái", "trạng thái đơn", lambda r: STATUS["soft"][r["status"]])]
    cols += _customer_cols(book, meta, "Mã KH", "Tên khách")
    cols += _optional_order_cols(book, {"channel": "Kênh bán", "payment": "Hình thức thanh toán", "staff": "Mã NV"})
    cols += [("Mã hàng", "mã hàng (tên hàng xem `danh_muc.csv`)", lambda r: r["product"].id), ("ĐVT", "đơn vị tính", lambda r: r["line"].unit),
             ("Số lượng", "số lượng", lambda r: _num(Decimal(r["line"].qty))), ("Đơn giá", "đơn giá", lambda r: _num(r["unit_price"])),
             ("Thành tiền", "thành tiền sau giảm", lambda r: int(Decimal(r["line"].amount)))]
    if "cost" in book.recorded:
        cols.append(("Giá vốn", "giá vốn một đơn vị bán", lambda r: _num(Decimal(r["line"].cost))))
    cols.append(("Tổng tiền đơn", "số khách phải trả cho cả đơn", lambda r: int(Decimal(r["sale"].total))))
    _write_csv(path / "ban_hang.csv", cols, rows)
    cat_cols = _catalog_cols(book)
    _write_csv(path / "danh_muc.csv", cat_cols, book.products)
    conv_cols = _conversion_table_cols()
    _write_csv(path / "quy_doi.csv", conv_cols, _conversion_rows(book))
    files = [("ban_hang.csv", None, cols), ("danh_muc.csv", None, cat_cols), ("quy_doi.csv", None, conv_cols)]
    conventions = ["- **Quy đổi**: hệ số ở `quy_doi.csv`; đơn vị không có dòng quy đổi là đơn vị cơ bản."]
    kept = {"sales", "product", "group", "base_unit", "customer", "channel", "payment", "staff", "shift", "cost", "active_ingredient"}
    notes = []
    if "purchases" in book.recorded:
        products = {p.id: p for p in book.products}
        slips = [e for e in book.events if isinstance(e, StockReceived)]
        n_cols = [("Mã phiếu nhập", "mã phiếu nhập", lambda e: e.purchase_id), ("Ngày nhập", "ngày nhập", lambda e: _d(e.ts)),
                  ("Nhà cung cấp", "nhà cung cấp", lambda e: _supplier(e.purchase_id)), ("Mã hàng", "mã hàng", lambda e: e.product),
                  ("SL nhập", "số lượng nhập", lambda e: _num(Decimal(e.qty_base))), ("ĐVT", "đơn vị nhập (đơn vị cơ bản)", lambda e: products[e.product].base_unit),
                  ("Giá nhập", "giá nhập một đơn vị (theo đơn vị nhập của dòng)", lambda e: _num(Decimal(e.amount) / Decimal(e.qty_base))),
                  ("Thành tiền", "tiền nhập của cả dòng", lambda e: int(Decimal(e.amount))),
                  ("Tổng tiền phiếu", "tổng tiền phiếu nhập (lặp lại ở mọi dòng của phiếu)", lambda e: int(Decimal(e.purchase_total))),
                  ("Ghi chú", "ghi chú (`nhập đầu kỳ` ở phiếu đầu; `huỷ` nếu phiếu huỷ)", lambda e: "huỷ" if e.cancelled else ("nhập đầu kỳ" if e.ts[:10] == book.coverage_start else ""))]
        _write_csv(path / "nhap_hang.csv", n_cols, slips)
        files.append(("nhap_hang.csv", None, n_cols))
        conventions.append("- **Nhập hàng**: một phiếu nhiều dòng, **Tổng tiền phiếu** lặp lại ở mọi dòng của phiếu; cộng theo dòng hàng.")
        kept.add("purchases")
    else:
        notes.append("shop keeps no purchase book: nhap_hang.csv omitted")
    if "expenses" in book.recorded:
        exps = [e for e in book.events if isinstance(e, ExpenseRecorded)]
        e_cols = [("Ngày chi", "ngày chi", lambda e: _d(e.ts)), ("Hạng mục", "hạng mục chi (thuê mặt bằng, điện, nước, sửa chữa...)", lambda e: _expense_name(e)),
                  ("Số tiền chi", "số tiền chi ra", lambda e: int(Decimal(e.amount)))]
        _write_csv(path / "chi_phi.csv", e_cols, exps)
        files.append(("chi_phi.csv", None, e_cols))
        conventions.append("- **Chi phí**: mọi khoản trong `chi_phi.csv` là chi phí của tháng có **Ngày chi**, kể cả sửa chữa, thay thiết bị.")
        kept.add("expenses")
    else:
        notes.append("shop keeps no expense book: chi_phi.csv omitted")
    _readme(path, f"Dữ liệu {meta['shop_id']}", "Sổ bán hàng ghi theo mã hàng (một dòng một món), danh mục hàng, bảng quy đổi đơn vị"
            + (", sổ nhập hàng" if "purchases" in kept else "") + (", sổ chi phí" if "expenses" in kept else "") + ".", files, conventions, book)
    return kept, notes or ["payments book absent"]


def _supplier(purchase_id):
    from .shops import SUPPLIERS
    return SUPPLIERS[int(purchase_id[2:]) % len(SUPPLIERS)]


def _expense_name(e):
    from .shops import EXPENSE_KINDS, EXTRA_EXPENSES
    d = int(e.ts[8:10])
    for name, dd, _ in EXPENSE_KINDS:
        if dd == d or (dd == 28 and d >= 28):
            return name
    return EXTRA_EXPENSES[int(e.id[1:]) % len(EXTRA_EXPENSES)]


WRITERS = {k: globals()[k] for k in KINDS}


def project(book, meta, kind, out_dir, seed):
    """Write one projection; return {projection_id, path, kind, recorded_fields, dropped, notes}. Deterministic."""
    if kind not in WRITERS:
        raise KeyError(f"unknown projection kind: {kind}")
    shop_id = f"{meta['slug']}_s{meta['seed']}"
    meta = dict(meta, shop_id=shop_id)
    path = Path(out_dir) / f"{shop_id}__{kind}"
    path.mkdir(parents=True, exist_ok=True)
    for old in path.iterdir():
        if old.is_file():
            old.unlink()
    rng = random.Random(f"{shop_id}|{kind}|{seed}")
    kept, notes = WRITERS[kind](book, meta, path, rng)
    recorded = sorted(set(book.recorded) & kept)
    return {"projection_id": f"{shop_id}__{kind}", "path": str(path), "kind": kind, "recorded_fields": recorded,
            "dropped": _lost(book, kept), "notes": notes, "customers_by_name": CUSTOMERS_BY_NAME in notes}
