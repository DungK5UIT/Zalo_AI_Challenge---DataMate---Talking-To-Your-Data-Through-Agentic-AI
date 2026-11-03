"""Symbolic mapping of a teacher program (closed pandas/H grammar) to one IR.

The mapper never executes teacher text and never looks at the label: a program yields exactly one IR or
`Unsupported`. Every statement must be consumed; any unknown construct rejects the whole program, so the
coverage denominator stays honest. Values below are symbolic (Frame / Mask / Column / Measure / Grouped).
"""
import ast
from dataclasses import dataclass, replace

from .ir import IR, Period, Filter
from .forbidden import require, Unsupported

COLUMN_FILTERS = {"product_code": "product", "product_key": "product", "product_name": "product_name",
                  "customer_key": "customer", "group": "group", "customer_group": "customer_group",
                  "channel": "channel", "payment_method": "payment", "staff": "staff",
                  "base_unit": "base_unit", "active_ingredient": "active_ingredient"}
GROUP_KEYS = {"product_key": "product", "product_code": "product", "product_name": "product",
              "customer_key": "customer", "staff": "staff"}
NAME_COLUMNS = {"product": {"product_name", "product_key", "product_code"},
                "customer": {"customer_name", "customer_key"}, "staff": {"staff"}, "day": set()}
THRESHOLD_OPS = {ast.Gt: "gt", ast.GtE: "ge", ast.Lt: "lt", ast.LtE: "le"}
# pseudo metrics only exist inside a program; `require` rejects them as final answers
CANCELLED, ALL_ORDERS = "cancelled_orders", "all_orders"


@dataclass(frozen=True)
class Mask:
    period: Period | None = None
    filters: tuple = ()
    valid: bool = False
    cancelled: bool = False
    threshold: tuple | None = None       # (op, value) on the order revenue
    customer_known: bool = False
    product_known: bool = False
    frame: str | None = None             # L / O: the table whose rows the mask selects

    def combine(self, other):
        if not isinstance(other, Mask):
            raise Unsupported("mask is not a supported conjunction")
        if self.period and other.period and self.period != other.period:
            raise Unsupported("multiple periods in a single mask")
        if self.threshold and other.threshold:
            raise Unsupported("two thresholds")
        if self.frame and other.frame and self.frame != other.frame:
            raise Unsupported("mask mixes two tables")
        return Mask(self.period or other.period, self.filters + other.filters, self.valid or other.valid,
                    self.cancelled or other.cancelled, self.threshold or other.threshold,
                    self.customer_known or other.customer_known, self.product_known or other.product_known,
                    self.frame or other.frame)


@dataclass(frozen=True)
class Frame:
    name: str
    mask: Mask = Mask()


@dataclass(frozen=True)
class Column:
    frame: Frame
    name: str
    day: bool = False          # ts.dt.date / normalize(): a per-day key


@dataclass(frozen=True)
class Measure:
    """A scalar aggregate over one masked frame."""
    metric: str
    mask: Mask
    grouped: "Grouped | None" = None     # count_where over a grouped measure

    @property
    def period(self):
        return self.mask.period


@dataclass(frozen=True)
class SideTable:
    """H.debt_at / H.debt_flows / expenses: a helper result bound to one period (unfiltered, §4/§5)."""
    kind: str                  # debt_at | debt_flows
    period: Period


@dataclass(frozen=True)
class GroupBy:
    frame: Frame
    key: str                   # product | customer | staff | day


@dataclass(frozen=True)
class Grouped:
    """groupby(key)[measure column].agg -> one value per key (plus optional name column)."""
    frame: Frame
    key: str
    metric: str
    sorted_desc: bool = False
    k: int | None = None
    names: bool = False        # a name/label column or the index was selected
    listed: bool = False       # .tolist() applied
    iloc: bool = False


def _metric(frame, column, fn):
    table = {("L", "amount", "sum"): "revenue", ("O", "revenue", "sum"): "revenue",
             ("L", "qty_base", "sum"): "qty_base", ("L", "order_id", "nunique"): "order_count",
             ("L", "__cogs__", "sum"): "cost_of_goods",
             ("O", "order_id", "nunique"): "order_count", ("L", "customer_key", "nunique"): "customer_count",
             ("O", "customer_key", "nunique"): "customer_count"}
    metric = table.get((frame.name, column, fn))
    if metric is None:
        raise Unsupported(f"unsupported aggregate {frame.name}.{column}.{fn}")
    return metric


