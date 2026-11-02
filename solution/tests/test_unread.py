"""A shop whose sales / repair tables are not recognised is "unread" (semantic.unread, --abstain-unread, C2)."""
import pandas as pd

from datamate import semantic
from tests.test_semantic import README, _T

ROWS = [["A", "2025-01-01", "Xong", "An", "Bia Tiger", 1, "lon", 10]]


def test_a_recognised_shop_is_read():
    assert not semantic.unread(semantic.build(_T(ROWS), README))


def test_unknown_column_names_leave_the_shop_unread():
    T = _T(ROWS)
    T["ban_hang.csv"].columns = ["CodeX", "WhenY", "StateZ", "WhoQ", "WhatR", "HowManyS", "PerT", "SumU"]
    assert semantic.unread(semantic.build(T, "# Dữ liệu test\n"))


def test_unread_cases():
    assert semantic.unread({}) and semantic.unread(None)
    assert semantic.unread({"lines": None, "orders": None, "status": {}})
    assert semantic.unread({"lines": None, "orders": pd.DataFrame(), "repairs": None})
    assert not semantic.unread({"lines": None, "orders": None, "repairs": pd.DataFrame({"a": [1]})})  # repair shop
    assert not semantic.unread({"lines": None, "orders": pd.DataFrame({"a": [1]})})  # orders-only book


def test_order_time_is_its_earliest_line_whatever_the_row_order():
    rows = [["A", "2025-06-05", "Xong", "An", "Coca", 1, "lon", 10],   # the June sheet comes first in the file
            ["B", "2025-06-01", "Xong", "Bình", "Coca", 1, "lon", 10],
            ["A", "2025-05-30", "Xong", "An", "Bia Tiger", 1, "lon", 10]]
    O = semantic.build(_T(rows), README)["orders"].set_index("order_id")
    assert str(O.loc["A", "ts"].date()) == "2025-05-30"
