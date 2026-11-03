"""IR to ordinary student code on L/O/P/N/E and H, never on a clean ledger."""
from .forbidden import require

COLUMNS = {"product": "product_key", "product_name": "product_name", "customer": "customer_key", "group": "group", "staff": "staff",
           "payment": "payment_method", "channel": "channel", "customer_group": "customer_group",
           "base_unit": "base_unit", "active_ingredient": "active_ingredient"}


def period_code(p):
    k, args = p.kind, ", ".join(repr(a) for a in p.args)
    if k in {"today", "yesterday", "this_month", "last_month", "prev_month_same_days", "this_week", "last_week", "year_to_date"}:
        return f"H.{k}(AS_OF)"
    if k in {"last_n_days", "month_no_year"}:
        return f"H.{k}({args}, AS_OF)"
    if k == "quarter_no_year":
        q = p.args[0]
        return f"H.quarter(AS_OF.year - (3 * ({q} - 1) + 1 > AS_OF.month), {q})"
    if k == "range":
        return f"H.days({args})"
    if k == "up_to":
        return f"H.up_to({args or 'AS_OF'})"
    if k in {"tet", "before_tet"}:
        expr = f"H.tet({args}, CAL)"
        return f"H.before({expr})" if k == "before_tet" else expr
    if k in {"month", "quarter", "year", "day"}:
        return f"H.{k}({args})"
    raise ValueError(f"unsupported period: {k}")


def _filter(f, frame="d"):
    if f.field == "shift":
        expr = " | ".join(f"H.shift_mask({frame}.ts, {v!r})" for v in f.values)
    else:
        expr = f"{frame}[{COLUMNS[f.field]!r}].isin({list(f.values)!r})"
    return f"~({expr})" if f.op == "not_in" else f"({expr})"


