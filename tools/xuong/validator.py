"""Validation through predict.prepare_business and the real child-process executor."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import pickle
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solution"))

from datamate.executor import run
from datamate.score import is_correct
from predict import prepare_business
from .compiler import compile_ir, COLUMNS
from .ledger import LineAdded
from .oracle import answer

MATCH = "KHỚP"
LOADER = "LỆCH_LOADER"
COMPILER = "LỆCH_COMPILER"
ORACLE = "LỆCH_ORACLE"
RUNTIME = "LỖI_CHẠY"


def prepare(shop, cache):
    """Content-address the cache: predict's original cache key is only a shop basename."""
    shop = Path(shop).resolve()
    h = sha256()
    for path in sorted((ROOT / "solution/datamate").glob("*.py")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    for path in sorted(p for p in shop.rglob("*") if p.is_file()):
        h.update(str(path.relative_to(shop)).encode())
        h.update(path.read_bytes())
    return prepare_business(str(shop), str(Path(cache).resolve() / h.hexdigest()))


def audit_sales(book, semantic, ir=None):
    """Compare row multisets, not just totals: duplicate/lost/changed lines cannot cancel out."""
    lines = semantic.get("lines")
    fields = ["order_id", "product_code", "qty_base", "amount", "counts"]
    if lines is None or not set(fields) <= set(lines):
        return ["standard sales fields missing"]
    sales = book.sales()
    def number(x):
        return round(float(x), 6)
    expected = Counter((str(e.sale_id), str(e.product), number(e.qty) * number(book.factor(e)),
                        number(e.amount), book.status(sales[e.sale_id]) not in {"cancelled", "returned"})
                       for e in book.events if isinstance(e, LineAdded))
    actual = Counter((str(r.order_id), str(r.product_code), number(r.qty_base), number(r.amount), bool(r.counts))
                     for r in lines[fields].itertuples(index=False))
    issues = []
    if expected != actual:
        issues.append(f"sales multiset differs: missing={list((expected - actual).items())[:5]}; extra={list((actual - expected).items())[:5]}")
    # Dates, cost and filters matter even when revenue happens to match.
    for e in book.events:
        if not isinstance(e, LineAdded):
            continue
        sale = sales[e.sale_id]
        found = lines[(lines.order_id.astype(str) == e.sale_id) & (lines.product_code.astype(str) == e.product)]
        if len(found) and (found.ts != __import__('pandas').Timestamp(sale.ts)).any():
            issues.append(f"order date differs: {e.sale_id}")
    if ir and ir.metric in {"cancel_rate", "cancelled_count"}:
        # §1 cancel metrics read every order's status, not only the counting flag.
        orders = semantic.get("orders")
        if orders is None or not {"order_id", "status", "ts"} <= set(orders):
            issues.append("standard order status missing")
        else:
            for sale in sales.values():
                found = orders[orders.order_id.astype(str) == sale.id]
                if len(found) != 1 or found.status.iloc[0] != book.status(sale) or found.ts.iloc[0] != __import__('pandas').Timestamp(sale.ts):
                    issues.append(f"order status/date differs: {sale.id}")
    if ir and ir.metric in {"cancel_rate", "cancelled_count"}:
        # §1 cancel metrics read every order's status, not only the counting flag.
        orders = semantic.get("orders")
        if orders is None or not {"order_id", "status", "ts"} <= set(orders):
            issues.append("standard order status missing")
        else:
            for sale in sales.values():
                found = orders[orders.order_id.astype(str) == sale.id]
                if len(found) != 1 or found.status.iloc[0] != book.status(sale) or found.ts.iloc[0] != __import__('pandas').Timestamp(sale.ts):
                    issues.append(f"order status/date differs: {sale.id}")
    if ir:
        required = {f.field for f in (*ir.filters, *ir.denominator_filters,
                    *(x.predicate for x in ir.exclusions)) if f.field != "shift"}
        if ir.metric == "qty_in_unit":
            required.add("base_unit")
        if ir.metric == "customer_count" or ir.mean_per == "customer" or ir.group_by == "customer":
            required.add("customer")
        if ir.group_by and ir.group_by not in {"order", "day"}:
            required.add(ir.group_by)
        products = {p.id: p for p in book.products}
        for f in sorted(required):
            col = COLUMNS[f]
            if f in book.recorded and col not in lines:
                issues.append(f"recorded field lost: {col}")
                continue
            if col not in lines:
                continue
            for e in book.events:
                if not isinstance(e, LineAdded):
                    continue
                sale, product = sales[e.sale_id], products[e.product]
                expected_value = {"product": product.id, "product_name": product.name, "base_unit": product.base_unit, "group": product.group,
                    "active_ingredient": product.active_ingredient, "customer": sale.customer,
                    "customer_group": sale.customer_group if sale.customer else "", "channel": sale.channel,
                    "payment": sale.payment, "staff": sale.staff}[f]
                found = lines[(lines.order_id.astype(str) == e.sale_id) & (lines.product_code.astype(str) == e.product)]
                if expected_value is None or expected_value == "":
                    bad = found[col].notna() & (found[col] != "")
                else:
                    bad = found[col].isna() | (found[col] != expected_value)
                if bad.any():
                    issues.append(f"field differs: {e.id}/{col}")
        if ir.metric in {"gross_profit", "net_profit"} and "cost" in book.recorded:
            if "cost" not in lines:
                issues.append("recorded line cost lost")
            else:
                # Full multiset avoids confusing multiple lines for the same product/order.
                expected_costs = Counter((e.sale_id, e.product, number(e.qty), None if e.cost is None else number(e.cost))
                    for e in book.events if isinstance(e, LineAdded))
                actual_costs = Counter((str(r.order_id), str(r.product_code), number(r.qty),
                    None if __import__('pandas').isna(r.cost) else number(r.cost)) for r in lines.itertuples())
                if actual_costs != expected_costs:
                    issues.append("line quantity/cost multiset differs")
    return issues


@dataclass
class Result:
    status: str
    expected: dict | None
    actual: dict | None
    program: str
    diagnostics: list


def validate(ir, book, shop, cache, calendar_path, as_of, question="", reference=None):
    """Only independently matching records with an audited sales projection may become SFT data.

    Oracle disagreements with an external trusted label are marked suspected, never silently relabelled.
    A matching answer alone does not certify that loader fields are correct.
    """
    import csv
    with open(calendar_path, encoding="utf-8") as f:
        calendar = list(csv.DictReader(f))
    expected = answer(ir, book, as_of, calendar)
    program = compile_ir(ir)
    if reference is not None and not is_correct(expected, reference):
        return Result(ORACLE, expected, None, program, ["Oracle disagrees with external label; manual definition review required"])
    biz = prepare(shop, cache)
    if not biz or not biz.get("semantic"):
        return Result(LOADER, expected, None, program, ["loader/semantic did not produce standard tables"])
    with open(biz["semantic"], "rb") as f:
        semantic = pickle.load(f)
    issues = audit_sales(book, semantic, ir)
    actual, stdout, error = run(program, biz["pickle"], str(Path(calendar_path).resolve()), as_of,
                               semantic_path=biz["semantic"], question=question)
    if issues:
        return Result(LOADER, expected, actual, program, issues + ([error] if error else []))
    if ir.metric not in {"revenue", "order_count", "customer_count", "qty_base", "qty_in_unit", "gross_profit", "avg_order_value",
                         "cancel_rate", "cancelled_count"}:
        return Result(RUNTIME, expected, actual, program, ["Independent side-table audit not implemented; cannot certify this sample"])
    if error or actual is None:
        return Result(RUNTIME, expected, actual, program, [error, stdout])
    return Result(MATCH if is_correct(actual, expected) else COMPILER, expected, actual, program,
                  [] if is_correct(actual, expected) else ["Audited sales rows agree; compiled answer differs. Inspect compiler and unaudited side tables."])
