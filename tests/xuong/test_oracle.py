from copy import deepcopy
from dataclasses import replace
from datetime import date
import json
import random

import pytest

from tools.xuong.ir import IR, Period, Filter, Exclusion
from tools.xuong.ledger import (Ledger, SaleCreated, LineAdded, SaleCancelled, ReturnRecorded,
                                DebtSettled, StockAdjusted, StockReceived, money)
from tools.xuong.invariants import errors
from tools.xuong.oracle import answer
from tools.xuong.forbidden import Unsupported, check
from tools.xuong.periods import resolve
from fixtures import book

P = Period("month", (2026, 2))
A = "2026-02-28"


def value(b, metric="revenue", **kwargs):
    return answer(IR(metric, P, **kwargs), b, A)["answer"]


def test_hand_computed_totals():
    b = book()
    assert not errors(b)
    assert value(b) == 174000  # voucher/order-total does not reduce revenue
    assert value(b, "order_count") == 2
    assert value(b, "customer_count") == 2  # same display name, two customer codes
    assert value(b, "qty_base") == 16
    assert value(b, "qty_in_unit", unit="chai") == 14
    assert value(b, "gross_profit") == 30000
    assert value(b, "net_profit") == 29000
    assert value(b, "avg_order_value") == 87000
    assert value(b, "debt_added") == 96000
    assert value(b, "debt_repaid") == 12000
    assert answer(IR("purchase_spend", Period("month", (2026, 1))), b, A)["answer"] == 1200000
    assert answer(IR("debt_at", Period("up_to", (A,))), b, A)["answer"] == 170000


def test_cancel_valid_partial_return_and_future_status():
    b = book()
    baseline = value(b)
    b.events += [SaleCreated("SX", "2026-02-05", "99"), LineAdded("LX", "SX", "P2", "1", "gói", "99", "1")]
    assert value(b) == baseline + 99
    b.events.append(ReturnRecorded("RX", "SX", "2026-05-01", "partial"))
    assert value(b) == baseline  # even when return is later than as-of
    b.events[-1] = SaleCancelled("CX", "SX", "2026-02-05")
    assert value(b) == baseline


def test_split_line_and_convert_unit_and_shuffle():
    b = book()
    expected = [value(b, m) for m in ("revenue", "order_count", "qty_base", "gross_profit")]
    i = next(i for i, e in enumerate(b.events) if e.id == "L1")
    line = b.events.pop(i)
    b.events.extend([replace(line, id="L1a", qty="6", unit="chai", amount="72000", cost="10000"),
                     replace(line, id="L1b", qty="6", unit="chai", amount="72000", cost="10000")])
    for seed in range(10):
        random.Random(seed).shuffle(b.events)
        assert [value(b, m) for m in ("revenue", "order_count", "qty_base", "gross_profit")] == expected


def test_outside_period_and_debt_payment_not_revenue():
    b = book()
    baseline = value(b)
    b.events += [SaleCreated("SX", "2026-03-01T00:00:00", "999"), LineAdded("LX", "SX", "P1", "1", "chai", "999", "1"),
                 DebtSettled("PAYX", "S1", "2026-02-20", "1")]
    assert value(b) == baseline


@pytest.mark.parametrize("kind,args,as_of,expected", [
    ("this_week", (), "2026-03-02", ("2026-03-02", "2026-03-03")),
    ("last_week", (), "2026-03-02", ("2026-02-23", "2026-03-02")),
    ("prev_month_same_days", (), "2026-03-31", ("2026-02-01", "2026-03-01")),
    ("month", (2024, 2), "2026-03-31", ("2024-02-01", "2024-03-01")),
    ("month_no_year", (12,), "2026-03-31", ("2025-12-01", "2026-01-01")),
    ("quarter_no_year", (4,), "2026-03-31", ("2025-10-01", "2026-01-01")),
    ("range", ("2026-02-01", "2026-02-28"), A, ("2026-02-01", "2026-03-01")),
])
def test_period_boundaries(kind, args, as_of, expected):
    assert resolve(Period(kind, args), as_of) == tuple(date.fromisoformat(x) for x in expected)


