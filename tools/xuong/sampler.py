"""Sample IRs that are meaningful for one clean ledger (P2/P3).

Only `forbidden.check` decides what is in scope; the sampler proposes, it never special-cases shops or answers.
Values (products, groups, periods, thresholds) come from the ledger vocabulary so questions are grounded.
"""
from collections import Counter
from datetime import date, timedelta
import random

from .ir import IR, Period, Filter, Exclusion
from .forbidden import check
from .ledger import SaleCreated, LineAdded, money
from .periods import day

SALES_METRICS = ["revenue"] * 6 + ["order_count"] * 3 + ["qty_base"] * 2 + ["customer_count", "avg_order_value",
                                                                             "gross_profit", "cancel_rate", "cancelled_count", "qty_in_unit"]
SIDE_METRICS = ["purchase_spend", "debt_at", "debt_added", "debt_repaid", "net_profit"]
FILTER_FIELDS = ["product_name", "group", "channel", "payment", "staff", "customer_group", "shift"]


def vocabulary(book):
    """Distinct values per filter field, as the ledger spells them."""
    products = {p.id: p for p in book.products}
    v = {"product_name": Counter(), "group": Counter(), "channel": Counter(), "payment": Counter(),
         "staff": Counter(), "customer_group": Counter(), "base_unit": Counter(), "shift": Counter({"morning": 1, "afternoon": 1})}
    sales = book.sales()
    for e in book.events:
        if isinstance(e, SaleCreated):
            for key in ("channel", "payment", "staff"):
                if getattr(e, key):
                    v[key][getattr(e, key)] += 1
            if e.customer and e.customer_group:
                v["customer_group"][e.customer_group] += 1
        elif isinstance(e, LineAdded):
            p = products[e.product]
            if not p.fee:
                v["product_name"][p.name] += 1
                v["base_unit"][p.base_unit] += 1
            if p.group:
                v["group"][p.group] += 1
    recorded_as = {"product_name": "product", "group": "group", "base_unit": "base_unit", "channel": "channel", "payment": "payment",
                   "staff": "staff", "customer_group": "customer_group", "shift": "shift"}
    return {k: ([x for x, _ in c.most_common()] if recorded_as[k] in book.recorded else []) for k, c in v.items()}


def order_values(book):
    statuses, totals = book.statuses(), Counter()
    sales = book.sales()
    for e in book.events:
        if isinstance(e, LineAdded) and statuses[sales[e.sale_id].id] not in {"cancelled", "returned"}:
            totals[e.sale_id] += money(e.amount)
    return sorted(totals.values())


def months_in(book):
    s, e = day(book.coverage_start), day(book.coverage_end)
    out, cur = [], date(s.year, s.month, 1)
    while cur <= e:
        out.append((cur.year, cur.month))
        cur = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    return out


