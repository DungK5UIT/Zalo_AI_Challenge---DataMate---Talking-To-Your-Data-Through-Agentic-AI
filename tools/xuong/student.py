"""IR -> a program in the STUDENT's own style, the one the SFT examples teach.

`compiler.compile_ir` writes a defensive program (need / coverage / MissingData) whose job is verification: run on the
real loader output, its guards confirm independently that a field or a period is really absent. The teacher programs
the student learned from look different: 7 lines in the median, a period, one mask, one aggregate, `int(round(..))`,
and an explicit `if` only when the data cannot answer. This module writes that style from the same IR, and the corpus
pass (`student_pass.py`) keeps a sample for training only when this program ALSO matches the oracle on the same book.

    compile_student(ir, frame="L")                          # answerable question
    compile_student(ir, frame="L", unanswerable="§7: book does not record staff")
`frame` is the sales table the shop's book gives: "L" (lines) or "O" (orders only: revenue column, no products).
"""
from .compiler import period_code, COLUMNS
from .forbidden import require

MONEY = {"revenue", "gross_profit", "net_profit", "purchase_spend", "debt_at", "debt_added", "debt_repaid"}
GROUP_KEY = {"product": "product_key", "customer": "customer_key", "staff": "staff", "order": "order_id"}
GROUP_NAME = {"product": "product_name", "customer": "customer_name", "staff": "staff", "order": "order_id"}
MEANING = {"revenue": "revenue of counted lines", "qty_base": "quantity in base units", "qty_in_unit": "quantity in base units of one unit",
           "order_count": "number of counted orders", "customer_count": "number of distinct customers",
           "avg_order_value": "revenue / counted orders", "gross_profit": "revenue - qty * line cost",
           "net_profit": "gross profit - expense book", "purchase_spend": "purchase slips", "debt_at": "unpaid order totals at end of day",
           "debt_added": "new credit left unpaid on the purchase day", "debt_repaid": "credit paid after the purchase day",
           "cancel_rate": "% cancelled among all orders placed", "cancelled_count": "cancelled orders by order date"}
FIELD_COLUMN = {"staff": "staff", "channel": "channel", "payment": "payment_method", "customer": "customer_key",
                "customer_group": "customer_group", "group": "group", "base_unit": "base_unit", "active_ingredient": "active_ingredient",
                "cost": "cost"}


def _cond(f, t):
    """One filter as a mask term on table t, teacher style: == for one value, isin for several."""
    if f.field == "shift":
        expr = " | ".join(f"H.shift_mask({t}.ts, {v!r})" for v in f.values)
        expr = f"({expr})"
    else:
        col = COLUMNS[f.field]
        expr = f"({t}.{col} == {f.values[0]!r})" if len(f.values) == 1 else f"{t}.{col}.isin({list(f.values)!r})"
    return f"~{expr}" if f.op == "not_in" else expr


def _mask(ir, t, period_var, side):
    """Mask of the counted rows of table t in the period, with the IR's filters for this side (numerator / denominator)."""
    terms = [f"{t}.counts", f"H.in_period({t}.ts, {period_var})"]
    filters = ir.denominator_filters if side == "denominator" else ir.filters
    terms += [_cond(f, t) for f in filters]
    for x in ir.exclusions:
        if x.scope in {"whole", "both"} or x.scope == side:
            terms.append(f"~({_cond(x.predicate, t)})")
    if ir.metric in {"qty_base", "qty_in_unit"} or ir.group_by == "product":
        terms.append(f"~{t}.fee")
    if ir.metric == "qty_in_unit":
        terms.append(f"({t}.base_unit == {ir.unit!r})")
    return " & ".join(terms)


def _value(metric, d, amount):
    return {"revenue": f"{d}.{amount}.sum()", "qty_base": f"{d}.qty_base.sum()", "qty_in_unit": f"{d}.qty_base.sum()",
            "order_count": f"{d}.order_id.nunique()", "customer_count": f"{d}.customer_key.nunique()",
            "avg_order_value": f"{d}.{amount}.sum() / {d}.order_id.nunique()",
            "gross_profit": f"({d}.amount - {d}.qty * {d}.cost).sum()"}[metric]


