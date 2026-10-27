import pytest

from datamate.tables import Tables


def make(*names):
    return Tables({n: n for n in names})


def test_sqlite_table_by_its_own_name():
    T = make("pos.sqlite::don_hang", "pos.sqlite::chi_tiet_don")
    assert T["don_hang"] == "pos.sqlite::don_hang"
    assert T["pos.sqlite::chi_tiet_don"] == "pos.sqlite::chi_tiet_don"


def test_file_name_prefers_the_merged_monthly_sheets():
    T = make("SoBanHang.xlsx::Ghi tắt", "SoBanHang.xlsx::*")
    assert T["SoBanHang.xlsx"] == "SoBanHang.xlsx::*"
    assert T["Ghi tat"] == "SoBanHang.xlsx::Ghi tắt"


def test_one_year_file_finds_the_merged_split_files():
    T = make("BanHang_TongHop_*.xlsx::BanHang", "BanHang_TongHop_2025.xlsx::BanHang_HangHoa")
    assert T["BanHang"] == "BanHang_TongHop_*.xlsx::BanHang"
    assert T["BanHang_TongHop_2025.xlsx::BanHang"] == "BanHang_TongHop_*.xlsx::BanHang"
    assert T["BanHang_HangHoa"] == "BanHang_TongHop_2025.xlsx::BanHang_HangHoa"


def test_case_accents_extension_are_ignored_and_unknown_lists_tables():
    T = make("DanhSachHoaDon.xlsx")
    assert T["danhsachhoadon"] == "DanhSachHoaDon.xlsx"
    with pytest.raises(KeyError, match="tables are"):
        T["khong_co"]