def _measure(frame, column, fn):
    m = frame.mask
    if not m.period:
        raise Unsupported("missing explicit date mask")
    metric = _metric(frame, column, fn)
    if metric == "customer_count":
        m = replace(m, customer_known=False)   # notna() is implied by the rulebook definition
    if m.product_known:
        raise Unsupported("product_name.notna() outside a product ranking")
    if m.cancelled:
        if metric != "order_count" or m.valid:
            raise Unsupported("cancelled mask only supports order counting")
        return Measure(CANCELLED, m)
    if not m.valid:
        if metric == "order_count" and not m.threshold and not m.customer_known:
            return Measure(ALL_ORDERS, m)
        raise Unsupported("missing explicit valid-order mask")
    if m.customer_known:
        raise Unsupported("customer_key.notna() changes the population of this measure")
    return Measure(metric, m)


def _same_scope(a, b):
    return a.mask.filters == b.mask.filters and a.mask.threshold == b.mask.threshold


def _scalar_ir(v):
    """Final IR of a scalar Measure (totals, thresholds)."""
    m = v.mask
    if v.grouped:
        g, (op, value) = v.grouped, m.threshold
        gm = g.frame.mask
        if not gm.valid or not gm.period or gm.threshold or gm.cancelled:
            raise Unsupported("grouped threshold needs the plain valid-order/date mask")
        return IR(g.metric, gm.period, "count_where", filters=gm.filters, group_by=g.key,
                  threshold_op=op, threshold=value)
    if v.metric == CANCELLED:
        return IR("cancelled_count", m.period, filters=m.filters)
    if m.threshold:
        if v.metric != "order_count":
            raise Unsupported("threshold measure must count orders")
        op, value = m.threshold
        return IR("revenue", m.period, "count_where", filters=m.filters, group_by="order",
                  threshold_op=op, threshold=value)
    return IR(v.metric, m.period, filters=m.filters)


def _ratio(a, b, percent):
    """a / b (percent=True when ×100 or H.pct): share, average, cancel rate."""
    if not isinstance(a, Measure) or not isinstance(b, Measure):
        raise Unsupported("ratio of non-measures")
    if a.period != b.period:
        raise Unsupported("ratio across different periods")
    if a.mask.threshold or b.mask.threshold:
        raise Unsupported("ratio with a threshold")
    if percent:
        if a.metric == CANCELLED and b.metric == ALL_ORDERS and a.mask.filters == b.mask.filters:
            return IR("cancel_rate", a.period, filters=a.mask.filters, output_shape="percent")
        if a.metric == b.metric and set(b.mask.filters) <= set(a.mask.filters):
            return IR(a.metric, a.period, "share_percent", filters=a.mask.filters,
                      denominator_filters=b.mask.filters, output_shape="percent")
        raise Unsupported("percent ratio is neither a share nor a cancel rate")
    if a.metric == "revenue" and b.metric == "order_count" and _same_scope(a, b):
        return IR("avg_order_value", a.period, filters=a.mask.filters)
    if a.metric == "revenue" and b.metric == "customer_count" and _same_scope(a, b):
        return IR("revenue", a.period, "mean_per", filters=a.mask.filters, mean_per="customer")
    raise Unsupported("unsupported ratio")


def _difference(a, b):
    """a - b: revenue - cost of goods on the same rows (§5 gross profit), gross profit - expenses of the same
    month (§5 net profit), or a period comparison."""
    if isinstance(a, Measure) and isinstance(b, Measure) and a.metric == "revenue" and b.metric == "cost_of_goods" and a.mask == b.mask:
        return Measure("gross_profit", a.mask)
    if isinstance(a, Measure) and isinstance(b, Measure) and a.metric == "gross_profit" and b.metric == "expenses" \
            and a.period == b.period and not a.mask.filters:
        return Measure("net_profit", a.mask)
    return _comparison(a, b, "diff")


def _comparison(new, old, kind):
    if not isinstance(new, Measure) or not isinstance(old, Measure):
        raise Unsupported("comparison of non-measures")
    if new.metric != old.metric or not _same_scope(new, old) or new.period == old.period:
        raise Unsupported("comparison must hold the measure fixed and change the period")
    if new.mask.threshold or new.metric in {CANCELLED, ALL_ORDERS}:
        raise Unsupported("comparison of a pseudo/threshold measure")
    return IR(new.metric, new.period, kind, filters=new.mask.filters, comparison=old.period,
              output_shape="percent" if kind == "pct_change" else "number")


