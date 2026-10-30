import pandas as pd

from datamate import roles, semantic

README = """# Dữ liệu test

## Cột trong `ban_hang.csv`
- **Mã HĐ**: mã đơn
- **Ngày**: ngày bán
- **TT**: trạng thái đơn
- **Khách**: tên khách (Khách lẻ nếu không lưu)
- **Hàng**: tên hàng
- **SL**: số lượng
- **ĐVT**: đơn vị tính
- **Tiền**: thành tiền sau giảm

## Quy ước
- **Quy đổi đơn vị**: số lượng ghi theo đơn vị của dòng:
  - Bia Tiger: 1 thùng = 24 lon
"""


def _T(rows):
    cols = ["Mã HĐ", "Ngày", "TT", "Khách", "Hàng", "SL", "ĐVT", "Tiền"]
    df = pd.DataFrame(rows, columns=cols)
    df["Ngày"] = pd.to_datetime(df["Ngày"])
    return {"ban_hang.csv": df}


def test_roles_from_readme_descriptions():
    r = roles.assign(_T([["A", "2025-01-01", "Xong", "An", "Bia Tiger", 1, "lon", 10]]), README)["ban_hang.csv"]
    assert r == {"Mã HĐ": "order_id", "Ngày": "date", "TT": "status", "Khách": "customer_name",
                 "Hàng": "product_name", "SL": "qty", "ĐVT": "unit", "Tiền": "amount"}


def test_fill_then_dedup_and_whole_order_status():
    S = semantic.build(_T([
        ["A", "2025-01-01", "Xong", "An", "Bia Tiger", 1, "thùng", 240],
        [None, None, None, None, "Coca", 2, "lon", 20],      # continuation line of A
        [None, None, None, None, "Coca", 2, "lon", 20],      # identical line of the same order: once
        ["B", "2025-01-02", "Xong", "Bình", "Coca", 2, "lon", 20],   # same line in another order: counts
        ["C", "2025-01-02", "Hoàn trả", "kl", "Coca", 1, "lon", 10],
        [None, None, None, None, "Bia Tiger", 1, "lon", 10],
    ]), README)
    L, O = S["lines"], S["orders"]
    assert len(L) == 5
    assert O.set_index("order_id")["revenue"].to_dict() == {"A": 260, "B": 20, "C": 20}
    assert O.set_index("order_id")["status"].to_dict() == {"A": "done", "B": "done", "C": "returned"}
    assert L.loc[L.order_id == "C", "counts"].eq(False).all()
    assert L.loc[(L.order_id == "A") & (L.unit == "thùng"), "qty_base"].item() == 24
    assert O.set_index("order_id")["customer_key"].to_dict() == {"A": "an", "B": "binh", "C": None}


def test_negative_quantity_marks_order_returned():
    S = semantic.build(_T([
        ["A", "2025-01-01", "Xong", "An", "Coca", 2, "lon", 20],
        ["A", "2025-01-01", "Xong", "An", "Coca", -1, "lon", -10],
    ]), README)
    assert S["orders"]["status"].tolist() == ["returned"]


def test_status_of():
    assert semantic.status_of("Đã huỷ") == "cancelled"
    assert semantic.status_of("Không giao được") == "cancelled"
    assert semantic.status_of("hàng trả về") == "returned"
    assert semantic.status_of("Đang vận chuyển") == "shipping"
    assert semantic.status_of("Thành công") == "done"
    assert semantic.status_of(None) is None


def test_spellings_of_one_product_are_one_product():
    S = semantic.build(_T([
        ["A", "2025-01-01", "Xong", "An", "Sữa tươi Vinamilk", 1, "hộp", 10],
        ["B", "2025-01-01", "Xong", "an", "SỮA TƯƠI  VINAMILK", 1, "hộp", 10],
        ["C", "2025-01-01", "Xong", "AN", "Sua tuoi Vinamilk", 1, "hộp", 10],
        ["D", "2025-01-01", "Xong", "Bình", "Sữa tươi Vinamilk", 1, "hộp", 10],
    ]), README)
    L = S["lines"]
    assert L["product_key"].nunique() == 1 and set(L["product_name"]) == {"Sữa tươi Vinamilk"}
    assert L.groupby("customer_key").size().to_dict() == {"an": 3, "binh": 1}


