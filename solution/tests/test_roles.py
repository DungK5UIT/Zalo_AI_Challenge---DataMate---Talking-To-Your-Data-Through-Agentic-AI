"""Column roles do not depend on where an export puts its columns (C1, found by scripts/perturb_shops.py order)."""
import pandas as pd

from datamate import roles


def _first(r, role):
    return next(c for c, x in r.items() if x == role)


def test_status_column_wins_whatever_the_order():
    a = pd.DataFrame(columns=["MaHoaDon", "TinhTrang", "TinhTrangHDDT", "TongThanhToan"])
    b = a[["TinhTrangHDDT", "TongThanhToan", "MaHoaDon", "TinhTrang"]]
    for df in (a, b):
        r = roles.assign({"t": df}, "")["t"]
        assert _first(r, "status") == "TinhTrang"  # the order status, not the e-invoice status
        assert set(r) == set(df.columns)


def test_described_column_beats_a_name_match():
    df = pd.DataFrame(columns=["Ghi chú khác", "Nội dung"])
    readme = "## Cột trong `t`\n- **Nội dung**: ghi chú\n"
    r = roles.assign({"t": df}, readme)["t"]
    assert _first(r, "note") == "Nội dung"


def test_single_columns_keep_their_order():
    df = pd.DataFrame(columns=["SL", "MaHoaDon", "DonGia"])
    assert list(roles.assign({"t": df}, "")["t"]) == ["SL", "MaHoaDon", "DonGia"]