def _grouped_ir(g, aggregation):
    m = g.frame.mask
    if not m.valid or not m.period or m.threshold or m.cancelled:
        raise Unsupported("grouped measure needs the plain valid-order/date mask")
    if m.product_known and g.key != "product":
        raise Unsupported("product_name.notna() outside a product ranking")
    if m.customer_known and g.key != "customer":
        raise Unsupported("customer_key.notna() outside a customer ranking")
    metric = g.metric
    shape = {"topk": "list_ordered", "argmax": "date" if g.key == "day" else "string"}[aggregation]
    return IR(metric, m.period, aggregation, filters=m.filters, group_by=g.key,
              k=g.k if aggregation == "topk" else 1, output_shape=shape)


def _finish(result):
    """ANSWER dict -> IR, checking the declared type against the aggregation."""
    if not isinstance(result, dict) or set(result) != {"type", "answer"}:
        raise Unsupported("answer is not a two-field dict")
    kind, value = result["type"], result["answer"]
    if isinstance(value, Measure):
        ir = _scalar_ir(value)
    elif isinstance(value, Grouped):
        if value.listed and value.sorted_desc and value.k:
            ir = _grouped_ir(value, "topk")
        elif value.k == 1 and value.sorted_desc and not value.listed:
            ir = _grouped_ir(value, "argmax")
        else:
            raise Unsupported("grouped result without a complete ranking")
    elif isinstance(value, IR):
        ir = value
    else:
        raise Unsupported("answer is not a supported measure")
    expected = {"topk": "list", "argmax": "date" if ir.group_by == "day" else "string",
                "pct_change": "percent", "share_percent": "percent"}.get(ir.aggregation, "number")
    if ir.metric == "cancel_rate":
        expected = "percent"
    if kind != expected:
        raise Unsupported(f"declared type {kind} does not fit {ir.aggregation}")
    require(ir)
    return ir


