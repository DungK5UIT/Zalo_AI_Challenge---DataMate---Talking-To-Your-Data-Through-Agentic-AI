import pandas as pd

from datamate import helpers as H, semantic
from tests.test_semantic import README, _T

PHARMA_README = README + """
## Cột trong `nhap_hang.csv`
- **Mã phiếu nhập**: mã phiếu nhập
- **Ngày nhập**: ngày nhập
- **Tên hàng**: tên hàng
- **ĐVT**: đơn vị nhập
- **SL**: số lượng nhập
- **Đơn giá**: giá nhập một đơn vị
- **Mã lô**: mã lô
- **Hạn dùng**: hạn sử dụng của lô

## Cột trong `don_lo.csv`
- **Mã HĐ**: mã đơn
- **Mã lô**: mã lô
- **SL**: số lượng bán từ lô (đơn vị cơ bản)
- **SL trả**: số lượng khách trả về lô
"""


def test_lot_table_from_purchases_and_lot_sales():
    rows = [["HD1", "2025-06-02", "Hoàn thành", "Lan", "Panadol hộp 10 vỉ x 10 viên", 5, "viên", 10],
            ["HD2", "2025-06-05", "Hoàn thành", "Hoa", "Panadol hộp 10 vỉ x 10 viên", 2, "viên", 4]]
    T = _T(rows)
    T["nhap_hang.csv"] = pd.DataFrame({"Mã phiếu nhập": ["PN1", "PN2"], "Ngày nhập": pd.to_datetime(["2025-06-01", "2025-06-04"]),
                                       "Tên hàng": ["Panadol hộp 10 vỉ x 10 viên"] * 2, "ĐVT": ["hộp", "hộp"], "SL": [1, 2],
                                       "Đơn giá": [100_000, 110_000], "Mã lô": ["L1", "L2"],
                                       "Hạn dùng": pd.to_datetime(["2026-01-31", "2026-06-30"])})
    T["don_lo.csv"] = pd.DataFrame({"Mã HĐ": ["HD1", "HD2"], "Mã lô": ["L1", "L1"], "SL": [5, 2], "SL trả": [0, 1]})
    S = semantic.build(T, PHARMA_README)
    LOT = S["lots"].set_index("lot")
    assert S["status"]["lots"] == "ok"
    assert LOT.loc["L1", "received"] == 100 and LOT.loc["L1", "sold"] == 7 and LOT.loc["L1", "returned"] == 1
    assert LOT.loc["L1", "remaining"] == 94 and LOT.loc["L2", "remaining"] == 200
    assert LOT.loc["L1", "cost_base"] == 1000 and LOT.loc["L2", "expiry"] == pd.Timestamp("2026-06-30")


def test_warranty_sheet_and_expense_book():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]
    T = _T(rows)
    T["SoNo.xlsx::Bảo hành"] = pd.DataFrame({"Ngày nhận": pd.to_datetime(["2025-03-01"]), "Khách": ["Lan"], "SĐT": ["0901"],
                                              "Máy": ["iPhone 13"], "IMEI": ["351234"], "Ngày mua": pd.to_datetime(["2025-01-02"]),
                                              "Lỗi": ["pin"], "Xử lý": ["thay pin"]})
    T["SoTay_ChiPhi.xlsx"] = pd.DataFrame({"Ngày mua": pd.to_datetime(["2025-01-05", "2025-02-01"]), "Lưu ý": ["điện", "thuê"],
                                           "Tiền chi": [500_000, 3_000_000], "Nhóm": ["điện nước", "mặt bằng"]})
    readme = README + """
## Cột trong `SoTay_ChiPhi.xlsx`
- **Ngày mua**: ngày chi
- **Lưu ý**: ghi chú
- **Tiền chi**: số tiền chi
- **Nhóm**: nhóm chi phí
"""
    S = semantic.build(T, readme)
    W, E = S["warranty"], S["expenses"]
    assert len(W) == 1 and W.loc[0, "imei"] == "351234" and W.loc[0, "bought_ts"] == pd.Timestamp("2025-01-02")
    assert E["amount"].tolist() == [500_000, 3_000_000] and E["group"].tolist() == ["điện nước", "mặt bằng"]
    assert H.expenses(E, H.month(2025, 1)) == 500_000 and H.expenses(None, H.month(2025, 1)) == 0.0
