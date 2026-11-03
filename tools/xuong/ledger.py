"""Clean event ledger. Amounts are decimal strings/numbers, never binary float arithmetic."""
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from datetime import datetime
from .periods import day


def money(value):
    return Decimal(str(value))


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    base_unit: str
    group: str = ""
    conversions: dict = field(default_factory=dict)
    fee: bool = False
    active_ingredient: str = ""


@dataclass(frozen=True)
class SaleCreated:
    id: str
    ts: str
    total: str
    customer: str | None = None
    customer_name: str = ""
    customer_group: str = ""
    channel: str = "Tại cửa hàng"
    payment: str = "Tiền mặt"
    staff: str = ""
    status: str = "done"
    credit: bool = False
    marketplace: bool = False
    cod: bool = False


@dataclass(frozen=True)
class LineAdded:
    id: str
    sale_id: str
    product: str
    qty: str
    unit: str
    amount: str
    cost: str | None = None


@dataclass(frozen=True)
class SaleCancelled:
    id: str
    sale_id: str
    ts: str


@dataclass(frozen=True)
class ReturnRecorded:
    id: str
    sale_id: str
    ts: str
    kind: str = "partial"


@dataclass(frozen=True)
class PaymentReceived:
    id: str
    sale_id: str
    ts: str
    amount: str


@dataclass(frozen=True)
class DebtSettled(PaymentReceived):
    pass


@dataclass(frozen=True)
class StockReceived:
    id: str
    purchase_id: str
    ts: str
    product: str
    qty_base: str
    amount: str
    purchase_total: str
    cancelled: bool = False
    lot: str = ""


@dataclass(frozen=True)
class StockAdjusted:
    id: str
    ts: str
    product: str
    delta: str
    reason: str


@dataclass(frozen=True)
class ExpenseRecorded:
    id: str
    ts: str
    amount: str


EVENTS = {c.__name__: c for c in (SaleCreated, LineAdded, SaleCancelled, ReturnRecorded,
          PaymentReceived, DebtSettled, StockReceived, StockAdjusted, ExpenseRecorded)}


@dataclass
class Ledger:
    products: list[Product]
    events: list
    coverage_start: str
    coverage_end: str
    recorded: set[str] = field(default_factory=lambda: {"sales", "cost", "payments", "purchases", "expenses",
        "product", "group", "channel", "payment", "staff", "customer", "customer_group", "shift", "base_unit", "active_ingredient"})

    def to_dict(self):
        return {"products": [asdict(p) for p in self.products],
                "events": [{"kind": type(e).__name__, "data": asdict(e)} for e in self.events],
                "coverage_start": self.coverage_start, "coverage_end": self.coverage_end,
                "recorded": sorted(self.recorded)}

    @classmethod
    def from_dict(cls, value):
        return cls([Product(**p) for p in value["products"]],
                   [EVENTS[e["kind"]](**e["data"]) for e in value["events"]],
                   value["coverage_start"], value["coverage_end"], set(value["recorded"]))

    def sales(self):
        return {e.id: e for e in self.events if isinstance(e, SaleCreated)}

    def status(self, sale):
        """§1 preamble: cancellation/return status applies even if the event is after as-of."""
        return self.statuses()[sale.id]

    def statuses(self):
        result = {s.id: s.status for s in self.events if isinstance(s, SaleCreated)}
        for e in self.events:
            if isinstance(e, SaleCancelled):
                result[e.sale_id] = "cancelled"
            elif isinstance(e, ReturnRecorded) and result.get(e.sale_id) != "cancelled":
                result[e.sale_id] = "returned"
        return result

    def factor(self, line):
        p = next(p for p in self.products if p.id == line.product)
        return money(1 if line.unit == p.base_unit else p.conversions[line.unit])

    def stock(self, product, at):
        """§5 event stock: received minus valid sales plus explicitly documented adjustments."""
        a, sales, statuses = day(at), self.sales(), self.statuses()
        value = money(0)
        for e in self.events:
            if isinstance(e, StockReceived) and e.product == product and not e.cancelled and day(e.ts) <= a:
                value += money(e.qty_base)
            elif isinstance(e, StockAdjusted) and e.product == product and day(e.ts) <= a:
                value += money(e.delta)
            elif isinstance(e, LineAdded) and e.product == product:
                s = sales[e.sale_id]
                if day(s.ts) <= a and statuses[s.id] not in {"cancelled", "returned"}:
                    value -= money(e.qty) * self.factor(e)
        return value

    def weighted_cost(self, product, at):
        """§5: acquisition-quantity weighted lot cost at a moment (not FIFO/last purchase).

        The generator may use this to write line cost; gross-profit oracle never calls it.
        P1 has no lot depletion event contract, so this is the weighted received-lot cost.
        """
        cutoff = datetime.fromisoformat(at)
        lots = [e for e in self.events if isinstance(e, StockReceived) and not e.cancelled
                and e.product == product and datetime.fromisoformat(e.ts) <= cutoff]
        qty = sum((money(e.qty_base) for e in lots), money(0))
        if not qty:
            raise ValueError("No positive received quantity at sale time")
        return sum((money(e.amount) for e in lots), money(0)) / qty
