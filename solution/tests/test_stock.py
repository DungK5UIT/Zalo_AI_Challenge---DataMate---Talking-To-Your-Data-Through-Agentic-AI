import pandas as pd

from datamate import helpers as H, semantic
from tests.test_semantic import README, _T


def test_factors_from_name():
    assert H.factors_from_name("Panadol Extra hộp 15 vỉ x 12 viên") == {"vi": 12, "hop": 180}
    assert H.factors_from_name("Hapacol 150 hộp 24 gói") == {"hop": 24}
    assert H.factors_from_name("Efticol 0,9% lốc 10 lọ x 10ml") == {"loc": 10}
    assert H.factors_from_name("Otrivin 0,1% xịt mũi chai 10ml") == {}
    assert H.factors_from_name(None) == {}


def test_split_units_and_unit_factor():
    assert H.split_units(97, 6) == [16, 1]
    assert H.split_units(180, 180) == [1, 0]
    assert H.split_units(39.0, 4) == [9, 3]
    assert H.split_units(5, None) is None
    U = pd.DataFrame({"product_key": ["p1", "p1"], "unit": ["hộp", "viên"], "factor": [30.0, 1.0]})
    assert H.unit_factor(U, "p1", "hop") == 30.0 and H.unit_factor(U, "p1", "Viên") == 1.0
    assert H.unit_factor(U, "p1", "vỉ") is None and H.unit_factor(None, "p1", "hộp") is None


def _tables():
    L = pd.DataFrame({"product_key": ["p1"] * 3, "counts": [True, True, False], "qty_base": [2.0, 3.0, 9.0],
                      "ts": pd.to_datetime(["2025-06-02", "2025-06-20", "2025-06-10"])})
    N = pd.DataFrame({"product_key": ["p1", "p1", "p1"], "cancelled": [False, False, True], "qty_base": [10.0, 5.0, 100.0],
                      "ts": pd.to_datetime(["2025-05-01", "2025-06-15", "2025-06-16"])})
    return L, N


def test_stock_at_from_purchases_minus_sales():
    L, N = _tables()
    assert H.stock_at(L, N, "p1", "2025-06-30") == 10.0 + 5.0 - 2.0 - 3.0  # cancelled slip, cancelled order left out
    assert H.stock_at(L, N, "p1", "2025-06-10") == 10.0 - 2.0


def test_stock_at_takes_the_last_day_of_a_period_like_debt_at():
    L, N = _tables()
    assert H.stock_at(L, N, "p1", H.day("2025-06-10")) == 10.0 - 2.0  # a one-day Period: that day
    assert H.stock_at(L, N, "p1", H.up_to("2025-06-10")) == 10.0 - 2.0  # not the 1900 start of H.up_to
    assert H.stock_at(L, N, "p1", H.month(2025, 6)) == 10.0 + 5.0 - 2.0 - 3.0  # end of June, not end of 01/06
    assert H.stock_all(L, N, H.up_to("2025-06-10")).stock.tolist() == [8.0]


def test_stock_at_from_the_report_adjusts_for_later_movements():
    L, N = _tables()
    K = pd.DataFrame({"product_key": ["p1"], "qty_base": [10.0]})  # stock at the end of the last data day
    assert H.stock_at(L, N, "p1", "2025-06-30", K) == 10.0
    assert H.stock_at(L, N, "p1", "2025-06-10", K) == 10.0 - 5.0 + 3.0  # purchase after the day undone, sale after it added back
    assert H.stock_at(L, N, "p2", "2025-06-30", K) == 0.0  # not in the report: purchases minus sales (none)


def test_build_makes_conversions_and_stock_tables():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "thùng", 100],
            ["HD2", "2025-01-03", "Hoàn thành", "Lan", "Bia Tiger", 5, "lon", 20]]
    T = _T(rows)
    T["ton_kho.csv"] = pd.DataFrame({"Tên hàng": ["Bia Tiger"], "ĐVT": ["lon"], "Tồn kho": [70]})
    S = semantic.build(T, README)  # README: Bia Tiger: 1 thùng = 24 lon
    U, K = S["conversions"], S["stock"]
    pk = S["lines"]["product_key"].iloc[0]
    assert H.unit_factor(U, pk, "thùng") == 24.0 and H.unit_factor(U, pk, "lon") == 1.0
    assert K["qty_base"].tolist() == [70.0] and K["product_key"].iloc[0] == pk
    assert H.stock_at(S["lines"], S.get("purchases"), pk, "2025-01-03", K) == 70.0
    assert H.stock_at(S["lines"], S.get("purchases"), pk, "2025-01-02", K) == 75.0
    assert H.split_units(75.0, H.unit_factor(U, pk, "thùng")) == [3, 3]
    assert S["status"]["stock"] == "ok" and S["status"]["conversions"] == "ok"