def _places(ir):
    if ir.output_shape == "percent" or ir.aggregation in {"pct_change", "share_percent"}:
        return 2
    if ir.aggregation == "count_where":
        return 0
    if ir.metric in MONEY or ir.metric == "avg_order_value":
        return 0
    return 2


def _rounded(ir, var="value"):
    places = _places(ir)
    averaged = ir.metric == "avg_order_value" or ir.aggregation == "mean_per"
    if places == 0 and averaged:
        return f"int({var} + 0.5)"          # an average of money is money: whole đồng, half rounds up (§3, rulebook rounding)
    if places == 0:
        return f"int(round({var}))"
    return f"round({var}, 2)"


def _sales_lines(ir, t):
    """Straight-line code for metrics over the sales table t (L, or O for an orders-only book)."""
    amount = "amount" if t == "L" else "revenue"
    out = [f"m = {_mask(ir, t, 'p', 'numerator')}", f"d = {t}[m]"]
    if ir.group_by:
        if ir.group_by == "day":
            key, names = "d.ts.dt.strftime('%Y-%m-%d')", None
            src = "d"
        else:
            key = repr(GROUP_KEY[ir.group_by])
            names = GROUP_NAME[ir.group_by]
            out += [f"d = d[d.{GROUP_KEY[ir.group_by]}.notna()]"]
            src = "d"
        col = "order_id" if ir.metric == "order_count" else ("qty_base" if ir.metric in {"qty_base", "qty_in_unit"} else amount)
        agg = "nunique()" if ir.metric == "order_count" else "sum()"
        if ir.metric == "gross_profit":
            out += ["d = d.assign(profit=d.amount - d.qty * d.cost)"]
            col = "profit"
        out += [f"g = {src}.groupby({key})[{col!r}].{agg}"]
        if ir.aggregation == "count_where":
            op = {"gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "=="}[ir.threshold_op]
            out += [f"value = int((g {op} {ir.threshold!r}).sum())", "ANSWER = {'type': 'number', 'answer': value}"]
            return out
        out += ["top = sorted(g.index, key=lambda k: (-g[k], str(k)))"]   # ties: code ascending (§3)
        if names and names != GROUP_KEY[ir.group_by]:
            out += [f"names = d.drop_duplicates({GROUP_KEY[ir.group_by]!r}).set_index({GROUP_KEY[ir.group_by]!r}).{names}"]
            pick = "names[k]"
        else:
            pick = "k"
        if ir.aggregation == "argmax":
            shape = "date" if ir.group_by == "day" else "string"
            first = pick.replace("k", "top[0]") if pick != "k" else "top[0]"
            out += [f"ANSWER = {{'type': {shape!r}, 'answer': {first}}}"]
        else:
            out += [f"ANSWER = {{'type': 'list', 'answer': [{pick} for k in top[:{ir.k}]]}}"]
        return out
    expr = _value(ir.metric, "d", amount)
    if ir.aggregation == "mean_per":
        divisor = {"order": "d.order_id.nunique()", "customer": "d.customer_key.nunique()",
                   "day": f"(min(p[1], {t}.ts.max().normalize() + pd.Timedelta(days=1)) - max(p[0], {t}.ts.min().normalize())).days"}[ir.mean_per]
        out += [f"value = {expr} / {divisor}"]
    else:
        out += [f"value = {expr}"]
    if ir.aggregation in {"diff", "pct_change"}:
        out += [f"d2 = {t}[{_mask(ir, t, 'p2', 'numerator')}]", f"old = {_value(ir.metric, 'd2', amount)}"]   # p2 is set in the head
        out += ["value = H.pct_change(value, old)" if ir.aggregation == "pct_change" else "value = value - old"]
    if ir.aggregation == "share_percent":
        out += [f"t = {t}[{_mask(ir, t, 'p', 'denominator')}]", f"value = value / {_value(ir.metric, 't', amount)} * 100"]
    shape = "percent" if ir.output_shape == "percent" else "number"
    rounded = "value" if ir.aggregation == "pct_change" else _rounded(ir)
    out += [f"ANSWER = {{'type': {shape!r}, 'answer': {rounded}}}"]
    return out


def _body(ir, t):
    m = ir.metric
    if m == "purchase_spend":
        return ["value = H.purchase_spend(N, p)", f"ANSWER = {{'type': 'number', 'answer': {_rounded(ir)}}}"]
    if m == "debt_at":
        return ["value = H.debt_at(O, P, p).owed.sum()", f"ANSWER = {{'type': 'number', 'answer': {_rounded(ir)}}}"]
    if m in {"debt_added", "debt_repaid"}:
        col = "new_debt" if m == "debt_added" else "repaid"
        return [f"value = H.debt_flows(O, P, p).{col}.sum()", f"ANSWER = {{'type': 'number', 'answer': {_rounded(ir)}}}"]
    if m == "net_profit":
        return ["d = L[L.counts & H.in_period(L.ts, p)]", "value = (d.amount - d.qty * d.cost).sum() - H.expenses(E, p)",
                f"ANSWER = {{'type': 'number', 'answer': {_rounded(ir)}}}"]
    if m in {"cancel_rate", "cancelled_count"}:
        # §1: every order placed in the period, any status; cancelled by status (compared on the whole O table)
        terms = ["H.in_period(O.ts, p)"] + [_cond(f, "O") for f in ir.filters]
        out = [f"m = {' & '.join(terms)}", "cancelled = m & (O.status == 'cancelled')"]
        if m == "cancelled_count":
            return out + ["value = O.loc[cancelled, 'order_id'].nunique()", "ANSWER = {'type': 'number', 'answer': int(value)}"]
        return out + ["value = cancelled.sum() / m.sum() * 100", "ANSWER = {'type': 'percent', 'answer': round(value, 2)}"]
    return _sales_lines(ir, t)


def _guard(ir, t, reason):
    """The data check that makes this question unanswerable, from the oracle's §7 reason."""
    if "outside recorded coverage" in reason:
        periods = ["p", "p2"] if ir.comparison is not None else ["p"]
        cond = " or ".join(f"{q}[1] <= {t}.ts.min().normalize() or {q}[0] > {t}.ts.max().normalize()" for q in periods)
        return cond, "the period is outside the shop's data (§7)"
    if "does not record" not in reason:
        raise ValueError(f"no guard for: {reason}")
    missing = [x.strip() for x in reason.split("does not record", 1)[1].split(",")]
    terms, said = [], []
    for field in missing:
        if field == "payments":
            terms.append("P is None or not len(P)")
        elif field == "purchases":
            terms.append("N is None or not len(N)")
        elif field == "expenses":
            terms.append("E is None or not len(E)")
        elif field == "product":
            terms.append("L is None")
        elif field == "shift":
            terms.append(f"({t}.ts == {t}.ts.dt.normalize()).all()")
        elif field in FIELD_COLUMN:
            col = FIELD_COLUMN[field]
            frame = "L" if field in {"cost", "group", "base_unit", "active_ingredient"} else t
            terms.append(f"{col!r} not in {frame} or {frame}.{col}.isna().all()")
        else:
            raise ValueError(f"no guard for field {field}")
        said.append(field)
    terms.sort(key=lambda x: " is None" not in x)    # a missing table first: `'cost' not in L` fails when L is None
    return " or ".join(f"({x})" for x in terms), "the shop does not record " + ", ".join(said) + " (§7)"


def compile_student(ir, frame="L", unanswerable=None):
    require(ir)
    if frame not in {"L", "O"}:
        raise ValueError(frame)
    head = [f"# {MEANING.get(ir.metric, ir.metric)}; {ir.aggregation}" + (f" by {ir.group_by}" if ir.group_by else ""),
            f"p = {period_code(ir.period)}"]
    if ir.comparison is not None:
        head.append(f"p2 = {period_code(ir.comparison)}")
    body = _body(ir, frame)
    if unanswerable is None:
        return "\n".join(head + body) + "\n"
    t = "O" if ir.metric in {"cancel_rate", "cancelled_count", "debt_at", "debt_added", "debt_repaid"} else frame
    condition, why = _guard(ir, t, unanswerable)
    if frame == "O" and "product" in unanswerable:
        body = _body(ir, "L")          # the else branch is the code for a book that has lines
    lines = head + [f"if {condition}:", f"    ANSWER = {{'type': 'unanswerable', 'reason': {why!r}}}", "else:"]
    lines += ["    " + x for x in body]
    return "\n".join(lines) + "\n"