def test_drug_list_joins_by_code():
    T = _T([["A", "2025-01-01", "Xong", "An", "Natri clorid 0.9%", 1, "chai", 10],
            ["B", "2025-01-01", "Xong", "An", "Panadol", 1, "vỉ", 20]])
    T["ban_hang.csv"]["Mã hàng"] = ["SP1", "SP2"]
    T["thuoc.csv"] = pd.DataFrame({"Mã hàng": ["SP1", "SP2"], "Hoạt chất": ["Natri clorid", "Paracetamol"],
                                   "Kê đơn": [True, False]})
    L = semantic.build(T, README.replace("- **Tiền**", "- **Mã hàng**: mã hàng\n- **Tiền**"))["lines"]
    assert L.set_index("product_code")["active_ingredient"].to_dict() == {"SP1": "Natri clorid", "SP2": "Paracetamol"}
    assert L.set_index("product_code")["prescription"].to_dict() == {"SP1": True, "SP2": False}


def test_toppings_in_the_dish_cell_are_their_own_lines():
    S = semantic.build(_T([
        ["A", "2025-01-01", "Xong", "An", "Trà chanh (M) + 2 Trân châu đen (14.000đ)", 2, "ly", 66000],
        ["B", "2025-01-01", "Xong", "An", "Topping Trân châu đen", 1, "phần", 7000],
        ["C", "2025-01-01", "Xong", "An", "Paracetamol + Cafein (10)", 1, "vỉ", 5000],
    ]), README)
    L = S["lines"].set_index(["order_id", "product_name"])
    assert L.loc[("A", "Trà chanh (M)"), ["qty", "amount"]].tolist() == [2, 52000]
    assert L.loc[("A", "Topping Trân châu đen"), ["qty", "amount"]].tolist() == [2, 14000]
    assert ("C", "Paracetamol + Cafein (10)") in L.index


def test_codes_with_stray_spaces_are_one_code():
    T = _T([["A", "2025-01-01", "Xong", "An", "x", 1, "lon", 10], ["B", "2025-01-01", "Xong", "An", "y", 1, "lon", 10]])
    T["ban_hang.csv"]["Mã hàng"] = ["SP1  ", "  SP1"]
    L = semantic.build(T, README.replace("- **Tiền**", "- **Mã hàng**: mã hàng\n- **Tiền**"))["lines"]
    assert set(L["product_code"]) == {"SP1"}


def test_vehicle_models_merge_case_and_abbreviations():
    m = pd.Series(["Air Blade", "airblade", "ab", "Exciter", "ex", "Wave RSX", "rsx", "Vision 110", "vision",
                   "Lead", "Air Blade", "Wave RSX"])
    g = semantic._model_groups(m)
    assert {g["ab"], g["airblade"]} == {"Air Blade"}
    assert g["ex"] == "Exciter" and g["rsx"] == "Wave RSX" and g["vision"] == "Vision 110" and g["Lead"] == "Lead"


def test_abbreviated_goods_get_their_full_name_and_kind():
    T = _T([["1", "2025-01-01", "Xong", "An", "CL 9D", 1, "cái", 100000]])
    T["ghi_tat.csv"] = pd.DataFrame({"Ghi tắt": ["CL 9D"], "Tên hàng": ["Kính cường lực 9D"], "Loại": ["phụ kiện"]})
    L = semantic.build(T, README)["lines"]
    assert L["product_name"].tolist() == ["Kính cường lực 9D"] and L["product_type"].tolist() == ["phụ kiện"]


