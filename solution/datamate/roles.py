"""Column roles: what each column of a shop's tables means, read from the README.

Most READMEs describe every column with a fixed vocabulary ("- **Tổng tiền**: thành tiền sau giảm"); that text
decides the role. Columns without a description (POS / software exports) are looked up by their name in a small
lexicon of the usual export names. `assign(T, readme)` returns {table: {column: role}}.
"""
import re

from .helpers import unaccent

# (pattern on the unaccented description, role), most specific first
_BY_DESC = [
    (r"cot trong", "ignore"),
    (r"so thu tu don .*trong so|so hoa don, ghi o moi dong", "order_id"),
    (r"so thu tu dong", "line_no"),
    (r"^dot giao|^lan giao|^luot giao", "delivery_round"),
    (r"^ma don$|^ma don hang$|^ma hoa don$", "order_id"),
    (r"ma phieu nhap", "purchase_id"),
    (r"ma phieu thu", "payment_id"),
    (r"ma nha cung cap|^nha cung cap", "supplier"),
    (r"ma nhan vien", "staff"),
    (r"^ma khach", "customer_id"),
    (r"^ma hang|^ma san pham|^ma sku", "product_code"),
    (r"so luong khach tra lai", "returned_qty"),
    (r"so luong ban lay tu lo", "lot_qty"),
    (r"so luong nhap", "qty"),
    (r"so luong da doi ra don vi co ban", "qty_base"),
    (r"so luong giao", "qty"),
    (r"so luong (khach )?tra( ve| lai)?", "returned_qty"),
    (r"^ma lo$|^so lo$|^ma lo |^lo hang$", "lot"),
    (r"^nhom(?! khach)", "group"),
    (r"^so luong", "qty"),
    (r"^ten hang|^hang ban", "product_name"),
    (r"^don vi co ban", "base_unit"),
    (r"^don vi lon", "big_unit"),
    (r"^he so|^quy doi|quy doi don vi lon|ti le quy doi|^ti le|bang bay nhieu|^1 don vi lon", "factor"),
    (r"^nguyen nhan|^ly do", "reason"),
    (r"^(tien |gia )?thu (may|xe|hang) cu", "trade_in"),
    (r"^imei", "imei"),
    (r"^don vi nhap|^don vi tinh", "unit"),
    (r"gio dat don", "time"),
    (r"thoi diem dat don", "datetime"),
    (r"^ngay (ban|dat|nhap|sua|giao|thu|mua|nhan|chi)|^ngay$|^ngay ban|thoi diem thu|^ngay chi", "date"),
    (r"^tien chi|so tien chi|^chi phi|tien chi ra|khoan chi", "expense"),
    (r"^ngay bat dau ap dung", "date"),
    (r"^trang thai", "status"),
    (r"thanh tien sau giam|thanh tien cua dong", "amount"),
    (r"tien nhap cua ca dong", "amount"),
    (r"tien giam cua ca dong", "line_discount"),
    (r"giam gia cua ca don|tien bot cho ca don", "order_discount"),
    (r"^giam gia$", "discount"),
    (r"tong tien phieu nhap|tong tien cua ca phieu", "purchase_total"),
    (r"tong tien hang|tien hang cua don", "goods_total"),
    (r"tong tien don|phai tra cho ca don|can tra cho ca don", "order_total"),
    (r"tong tien ca phieu", "order_total"),
    (r"da thanh toan|khach da tra|so tien khach tra", "paid"),
    (r"con no", "debt"),
    (r"ngay phai tra|han thanh toan|ngay den han|han tra", "due_date"),
    (r"^ky han|so ngay duoc no|so ngay no", "term_days"),
    (r"phi giao", "shipping"),
    (r"^kenh ban", "channel"),
    (r"hinh thuc thanh toan", "payment_method"),
    (r"^ghi chu", "note"),
    (r"^gia von", "cost"),
    (r"gia ban hien tai", "list_price"),
    (r"^gia ban ap dung", "price"),
    (r"gia truoc lan doi", "old_price"),
    (r"^gia nhap mot don vi", "unit_price"),
    (r"^don gia", "unit_price"),
    (r"^ten khach|khach hang mua", "customer_name"),
    (r"^ten$", "name"),
    (r"^nhom hang", "group"),
    (r"^nhom khach", "customer_group"),
    (r"^so lo", "lot"),
    (r"^han su dung", "expiry"),
    (r"^ton kho", "stock"),
    (r"^so tien", "amount"),
    (r"^so dien thoai", "phone"),
    (r"^dong xe", "vehicle"),
    (r"^cac viec|^viec da lam|^noi dung sua", "jobs"),
    (r"^tho lam|^tho sua|^tho\b", "mechanic"),
    (r"^ho ten tho|^ho ten nhan vien|^ten nhan vien|^ten nv$", "staff_name"),
    (r"^phan tram hoa hong", "commission_pct"),
    (r"^cach ghi tat", "abbr"),
    (r"^ten goi khac", "alias"),
    (r"^so cua sua|^size\b", "size"),
    (r"^hoat chat", "active_ingredient"),
    (r"^thuoc ke don", "prescription"),
]
_BY_DESC = [(re.compile(p), r) for p, r in _BY_DESC]

