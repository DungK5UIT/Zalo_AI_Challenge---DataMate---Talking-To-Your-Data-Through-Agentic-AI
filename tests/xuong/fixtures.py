"""Small, hand-auditable fixtures. These are test projections, not a P2 shop generator."""
import csv
from pathlib import Path
from tools.xuong.ledger import (Ledger, Product, SaleCreated, LineAdded, SaleCancelled,
    ReturnRecorded, PaymentReceived, DebtSettled, StockReceived, ExpenseRecorded)


def book():
    return Ledger([Product("P1", "Nước cam", "chai", "Đồ uống", {"thùng": "12"}),
                   Product("P2", "Bánh gạo", "gói", "Bánh")], [
        StockReceived("N1L1", "N1", "2026-01-01", "P1", "100", "1000000", "1200000"),
        StockReceived("N1L2", "N1", "2026-01-01", "P2", "100", "200000", "1200000"),
        SaleCreated("S0", "2026-01-01T08:00:00", "12000", "C1", "Chị Lan", credit=True, payment="Ghi nợ"),
        LineAdded("L0", "S0", "P1", "1", "chai", "12000", "10000"),
        SaleCreated("S1", "2026-02-01T00:00:00", "146000", "C1", "Chị Lan", credit=True, payment="Ghi nợ"),
        LineAdded("L1", "S1", "P1", "1", "thùng", "144000", "120000"),
        LineAdded("L2", "S1", "P2", "2", "gói", "6000", "2000"),
        PaymentReceived("PAY1", "S1", "2026-02-01", "50000"),
        DebtSettled("PAY2", "S0", "2026-02-15", "12000"),
        SaleCreated("S2", "2026-02-28T23:59:59", "24000", "C2", "Chị Lan", channel="Online"),
        LineAdded("L3", "S2", "P1", "2", "chai", "24000", "10000"),
        SaleCreated("S3", "2026-02-10T09:00:00", "50000"),
        LineAdded("L4", "S3", "P2", "10", "gói", "50000", "2000"),
        ReturnRecorded("RET", "S3", "2026-03-20", "partial"),
        SaleCreated("S4", "2026-02-12T09:00:00", "30000"),
        LineAdded("L5", "S4", "P2", "10", "gói", "30000", "2000"),
        SaleCancelled("CANCEL", "S4", "2026-02-12"),
        SaleCreated("S5", "2026-03-31T08:00:00", "12000"),
        LineAdded("L6", "S5", "P1", "1", "chai", "12000", "10000"),
        ExpenseRecorded("E1", "2026-02-15", "1000"),
    ], "2026-01-01", "2026-03-31")


def write_shop(book, path, duplicate=False, blanks=False, shuffled=False, short_readme=False):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    products, sales = {p.id: p for p in book.products}, book.sales()
    rows = []
    for line in book.events:
        if not isinstance(line, LineAdded):
            continue
        s, p = sales[line.sale_id], products[line.product]
        rows.append({"Mã đơn hàng": s.id, "Ngày bán": s.ts.replace("T", " "), "Trạng thái":
            {"done": "Hoàn thành", "shipping": "Đang giao", "returned": "Trả hàng", "cancelled": "Huỷ"}[book.status(s)],
            "Mã sản phẩm": p.id, "Tên hàng": p.name, "Nhóm hàng": p.group, "Đơn vị tính": line.unit,
            "Đơn vị cơ bản": p.base_unit, "Số lượng": line.qty, "Số lượng cơ bản": str(float(line.qty) * float(book.factor(line))),
            "Thành tiền": line.amount, "Giá vốn": line.cost, "Mã khách hàng": s.customer or "",
            "Tên khách": s.customer_name, "Kênh bán": s.channel, "Hình thức thanh toán": s.payment,
            "Mã nhân viên": s.staff, "Tổng tiền đơn": s.total, "STT dòng": line.id})
    if blanks:
        seen = set()
        for r in rows:
            if r["Mã đơn hàng"] in seen:
                for c in ("Trạng thái", "Mã khách hàng", "Tên khách", "Kênh bán", "Hình thức thanh toán"):
                    r[c] = ""
            seen.add(r["Mã đơn hàng"])
    if duplicate:
        rows.append(dict(rows[1]))
    if shuffled:
        import random
        random.Random(23).shuffle(rows)
    with (path / "ban_hang.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (path / "danh_muc.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Mã sản phẩm", "Tên hàng", "Đơn vị cơ bản"])
        writer.writerows((p.id, p.name, p.base_unit) for p in book.products)
    readme = """# Tiệm thử tự sinh
Một dòng một món; STT dòng là mã dòng. Không lấy dữ liệu từ public.
## Cột trong `ban_hang.csv`
- **Ngày bán**: thời điểm đặt đơn.
- **Số lượng cơ bản**: số lượng đã đổi ra đơn vị cơ bản.
- **Đơn vị cơ bản**: đơn vị cơ bản.
- **Tên khách**: tên khách.
- **STT dòng**: số thứ tự dòng.
- **Thành tiền**: thành tiền sau giảm giá dòng.
- **Tổng tiền đơn**: phải trả cho cả đơn.
- **Giá vốn**: giá vốn một đơn vị bán.
## Cột trong `danh_muc.csv`
- **Mã sản phẩm**: mã sản phẩm.
- **Tên hàng**: tên hàng.
- **Đơn vị cơ bản**: đơn vị cơ bản.
"""
    if short_readme:
        readme = readme.replace("## Cột trong `ban_hang.csv`\n", "")
    (path / "README.md").write_text(readme, encoding="utf-8")
    return path