def test_debt_written_in_the_order_note():
    from datamate.semantic import _note_debt, _payments_from_notes
    assert _note_debt("nợ 79k, khách ck đủ rồi", 500000) == (79000, True)
    assert _note_debt("ck 50 nghìn, thiếu lại 30.000đ", 500000) == (30000, False)
    assert _note_debt("nợ 1.250.000, khách ck", 5000000) == (1250000, False)
    assert _note_debt("đưa trước 100k, còn lại ghi sổ", 500000) == (400000, False)
    assert _note_debt("nợ cả đơn", 500000) == (500000, False)
    assert _note_debt("khách quen, giao trễ", 500000) is None
    ts = pd.to_datetime(["2026-07-01 10:00", "2026-07-02 10:00", "2026-07-03 10:00"])
    orders = pd.DataFrame({"order_id": ["A", "B", "C"], "ts": ts, "order_total": [100000.0, 200000.0, 50000.0]})
    lines = pd.DataFrame({"order_id": ["A", "B", "C"], "note": [None, "nợ 80k, đã trả đủ", "còn thiếu 20k"]})
    P = _payments_from_notes(lines, orders)
    paid = P.groupby("order_id")["amount"].sum()
    assert paid.to_dict() == {"A": 100000, "B": 200000, "C": 30000}
    assert P[P.order_id == "B"]["ts"].max() == pd.Timestamp("2026-07-03 23:59")  # settled, day not written


def test_installment_book_gives_payments_and_schedule():
    from datamate import helpers as H
    from datamate.semantic import _credit_books
    orders = pd.DataFrame({"order_id": [1.0, 2.0], "ts": pd.to_datetime(["2025-08-23", "2025-08-24"]),
                           "status": ["done", "done"], "paid": [4550000.0, 80000.0], "customer_key": ["an", None], "customer_name": ["An", None]})
    inst = pd.DataFrame({"Ngày": pd.to_datetime(["2025-08-23", None, None]), "STT": [1, 1, 1],
                         "Giá": [4550000.0, None, None], "Trả trước": [1850000.0, None, None],
                         "Số kỳ": [9.0, None, None], "Góp/tháng": [300000.0, None, None],
                         "Hạn góp (ngày)": [23.0, None, None],
                         "Ngày góp": pd.to_datetime(["2025-09-23", "2025-10-22", "2025-11-30"]),
                         "Đã góp": [300000.0, 300000.0, 300000.0]})
    o, P, G = _credit_books({"SoNo::Trả góp": inst}, orders)
    assert o["order_total"].tolist() == [4550000.0, 80000.0]
    assert P.groupby("order_id")["amount"].sum().to_dict() == {"1.0": 2750000.0, "2.0": 80000.0}
    assert len(G) == 9 and G["due"].iloc[0] == pd.Timestamp("2025-09-23")
    I = H.installments_at(G, P, "2025-11-24")  # third instalment due 23/11, paid only on 30/11
    assert I["due_by"].sum() == 3 and I["overdue"].sum() == 1 and I["unpaid"].sum() == 7 * 300000
    assert I.loc[I["k"] == 3, "overdue"].item()
    assert not H.installments_at(G, P, "2025-11-23")["overdue"].any()  # due today is not overdue yet
    assert H.debt_at(o, P, "2025-11-24")["owed"].sum() == 7 * 300000


def test_debt_at_accepts_the_up_to_period():
    from datamate import helpers as H
    O = pd.DataFrame({"order_id": ["A"], "ts": pd.to_datetime(["2026-07-01"]), "status": ["done"],
                      "order_total": [100.0]})
    P = pd.DataFrame({"order_id": ["A"], "ts": pd.to_datetime(["2026-07-01"]), "amount": [40.0]})
    assert H.debt_at(O, P, H.up_to("2026-07-22"))["owed"].sum() == 60
    assert H.debt_at(O, P, H.up_to("2026-07-22"))["age"].item() == 21


def test_customer_type_column_is_the_customer_group():
    assert roles._by_name("LoaiKhachHang") == "customer_group"
    assert roles._by_name("Nhóm khách hàng") == "customer_group"