# names of undescribed export columns (unaccented, lowercase, letters/digits only)
_BY_NAME = {
    "mahoadon": "order_id", "madonhang": "order_id", "orderid": "order_id", "magiaodich": "order_id",
    "donso": "order_id", "madon": "order_id", "mabill": "order_id", "soct": "order_id",
    "thoigian": "datetime", "ngaylap": "date", "thoigianlap": "datetime", "ngayban": "date", "ngayhd": "date",
    "gioaodon": "time", "giotaodon": "time",
    "trangthai": "status", "tinhtrang": "status",
    "ghitat": "abbr", "loai": "product_type", "imei": "imei", "thumaycu": "trade_in", "giathu": "trade_in",
    "tienthumaycu": "trade_in",
    "ngay": "date", "khach": "customer_name", "hang": "product_name", "gia": "unit_price", "bot": "order_discount",
    "khachtra": "paid", "sdt": "phone",
    "thuonghieu": "brand", "sosize": "size", "size": "size", "tengoikhac": "alias",
    "danhmuc": "group", "donvicoso": "base_unit", "giavonhang": "cost", "hesoquydoi": "factor", "quydoi": "factor",
    "tilequydoi": "factor", "nguyennhan": "reason", "lydo": "reason", "lydohuy": "reason", "lydotra": "reason",
    "tienchi": "expense", "sotienchi": "expense", "chiphi": "expense", "luuy": "note",
    "luotgiao": "delivery_round", "langiao": "delivery_round", "dotgiao": "delivery_round",
    "hoatchat": "active_ingredient", "thanhphanchinh": "active_ingredient",
    "kedon": "prescription", "thuockedon": "prescription", "bantheodon": "prescription",
    "makh": "customer_id", "makhachhang": "customer_id", "makhmua": "customer_id", "makhach": "customer_id",
    "customerid": "customer_id", "idkhach": "customer_id", "idkhachhang": "customer_id", "phanloai": "group",
    "khachhang": "customer_name", "tenkh": "customer_name", "khachhangten": "customer_name",
    "loaikhachhang": "customer_group", "loaikhach": "customer_group", "loaikh": "customer_group",
    "nhomkhachhang": "customer_group", "nhomkhach": "customer_group", "nhomkh": "customer_group",
    "tongtienhang": "goods_total", "tientientruocgiam": "goods_total", "tienhangtruocgiam": "goods_total",
    "giamgia": "discount", "ck": "order_discount", "tiengiam": "order_discount", "chietkhau": "discount",
    "tongsaugiamgia": "order_total", "tongtien": "order_total", "tongthanhtoan": "order_total",
    "khachdatra": "paid", "datra": "paid", "dathu": "paid", "khachdatrara": "paid",
    "conno": "debt", "congno": "debt", "conphaithu": "debt",
    "ngayphaitra": "due_date", "hanthanhtoan": "due_date", "ngaydenhan": "due_date", "hantra": "due_date",
    "kyhan": "term_days", "songayduocno": "term_days",
    "phuongthucthanhtoan": "payment_method", "phuongthuctt": "payment_method", "hinhthucthanhtoan": "payment_method",
    "phuongthuctt_": "payment_method",
    "kenhban": "channel", "nguondon": "channel", "nguon": "channel", "kenhbanhang": "channel",
    "nguoiban": "staff", "manvban": "staff", "manhanvien": "staff", "tennhanvien": "staff_name", "tennv": "staff_name",
    "phiship": "shipping", "phivanchuyen": "shipping",
    "ghichu": "note", "diengiai": "note",
    "mahang": "product_code", "mahanghoa": "product_code", "masp": "product_code", "mahh": "product_code",
    "masanpham": "product_code", "sanpham": "product_name",
    "soluongtra": "returned_qty", "sltra": "returned_qty", "sltraquydoi": "returned_qty", "slnhapquydoi": "qty_base",
    "nhomhang": "group", "nhomhang3cap": "group", "nhomhanghoa": "group",
    "slquyrale": "qty_base", "soluongquyrale": "qty_base", "slnhapdvtcoban": "qty_base", "sltradvtcoban": "returned_qty",
    "soluongtradvtcoban": "returned_qty",
    "tonkho": "stock", "toncuoiky": "stock", "toncuoi": "stock", "tonthuc": "stock", "soluongton": "stock", "slton": "stock",
    "barcode": "product_code",
    "tenhang": "product_name", "hanghoa": "product_name", "chitiethang": "product_name", "tengoi": "name",
    "soluong": "qty", "slg": "qty", "sl": "qty",
    "soluongquydoi": "qty_base", "slcoban": "qty_base", "slquydoi": "qty_base", "sldvcoban": "qty_base",
    "donvitinh": "unit", "dvt": "unit", "dvi": "unit", "dv": "unit",
    "dongia": "unit_price", "gia1dv": "unit_price", "gianiemyet": "unit_price", "giadonvi": "unit_price",
    "khuyenmai": "line_discount", "giamd": "line_discount",
    "thanhtien": "amount", "thanhtiend": "amount", "trigia": "amount",
    "giavon": "cost", "giavonlucban": "cost",
    "manhaphang": "purchase_id", "maphieunhap": "purchase_id", "madonnhap": "purchase_id",
    "mancc": "supplier", "manhacungcap": "supplier", "nhacungcap": "supplier",
    "cantrancc": "purchase_total", "tonggiatrinhap": "purchase_total", "ngaynhapkho": "date", "ngaynhap": "date",
    "dongianhap": "unit_price", "gianhap": "unit_price", "slnhap": "qty", "soluongnhap": "qty",
    "malo": "lot", "lo": "lot", "hansudung": "expiry", "hsd": "expiry",
    "sophieu": "order_id", "product": "product_name", "dvtnhap": "unit", "mota": "note", "luuy": "note",
    "ngayapdung": "date", "giamoi": "price", "giacu": "old_price", "giabanle": "price",
    "stt": "line_no", "dong": "line_no", "ttdong": "line_no", "sothutu": "line_no",
    # product / customer lists of POS exports (Mã H.hóa, Nhóm hàng, Giá lẻ, Kiểu khách) and their price history
    "mahhoa": "product_code", "tenhanghoa": "product_name", "tensanpham": "product_name", "item": "product_name",
    "nhomhang": "group", "nhomhanghoa": "group", "giale": "list_price", "giavonhientai": "cost",
    "khachhangmua": "customer_name", "kieukhach": "customer_group", "kieukhachhang": "customer_group",
    # common export / hand-book names a README may leave undescribed ("some come with almost nothing"): Vietnamese
    # with or without accents, abbreviations and the English of POS software
    "sodon": "order_id", "sohd": "order_id", "sohoadon": "order_id", "mahd": "order_id", "madh": "order_id",
    "machungtu": "order_id", "sochungtu": "order_id", "sobill": "order_id", "invoice": "order_id", "invoiceno": "order_id",
    "orderno": "order_id", "order": "order_id",
    # (not "Thời gian tạo" / "Ngày tạo" / created_at: semantic._time_of_day reads the order's moment from such a column
    # as it is; a datetime role on it hides that column and the shop loses its shifts — biz_106 / biz_109)
    "ngaygiaodich": "datetime", "ngaydathang": "datetime",
    "thoigiangiaodich": "datetime", "datetime": "datetime", "date": "date", "orderdate": "date",
    "gio": "time", "giodat": "time", "time": "time",
    "status": "status", "orderstatus": "status",
    "tenkhachhang": "customer_name", "benmua": "customer_name", "nguoimua": "customer_name", "customer": "customer_name",
    "customername": "customer_name", "sokh": "customer_id",
    "hinhthuctt": "payment_method", "httt": "payment_method", "pttt": "payment_method", "payment": "payment_method",
    "paymentmethod": "payment_method",
    "phigiao": "shipping", "phigiaohang": "shipping", "shippingfee": "shipping",
    "kenh": "channel", "channel": "channel", "banqua": "channel",
    "nhanvien": "staff", "nv": "staff", "nvban": "staff", "staff": "staff",
    "idsp": "product_code", "sku": "product_code", "masku": "product_code", "productcode": "product_code",
    "tensp": "product_name", "productname": "product_name", "mathang": "product_name", "tenmon": "product_name",
    "mon": "product_name",
    "qty": "qty", "quantity": "qty", "soluongban": "qty",
    "tien": "amount", "sotien": "amount", "ttien": "amount", "amount": "amount", "thanhtiensaugiam": "amount",
    "tienhang": "goods_total", "tongtiendon": "order_total", "tongdon": "order_total", "tongbill": "order_total",
    "ordertotal": "order_total", "total": "order_total",
    "unitprice": "unit_price", "price": "unit_price", "unit": "unit", "donvi": "unit", "thutu": "line_no",
    "maphieuthu": "payment_id", "sophieuthu": "payment_id",
    "donvicoban": "base_unit", "dvcoban": "base_unit", "xuly": "status",
    "tenkhach": "customer_name", "manv": "staff", "nhanvienxuly": "staff", "nhanvienban": "staff", "ngaychi": "date",
    "donvilon": "big_unit", "dvlon": "big_unit", "heso": "factor",
    # marketplace (Shopee-style) order exports
    "skuphanloaihang": "product_code", "skusanpham": "product_code", "giagoc": "unit_price",
    "tonggiabansanpham": "amount", "tongsotiennguoimuathanhtoan": "order_total", "tendangnhapnguoimua": "customer_name",
}