def test_stock_at_reads_a_ledger():
    K = pd.DataFrame({"product_key": ["p1", "p1", "p1"],
                      "ts": pd.to_datetime(["2025-06-01 00:00", "2025-06-10 09:00", "2025-06-20 00:00"]),
                      "qty_base": [100.0, 80.0, 130.0]})
    assert H.stock_at(None, None, "p1", "2025-06-10", K) == 80.0
    assert H.stock_at(None, None, "p1", "2025-06-30", K) == 130.0
    assert H.stock_at(None, None, "p1", "2025-05-01", K) == 0.0


def test_build_makes_a_lot_ledger_for_a_pharmacy_without_a_stock_report():
    sales = pd.DataFrame({"Mã HĐ": ["HD1", "HD2"], "Ngày": pd.to_datetime(["2025-06-02", "2025-06-05"]), "TT": "Hoàn thành",
                          "Khách": "Lan", "Hàng": "Panadol hộp 10 vỉ x 10 viên", "SL": [5, 2], "ĐVT": "viên", "Tiền": 10})
    recv = pd.DataFrame({"Mã phiếu nhập": ["PN1", "PN2"], "Ngày nhập": pd.to_datetime(["2025-06-01", "2025-06-04"]),
                         "Tên hàng": "Panadol hộp 10 vỉ x 10 viên", "Mã lô": ["L1", "L2"], "Số lượng nhập": [100, 50]})
    lots = pd.DataFrame({"Mã HĐ": ["HD1", "HD2", "HD2"], "Mã lô": ["L1", "L1", "L2"], "Số lượng": [5, 1, 1], "Số lượng trả": [0, 0, 1]})
    readme = README + ("\n## Cột trong `nhap.csv`\n- **Mã phiếu nhập**: mã phiếu nhập\n"
                       "- **Số lượng nhập**: số lượng nhập (đơn vị cơ bản)\n"
                       "\n## Cột trong `don_lo.csv`\n- **Mã HĐ**: mã đơn\n- **Mã lô**: số lô\n"
                       "- **Số lượng**: số lượng bán lấy từ lô (đơn vị cơ bản)\n")
    S = semantic.build({"ban_hang.csv": sales, "nhap.csv": recv, "don_lo.csv": lots}, readme)
    K = S["stock"]
    assert K is not None and "ts" in K, S["status"]
    pk = S["lines"]["product_key"].iloc[0]
    assert H.stock_at(S["lines"], S["purchases"], pk, "2025-06-02", K) == 95.0        # 100 received, 5 sold
    assert H.stock_at(S["lines"], S["purchases"], pk, "2025-06-05", K) == 144.0       # +50, -1 (L1), -(1-1) (L2 returned)


def test_product_name_works_as_a_key_in_the_helpers():
    L, N = _tables()
    N["product_name"], N["qty"], N["amount"] = "Bia Tiger", [1.0, 2.0, 3.0], [10.0, 50.0, 90.0]
    assert H.product_key_of("Bia Tiger", N) == "p1" and H.product_key_of("p2", L, N) == "p2"
    assert H.avg_purchase_price(N, "Bia Tiger", H.month(2025, 6)) == H.avg_purchase_price(N, "p1", H.month(2025, 6))
    U = pd.DataFrame({"product_key": ["p1"], "product_name": ["Bia Tiger"], "unit": ["thùng"], "unit_norm": ["thung"],
                      "factor": [24.0], "source": ["table"]})
    assert H.unit_factor(U, "Bia Tiger", "Thùng") == 24.0
    assert H.stock_at(L, N, "Bia Tiger", "2025-06-30") == H.stock_at(L, N, "p1", "2025-06-30")


def test_purchase_qty_base_uses_the_conversion_table_keyed_by_product_code():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]
    T = _T(rows)
    T["san_pham.csv"] = pd.DataFrame({"Mã hàng": ["SP1"], "Tên hàng": ["Bia Tiger"], "ĐVT": ["lon"]})
    T["don_vi.csv"] = pd.DataFrame({"Mã hàng": ["SP1"], "Đơn vị": ["thùng"], "Hệ số quy đổi": [24]})
    T["nhap_hang.csv"] = pd.DataFrame({"Mã phiếu nhập": ["PN1"], "Ngày nhập": ["2025-01-01"], "Mã hàng": ["SP1"],
                                       "Tên hàng": ["Bia Tiger"], "ĐVT": ["thùng"], "SL": [3], "Đơn giá": [300000],
                                       "Thành tiền": [900000]})
    S = semantic.build(T, README)
    N = S["purchases"]
    assert N is not None and N["qty_base"].tolist() == [72.0]  # 3 thùng x 24, through U although N holds the code
