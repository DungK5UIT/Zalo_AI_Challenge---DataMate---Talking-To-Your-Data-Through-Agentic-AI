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
