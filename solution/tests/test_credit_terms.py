import pandas as pd

from datamate import card, semantic
from tests.test_semantic import README, _T


def test_credit_book_joins_due_date_and_term_days_onto_orders():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100],
            ["HD2", "2025-01-03", "Hoàn thành", "Hoa", "Bia Tiger", 5, "lon", 20]]
    T = _T(rows)
    T["SoHanNo.xlsx"] = pd.DataFrame({"Mã đơn hàng": ["HD2"], "Kỳ hạn": [30], "Ngày phải trả": ["2025-02-02"]})
    readme = README + ("\n## Cột trong `SoHanNo.xlsx`\n- **Mã đơn hàng**: mã đơn\n- **Kỳ hạn**: số ngày được nợ\n"
                       "- **Ngày phải trả**: hạn thanh toán\n")
    S = semantic.build(T, readme)
    O = S["orders"].set_index("order_id")
    assert S["status"]["credit_terms"] == "ok"
    assert pd.isna(O.loc["HD1", "due_date"]) and O.loc["HD2", "due_date"] == pd.Timestamp("2025-02-02")
    assert O.loc["HD2", "term_days"] == 30
    caps, _ = card.build(S, T, readme)
    assert caps["debt"][0] is False  # due dates without amounts are not debt records


def test_without_a_credit_book_orders_are_unchanged():
    S = semantic.build(_T([["HD1", "2025-01-02", "Hoàn thành", "Lan", "Bia Tiger", 2, "lon", 100]]), README)
    assert S["status"]["credit_terms"] == "absent" and "due_date" not in S["orders"]
