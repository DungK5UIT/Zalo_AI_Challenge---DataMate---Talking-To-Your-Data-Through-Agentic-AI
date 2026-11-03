"""Structural checks separate from oracle answers; invalid books never enter validation."""
from .ledger import (SaleCreated, LineAdded, ReturnRecorded, PaymentReceived, StockReceived,
                     StockAdjusted, money)
from .periods import day


def errors(book):
    out, ids = [], set()
    products, sales = {p.id: p for p in book.products}, book.sales()
    if len(products) != len(book.products):
        out.append("duplicate product id")
    if day(book.coverage_start) > day(book.coverage_end):
        out.append("reversed coverage")
    slips = {}
    for p in book.products:
        if any(not money(v).is_finite() or money(v) <= 0 for v in p.conversions.values()):
            out.append("invalid unit conversion")
    for e in book.events:
        if e.id in ids:
            out.append(f"duplicate event id: {e.id}")
        ids.add(e.id)
        if hasattr(e, "sale_id") and e.sale_id not in sales:
            out.append(f"dangling sale: {e.id}")
        if hasattr(e, "product") and e.product not in products:
            out.append(f"dangling product: {e.id}")
        for key in ("qty", "qty_base", "amount", "total", "purchase_total", "cost", "delta"):
            v = getattr(e, key, None)
            if v is not None and (not money(v).is_finite() or (key != "delta" and money(v) < 0)):
                out.append(f"invalid {key}: {e.id}")
        if isinstance(e, SaleCreated) and e.status not in {"done", "shipping", "cancelled", "returned"}:
            out.append(f"invalid status: {e.id}")
        if isinstance(e, ReturnRecorded) and e.kind not in {"partial", "full"}:
            out.append(f"invalid return kind: {e.id}")
        if isinstance(e, LineAdded) and e.product in products:
            p = products[e.product]
            if e.unit != p.base_unit and e.unit not in p.conversions:
                out.append(f"missing conversion: {e.id}")
        if isinstance(e, PaymentReceived) and e.sale_id in sales and day(e.ts) < day(sales[e.sale_id].ts):
            out.append(f"payment before sale: {e.id}")
        if isinstance(e, StockReceived):
            header = (e.ts, money(e.purchase_total), e.cancelled)
            if e.purchase_id in slips and slips[e.purchase_id] != header:
                out.append(f"inconsistent purchase header: {e.purchase_id}")
            slips[e.purchase_id] = header
        if isinstance(e, StockAdjusted) and not e.reason:
            out.append(f"undocumented adjustment: {e.id}")
    return out


def require(book):
    found = errors(book)
    if found:
        raise ValueError("; ".join(found))
