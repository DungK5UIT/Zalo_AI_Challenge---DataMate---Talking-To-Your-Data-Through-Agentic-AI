"""Independent oracle: stdlib + clean ledger only. No datamate imports, even indirectly."""
from dataclasses import replace
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta
import operator

from .forbidden import require, Unsupported
from .invariants import require as require_book
from .ledger import LineAdded, PaymentReceived, StockReceived, ExpenseRecorded, money
from .periods import resolve, day

ZERO = Decimal(0)
MONEY = {"revenue", "gross_profit", "net_profit", "purchase_spend", "debt_at", "debt_added", "debt_repaid", "avg_order_value"}


class Unanswerable(ValueError):
    pass


def rounded(value, places=0):
    """§9: decimal half-up for money and explicit decimal rounding for numeric output."""
    n = money(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return int(n) if places == 0 else float(n)


def _rows(book, ir, period, as_of, calendar, side="numerator"):
    """§1, §3, §8: whole-order eligibility, order date, identified customers and base units."""
    s, e = resolve(period, as_of, calendar)
    products, sales, statuses = {p.id: p for p in book.products}, book.sales(), book.statuses()
    filters = ir.denominator_filters if side == "denominator" else ir.filters
    exclusions = [x.predicate for x in ir.exclusions if x.scope in {"both", "whole", side}]
    if ir.metric == "qty_in_unit":
        from .ir import Filter
        filters = (*filters, Filter("base_unit", (ir.unit,)))
    needed = {"product" if f.field == "product_name" else f.field for f in (*filters, *exclusions)}
    needed |= {ir.group_by} if ir.group_by and ir.group_by not in {"order", "day"} else set()
    if not needed <= book.recorded:
        raise Unanswerable("§7: required filter/group field not recorded: " + ", ".join(sorted(needed - book.recorded)))
    rows = []
    for line in book.events:
        if not isinstance(line, LineAdded):
            continue
        sale, product = sales[line.sale_id], products[line.product]
        if statuses[sale.id] in {"cancelled", "returned"} or not s <= day(sale.ts) < e:
            continue
        hour = datetime.fromisoformat(sale.ts).hour
        row = {"product": product.id, "product_name": product.name, "group": product.group,
               "base_unit": product.base_unit, "active_ingredient": product.active_ingredient,
               "order": sale.id, "day": day(sale.ts).isoformat(), "customer": sale.customer, "customer_name": sale.customer_name,
               "customer_group": sale.customer_group if sale.customer else "", "channel": sale.channel,
               "payment": sale.payment, "staff": sale.staff, "fee": product.fee,
               "shift": "morning" if 6 <= hour < 14 else "afternoon" if 14 <= hour < 22 else "outside",
               "amount": money(line.amount), "qty_base": money(line.qty) * money(1 if line.unit == product.base_unit else product.conversions[line.unit]),
               "cost": None if line.cost is None else money(line.qty) * money(line.cost)}
        def matches(f):
            yes = row[f.field] in f.values
            return yes if f.op == "in" else not yes
        if all(matches(f) for f in filters) and not any(matches(f) for f in exclusions):
            rows.append(row)
    return rows


def _sales_value(rows, metric):
    """§1/§3/§5: distinct orders/customers; profit uses cost recorded on each sold line."""
    if metric == "revenue":
        return sum((r["amount"] for r in rows), ZERO)
    if metric == "order_count":
        return Decimal(len({r["order"] for r in rows}))
    if metric == "customer_count":
        return Decimal(len({r["customer"] for r in rows if r["customer"] is not None}))
    if metric in {"qty_base", "qty_in_unit"}:
        return sum((r["qty_base"] for r in rows if not r["fee"]), ZERO)
    if metric == "gross_profit":
        if any(r["cost"] is None for r in rows):
            raise Unanswerable("§7: missing cost on a sold line")
        return sum((r["amount"] - r["cost"] for r in rows), ZERO)
    if metric == "avg_order_value":
        n = _sales_value(rows, "order_count")
        if not n:
            raise Unsupported("§3 does not define average over zero orders")
        return _sales_value(rows, "revenue") / n
    raise Unsupported(metric)


def _total(book, ir, period, as_of, calendar, side="numerator"):
    """§1–5 totals. Missing recording is different from an empty, recorded book (§7)."""
    s, e = resolve(period, as_of, calendar)
    needed = {"sales"}
    for f in (*ir.filters, *ir.denominator_filters, *(x.predicate for x in ir.exclusions)):
        if f.field in {"channel", "payment", "staff", "customer_group", "customer", "shift"}:
            needed.add(f.field)       # §7: a book with no channel / payment / staff column cannot filter on it
    if ir.group_by in {"customer", "staff"}:
        needed.add(ir.group_by)
    if ir.metric == "customer_count" or ir.mean_per == "customer":
        needed.add("customer")
    if ir.metric in {"qty_base", "qty_in_unit", "gross_profit", "net_profit"} or ir.group_by == "product"             or any(f.field in {"product", "product_name", "group", "base_unit", "active_ingredient"}
                   for f in (*ir.filters, *ir.denominator_filters, *(x.predicate for x in ir.exclusions))):
        needed.add("product")       # §7: a book without product lines cannot answer product-level questions
    if ir.metric in {"gross_profit", "net_profit"}:
        needed.add("cost")
    if ir.metric == "net_profit":
        needed.add("expenses")
    if ir.metric.startswith("debt_"):
        needed.add("payments")
    if ir.metric == "purchase_spend":
        needed = {"purchases"}
    if not needed <= book.recorded:
        raise Unanswerable("§7: book does not record " + ", ".join(sorted(needed - book.recorded)))
    if e <= day(book.coverage_start) or s > day(book.coverage_end):
        raise Unanswerable("§7: period is entirely outside recorded coverage")
    if ir.metric in {"cancel_rate", "cancelled_count"}:
        # §1: cancelled orders by order date; the rate is a percent of every order placed in the period.
        statuses, rows = book.statuses(), []
        for sale in book.sales().values():
            if not s <= day(sale.ts) < e:
                continue
            row = {"channel": sale.channel, "payment": sale.payment, "staff": sale.staff, "customer": sale.customer,
                   "customer_group": sale.customer_group if sale.customer else ""}
            if all((row[f.field] in f.values) == (f.op == "in") for f in ir.filters):
                rows.append(statuses[sale.id] == "cancelled")
        if ir.metric == "cancelled_count":
            return Decimal(sum(rows))
        if not rows:
            raise Unsupported("§1 cancel rate over zero orders is not defined")
        return Decimal(sum(rows)) / Decimal(len(rows)) * 100
    if ir.metric == "purchase_spend":
        slips = {x.purchase_id: money(x.purchase_total) for x in book.events
                 if isinstance(x, StockReceived) and not x.cancelled and s <= day(x.ts) < e}
        return sum(slips.values(), ZERO)
    if ir.metric == "net_profit":
        gross = _total(book, replace(ir, metric="gross_profit"), period, as_of, calendar)
        expenses = sum((money(x.amount) for x in book.events
                        if isinstance(x, ExpenseRecorded) and s <= day(x.ts) < e), ZERO)
        return gross - expenses
    if ir.metric.startswith("debt_"):
        value = ZERO
        from collections import defaultdict
        statuses, by_sale = book.statuses(), defaultdict(list)
        for x in book.events:
            if isinstance(x, PaymentReceived):
                by_sale[x.sale_id].append(x)
        for sale in book.sales().values():
            if statuses[sale.id] == "cancelled" or sale.cod or sale.marketplace:
                continue
            payments = by_sale[sale.id]
            if ir.metric == "debt_at" and day(sale.ts) < e:
                value += max(ZERO, money(sale.total) - sum((money(x.amount) for x in payments if day(x.ts) < e), ZERO))
            elif ir.metric == "debt_added" and sale.credit and s <= day(sale.ts) < e:
                value += max(ZERO, money(sale.total) - sum((money(x.amount) for x in payments if day(x.ts) == day(sale.ts)), ZERO))
            elif ir.metric == "debt_repaid" and sale.credit:
                value += sum((money(x.amount) for x in payments if s <= day(x.ts) < e and day(x.ts) > day(sale.ts)), ZERO)
        return value
    return _sales_value(_rows(book, ir, period, as_of, calendar, side), ir.metric)


def answer(ir, book, as_of, calendar=()):
    """§9 output. Unsupported/invalid inputs raise; only actual missing data yields unanswerable."""
    require(ir)
    require_book(book)
    try:
        value = _total(book, ir, ir.period, as_of, calendar)
        if ir.aggregation in {"diff", "pct_change"}:
            old = _total(book, ir, ir.comparison, as_of, calendar)
            if ir.aggregation == "pct_change" and old == 0:
                raise Unsupported("percentage change from zero is not defined")
            value = value - old if ir.aggregation == "diff" else (value - old) / old * 100
        elif ir.aggregation == "share_percent":
            denominator = _total(book, ir, ir.period, as_of, calendar, "denominator")
            if denominator == 0:
                raise Unsupported("share with zero denominator is not defined")
            value = value / denominator * 100
        elif ir.aggregation == "mean_per":
            rows = _rows(book, ir, ir.period, as_of, calendar)
            s, e = resolve(ir.period, as_of, calendar)
            n = (min(e, day(book.coverage_end) + timedelta(days=1)) - max(s, day(book.coverage_start))).days if ir.mean_per == "day" else _sales_value(rows,
                    "order_count" if ir.mean_per == "order" else "customer_count")
            if not n:
                raise Unsupported("mean over an empty denominator is not defined")
            value /= n
        elif ir.aggregation in {"topk", "argmax", "count_where"}:
            rows, groups = _rows(book, ir, ir.period, as_of, calendar), {}
            for r in rows:
                key = r[ir.group_by]
                if key is None or key == "" or (ir.group_by == "product" and r["fee"]):
                    continue
                groups.setdefault(key, []).append(r)
            ranked = sorted(((key, _sales_value(rs, ir.metric)) for key, rs in groups.items()),
                            key=lambda pair: (-pair[1], pair[0]))
            if ir.aggregation == "count_where":
                op = {"gt": operator.gt, "ge": operator.ge, "lt": operator.lt, "le": operator.le, "eq": operator.eq}[ir.threshold_op]
                value = sum(op(v, money(ir.threshold)) for _, v in ranked)
            else:
                names = [groups[key][0].get(ir.group_by + "_name", key) for key, _ in ranked[:ir.k if ir.aggregation == "topk" else 1]]
                if ir.aggregation == "argmax" and not names:
                    raise Unsupported("argmax of an empty set is not defined")
                kind = "list" if ir.aggregation == "topk" else "date" if ir.group_by == "day" else "string"
                return {"type": kind, "answer": names if ir.aggregation == "topk" else names[0]}
        places = 2 if ir.output_shape == "percent" or ir.metric not in MONEY else 0
        if ir.aggregation == "count_where":
            places = 0
        return {"type": ir.output_shape, "answer": rounded(value, places)}
    except Unanswerable as exc:
        return {"type": "unanswerable", "reason": str(exc)}