# names with two readings, decided by the column's values: text = the payment method, numbers = the money paid
_BY_VALUES = {"thanhtoan": ("payment_method", "paid"), "tt": ("payment_method", "paid")}


def _key(s):
    return re.sub(r"[^a-z0-9]", "", unaccent(str(s)).lower())


# names that unaccent to the same key as another word: decided on the accented name first
_ACCENTED = [(re.compile(r"^hạng( khách| thành viên| kh)?$"), "customer_group"),  # "hạng" (tier), not "hàng" (goods)
             (re.compile(r"^hãng$"), "brand")]


def _by_name(col):
    name = " ".join(str(col).lower().split())
    for pat, role in _ACCENTED:
        if pat.match(name):
            return role
    k = _key(col)
    if k in _BY_NAME:
        return _BY_NAME[k]
    for prefix, role in (("trangthai", "status"), ("tinhtrang", "status"), ("ghichu", "note")):
        if k.startswith(prefix):
            return role
    return None


def _by_values(col, s):
    """Role of an undescribed column whose name has two readings (_BY_VALUES), from what it holds."""
    pair = _BY_VALUES.get(_key(col))
    if pair is None:
        return None
    vals = s.dropna()
    vals = vals[vals.astype(str).str.strip() != ""].head(200)
    if not len(vals):
        return None
    numeric = vals.map(lambda v: isinstance(v, (int, float)) or bool(re.fullmatch(r"[\d.,\s]+(k|đ|d|vnd)?", str(v).strip().lower())))
    return pair[1] if numeric.mean() >= 0.9 else pair[0] if numeric.mean() <= 0.1 else None


