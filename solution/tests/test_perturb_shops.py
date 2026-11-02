"""Strange-shop rewrites (scripts/perturb_shops.py, T1): values written differently, never changed."""
import os
import sys

import pandas as pd
import pytest

from datamate import loader
from datamate.parse import to_date, to_num

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import perturb_shops as P  # noqa: E402


@pytest.mark.parametrize("v", [0, 500, 1000, 120000, 999000, 1000000, 1050000, 1200000, 1250000, 1000500,
                               12345678, -500, -120000, -1250000])
def test_money_text_reads_back_exactly(v):
    for k in range(4):
        t = P.money_text(v, k)
        assert to_num(t) == v, t
        assert to_date(t, 2025) is None, t


def test_money_text_shapes():
    assert [P.money_text(1250000, k) for k in range(4)] == ["1tr250", "1tr25", "1.250.000đ", "1,250,000 VND"]
    assert P.money_text(120000, 0) == "120k"
    assert P.money_text(-1250000, 0) == "-1.250.000đ"  # no "-1tr250" (reads as -750k)


def test_column_names():
    assert P.new_column_name("Thành tiền") == "Gia tri dong"
    assert P.new_column_name("Số lượng hàng") == "Luong hang"
    assert P.new_column_name("TongThanhToan") == "TotalPayment"
    assert P.new_column_name("ma_kh") == "code_cust"
    assert P.new_column_name("Hệ số QĐ") == "He so qd"  # no synonym: accents dropped only


def test_column_map_is_one_to_one_and_readme_follows():
    b1 = P.Book("a.csv", "csv", [(None, [["Tên SP", "Thành tiền"], ["x", "1"]])])
    b2 = P.Book("b.csv", "csv", [(None, [["Product", "Ghi chú"], ["x", None]])])
    books, readme, _ = P.rename_columns([b1, b2], "## Cột trong `a.csv`\n- **Tên SP**: tên hàng\n"
                                                  "## Cột trong `b.csv`\n- **Product**: tên hàng\n")
    h1, h2 = books[0].sheets[0][1][0], books[1].sheets[0][1][0]
    assert h1 == ["Mat hang", "Gia tri dong"]
    assert h2[0] == "Mat hang 2"  # 'Product' maps to the same synonym: kept distinct
    assert "- **Mat hang**: tên hàng" in readme and "- **Mat hang 2**: tên hàng" in readme


def test_change_format_monthly_workbook_and_readme():
    rows = [["Ngày", "Tiền"], ["1/2", 5]]
    b = P.Book("SoBanHang.xlsx", "xlsx", [("Tháng 01-2025", rows), ("Tháng 02-2025", rows)])
    c = P.Book("kh.csv", "csv", [(None, [["Tên"], ["A"]])])
    readme = ("## File\n- `SoBanHang.xlsx` (xlsx)\n- `kh.csv` (csv)\n\n## Cột trong `SoBanHang.xlsx`\n- **Tiền**: x\n"
              "## Cột trong `kh.csv`\n- **Tên**: tên\n")
    out, readme2, _ = P.change_format([b, c], readme)
    assert [o.name for o in out] == ["kh.xlsx", "SoBanHang_2025_01.csv", "SoBanHang_2025_02.csv"] or \
        sorted(o.name for o in out) == ["SoBanHang_2025_01.csv", "SoBanHang_2025_02.csv", "kh.xlsx"]
    assert "- `SoBanHang_<năm>_<tháng>.csv` (csv)" in readme2 and "- `kh.xlsx` (xlsx)" in readme2
    assert "## Cột trong `kh.xlsx`" in readme2


def test_change_format_named_sheets_get_their_own_file():
    b = P.Book("DuLieu.xlsx", "xlsx", [("DanhSachSanPham", [["Tên"], ["A"]]), ("DonNhap", [["Mã", "Ngày"], ["1", "2"]])])
    out, readme, _ = P.change_format([b], "## Cột trong `DuLieu.xlsx`, sheet `DonNhap`\n- **Mã**: mã\n")
    assert sorted(o.name for o in out) == ["DanhSachSanPham.csv", "DonNhap.csv"]
    assert readme.startswith("## Cột trong `DonNhap.csv`")


def test_round_trip_through_the_loader(tmp_path):
    rows = [["Ngày bán", "Tên hàng", "Thành tiền", "Số lượng", "Đơn vị tính"],
            ["2025-01-03", "Bia", 1250000, 3, "thùng"], ["2025-01-04", "Nước", 120000, 2, "chai"],
            ["2025-01-05", "Bia", 1200000, 1, "thùng"], ["2025-01-06", "Nước", 30000, 5, "chai"],
            ["2025-01-07", "Bia", 2400000, 2, "thùng"], ["2025-01-08", "Bia", 1000500, 1, "thùng"]]
    readme = ("## File\n- `ban.csv` (csv)\n\n## Cột trong `ban.csv`\n- **Ngày bán**: ngày bán\n- **Tên hàng**: tên\n"
              "- **Thành tiền**: thành tiền sau giảm\n- **Số lượng**: số lượng\n- **Đơn vị tính**: đơn vị tính\n")
    src = tmp_path / "src"
    src.mkdir()
    P.write_csv(str(src / "ban.csv"), rows)
    (src / "README.md").write_text(readme, encoding="utf-8")
    base = loader.load_business(str(src))["ban.csv"]
    for kind in P.KINDS:
        dst = tmp_path / kind
        P.build_shop(str(src), str(dst), kind, seed=1)
        t = loader.load_business(str(dst))
        (df,) = t.values()
        if kind == "cols":
            df = df.rename(columns={"Thoi diem ban": "Ngày bán", "Mat hang": "Tên hàng", "Gia tri dong": "Thành tiền",
                                    "Luong": "Số lượng", "Quy cach": "Đơn vị tính"})
        cols = ["Ngày bán", "Tên hàng", "Thành tiền", "Số lượng", "Đơn vị tính"]
        pd.testing.assert_frame_equal(df[cols].reset_index(drop=True), base[cols].reset_index(drop=True),
                                      check_dtype=False, obj=kind)
