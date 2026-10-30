import pandas as pd

from datamate import helpers as H, semantic
from tests.test_semantic import README, _T

PHONE_README = README + """
## Cột trong `so_ban.csv`
- **Ngày**: ngày bán
- **STT**: số thứ tự đơn (hoá đơn) trong sổ
- **Khách**: tên khách (khách không lưu: khách lẻ)
- **Hàng**: hàng bán
- **IMEI**: IMEI của máy bán, dòng 2 máy ghi 2 số cách nhau " / "
- **SL**: số lượng
- **Thành tiền**: thành tiền của dòng
- **Bớt**: tiền bớt cho cả đơn (trống: không bớt)
- **Thu máy cũ**: tiền thu máy cũ của khách, trừ vào tiền đơn (trống: không thu máy)
- **Khách trả**: số tiền khách trả cho cả đơn, đã trừ bớt và thu máy cũ
- **Ghi chú**: ghi chú của đơn; đơn khách trả lại hàng ghi ở đây

## Quy ước
- **Đơn**: các dòng cùng **STT** là một đơn.
- **Đơn khách trả lại**: **Ghi chú** của đơn ghi khách trả lại.
"""


def _phone_book():
    return {"so_ban.csv": pd.DataFrame({
        "STT": [1, 2, 3], "Ngày": pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-04"]),
        "Khách": ["Lan 0901", "Hoa 0902", "Minh 0903"], "Hàng": ["iPhone 13 128GB", "Samsung A15", "Củ sạc 20W"],
        "IMEI": ["351234", "352222 / 352223", None], "SL": [1, 2, 1], "Thành tiền": [15_000_000, 9_000_000, 300_000],
        "Bớt": [500_000, 0, 0], "Thu máy cũ": [3_000_000, 0, 0], "Khách trả": [11_500_000, 9_000_000, 300_000],
        "Ghi chú": [None, "khách mang trả", None]})}


def test_phone_book_trade_in_imei_order_total_and_payments():
    S = semantic.build(_phone_book(), PHONE_README)
    L, O, P = S["lines"], S["orders"].set_index("order_id"), S["payments"]
    assert L["imei"].tolist()[:2] == ["351234", "352222 / 352223"]
    assert O["status"].tolist() == ["done", "returned", "done"]  # the note says the customer brought it back
    assert O.loc[O.index[0], "trade_in"] == 3_000_000 and O.loc[O.index[2], "trade_in"] == 0
    assert O.loc[O.index[0], "order_total"] == 11_500_000  # no debt column: paid in full
    assert S["status"]["order_total"] == "paid + debt"
    assert P is not None and len(P) == 3 and float(P["amount"].sum()) == 20_800_000
    assert H.debt_at(S["orders"], P, "2025-01-10").empty


def test_trade_in_book_joins_onto_orders():
    T = _phone_book()
    T["so_ban.csv"] = T["so_ban.csv"].drop(columns=["Thu máy cũ"])
    T["ThuMayCu.xlsx"] = pd.DataFrame({"Ngày": pd.to_datetime(["2025-01-02"]), "Khách": ["Lan 0901"], "Máy thu": ["iPhone X"],
                                       "Giá thu": [3_000_000], "Trừ vào (STT sổ bán)": [1]})
    readme = PHONE_README.replace("- **Thu máy cũ**: tiền thu máy cũ của khách, trừ vào tiền đơn (trống: không thu máy)\n", "") + """
## Cột trong `ThuMayCu.xlsx`
- **Ngày**: ngày thu
- **Khách**: tên khách
- **Máy thu**: máy thu
- **Giá thu**: tiền thu máy cũ
- **Trừ vào (STT sổ bán)**: số thứ tự đơn bán được trừ
"""
    S = semantic.build(T, readme)
    O = S["orders"].set_index("order_id")
    assert S["status"]["trade_in"] == "ok"
    assert O["trade_in"].tolist() == [3_000_000, 0, 0]


def test_paid_and_debt_columns_give_order_total_and_payments():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]
    T = _T(rows)
    T["don_hang.csv"] = pd.DataFrame({"Mã đơn hàng": ["HD1"], "Ngày": pd.to_datetime(["2025-01-02"]), "Khách đã trả": [60],
                                      "Còn nợ": [40]})
    S = semantic.build(T, README)
    O = S["orders"].set_index("order_id")
    assert O.loc["HD1", "order_total"] == 100 and S["payments"]["amount"].tolist() == [60]
    d = H.debt_at(S["orders"], S["payments"], "2025-01-05")
    assert d["owed"].tolist() == [40]


def test_sheet_footer_rows_are_dropped_and_toppings_are_portions():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Trà sữa (M) + Trân châu đen (7.000đ)", 1, "ly", 37000],
            [None, None, "Ghi chú: số liệu ghi tay", None, None, None, None, None]]
    S = semantic.build(_T(rows), README)
    L = S["lines"]
    assert len(L) == 2 and L["product_name"].notna().all()
    top = L[L["product_name"].str.contains("Trân châu")].iloc[0]
    assert top["unit"] == "phần" and top["amount"] == 7000