def test_customer_group_from_the_customer_list_reaches_lines_and_orders():
    T = _T([["A", "2025-01-01", "Xong", "An", "Bia", 1, "lon", 10],
            ["B", "2025-01-01", "Xong", "Bình", "Bia", 2, "lon", 20]])
    T["ban_hang.csv"]["Mã KH"] = ["KH1", "KH2"]
    T["khach_hang.csv"] = pd.DataFrame({"Mã KH": ["KH1", "KH2"], "LoaiKhachHang": ["sỉ", "lẻ"]})
    sem = semantic.build(T, README.replace("- **Tiền**", "- **Mã KH**: mã khách\n- **Tiền**"))
    assert sem["lines"].set_index("order_id")["customer_group"].to_dict() == {"A": "sỉ", "B": "lẻ"}
    assert sem["orders"].set_index("order_id")["customer_group"].to_dict() == {"A": "sỉ", "B": "lẻ"}


def test_pos_product_list_gives_group_and_base_unit_by_code():
    T = _T([["A", "2025-01-01", "Xong", "An", "Bia", 1, "lon", 10]])
    T["ban_hang.csv"]["Barcode"] = ["SP1"]
    T["hang_hoa.csv"] = pd.DataFrame({"Mã H.hóa": ["SP1"], "Tên hàng hóa": ["Bia"], "Nhóm hàng": ["đồ uống"],
                                      "DVT": ["lon"], "Giá lẻ": [12]})
    L = semantic.build(T, README)["lines"]
    assert L[["group", "base_unit"]].values.tolist() == [["đồ uống", "lon"]]


def test_pos_price_history_and_customer_list_names():
    assert [roles._by_name(c) for c in ("Item", "Mã H.hóa", "Kiểu khách", "Khách hàng mua")] == [
        "product_name", "product_code", "customer_group", "customer_name"]


def test_catalog_size_is_a_column_attribute_access_can_reach():
    T = _T([["A", "2025-01-01", "Xong", "An", "Sữa X số 4", 1, "lon", 10]])
    T["hang_hoa.csv"] = pd.DataFrame({"Tên hàng hóa": ["Sữa X số 4"], "Nhóm hàng": ["sữa bột"], "Size": ["Số 4"]})
    L = semantic.build(T, README)["lines"]
    assert (L.size_label == "Số 4").tolist() == [True]
    assert not set(L.columns) & set(dir(pd.DataFrame))  # L.<column> must never be a DataFrame attribute


def test_unit_without_a_conversion_row_is_the_base_unit():
    T = _T([["A", "2025-01-01", "Xong", "An", "Bia", 1, "lon", 10], ["B", "2025-01-01", "Xong", "An", "Trà", 2, "ly", 5]])
    T["hang_hoa.csv"] = pd.DataFrame({"Tên hàng hóa": ["Bia"], "Nhóm hàng": ["đồ uống"], "DVT": ["lon"]})
    L = semantic.build(T, README)["lines"]
    assert L[["product_name", "base_unit"]].values.tolist() == [["Bia", "lon"], ["Trà", "ly"]]


def test_phone_shop_lines_get_model_line_and_maker():
    T = _T([["A", "2025-01-01", "Xong", "An", "Xiaomi Redmi Note 14 128GB Đen", 1, "chiếc", 10],
            ["B", "2025-01-01", "Xong", "An", "iPhone 16 Pro Max 256GB Titan", 1, "chiếc", 30],
            ["C", "2025-01-01", "Xong", "An", "Nokia 105 4G", 1, "chiếc", 5]])
    L = semantic.build(T, README)["lines"]
    assert L["model_line"].tolist() == ["Xiaomi Redmi Note 14", "iPhone 16 Pro Max", "Nokia 105 4G"]
    assert L["maker"].tolist() == ["Xiaomi", "Apple", "Nokia"]