def sample_period(book, as_of, rng, balance=False):
    """§2 forms that fall inside coverage for the given as-of date (balances use up_to)."""
    if balance:
        return Period("up_to", (rng.choice([as_of, (day(as_of) - timedelta(days=rng.randint(1, 20))).isoformat()]),))
    months = [m for m in months_in(book) if date(m[0], m[1], 1) <= day(as_of)]
    a = day(as_of)
    choices = [lambda: Period("month", rng.choice(months)),
               lambda: Period("month", rng.choice(months)),
               lambda: Period("month_no_year", (rng.choice(months)[1],)),
               lambda: Period("this_month"), lambda: Period("last_month"), lambda: Period("this_week"),
               lambda: Period("last_week"), lambda: Period("yesterday"), lambda: Period("today"),
               lambda: Period("last_n_days", (rng.choice([7, 10, 14, 30]),)),
               lambda: Period("year_to_date"),
               lambda: Period("quarter", (a.year if a.month > 3 else a.year - 1, rng.randint(1, max(1, (a.month - 1) // 3) if a.month > 3 else 4))),
               lambda: Period("day", ((a - timedelta(days=rng.randint(0, 40))).isoformat(),))]
    def rng_range():
        start = a - timedelta(days=rng.randint(5, 60))
        return Period("range", (start.isoformat(), (start + timedelta(days=rng.randint(2, 20))).isoformat()))
    choices.append(rng_range)
    return rng.choice(choices)()


def sample_as_of(book, rng):
    s, e = day(book.coverage_start), day(book.coverage_end)
    if (e - s).days < 40:
        return e.isoformat()
    return (e - timedelta(days=rng.randint(0, min(45, (e - s).days // 3)))).isoformat()


def sample_filters(vocab, rng, n=1, fields=FILTER_FIELDS):
    out = []
    for field in rng.sample(fields, k=min(n, len(fields))):
        values = vocab.get(field) or []
        if not values:
            continue
        k = 1 if rng.random() < .8 else min(2, len(values))
        out.append(Filter(field, tuple(rng.sample(values, k)), "in" if rng.random() < .9 else "not_in"))
    return tuple(out)


def sample_ir(book, as_of, rng, vocab=None, values=None):
    """One meaningful IR for this book, or None when the draw is out of scope (caller redraws)."""
    vocab = vocab if vocab is not None else vocabulary(book)
    metric = rng.choice(SALES_METRICS if rng.random() < .85 else SIDE_METRICS)
    agg_roll = rng.random()
    kw = {}
    if metric in SIDE_METRICS:
        period = sample_period(book, as_of, rng, balance=metric == "debt_at")
        if metric == "net_profit":
            period = Period("month", rng.choice([m for m in months_in(book) if date(m[0], m[1], 1) <= day(as_of)]))
        ir = IR(metric, period)
    else:
        period = sample_period(book, as_of, rng)
        filters = sample_filters(vocab, rng, n=rng.choice([0, 0, 0, 1, 1, 2])) if metric not in {"cancel_rate", "cancelled_count"} \
            else sample_filters(vocab, rng, n=rng.choice([0, 0, 1]), fields=["channel", "payment", "staff", "customer_group"])
        if metric == "qty_in_unit":
            kw["unit"] = rng.choice(vocab["base_unit"]) if vocab["base_unit"] else None
        if metric in {"cancel_rate", "cancelled_count", "qty_in_unit", "customer_count", "avg_order_value", "gross_profit"} or agg_roll < .45:
            ir = IR(metric, period, filters=filters, output_shape="percent" if metric == "cancel_rate" else "number", **kw)
        elif agg_roll < .55 and metric == "revenue":
            comparison = {"this_month": Period("prev_month_same_days"), "last_month": None}.get(period.kind, "same_kind")
            if comparison == "same_kind":
                if period.kind == "month":
                    y, m = period.args
                    comparison = Period("month", (y - (m == 1), m - 1 or 12))
                elif period.kind == "quarter":
                    y, q = period.args
                    comparison = Period("quarter", (y - (q == 1), q - 1 or 4))
                else:
                    comparison = None
            if comparison is None:
                return None
            kind = rng.choice(["pct_change", "diff"])
            ir = IR(metric, period, kind, filters=filters, comparison=comparison, output_shape="percent" if kind == "pct_change" else "number")
        elif agg_roll < .65 and metric == "revenue":
            num = sample_filters(vocab, rng, n=1, fields=["group", "channel", "payment", "product_name", "customer_group", "staff"])
            if not num:
                return None
            exclusions = ()
            if rng.random() < .25 and vocab["product_name"]:
                exclusions = (Exclusion(Filter("product_name", (rng.choice(vocab["product_name"]),)), rng.choice(["both", "numerator"])),)
            ir = IR(metric, period, "share_percent", filters=num, exclusions=exclusions, output_shape="percent")
        elif agg_roll < .72 and metric == "revenue":
            ir = IR(metric, period, "mean_per", filters=filters, mean_per=rng.choice(["order", "day", "customer"]))
        elif agg_roll < .82 and metric in {"revenue", "order_count"}:
            values = values if values is not None else order_values(book)
            if not values:
                return None
            if rng.random() < .7:
                threshold = int(rng.choice(values[len(values) // 4: 3 * len(values) // 4 + 1] or values))
                threshold = int(round(threshold, -3)) if threshold >= 10000 else threshold
                ir = IR("revenue", period, "count_where", filters=filters, group_by="order",
                        threshold_op=rng.choice(["gt", "ge", "lt", "le"]), threshold=threshold)
            else:
                ir = IR("order_count", period, "count_where", filters=filters, group_by=rng.choice(["customer", "product"]),
                        threshold_op=rng.choice(["gt", "ge"]), threshold=rng.randint(1, 4))
        else:
            group_by = rng.choice(["product", "product", "customer", "staff", "day"])
            metric = {"product": rng.choice(["qty_base", "qty_base", "revenue", "gross_profit"]), "customer": "revenue",
                      "staff": "revenue", "day": rng.choice(["revenue", "order_count"])}[group_by]
            if rng.random() < .5:
                ir = IR(metric, period, "argmax", filters=filters, group_by=group_by,
                        output_shape="date" if group_by == "day" else "string")
            else:
                ir = IR(metric, period, "topk", filters=filters, group_by=group_by, k=rng.choice([2, 3, 3, 5]), output_shape="list_ordered")
    if check(ir):
        return None
    return ir


def unanswerable_ir(book, as_of, rng, vocab=None):
    """An IR whose answer the book cannot support (§7): unrecorded field/book, or a period before the data."""
    vocab = vocab if vocab is not None else vocabulary(book)
    missing_fields = [f for f in ("channel", "payment", "staff", "customer_group", "cost", "expenses", "payments", "purchases")
                      if f not in book.recorded]
    roll = rng.random()
    if missing_fields and roll < .7:
        f = rng.choice(missing_fields)
        period = sample_period(book, as_of, rng)
        if f == "cost":
            return IR("gross_profit", period), "§7: giá vốn không được ghi"
        if f == "expenses":
            months = [m for m in months_in(book) if date(m[0], m[1], 1) <= day(as_of)]
            return IR("net_profit", Period("month", rng.choice(months))), "§7: không có sổ chi phí"
        if f == "payments":
            return IR(rng.choice(["debt_repaid", "debt_added"]), period), "§7: không ghi khoản thu / trả nợ"
        if f == "purchases":
            return IR("purchase_spend", period), "§7: không có phiếu nhập"
        placeholder = {"channel": "Online", "payment": "Chuyển khoản", "staff": "NV01", "customer_group": "Khách sỉ"}[f]
        return IR("revenue", period, filters=(Filter(f, (placeholder,)),)), f"§7: sổ không ghi {f}"
    start = day(book.coverage_start)
    before = date(start.year - (start.month <= 2), (start.month - 2) % 12 + 1, 1)
    return IR(rng.choice(["revenue", "order_count"]), Period("month", (before.year, before.month))), "§7: kỳ hoàn toàn ngoài khoảng dữ liệu"