def readme_columns(readme):
    """{file or 'file::sheet' (as written): {column: description}} from the '## Cột trong' sections."""
    out, cur = {}, None
    for line in readme.splitlines():
        m = re.match(r"^## C(?:ột|ot|ôt|ọt) trong `([^`]+)`(?:, sheet `([^`]+)`)?", line, re.I)
        if m:
            cur = m.group(1) + ("::" + m.group(2) if m.group(2) else "")
            out[cur] = {}
            continue
        if line.startswith("## "):
            cur = None
        elif cur is not None:
            m = re.match(r"^- \*\*(.+?)\*\*: (.+)$", line)
            if m:
                out[cur][m.group(1).strip()] = m.group(2).strip()
    return out


def role_of_description(desc):
    if re.match(r"^(hãng|thương hiệu)(\s|$)", desc.strip().lower()):  # "hãng" unaccents to "hang" (= hàng, goods)
        return "brand"
    d = unaccent(desc).lower().strip()
    for pat, role in _BY_DESC:
        if pat.search(d):
            return role
    return None


def _described(table, described):
    """The README section that describes `table` (sections name a file, optionally a sheet; split files are
    written with their digits or a placeholder: `BanHang_T<tháng>_<năm>.xlsx`)."""
    def stem(f):
        return _key(re.sub(r"<[^>]*>|[\d_*]+", "", f))
    tfile, _, tsheet = table.partition("::")
    best = None
    for sec, cols in described.items():
        f, _, sh = sec.partition("::")
        if stem(f) and stem(f) == stem(tfile):
            if not sh or not tsheet or tsheet == "*" or _key(sh) == _key(tsheet):
                best = cols
    return best


