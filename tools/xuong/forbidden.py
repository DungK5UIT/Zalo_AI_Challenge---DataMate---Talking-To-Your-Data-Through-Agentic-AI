"""Explicit implementation boundary. Unsupported meaning must never become a guessed answer."""
from .periods import resolve

METRICS = {"revenue": "§1", "order_count": "§1", "qty_base": "§3", "qty_in_unit": "§3",
           "customer_count": "§3", "avg_order_value": "§3", "gross_profit": "§5", "net_profit": "§5",
           "purchase_spend": "§5", "debt_at": "§4", "debt_added": "§4", "debt_repaid": "§4",
           "stock_at": "§5"}
SALES = {"revenue", "order_count", "qty_base", "qty_in_unit", "customer_count", "avg_order_value", "gross_profit"}
FIELDS = {"product", "group", "channel", "payment", "staff", "customer", "customer_group", "shift", "status",
          "active_ingredient", "base_unit"}


class Unsupported(ValueError):
    pass


def check(ir):
    """Return an explicit reason, or None; IR schema is broader than P1 execution support."""
    if ir.metric not in METRICS:
        return "metric has no implemented rulebook definition"
    expected_args = {"range": 2, "day": 1, "month": 2, "quarter": 2, "year": 1, "month_no_year": 1,
        "quarter_no_year": 1, "last_n_days": 1, "tet": 1, "before_tet": 1, "today": 0, "yesterday": 0,
        "this_month": 0, "last_month": 0, "prev_month_same_days": 0, "this_week": 0, "last_week": 0, "year_to_date": 0}
    for p in (ir.period, ir.comparison, ir.cohort):
        if p is None:
            continue
        if p.kind == "up_to" and len(p.args) <= 1:
            pass
        elif p.kind not in expected_args or len(p.args) != expected_args[p.kind]:
            return "invalid period shape"
        try:
            if p.kind not in {"tet", "before_tet"}:
                resolve(p, "2026-06-15")
        except (ValueError, TypeError, OverflowError):
            return "invalid period value"
    if ir.cohort:
        return "two-date occupational cohorts await a README-backed event contract"
    if ir.aggregation not in {"total", "diff", "pct_change", "share_percent", "mean_per", "count_where", "topk", "argmax"}:
        return "aggregation not implemented"
    if ir.tie_rule != "code_ascending":
        return "only rulebook §9 tie ordering is implemented"
    for f in (*ir.filters, *ir.denominator_filters, *(e.predicate for e in ir.exclusions)):
        if f.field not in FIELDS or f.op not in {"in", "not_in"} or not f.values:
            return "unsupported filter"
        if f.field == "status":
            return "explicit status overrides require a separate metric definition"
        if f.field == "shift" and not set(f.values) <= {"morning", "afternoon"}:
            return "unknown shift"
    if any(e.scope not in {"numerator", "denominator", "both", "whole"} for e in ir.exclusions):
        return "unknown exclusion scope"
    if ir.aggregation != "share_percent" and (ir.denominator_filters or
            any(e.scope != "whole" for e in ir.exclusions)):
        return "numerator/denominator scope requires share_percent"
    if ir.aggregation == "share_percent":
        if ir.metric != "revenue":
            return "P1 shares cover revenue only"
        if not set(ir.denominator_filters) <= set(ir.filters):
            return "numerator must include every denominator restriction"
        if any(e.scope == "denominator" for e in ir.exclusions):
            return "denominator-only exclusions may violate numerator subset; unsupported until proved"
    if ir.aggregation in {"diff", "pct_change"} and not ir.comparison:
        return "comparison period required"
    if ir.aggregation not in {"diff", "pct_change"} and ir.comparison:
        return "comparison would be ignored"
    if ir.metric not in SALES and (ir.aggregation != "total" or ir.filters or ir.exclusions):
        return "P1 non-sales metrics currently support unfiltered totals only"
    if ir.metric in {"debt_at", "stock_at"} and ir.period.kind != "up_to":
        return "balances require an end-of-day up_to period"
    if ir.metric == "stock_at":
        return "stock metric awaits an explicit opening-balance/adjustment projection contract"
    if ir.metric == "net_profit" and ir.period.kind not in {"month", "month_no_year", "last_month"}:
        return "§5 defines net profit for a whole month"
    if ir.metric == "qty_in_unit" and not ir.unit:
        return "base unit required"
    if ir.metric != "qty_in_unit" and ir.unit:
        return "unit would be ignored"
    grouped = ir.aggregation in {"topk", "argmax", "count_where"}
    if grouped and ir.group_by not in {"product", "customer", "staff", "order"}:
        return "grouping key required"
    if not grouped and ir.group_by:
        return "grouping would be ignored"
    if grouped and ir.metric not in {"revenue", "qty_base", "gross_profit", "order_count"}:
        return "grouped metric not implemented"
    if ir.aggregation in {"topk", "argmax"} and (ir.group_by == "order" or ir.k < 1):
        return "ranking needs named objects and positive k"
    if ir.aggregation == "count_where" and (ir.threshold_op not in {"gt", "ge", "lt", "le", "eq"}
                                           or ir.threshold is None):
        return "numeric threshold and explicit boundary operator required"
    if ir.aggregation == "count_where" and ir.group_by != "order":
        return "count_where for catalog/customer populations awaits an explicit zero-activity universe"
    if ir.aggregation != "count_where" and (ir.threshold_op or ir.threshold is not None):
        return "threshold would be ignored"
    if ir.aggregation == "mean_per":
        if ir.mean_per not in {"order", "day", "customer"} or ir.metric != "revenue":
            return "P1 means support revenue per order/day/customer; weekday occurrence awaits support"
    elif ir.mean_per:
        return "mean denominator would be ignored"
    expected = {"topk": "list_ordered", "argmax": "string", "pct_change": "percent", "share_percent": "percent"}.get(ir.aggregation, "number")
    if ir.output_shape != expected:
        return "output shape incompatible with aggregation"
    return None


def require(ir):
    reason = check(ir)
    if reason:
        raise Unsupported(reason)