def compile_ir(ir):
    require(ir)
    code = [f"# Meaning: {ir.metric}; {ir.aggregation}; valid orders by order date; train rulebook §§1-9.",
            "from decimal import Decimal, ROUND_HALF_UP",
            "def rounded(v, places=0):",
            "    n = Decimal(str(v)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)",
            "    return int(n) if places == 0 else float(n)",
            "class MissingData(Exception): pass",
            "def need(frame, columns):",
            "    if frame is None or not set(columns).issubset(frame.columns):",
            "        raise MissingData('Required recording is absent (§7)')",
            "    for c in set(columns) & {'customer_key', 'channel', 'payment_method', 'staff', 'customer_group'}:",
            "        if frame[c].isna().all():  # the column exists in the standard table but the book never filled it",
            "            raise MissingData('Recording never filled: ' + c + ' (§7)')",
            "def coverage(frame, p):",
            "    need(frame, ['ts'])",
            "    dates = frame.ts.dropna()",
            "    if not len(dates) or p[1] <= dates.min().normalize() or p[0] > dates.max().normalize():",
            "        raise MissingData('Period is outside recorded data (§7)')",
            "def calc(p, denominator=False, grouped=False):"]
    body = []
    metric = ir.metric
    if metric in {"purchase_spend", "debt_at", "debt_added", "debt_repaid", "net_profit"}:
        if metric == "purchase_spend":
            body += ["need(N, ['ts', 'cancelled', 'purchase_id', 'amount'])", "coverage(L if L is not None else O, p)", "return H.purchase_spend(N, p)"]
        elif metric.startswith("debt_"):
            body += ["need(O, ['ts', 'status', 'order_id', 'order_total'])", "need(P, ['ts', 'order_id', 'amount'])", "coverage(O, p)"]
            if metric == "debt_at":
                body += ["return H.debt_at(O, P, p).owed.sum()"]
            else:
                body += [f"return H.debt_flows(O, P, p)[{'new_debt' if metric == 'debt_added' else 'repaid'!r}].sum()"]
        else:
            body += ["need(L, ['ts', 'counts', 'amount', 'qty', 'cost'])", "need(E, ['ts', 'amount'])", "coverage(L, p)",
                     "d = L[L.counts & H.in_period(L.ts, p)]", "if d.cost.isna().any(): raise MissingData('Missing line cost (§7)')",
                     "return (d.amount - d.qty * d.cost).sum() - H.expenses(E, p)"]
    elif metric == "cancelled_count":
        cols = {"ts", "status", "order_id"} | {COLUMNS[f.field] for f in ir.filters}
        body += ["# §1: cancelled orders by order date; an order is cancelled by its status, not by a return",
                 f"need(O, {sorted(cols)!r})", "coverage(O, p)", "d = O[H.in_period(O.ts, p) & (O.status == 'cancelled')].copy()"]
        num = [_filter(f) for f in ir.filters]
        if num:
            body += ["d = d[" + " & ".join(num) + "]"]
        body += ["return d.order_id.nunique()"]
    elif metric == "cancel_rate":
        cols = {"ts", "status", "order_id"} | {COLUMNS[f.field] for f in ir.filters}
        body += ["# §1: percent of cancelled orders among ALL orders placed in the period (every status)",
                 f"need(O, {sorted(cols)!r})", "coverage(O, p)", "d = O[H.in_period(O.ts, p)].copy()"]
        num = [_filter(f) for f in ir.filters]
        if num:
            body += ["d = d[" + " & ".join(num) + "]"]
        body += ["if not len(d): raise ValueError('Undefined rate over zero orders')",
                 "return (d.status == 'cancelled').sum() / len(d) * 100"]
    else:
        cols = {"ts", "counts", "order_id", "amount"}
        cols |= {COLUMNS[f.field] for f in (*ir.filters, *ir.denominator_filters, *(x.predicate for x in ir.exclusions)) if f.field != "shift"}
        if metric in {"qty_base", "qty_in_unit"}:
            cols |= {"qty_base", "fee"}
        if metric == "qty_in_unit":
            cols.add("base_unit")
        if metric == "gross_profit":
            cols |= {"cost", "qty"}
        if metric == "customer_count" or ir.mean_per == "customer":
            cols.add("customer_key")
        if ir.group_by:
            cols.add({"product": "product_key", "customer": "customer_key", "staff": "staff", "order": "order_id", "day": "ts"}[ir.group_by])
        if ir.group_by == "product":
            cols |= {"fee", "product_name"}
        if ir.group_by == "customer":
            cols.add("customer_name")
        body += ["sales = L if L is not None else (O.rename(columns={'revenue': 'amount'}) if O is not None else None)",
                 f"need(sales, {sorted(cols)!r})", "coverage(sales, p)", "d = sales[sales.counts & H.in_period(sales.ts, p)].copy()"]
        body += ["if denominator:"]
        den = [_filter(f) for f in ir.denominator_filters]
        body += ["    d = d[" + " & ".join(den) + "]" if den else "    pass"]
        body += ["else:"]
        num = [_filter(f) for f in ir.filters]
        body += ["    d = d[" + " & ".join(num) + "]" if num else "    pass"]
        for x in ir.exclusions:
            condition = {"whole": "True", "both": "True", "numerator": "not denominator", "denominator": "denominator"}[x.scope]
            body += [f"if {condition}: d = d[~{_filter(x.predicate)}]"]
        if metric in {"qty_base", "qty_in_unit"} or ir.group_by == "product":
            body += ["d = d[~d.fee]"]
        if metric == "qty_in_unit":
            body += [f"d = d[d.base_unit == {ir.unit!r}]"]
        if metric == "gross_profit":
            body += ["if d.cost.isna().any(): raise MissingData('Missing line cost (§7)')", "d['_value'] = d.amount - d.qty * d.cost"]
        else:
            body += ["d['_value'] = d." + ("qty_base" if metric in {"qty_base", "qty_in_unit"} else "amount")]
        if ir.group_by:
            key = {"product": "product_key", "customer": "customer_key", "staff": "staff", "order": "order_id", "day": "_day"}[ir.group_by]
            name = {"product": "product_name", "customer": "customer_name", "staff": "staff", "order": "order_id", "day": "_day"}[ir.group_by]
            if ir.group_by == "day":
                body += ["d['_day'] = d.ts.dt.strftime('%Y-%m-%d')  # one group per order date (§1)"]
            body += [f"d = d[d[{key!r}].notna()]", f"g = d.groupby({key!r})"]
            expression = "g.order_id.nunique()" if metric == "order_count" else "g._value.sum()"
            body += [f"values = {expression}"]
            body += ["names = pd.Series(values.index, index=values.index)" if name == key else
                     f"names = d.drop_duplicates({key!r}).set_index({key!r})[{name!r}]"]
            body += ["return values, names"]
        else:
            expression = {"order_count": "d.order_id.nunique()", "customer_count": "d.customer_key.nunique()",
                          "avg_order_value": "d.amount.sum() / d.order_id.nunique()"}.get(metric, "d._value.sum()")
            if metric == "avg_order_value":
                body += ["if not d.order_id.nunique(): raise ValueError('Undefined empty average')"]
            if ir.aggregation == "mean_per":
                divisor = {"order": "d.order_id.nunique()", "customer": "d.customer_key.nunique()",
                           "day": "(min(p[1], sales.ts.max().normalize() + pd.Timedelta(days=1)) - max(p[0], sales.ts.min().normalize())).days"}[ir.mean_per]
                body += [f"divisor = {divisor}", "if not divisor: raise ValueError('Undefined empty mean')", f"return ({expression}) / divisor"]
            else:
                body += [f"return {expression}"]
    code.extend("    " + line for line in body)
    code += ["try:", f"    p = {period_code(ir.period)}", "    value = calc(p)"]
    tail = []
    if ir.aggregation in {"diff", "pct_change"}:
        tail += [f"old = calc({period_code(ir.comparison)})"]
        if ir.aggregation == "pct_change":
            tail += ["if old == 0: raise ValueError('Undefined percentage from zero')", "value = (value - old) / old * 100"]
        else:
            tail += ["value -= old"]
    if ir.aggregation == "share_percent":
        tail += ["denominator = calc(p, denominator=True)", "if denominator == 0: raise ValueError('Undefined zero share')", "value = value / denominator * 100"]
    if ir.aggregation in {"argmax", "topk", "count_where"}:
        tail += ["values, names = value"]
        if ir.aggregation == "count_where":
            op = {"gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "=="}[ir.threshold_op]
            tail += [f"value = int((values {op} {ir.threshold!r}).sum())"]
        else:
            tail += ["keys = sorted(values.index, key=lambda k: (-values[k], str(k)))", f"value = [names[k] for k in keys[:{ir.k if ir.aggregation == 'topk' else 1}]]"]
            if ir.aggregation == "argmax":
                tail += ["if not value: raise ValueError('Undefined empty argmax')", "value = value[0]"]
    if ir.output_shape in {"number", "percent"}:
        places = 0 if metric in {"revenue", "gross_profit", "net_profit", "purchase_spend", "debt_at", "debt_added", "debt_repaid", "avg_order_value"} else 2
        if ir.output_shape == "percent":
            places = 2
        if ir.aggregation == "count_where":
            places = 0
        tail += [f"value = rounded(value, {places})"]
    shape = "list" if ir.output_shape == "list_ordered" else ir.output_shape
    tail += [f"ANSWER = {{'type': {shape!r}, 'answer': value}}"]
    code += ["    " + line for line in tail]
    code += ["except MissingData as exc:", "    ANSWER = {'type': 'unanswerable', 'reason': str(exc)}"]
    return "\n".join(code) + "\n"