def test_safe_records_absent_versus_error():
    st = {}
    assert semantic._safe(lambda: None, status=st, name="a") is None and st["a"] == "absent"
    assert semantic._safe(lambda: 1 / 0, status=st, name="b") is None and st["b"].startswith("error: ZeroDivisionError")
    assert semantic._safe(lambda: 3, status=st, name="c") == 3 and st["c"] == "ok"


def test_build_reports_side_table_status():
    T = _T([["HD1", "2025-01-02", "Hoàn thành", "A", "Bia Tiger", 2, "thùng", 100]])
    S = semantic.build(T, README)
    assert S["status"]["payments"] == "absent" and S["status"]["purchases"] == "absent"
    assert all(v in ("ok", "absent") for v in S["status"].values()), S["status"]


def test_order_time_taken_from_the_creation_moment_column():
    """A POS export writes the day in 'Thời gian' (the dated role) and the moment in 'Thời gian tạo' (no role):
    the order time of day comes from the latter (shift questions need it). A birthday column is never used."""
    df = pd.DataFrame({"Mã HĐ": ["A%d" % (i // 2) for i in range(24)], "Ngày": pd.to_datetime(["2025-01-02"] * 24),
                       "TT": "Hoàn thành", "Khách": "Lan", "Hàng": ["Bia Tiger", "Bia 333"] * 12, "SL": 1,
                       "ĐVT": "lon", "Tiền": 10})
    df["Thời gian tạo"] = pd.to_datetime(["2025-01-02 08:15"] * 16 + ["2025-01-02 15:30"] * 8)
    df["Sinh nhật"] = pd.to_datetime(["1990-05-05 09:00"] * 24)
    S = semantic.build({"ban_hang.csv": df}, README)
    assert S["lines"]["ts"].dt.hour.tolist() == [8] * 16 + [15] * 8
    assert "tod" not in S["lines"] and "tod" not in S["orders"]
    hours = S["orders"].set_index("order_id")["ts"].dt.hour
    assert hours["A0"] == 8 and hours["A11"] == 15
    df2 = df.drop(columns="Thời gian tạo")
    assert (semantic.build({"ban_hang.csv": df2}, README)["lines"]["ts"].dt.hour == 0).all()


def test_staff_name_joined_from_the_staff_list():
    sales = pd.DataFrame({"Mã HĐ": ["A1", "A2"], "Ngày": pd.to_datetime(["2025-01-02"] * 2), "TT": "Hoàn thành",
                          "Khách": "Lan", "Hàng": "Bia Tiger", "SL": 1, "ĐVT": "lon", "Tiền": 10,
                          "Mã nhân viên": ["NV001", "NV002 "]})
    staff = pd.DataFrame({"Mã nhân viên": ["NV001", "NV002"], "Tên nhân viên": ["Bùi Dũng Lan", "Lê An"]})
    S = semantic.build({"ban_hang.csv": sales, "nhan_vien.csv": staff}, README)
    assert S["lines"]["staff"].tolist() == ["NV001", "NV002"]  # the code stays: answers use it
    assert S["lines"]["staff_name"].tolist() == ["Bùi Dũng Lan", "Lê An"]
    assert S["orders"].set_index("order_id")["staff_name"].to_dict() == {"A1": "Bùi Dũng Lan", "A2": "Lê An"}


def test_accented_lookalike_column_names():
    """'Hạng' (customer tier) and 'Hàng' (goods) unaccent to the same key; 'Customer ID' is the customer code."""
    cust = pd.DataFrame({"Customer ID": ["KH1", "KH2"], "ten_kh": ["Lan", "An"], "Hạng": ["thân thiết", "sỉ"]})
    goods = pd.DataFrame({"Hàng": ["Bia"], "Hãng": ["Heineken"], "Phân loại": ["bia"]})
    RL = roles.assign({"khach.xlsx": cust, "hang.xlsx": goods}, "")
    assert RL["khach.xlsx"] == {"Customer ID": "customer_id", "ten_kh": "customer_name", "Hạng": "customer_group"}
    assert RL["hang.xlsx"] == {"Hàng": "product_name", "Hãng": "brand", "Phân loại": "group"}