def assign(T, readme):
    """{table: {column: role}} for every table; columns without a known role are left out."""
    described = readme_columns(readme)
    # "các dòng cùng **STT** là một đơn": that column is the order code whatever its name suggests
    order_cols = set(re.findall(r"c(?:ùng|ung) \*\*([^*]+)\*\* l(?:à|a) m(?:ột|ot) (?:đơn|don|ho(?:á|a|ó) (?:đơn|don))",
                                readme, re.I))
    out = {}
    for name, df in T.items():
        desc = _described(name, described) or {}
        roles = {}
        for c in df.columns:
            if str(c).endswith("__raw") or c in ("_sheet", "_file"):
                continue
            r = role_of_description(desc[c]) if c in desc else (_by_name(c) or _by_values(c, df[c]))
            if r and r != "ignore":
                roles[c] = r
        if "product_name" in roles.values() or "product_code" in roles.values():  # the convention is the sales book's
            roles.update({c: "order_id" for c in roles if c in order_cols})
        out[name] = _best_first(roles, desc)
    return out


def _fit(col, desc):
    """How surely a column has its role: described in the README, else its whole name in the lexicon, else a
    prefix ('TinhTrangHDDT' starts like 'TinhTrang'); a shorter name is the plainer one."""
    k = _key(col)
    return (0 if col in desc else 1 if k in _BY_NAME else 2, len(k))


def _best_first(roles, desc):
    """The same {column: role}, with the surest column of each role first: every reader takes the first column of
    a role, which must not depend on where the export put its columns (an e-invoice status after or before the
    order status)."""
    by_role = {}
    for c, r in roles.items():
        by_role.setdefault(r, []).append(c)
    if all(len(v) == 1 for v in by_role.values()):
        return roles
    queue = {r: sorted(v, key=lambda c: _fit(c, desc)) for r, v in by_role.items()}  # sorted is stable: ties keep order
    return {queue[r].pop(0): r for r in roles.values()}