def test_threshold_inclusive_and_strict():
    b = book()
    assert value(b, aggregation="count_where", group_by="order", threshold_op="gt", threshold=24000) == 1
    assert value(b, aggregation="count_where", group_by="order", threshold_op="ge", threshold=24000) == 2


def test_shares_comparisons_ranking():
    b = book()
    ir = IR("revenue", P, "share_percent", filters=(Filter("channel", ("Online",)),), output_shape="percent")
    assert answer(ir, b, A)["answer"] == 13.79
    assert answer(replace(ir, exclusions=(Exclusion(Filter("product", ("P2",)), "numerator"),)), b, A)["answer"] == 13.79
    ir = IR("revenue", P, "diff", comparison=Period("month", (2026, 1)))
    assert answer(ir, b, A)["answer"] == 162000
    assert answer(IR("qty_base", P, "topk", group_by="product", k=3, output_shape="list_ordered"), b, A)["answer"] == ["Nước cam", "Bánh gạo"]


def test_missing_data_not_zero():
    b = book()
    for capability, metric in (("cost", "gross_profit"), ("expenses", "net_profit"), ("payments", "debt_added")):
        c = deepcopy(b)
        c.recorded.remove(capability)
        assert answer(IR(metric, P), c, A)["type"] == "unanswerable"
    b.recorded.remove("channel")
    assert answer(IR("revenue", P, filters=(Filter("channel", ("Online",)),)), b, A)["type"] == "unanswerable"
    assert answer(IR("revenue", Period("month", (2025, 1))), b, A)["type"] == "unanswerable"
    assert answer(IR("revenue", Period("day", ("2026-02-02",))), b, A)["answer"] == 0


def test_stock_identity_and_ids():
    b = book()
    assert b.stock("P1", A) == 85
    b.events.append(StockAdjusted("ADJ", "2026-02-10", "P1", "-3", "Hư hỏng được ghi rõ"))
    assert b.stock("P1", A) == 82
    b.events.append(LineAdded("BAD", "MISSING", "P1", "1", "chai", "1"))
    assert any("dangling sale" in s for s in errors(b))


def test_ir_json_hash_and_unsupported():
    a = IR("revenue", P, filters=(Filter("product", ("P1",)),))
    b = replace(a, period=Period("month", (2025, 1)), filters=(Filter("product", ("P2",)),))
    assert IR.from_dict(json.loads(a.to_json())) == a
    assert a.ir_hash != b.ir_hash and a.skeleton_hash == b.skeleton_hash
    assert replace(a, exclusions=(Exclusion(Filter("product", ("P1",)), "numerator"),)).skeleton_hash != a.skeleton_hash
    assert Ledger.from_dict(book().to_dict()).to_dict() == book().to_dict()
    c = replace(a, filters=(Filter("group", ("B", "A")), Filter("channel", ("Online",))))
    d = replace(c, filters=(Filter("channel", ("Online",)), Filter("group", ("A", "B"))))
    assert c.ir_hash == d.ir_hash and c.skeleton_hash == d.skeleton_hash
    assert check(IR("stock_at", Period("up_to")))
    with pytest.raises(Unsupported):
        answer(IR("revenue", P, "mean_per", mean_per="weekday-occurrence"), book(), A)


def test_weighted_cost_is_not_average_of_prices_or_profit_recomputation():
    b = book()
    b.events.append(StockReceived("N2L1", "N2", "2026-02-01T09:00:00", "P1", "300", "6000000", "6000000"))
    assert b.weighted_cost("P1", "2026-02-01T08:00:00") == 10000
    assert b.weighted_cost("P1", "2026-02-01T10:00:00") == 17500
    assert value(b, "gross_profit") == 30000  # recorded line costs remain authoritative


def test_half_up_and_invalid_periods():
    from tools.xuong.oracle import rounded
    assert rounded("2.5") == 3 and rounded("-2.5") == -3
    assert check(IR("revenue", Period("month", (2026, 13))))
    assert check(IR("revenue", Period("unknown")))


def test_oracle_independence():
    import ast
    from pathlib import Path
    for name in ("oracle", "ledger", "invariants", "periods", "ir", "forbidden"):
        tree = ast.parse(Path(f"tools/xuong/{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(not a.name.startswith("datamate") for a in node.names)
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("datamate")
