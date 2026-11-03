import csv
from dataclasses import replace
import pytest

from tools.xuong.train_import import convert
from tools.xuong.ir import IR, Period
from tools.xuong.oracle import answer


def test_independent_raw_import_with_dedup_return_and_blanks(tmp_path):
    (tmp_path / "README.md").write_text('''# Sổ thử tự sinh
## Cột trong `sales.csv`
- **oid**: mã đơn
- **date**: ngày bán
- **state**: trạng thái đơn
- **item**: tên hàng
- **unit**: đơn vị tính
- **qty**: số lượng
- **base**: số lượng đã đổi ra đơn vị cơ bản
- **amount**: thành tiền sau giảm
- **customer**: tên khách
- Nước cam: 1 thùng = 12 chai
''', encoding="utf-8")
    rows = [
        ["O1", "1 thg 2 2026", "Xong", "Nước cam", "thùng", "2", "24", "240,000", "Lan"],
        ["O1", "", "", "Nuoc cam", "chai", "1", "1", "10,000", ""],
        ["O1", "", "", "Nuoc cam", "chai", "1", "1", "10,000", ""],
        ["O2", "28/02/2026", "Đổi trả", "Nước cam", "chai", "2", "2", "20,000", "Lan"],
    ]
    path = tmp_path / "sales.csv"
    def write():
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["oid", "date", "state", "item", "unit", "qty", "base", "amount", "customer"])
            w.writerows(rows)
    write()
    b = convert(tmp_path)
    p = Period("month", (2026, 2))
    assert answer(IR("revenue", p), b, "2026-02-28")["answer"] == 250000
    assert answer(IR("qty_base", p), b, "2026-02-28")["answer"] == 25
    assert answer(IR("order_count", p), b, "2026-02-28")["answer"] == 1
    assert answer(IR("gross_profit", p), b, "2026-02-28")["type"] == "unanswerable"
    rows[0][6] = "23"
    write()
    with pytest.raises(ValueError, match="disagrees"):
        convert(tmp_path)
