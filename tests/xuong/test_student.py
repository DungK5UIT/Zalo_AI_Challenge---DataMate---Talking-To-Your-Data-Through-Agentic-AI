"""Student-style programs (tools/xuong/student.py) give the oracle's answer through the REAL loader, and their
unanswerable guard fires exactly when the book lacks what the question needs."""
from dataclasses import replace
from pathlib import Path

import pytest

from tools.xuong.ir import IR, Period, Filter
from tools.xuong.oracle import answer
from tools.xuong.student import compile_student
from tools.xuong.validator import prepare, run, is_correct
from test_families import staffed, P, A, CALENDAR
from fixtures import write_shop

IRS = [
    IR("revenue", P), IR("order_count", P), IR("customer_count", P), IR("avg_order_value", P), IR("qty_base", P),
    IR("cancel_rate", P, output_shape="percent"), IR("cancelled_count", P), IR("gross_profit", P),
    IR("revenue", P, "argmax", group_by="day", output_shape="date"),
    IR("revenue", P, "argmax", group_by="staff", output_shape="string"),
    IR("revenue", P, "argmax", group_by="customer", output_shape="string"),
    IR("order_count", P, "count_where", group_by="customer", threshold_op="ge", threshold=1),
    IR("qty_base", P, "count_where", group_by="product", threshold_op="gt", threshold=2),
    IR("revenue", P, filters=(Filter("shift", ("afternoon",)),)),
    IR("revenue", P, filters=(Filter("product_name", ("Nước cam",)),)),
    IR("revenue", P, filters=(Filter("channel", ("Online",), "not_in"),)),
    IR("revenue", P, "share_percent", filters=(Filter("channel", ("Online",)),), output_shape="percent"),
    IR("revenue", P, "pct_change", comparison=Period("month", (2026, 1)), output_shape="percent"),
    IR("revenue", P, "diff", comparison=Period("month", (2026, 1))),
    IR("qty_base", P, "argmax", group_by="product", output_shape="string"),
    IR("revenue", P, "topk", group_by="customer", k=2, output_shape="list_ordered"),
    IR("revenue", P, "mean_per", mean_per="day"),
]


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    b = staffed()
    d = tmp_path_factory.mktemp("student")
    path = write_shop(b, d / "shop", duplicate=True, blanks=True, shuffled=True)
    return b, prepare(path, d / "cache")


@pytest.mark.parametrize("ir", IRS, ids=lambda ir: ir.family)
def test_student_program_matches_oracle_on_real_loader(shop, ir):
    b, biz = shop
    expected = answer(ir, b, A)
    code = compile_student(ir, "L")
    assert "MissingData" not in code and "def " not in code and len(code.splitlines()) <= 14, code
    actual, stdout, error = run(code, biz["pickle"], str(CALENDAR), A, semantic_path=biz["semantic"], question="q")
    assert not error and is_correct(actual, expected), (expected, actual, error, code)


def test_unanswerable_guard_fires_only_on_missing_data(shop):
    b, biz = shop
    # period before the data: the guard fires; inside the data: it does not
    early = IR("revenue", Period("month", (2020, 1)))
    code = compile_student(early, "L", unanswerable=answer(early, b, A)["reason"])
    actual, _, error = run(code, biz["pickle"], str(CALENDAR), A, semantic_path=biz["semantic"], question="q")
    assert actual["type"] == "unanswerable" and not error
    inside = IR("revenue", P)
    code = compile_student(inside, "L", unanswerable="§7: period is entirely outside recorded coverage")
    actual, _, error = run(code, biz["pickle"], str(CALENDAR), A, semantic_path=biz["semantic"], question="q")
    assert actual["type"] == "number" and is_correct(actual, answer(inside, b, A))
