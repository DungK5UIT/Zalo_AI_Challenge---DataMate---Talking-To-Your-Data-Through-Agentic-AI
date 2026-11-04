"""v44: total / note rows of hand-kept sheets, with or without accents, and unlabelled sum rows (loader)."""
import pandas as pd

from datamate.loader import _drop_footer_rows, _footer_cell


def test_unaccented_footer_shapes():
    for v in ("Tong cong", "TONG CONG:", "tong cong: 1.250.000", "Tong thang 3", "cong ngay 01/01", "Cong ngay 1/4:",
              "ghi chu: so lieu ghi tay", "Tong", "tong so luong: 50", "Tổng cộng", "Cộng ngày 01/01", "Ghi chú: ..."):
        assert _footer_cell(v, True), v
    for v in ("Tong cong", "cong ngay 01/01", "Tong thang 3", "tong:", "Tổng tháng 3"):
        assert _footer_cell(v, False), v


def test_names_that_look_like_footers_are_kept():
    for first in (True, False):
        for v in ("Tong hop vitamin C", "Cong ty TNHH Minh Long", "Công ty Minh Long", "Cong", "Anh Cong",
                  "Tongkho", "Cống thoát nước D90", "Cộng đồng"[:0] + "Cong viec khac", "Tông đơ Kemei"):
            assert not _footer_cell(v, first), (v, first)
    assert not _footer_cell("Tổng hợp vitamin", False)  # accented: unchanged shapes outside the first columns


def _sheet(rows):
    return pd.DataFrame(rows, columns=["Ngày", "Mã HĐ", "Hàng", "SL", "Thành tiền"])


def test_unaccented_total_rows_are_dropped_and_records_kept():
    df = _sheet([["01/01", "HD1", "Nước cam", "1", "12.000"], ["01/01", "HD2", "Bánh", "2", "6.000"],
                 ["Tong cong", None, None, None, "18.000"], ["Cong ty Minh Long", "HD3", "Bánh", "1", "3.000"]])
    out = _drop_footer_rows(df)
    assert out["Mã HĐ"].tolist() == ["HD1", "HD2", "HD3"]


def test_unlabelled_sum_row_is_a_total():
    day1 = [["01/01", f"HD{i}", "Nước cam", "1", "12.000"] for i in range(1, 5)]
    day2 = [["02/01", f"HD{i}", "Bánh", "2", "6.000"] for i in range(5, 9)]
    df = _sheet(day1 + [[None, None, None, None, "48.000"]] + day2 + [[None, None, "Cộng sổ", None, "24.000"]]
                + [["03/01", "HD9", "Bánh", "1", "72.000"]])  # HD9 = everything above, but a full record
    out = _drop_footer_rows(df)
    assert out["Mã HĐ"].tolist() == [f"HD{i}" for i in range(1, 10)]


def test_a_record_equal_to_the_sum_above_is_kept():
    # HD3's amount equals HD1 + HD2 but it is a full record (date, code, product, qty): not a total
    df = _sheet([["01/01", "HD1", "Nước cam", "1", "12.000"], ["01/01", "HD2", "Bánh", "2", "6.000"],
                 ["01/01", "HD3", "Nước cam", "1", "18.000"]])
    assert len(_drop_footer_rows(df)) == 3
    # a single row above is not a sum: a continuation line copying its amount stays
    df = _sheet([["01/01", "HD1", "Nước cam", "1", "12.000"], [None, None, None, None, "12.000"],
                 ["01/01", "HD2", "Bánh", "2", "6.000"]])
    assert len(_drop_footer_rows(df)) == 3


def test_a_customer_spelled_like_a_total_is_kept():
    """'Tong Nam Huong' (Tống Nam Hương typed without accents) reads 'tổng năm ...': the row is a full sale
    (code, product, quantity), so the plain-text label alone does not make it a total."""
    rows = [["01/01", f"HD{i}", "Nước cam", "1", "12.000"] for i in range(1, 6)]
    df = pd.DataFrame([r[:2] + ["Tong Nam Huong" if i == 2 else "Lan"] + r[2:] for i, r in enumerate(rows)],
                      columns=["Ngày", "Mã HĐ", "Khách", "Hàng", "SL", "Thành tiền"])
    assert len(_drop_footer_rows(df)) == 5
    df.loc[len(df)] = ["Tong cong", None, None, None, None, "60.000"]
    assert _drop_footer_rows(df)["Mã HĐ"].tolist() == [f"HD{i}" for i in range(1, 6)]