def map_program(code):
    env = {"L": Frame("L"), "O": Frame("O"), "P": "P", "N": "N", "E": "E", "AS_OF": "AS_OF", "CAL": "CAL",
           "True": True, "False": False}

    def period_call(name, args):
        if name in {"today", "yesterday", "this_month", "last_month", "this_week", "last_week",
                    "year_to_date", "prev_month_same_days"} and args == ("AS_OF",):
            return Period(name)
        if name in {"last_n_days", "month_no_year"} and len(args) == 2 and args[1] == "AS_OF" and isinstance(args[0], int):
            return Period(name, args[:1])
        if name in {"month", "quarter", "year", "day", "days"} and all(isinstance(a, (int, str)) for a in args):
            return Period("range" if name == "days" else name, args)
        if name == "up_to" and len(args) == 1 and isinstance(args[0], str):
            return Period("up_to", args)
        if name == "tet" and len(args) == 2 and isinstance(args[0], int) and args[1] == "CAL":
            return Period("tet", args[:1])
        if name == "before" and len(args) == 1 and isinstance(args[0], Period) and args[0].kind == "tet":
            return Period("before_tet", args[0].args)
        raise Unsupported(f"unsupported H.{name}")

    def attribute(base, attr):
        if isinstance(base, Frame):
            if attr == "counts":
                return Mask(valid=True, frame=base.name)
            return Column(base, attr)
        if isinstance(base, Column) and attr == "dt":
            return base
        if isinstance(base, Column) and base.name == "ts" and attr in {"date", "normalize"}:
            return replace(base, day=True)
        if isinstance(base, Grouped) and attr == "index":
            return replace(base, names=True)
        if isinstance(base, Grouped) and attr == "iloc":
            return replace(base, iloc=True)
        if isinstance(base, SideTable):
            return subscript(base, attr)
        if isinstance(base, GroupBy):
            return subscript(base, attr)
        raise Unsupported(f"unsupported attribute .{attr}")

    def subscript(base, index):
        if isinstance(base, Frame):
            if isinstance(index, Mask):
                return Frame(base.name, base.mask.combine(index))
            if isinstance(index, str):
                return attribute(base, index)
        if isinstance(base, GroupBy) and isinstance(index, str):
            if base.key == "day":
                if index not in {"amount", "revenue", "qty_base", "order_id"}:
                    raise Unsupported("unsupported per-day column")
            return ("groupcol", base, index)
        if isinstance(base, SideTable) and isinstance(index, str):
            metric = {("debt_at", "owed"): "debt_at", ("debt_flows", "new_debt"): "debt_added",
                      ("debt_flows", "repaid"): "debt_repaid"}.get((base.kind, index))
            if metric is None:
                raise Unsupported(f"unsupported side-table column {index}")
            return Column(Frame("__side__", Mask(period=base.period, valid=True, frame="__side__")), metric)
        if isinstance(base, Grouped) and base.iloc and index == 0:
            if not base.sorted_desc:
                raise Unsupported("iloc[0] of an unsorted grouping")
            return replace(base, iloc=False, k=1)
        if isinstance(base, Grouped) and isinstance(index, str):
            if index in NAME_COLUMNS[base.key] or index in {"name", "rev", "value", "val", "qty", "total", "revenue", "amount", "qty_base", "profit"}:
                return replace(base, names=index in NAME_COLUMNS[base.key] or index == "name")
        raise Unsupported("unsupported subscript")

    def compare(left, op, right):
        if isinstance(left, Grouped) and type(op) in THRESHOLD_OPS and isinstance(right, (int, float)) and not left.names and not left.sorted_desc:
            return ("grouped_threshold", Mask(threshold=(THRESHOLD_OPS[type(op)], right), frame="__grouped__"), left)
        if isinstance(left, Column) and isinstance(right, (str, int, float)):
            if left.name == "status" and isinstance(op, ast.Eq) and right == "cancelled":
                return Mask(cancelled=True, frame=left.frame.name)
            if left.name in COLUMN_FILTERS and isinstance(op, (ast.Eq, ast.NotEq)) and right != "":
                return Mask(filters=(Filter(COLUMN_FILTERS[left.name], (right,),
                                            "not_in" if isinstance(op, ast.NotEq) else "in"),), frame=left.frame.name)
            if left.frame.name == "O" and left.name == "revenue" and type(op) in THRESHOLD_OPS and isinstance(right, (int, float)):
                return Mask(threshold=(THRESHOLD_OPS[type(op)], right), frame="O")
        raise Unsupported("unsupported comparison")

    def call(func, args, keywords):
        if isinstance(func, ast.Name):
            name = func.id
            if name in {"int", "float", "round", "str"} and 1 <= len(args) <= 2 and not keywords:
                if len(args) == 2 and (name != "round" or visit(args[1]) not in {0, 2}):
                    raise Unsupported("unsupported rounding wrapper")
                return visit(args[0])
            if name == "len" and len(args) == 1 and not keywords:
                frame = visit(args[0])
                if isinstance(frame, Frame) and frame.name == "O":
                    return _measure(frame, "order_id", "nunique")
                raise Unsupported("len() of a non-order frame")
            raise Unsupported(f"unsupported builtin {name}")
        if not isinstance(func, ast.Attribute):
            raise Unsupported("unsupported call target")
        name = func.attr
        if isinstance(func.value, ast.Name) and func.value.id == "H" and not keywords:
            vals = tuple(visit(a) for a in args)
            if name == "in_period" and len(vals) == 2 and isinstance(vals[0], Column) and vals[0].name == "ts" and isinstance(vals[1], Period):
                return Mask(period=vals[1], frame=vals[0].frame.name)
            if name == "shift_mask" and len(vals) == 2 and isinstance(vals[0], Column) and vals[0].name == "ts" and vals[1] in {"morning", "afternoon"}:
                return Mask(filters=(Filter("shift", (vals[1],)),), frame=vals[0].frame.name)
            if name == "order_status" and len(vals) == 1 and isinstance(vals[0], Column) and vals[0].name == "status":
                return vals[0]
            if name == "pct" and len(vals) == 2:
                return _ratio(vals[0], vals[1], True)
            if name == "pct_change" and len(vals) == 2:
                return _comparison(vals[0], vals[1], "pct_change")
            if name == "debt_at" and vals[:2] == (Frame("O"), "P") and len(vals) == 3 and isinstance(vals[2], Period) and vals[2].kind == "up_to":
                return SideTable("debt_at", vals[2])
            if name == "debt_flows" and vals[:2] == (Frame("O"), "P") and len(vals) == 3 and isinstance(vals[2], Period):
                return SideTable("debt_flows", vals[2])
            if name == "purchase_spend" and len(vals) == 2 and vals[0] == "N" and isinstance(vals[1], Period):
                return Measure("purchase_spend", Mask(period=vals[1], valid=True, frame="N"))
            if name == "expenses" and len(vals) == 2 and vals[0] == "E" and isinstance(vals[1], Period):
                return Measure("expenses", Mask(period=vals[1], valid=True, frame="E"))
            return period_call(name, vals)
        base = visit(func.value)
        kw = {k.arg: k.value for k in keywords}
        if name == "copy" and isinstance(base, Frame) and not args:
            return base
        if name in {"sum", "nunique"} and not args and not keywords:
            if isinstance(base, Column) and base.frame.name == "__side__" and name == "sum":
                return Measure(base.name, base.frame.mask)
            if isinstance(base, Column):
                return _measure(base.frame, base.name, name)
            if isinstance(base, Mask) and name == "sum":
                if base.frame != "O":
                    raise Unsupported("mask.sum() counts rows of a non-order table")
                return _measure(Frame("O", base), "order_id", "nunique")
            if isinstance(base, tuple) and base[0] == "grouped_threshold" and name == "sum":
                return Measure("order_count", base[1], grouped=base[2])
            if isinstance(base, tuple) and base[0] == "groupcol":
                _, gb, col = base
                return Grouped(gb.frame, gb.key, _metric(gb.frame, col, name))
        if name == "isin" and isinstance(base, Column) and base.name in COLUMN_FILTERS and len(args) == 1:
            values = visit(args[0])
            if isinstance(values, tuple) and values and all(isinstance(v, (str, int, float)) for v in values):
                return Mask(filters=(Filter(COLUMN_FILTERS[base.name], values),))
        if name == "notna" and isinstance(base, Column) and base.name == "customer_key" and not args:
            return Mask(customer_known=True, frame=base.frame.name)
        if name == "notna" and isinstance(base, Column) and base.name in {"product_name", "product_key"} and not args:
            return Mask(product_known=True, frame=base.frame.name)
        if name == "groupby" and isinstance(base, Frame) and len(args) == 1 and set(kw) <= {"sort"}:
            key = visit(args[0])
            if isinstance(key, tuple) and key and all(isinstance(x, str) and x in GROUP_KEYS for x in key) and len({GROUP_KEYS[x] for x in key}) == 1:
                key = key[0]                          # ["product_key", "product_name"]: one object, two labels
            if isinstance(key, str) and key in GROUP_KEYS:
                return GroupBy(base, GROUP_KEYS[key])
            if isinstance(key, Column) and key.frame.mask == base.mask and key.frame.name == base.name:
                if key.day:
                    return GroupBy(base, "day")
                if key.name in GROUP_KEYS:
                    return GroupBy(base, GROUP_KEYS[key.name])
            raise Unsupported("unsupported group key")
        if name == "groupby" and isinstance(base, Column) and len(args) == 1 and not keywords:
            key = visit(args[0])
            if isinstance(key, Column) and key.frame == base.frame:
                gb = GroupBy(base.frame, "day" if key.day else GROUP_KEYS.get(key.name, "?"))
                if gb.key == "?":
                    raise Unsupported("unsupported group key")
                return ("groupcol", gb, base.name)
        if name == "agg" and isinstance(base, GroupBy) and not args:
            metric = None
            for k, v in kw.items():
                spec = visit(v)
                if not (isinstance(spec, tuple) and len(spec) == 2):
                    raise Unsupported("unsupported agg spec")
                col, fn = spec
                if fn == "first" and col in NAME_COLUMNS[base.key]:
                    continue
                if fn in {"sum", "nunique"} and metric is None:
                    metric = _metric(base.frame, col, fn)
                    continue
                raise Unsupported("unsupported agg column")
            if metric is None:
                raise Unsupported("agg without a measure")
            return Grouped(base.frame, base.key, metric)
        if isinstance(base, Grouped):
            if name == "reset_index" and not args:
                return base
            if name == "idxmax" and not args:
                return replace(base, sorted_desc=True, k=1, names=True)
            if name == "nlargest" and len(args) == 1 and isinstance(visit(args[0]), int):
                return replace(base, sorted_desc=True, k=visit(args[0]))
            if name == "sort_values":
                asc = visit(kw["ascending"]) if "ascending" in kw else True
                by = visit(args[0]) if args else None
                if isinstance(by, (list, tuple)) and len(by) == 2 and isinstance(asc, tuple) and asc == (False, True):
                    return replace(base, sorted_desc=True)       # measure desc, key asc = §9 tie rule
                if (by is None or isinstance(by, str)) and asc is False:
                    return replace(base, sorted_desc=True)
                raise Unsupported("unsupported sort order")
            if name == "head" and len(args) == 1 and isinstance(visit(args[0]), int):
                return replace(base, k=visit(args[0]))
            if name == "tolist" and not args:
                if not base.names and base.key != "day":
                    raise Unsupported("list of measures, not of names")
                return replace(base, listed=True, names=True)
        raise Unsupported(f"unsupported method .{name}")

    def visit(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            raise Unsupported(f"unknown name {n.id}")
        if isinstance(n, (ast.List, ast.Tuple)):
            return tuple(visit(x) for x in n.elts)
        if isinstance(n, ast.Dict):
            return {visit(k): visit(v) for k, v in zip(n.keys, n.values)}
        if isinstance(n, ast.Attribute):
            return attribute(visit(n.value), n.attr)
        if isinstance(n, ast.Subscript):
            if isinstance(n.value, ast.Attribute) and n.value.attr == "loc":
                frame = visit(n.value.value)
                if not isinstance(frame, Frame):
                    raise Unsupported("loc on a non-frame")
                sl = n.slice
                if isinstance(sl, ast.Tuple) and len(sl.elts) == 2:
                    mask, col = visit(sl.elts[0]), visit(sl.elts[1])
                    if isinstance(mask, Mask) and isinstance(col, str):
                        return Column(Frame(frame.name, frame.mask.combine(mask)), col)
                else:
                    mask = visit(sl)
                    if isinstance(mask, Mask):
                        return Frame(frame.name, frame.mask.combine(mask))
                raise Unsupported("unsupported loc")
            return subscript(visit(n.value), visit(n.slice))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Invert):
            inner = visit(n.operand)
            if isinstance(inner, Mask) and len(inner.filters) == 1 and not (inner.period or inner.valid or inner.threshold or inner.cancelled):
                f = inner.filters[0]
                return Mask(filters=(Filter(f.field, f.values, "not_in" if f.op == "in" else "in"),))
            raise Unsupported("unsupported negation")
        if isinstance(n, ast.BinOp):
            left, right = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.BitAnd) and isinstance(left, Mask):
                return left.combine(right)
            if isinstance(n.op, ast.Sub) and isinstance(left, Measure):
                return _difference(left, right)
            if isinstance(n.op, ast.Mult) and isinstance(left, Column) and isinstance(right, Column) and left.frame == right.frame:
                if {left.name, right.name} == {"qty", "cost"}:
                    return Column(left.frame, "__cogs__")   # §5: line cost = qty x cost written on the sold line
            if isinstance(n.op, ast.Div) and isinstance(left, Measure) and isinstance(right, Measure):
                return ("ratio", left, right)
            if isinstance(n.op, ast.Div) and isinstance(left, IR) and left.aggregation == "diff" and isinstance(right, Measure):
                if right.period == left.comparison and right.metric == left.metric and right.mask.filters == left.filters:
                    return ("pct_change", left)
            if isinstance(n.op, ast.Mult) and right == 100:
                if isinstance(left, tuple) and left[0] == "ratio":
                    return _ratio(left[1], left[2], True)
                if isinstance(left, tuple) and left[0] == "pct_change":
                    return replace(left[1], aggregation="pct_change", output_shape="percent")
            raise Unsupported("unsupported arithmetic")
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            return compare(visit(n.left), n.ops[0], visit(n.comparators[0]))
        if isinstance(n, ast.Call):
            return call(n.func, n.args, n.keywords)
        raise Unsupported("unsupported AST: " + type(n).__name__)

    try:
        tree = ast.parse(code)
        for statement in tree.body:
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
                value = visit(statement.value)
                if isinstance(value, tuple) and value and value[0] == "ratio":
                    value = _ratio(value[1], value[2], False)
                env[statement.targets[0].id] = value
            else:
                raise Unsupported("unsupported statement: " + type(statement).__name__)
        return _finish(env.get("ANSWER"))
    except (KeyError, TypeError, SyntaxError, AttributeError, ValueError, IndexError) as exc:
        raise Unsupported(str(exc)) from exc
