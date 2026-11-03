"""Property tests that stand in for the 99 % train gate on IR families with fewer than 20 train questions.

Each test name is referenced by tools.xuong.align_train.FAMILY_TESTS; a family is only accepted when every test
listed for it passed in the JUnit report handed to align_train.
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from tools.xuong.ir import IR, Period, Filter
from tools.xuong.ledger import SaleCreated, LineAdded, SaleCancelled, ReturnRecorded
from tools.xuong.oracle import answer
from tools.xuong.compiler import compile_ir
from tools.xuong.mapper import map_program
from tools.xuong.forbidden import Unsupported
from tools.xuong.validator import validate, MATCH
from fixtures import book, write_shop

P = Period("month", (2026, 2))
A = "2026-02-28"
CALENDAR = Path("train/train/calendar.csv").resolve()


def staffed():
    """Fixture book with staff codes and hours so staff/shift/day families have something to rank."""
    b = book()
    staff = {"S1": "NV01", "S2": "NV02", "S3": "NV01", "S4": "NV02", "S5": "NV01", "S0": "NV02"}
    hours = {"S1": "2026-02-01T08:30:00", "S2": "2026-02-28T15:00:00", "S3": "2026-02-10T09:00:00",
             "S4": "2026-02-12T16:00:00", "S5": "2026-03-31T08:00:00", "S0": "2026-01-01T08:00:00"}
    b.events = [replace(e, staff=staff[e.id], ts=hours[e.id]) if isinstance(e, SaleCreated) else e for e in b.events]
    return b


def test_cancel_rate_and_cancelled_count_use_every_order_by_order_date():
    b = staffed()
    # February: S1 (done), S2 (done), S3 (returned later), S4 (cancelled) -> 4 orders, 1 cancelled
    assert answer(IR("cancelled_count", P), b, A)["answer"] == 1
    assert answer(IR("cancel_rate", P, output_shape="percent"), b, A)["answer"] == 25.0
    # a returned order is not a cancelled order (§1)
    b.events.append(ReturnRecorded("R2", "S2", "2026-02-28", "full"))
    assert answer(IR("cancelled_count", P), b, A)["answer"] == 1
    # a cancelled order placed in another period does not count
    b.events += [SaleCreated("SM", "2026-03-02T10:00:00", "5"), LineAdded("LM", "SM", "P2", "1", "gói", "5"),
                 SaleCancelled("CM", "SM", "2026-03-02")]
    assert answer(IR("cancel_rate", P, output_shape="percent"), b, A)["answer"] == 25.0
    assert answer(IR("cancelled_count", Period("month", (2026, 3))), b, "2026-03-31")["answer"] == 1


def test_day_argmax_shift_filter_and_staff_ranking():
    b = staffed()
    assert answer(IR("revenue", P, "argmax", group_by="day", output_shape="date"), b, A) == {"type": "date", "answer": "2026-02-01"}
    assert answer(IR("revenue", P, filters=(Filter("shift", ("afternoon",)),)), b, A)["answer"] == 24000
    assert answer(IR("revenue", P, filters=(Filter("shift", ("morning",)),)), b, A)["answer"] == 150000
    assert answer(IR("revenue", P, "argmax", group_by="staff", output_shape="string"), b, A)["answer"] == "NV01"
    assert answer(IR("revenue", P, "argmax", group_by="customer", output_shape="string"), b, A)["answer"] == "Chị Lan"
    # tie on the measure: code ascending (§9) -- make both days equal
    c = deepcopy(b)
    c.events = [replace(e, amount="24000") if e.id == "L1" else e for e in c.events]
    c.events = [replace(e, id="L2x", amount="0") if e.id == "L2" else e for e in c.events]
    assert answer(IR("revenue", P, "argmax", group_by="day", output_shape="date"), c, A)["answer"] == "2026-02-01"


def test_count_where_over_customers_and_products_and_product_name_filter():
    b = staffed()
    ir = IR("order_count", P, "count_where", group_by="customer", threshold_op="ge", threshold=1)
    assert answer(ir, b, A)["answer"] == 2
    assert answer(replace(ir, threshold=2), b, A)["answer"] == 0
    ir = IR("qty_base", P, "count_where", group_by="product", threshold_op="gt", threshold=2)
    assert answer(ir, b, A)["answer"] == 1
    assert answer(IR("revenue", P, filters=(Filter("product_name", ("Nước cam",)),)), b, A)["answer"] == 168000
    assert answer(IR("gross_profit", P), b, A)["answer"] == 30000
    # lower bounds that include zero-activity objects are refused, not guessed
    with pytest.raises(Unsupported):
        answer(replace(ir, threshold_op="lt"), b, A)


@pytest.mark.parametrize("code,expected", [
    ('''p = H.month(2026, 2)
all_orders = O[H.in_period(O.ts, p)]
cancelled = O[(H.order_status(O.status) == 'cancelled') & H.in_period(O.ts, p)]
rate = H.pct(len(cancelled), len(all_orders))
ANSWER = {"type": "percent", "answer": rate}
''', IR("cancel_rate", P, output_shape="percent")),
    ('''p = H.month(2026, 2)
m = (H.order_status(O.status) == 'cancelled') & H.in_period(O.ts, p)
ANSWER = {"type": "number", "answer": int(m.sum())}
''', IR("cancelled_count", P)),
    ('''p = H.month(2026, 2)
m = L.counts & H.in_period(L.ts, p)
rev = L.loc[m, "amount"].groupby(L.loc[m, "ts"].dt.date).sum()
best_day = rev.idxmax()
ANSWER = {"type": "date", "answer": str(best_day)}
''', IR("revenue", P, "argmax", group_by="day", output_shape="date")),
    ('''p = H.month(2026, 2)
o = O[O.counts & H.in_period(O.ts, p) & O.customer_key.notna()]
cnt = o.groupby("customer_key")["order_id"].nunique()
ANSWER = {"type": "number", "answer": int((cnt >= 12).sum())}
''', IR("order_count", P, "count_where", group_by="customer", threshold_op="ge", threshold=12)),
    ('''p = H.month(2026, 2)
l = L[L.counts & H.in_period(L.ts, p) & L.product_name.notna()]
q = l.groupby(["product_key", "product_name"])["qty_base"].sum().reset_index()
q = q.sort_values(["qty_base", "product_key"], ascending=[False, True])
top3 = q.head(3)["product_name"].tolist()
ANSWER = {"type": "list", "answer": top3}
''', IR("qty_base", P, "topk", group_by="product", k=3, output_shape="list_ordered")),
    ('''p = H.month(2026, 2)
m = O.counts & H.in_period(O.ts, p) & H.shift_mask(O.ts, "afternoon")
ANSWER = {"type": "number", "answer": int(round(O.loc[m, "revenue"].sum()))}
''', IR("revenue", P, filters=(Filter("shift", ("afternoon",)),))),
    ('''p = H.month(2026, 2)
l = L[L.counts & H.in_period(L.ts, p)]
revenue = l["amount"].sum()
cost = (l["qty"] * l["cost"]).sum()
gross_profit = revenue - cost
ANSWER = {"type": "number", "answer": int(round(gross_profit))}
''', IR("gross_profit", P)),
    ('''p = H.month(2026, 2)
m = L.counts & H.in_period(L.ts, p)
total_rev = L.loc[m, "amount"].sum()
group_rev = L.loc[m & (L.group == "đá xay"), "amount"].sum()
pct = H.pct(group_rev, total_rev)
ANSWER = {"type": "percent", "answer": pct}
''', IR("revenue", P, "share_percent", filters=(Filter("group", ("đá xay",)),), output_shape="percent")),
    ('''p = H.month(2026, 2)
o = O[O.counts & H.in_period(O.ts, p)]
revenue = o["revenue"].sum()
n_orders = o["order_id"].nunique()
avg = revenue / n_orders
ANSWER = {"type": "number", "answer": int(round(avg))}
''', IR("avg_order_value", P)),
    ('''day = H.up_to("2026-02-28")
debt = H.debt_at(O, P, day)
ANSWER = {"type": "number", "answer": int(round(debt["owed"].sum()))}
''', IR("debt_at", Period("up_to", ("2026-02-28",)))),
    ('''p = H.month(2026, 2)
ANSWER = {"type": "number", "answer": int(round(H.purchase_spend(N, p)))}
''', IR("purchase_spend", P)),
    ('''p = H.month(2026, 2)
o = O[O.counts & H.in_period(O.ts, p) & (O.revenue >= 270000)]
ANSWER = {"type": "number", "answer": int(len(o))}
''', IR("revenue", P, "count_where", group_by="order", threshold_op="ge", threshold=270000)),
])
def test_mapper_idioms(code, expected):
    assert map_program(code) == expected
    compile(compile_ir(expected), "<compiled>", "exec")


def test_mapper_rejects_label_fitting_shapes():
    bad = ['''p = H.month(2026, 2)
m = L.counts & H.in_period(L.ts, p)
ANSWER = {"type": "number", "answer": int(len(L[m]))}
''',  # len of a line table is not an order count
           '''p = H.month(2026, 2)
m = (H.order_status(O.status) == 'cancelled') & H.in_period(O.ts, p)
ANSWER = {"type": "percent", "answer": int(m.sum())}
''',  # declared type does not fit the measure
           '''p = H.month(2026, 2)
o = O[O.counts & H.in_period(O.ts, p) & O.customer_key.notna()]
ANSWER = {"type": "number", "answer": int(round(o.revenue.sum()))}
''',  # notna changes the population of a revenue total
           '''p = H.month(2026, 2)
cod = O[O.counts & H.in_period(O.ts, p) & (O.payment_method == 'cod')].revenue.sum()
cash = O[O.counts & H.in_period(O.ts, p) & (O.payment_method == 'cash')].revenue.sum()
ANSWER = {"type": "list", "answer": [int(cod), int(cash)]}
''']  # multi-part answers are not an IR shape yet
    for code in bad:
        with pytest.raises(Unsupported):
            map_program(code)


@pytest.mark.parametrize("ir", [
    IR("cancel_rate", P, output_shape="percent"),
    IR("cancelled_count", P),
    IR("revenue", P, "argmax", group_by="day", output_shape="date"),
    IR("revenue", P, "argmax", group_by="staff", output_shape="string"),
    IR("revenue", P, "argmax", group_by="customer", output_shape="string"),
    IR("order_count", P, "count_where", group_by="customer", threshold_op="ge", threshold=1),
    IR("qty_base", P, "count_where", group_by="product", threshold_op="gt", threshold=2),
    IR("revenue", P, filters=(Filter("shift", ("afternoon",)),)),
    IR("revenue", P, filters=(Filter("product_name", ("Nước cam",)),)),
    IR("gross_profit", P),
    IR("revenue", P, "share_percent", filters=(Filter("channel", ("Online",)),), output_shape="percent"),
    IR("revenue", P, "pct_change", comparison=Period("month", (2026, 1)), output_shape="percent"),
    IR("revenue", P, "diff", comparison=Period("month", (2026, 1))),
    IR("qty_base", P, "argmax", group_by="product", output_shape="string"),
    IR("revenue", P, "topk", group_by="customer", k=2, output_shape="list_ordered"),
])
def test_real_loader_new_families(tmp_path, ir):
    b = staffed()
    shop = write_shop(b, tmp_path / "shop", duplicate=True, blanks=True, shuffled=True)
    r = validate(ir, b, shop, tmp_path / "cache", CALENDAR, A)
    assert r.status == MATCH, r


def test_filter_on_unrecorded_field_is_unanswerable():
    """§7: a filter (or grouping) on a field the book does not record cannot be answered, whatever the metric.
    Found in pilot P2: one-channel shops write no channel column, yet a channel filter was answered."""
    b = staffed()
    for field, value in (("channel", "Online"), ("payment", "Tiền mặt"), ("staff", "NV01")):
        ok = answer(IR("revenue", P, filters=(Filter(field, (value,)),)), b, A)
        assert ok["type"] != "unanswerable", (field, ok)
        cut = replace(b, recorded=b.recorded - {field})
        assert answer(IR("revenue", P, filters=(Filter(field, (value,)),)), cut, A)["type"] == "unanswerable"
        assert answer(IR("cancel_rate", P, filters=(Filter(field, (value,)),), output_shape="percent"), cut, A)["type"] == "unanswerable"
    cut = replace(b, recorded=b.recorded - {"staff"})
    assert answer(IR("revenue", P, aggregation="argmax", group_by="staff", output_shape="string"), cut, A)["type"] == "unanswerable"
