import pandas as pd

from datamate import card, helpers as H, semantic
from tests.test_semantic import README, _T


def test_service_fee_lines_are_flagged_but_still_count_in_revenue():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100],
            ["HD1", "2025-01-02", "Hoàn thành", "Lan", "Phí phục vụ", 1, "lần", 30],
            ["HD2", "2025-01-03", "Hoàn thành", "Hoa", "Phí ship", 1, "lần", 15]]
    S = semantic.build(_T(rows), README)
    L = S["lines"]
    assert L["fee"].tolist() == [False, True, True]
    assert S["orders"].set_index("order_id").loc["HD1", "revenue"] == 130


def test_customer_bringing_goods_back_in_the_note_is_a_return():
    assert H.order_status("khách mang trả") == "returned" and H.order_status("trả máy") == "returned"
    assert H.order_status("ghi sổ, khách trả hết rồi") == "ok"  # a repaid debt is not a return


def test_conversion_cells_written_as_text_are_chained_or_parsed():
    assert semantic._conversion_cell("15 vỉ", "hộp") == [("hộp", 15.0, "vỉ")]
    assert semantic._conversion_cell("12", "vỉ") == [("vỉ", 12.0, None)]
    assert semantic._conversion_cell("1 thùng = 4 bịch; 1 lốc = 12 hộp", None) == [("thùng", 4.0, "bịch"), ("lốc", 12.0, "hộp")]
    assert semantic._resolve_chain([("hộp", 15.0, "vỉ"), ("vỉ", 12.0, None)]) == {"hộp": 180.0, "vỉ": 12.0}
    assert semantic._resolve_chain([("thùng", 4.0, "bịch")]) == {"thùng": 4.0}


def test_lines_use_chained_table_conversions_keyed_by_product():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Panadol Extra hộp 15 vỉ x 12 viên", 2, "hộp", 100],
            ["HD2", "2025-01-03", "Hoàn thành", "Lan", "Panadol Extra hop 15 vi x 12 vien", 3, "vỉ", 20],
            ["HD3", "2025-01-03", "Hoàn thành", "Lan", "Panadol Extra hộp 15 vỉ x 12 viên", 5, "viên", 2]]
    T = _T(rows)
    T["DanhSachQuyDoi.xlsx"] = pd.DataFrame({
        "Tên sản phẩm": ["Panadol Extra hộp 15 vỉ x 12 viên"] * 2, "Đơn vị quy đổi": ["hộp", "vỉ"],
        "Tỉ lệ quy đổi": [15.0, 12.0], "Tỉ lệ quy đổi__raw": ["15 vỉ", "12"], "Đơn vị cơ bản": ["viên", "viên"]})
    readme = README + ("\n## Cột trong `DanhSachQuyDoi.xlsx`\n- **Tên sản phẩm**: tên hàng\n- **Đơn vị quy đổi**: đơn vị lớn\n"
                       "- **Tỉ lệ quy đổi**: 1 đơn vị lớn bằng bấy nhiêu đơn vị ngay dưới nó\n- **Đơn vị cơ bản**: đơn vị cơ bản\n")
    S = semantic.build(T, readme)
    L = S["lines"]
    assert L["qty_base"].tolist() == [360.0, 36.0, 5.0]  # 2 hộp x 180, 3 vỉ x 12 (unaccented spelling too), 5 viên
    assert H.unit_factor(S["conversions"], L["product_key"].iloc[0], "hộp") == 180.0


def test_reason_column_gives_the_reasons_capability():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]
    T = _T(rows)
    T["tra_hang.csv"] = pd.DataFrame({"Mã HĐ": ["HD1"], "Nguyên nhân": ["hàng lỗi"], "Tiền hoàn trả": [100]})
    S = semantic.build(T, README)
    caps, _ = card.build(S, T, README)
    assert caps["reasons"][0] is True


def test_order_list_discount_becomes_the_order_discount():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]
    T = _T(rows)
    T["don_hang.csv"] = pd.DataFrame({"Mã đơn hàng": ["HD1"], "Ngày": pd.to_datetime(["2025-01-02"]), "Giảm giá": [10],
                                      "Tổng tiền": [90]})
    S = semantic.build(T, README)
    O = S["orders"].set_index("order_id")
    assert O.loc["HD1", "order_discount"] == 10
