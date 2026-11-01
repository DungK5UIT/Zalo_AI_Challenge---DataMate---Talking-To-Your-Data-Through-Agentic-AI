"""What a generated program computes, read back from its code (V1): a small intermediate representation (IR).

`extract(code)` parses the program with `ast` (it never runs it) and returns
    {"ok", "tables", "raw_tables", "periods", "filters", "aggs", "group_by", "sort", "head", "unit", "answer_type",
     "helpers", "error"}
- tables: the canonical frames the program reads (L lines, O orders, N purchases, P payments, ...), raw_tables the
  T["..."] tables it opens;
- periods: the H period expressions it filters on, local names substituted ("H.month(2025, 9)");
- filters: (table, column, op, value, negated) for every comparison / mask on a column ("L", "group", "==", "điện",
  False); a bare boolean column (L.counts) is op "bool"; `~`, `!=`, `not in`, `== False` set negated;
- aggs: (op, table, column) of every reduction (sum / nunique / len / count / mean / max / min / idxmax / ...);
- group_by, sort ((column, ascending)), head (n), unit (quantity columns, conversions, unit filters),
  answer_type (the "type" of every ANSWER dict literal).
It is a reading aid for checks and votes (verify.ir_check, scripts/ir_revote.py), not a semantics: a program that
computes the same thing two ways may get two IRs, and anything it cannot resolve is kept as source text.
"""
import ast
import json

TABLES = {"L", "O", "X", "N", "P", "PR", "D", "R", "G", "E", "U", "K", "W", "LOT"}  # executor namespace
PERIOD_HELPERS = {"day", "days", "month", "month_no_year", "quarter", "year", "today", "yesterday", "this_month",
                  "prev_month_same_days", "last_month", "this_week", "last_week", "last_n_days", "next_n_days",
                  "year_to_date", "up_to", "tet", "before", "prev_period"}
REDUCERS = {"sum", "nunique", "count", "size", "mean", "median", "max", "min", "idxmax", "idxmin", "nlargest",
            "nsmallest", "value_counts", "std"}
# H helpers that return a frame the program goes on filtering ("H:debt_at" is then the table of its columns)
FRAME_HELPERS = {"debt_at", "debt_flows", "stock_all", "unsold", "installments_at", "expenses", "readme_bundles"}
MASK_HELPERS = {"shift_mask": "shift", "job_mask": "job"}
MONEY_HELPERS = {"purchase_spend", "debt_at", "debt_flows", "expenses", "avg_purchase_price", "installments_at"}
_QTY_COLS = {"qty", "qty_base", "quantity"}
_MAX_VALUE = 120
_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}


def _src(node):
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - unparse handles every node ast.parse produces
        return "?"


class _Reader(ast.NodeVisitor):
    def __init__(self):
        self.alias = {}  # local name -> canonical table it is a view of
        self.consts = {}  # local name -> literal value
        self.exprs = {}  # local name -> source of its value (for period substitution)
        self.shadowed = set()  # table names the program rebinds (N = 30)
        self.masks = set()  # local names holding a boolean mask (m = L.counts & ...)
        self.tables, self.raw, self.periods, self.filters, self.aggs = [], [], [], [], []
        self.group_by, self.sort, self.head, self.types, self.helpers = [], [], [], [], []
        self.qty_cols, self.unit_vals = set(), []
        self.convert = False
        self._neg = 0

    # --- where a value comes from -------------------------------------------------------------------------------
    def root(self, node):
        """The canonical table an expression is a view of (L, O ...), "T:<name>" for a raw table, or None."""
        while True:
            if isinstance(node, ast.Name):
                if node.id in TABLES and node.id not in self.shadowed:
                    return node.id
                return self.alias.get(node.id)
            if isinstance(node, ast.Subscript):
                if isinstance(node.value, ast.Name) and node.value.id == "T" and isinstance(node.slice, ast.Constant):
                    return f"T:{node.slice.value}"
                node = node.value
            elif isinstance(node, ast.Attribute):
                node = node.value
            elif isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "H":
                    return f"H:{f.attr}" if f.attr in FRAME_HELPERS else None
                if isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in ("pd", "np")):
                    node = f.value
                elif isinstance(f, ast.Attribute) and f.attr in ("merge", "concat") and node.args:
                    node = node.args[0]
                else:
                    return None
            else:
                return None

    def column(self, node):
        """(table, column) when node reads one column of a frame (X.col, X["col"], X.loc[m, "col"]), else None."""
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Store):
            t = self.root(node.value)
            if t and node.attr not in ("loc", "iloc", "str", "dt", "index", "columns", "values", "shape", "T"):
                return t, node.attr
        if isinstance(node, ast.Subscript):
            s = node.slice
            if isinstance(node.value, ast.Attribute) and node.value.attr == "loc" and isinstance(s, ast.Tuple) \
                    and len(s.elts) == 2 and isinstance(s.elts[1], ast.Constant) and isinstance(s.elts[1].value, str):
                t = self.root(node.value.value)
                return (t, s.elts[1].value) if t else None
            if isinstance(s, ast.Constant) and isinstance(s.value, str):
                t = self.root(node.value)
                if t:
                    return t, s.value
        return None

    def inner_column(self, node, depth=0):
        """The column an expression is built on: X.col, X.col.str.lower(), H.order_status(X.status), X.ts.dt.hour."""
        if depth > 6 or node is None:
            return None
        c = self.column(node)
        if c:
            return c
        if isinstance(node, ast.Attribute):
            return self.inner_column(node.value, depth + 1)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                c = self.inner_column(node.func.value, depth + 1)
                if c:
                    return c
            for a in node.args:
                c = self.inner_column(a, depth + 1)
                if c:
                    return c
        if isinstance(node, ast.Subscript):
            return self.inner_column(node.value, depth + 1)
        return None

    def value(self, node):
        """A filter value: the literal, a resolved local constant, H.find_names(...) as text, else source."""
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in self.consts:
            return self.consts[node.id]
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return [self.value(e) for e in node.elts]
        if isinstance(node, ast.Name) and node.id in self.exprs:
            return self.exprs[node.id][:_MAX_VALUE]
        return _src(node)[:_MAX_VALUE]

    def period_text(self, node, depth=0):
        """Source of a period expression with local names replaced by what they hold (one level per name)."""
        if isinstance(node, ast.Name) and node.id in self.exprs and depth < 4:
            return self.exprs[node.id]
        if isinstance(node, ast.Call):
            args = [self.period_text(a, depth + 1) for a in node.args]
            kw = [f"{k.arg}={self.period_text(k.value, depth + 1)}" for k in node.keywords]
            return f"{_src(node.func)}({', '.join(args + kw)})"
        if isinstance(node, ast.BinOp):
            return f"{self.period_text(node.left, depth + 1)} {_src(node.op) if False else type(node.op).__name__} " \
                   f"{self.period_text(node.right, depth + 1)}"
        return _src(node)

    # --- statements ---------------------------------------------------------------------------------------------
    def visit_Assign(self, node):
        self.visit(node.value)
        for tg in node.targets:
            self._bind(tg, node.value)
            if isinstance(tg, (ast.Subscript, ast.Attribute)):
                self.visit(tg)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.visit(node.value)
            self._bind(node.target, node.value)

    def visit_For(self, node):
        self.visit(node.iter)
        if isinstance(node.target, ast.Name):  # for p in [H.month(...), ...]: p holds those periods
            self.exprs[node.target.id] = self.period_text(node.iter)
            t = self.root(node.iter)
            self.alias.pop(node.target.id, None)
            if t:
                self.alias[node.target.id] = t
        else:
            self._bind(node.target, node.iter)
        for st in node.body + node.orelse:
            self.visit(st)

    def _bind(self, tg, value):
        if isinstance(tg, ast.Name):
            if tg.id == "ANSWER":
                self._answer(value)
            if _is_mask_expr(value):
                self.masks.add(tg.id)
            else:
                self.masks.discard(tg.id)
            t = self.root(value)
            if tg.id in TABLES and t != tg.id:
                self.shadowed.add(tg.id)
            if t:
                self.alias[tg.id] = t
            else:
                self.alias.pop(tg.id, None)
            if isinstance(value, ast.Constant):
                self.consts[tg.id] = value.value
            else:
                self.consts.pop(tg.id, None)
            self.exprs[tg.id] = self.period_text(value)
        elif isinstance(tg, (ast.Tuple, ast.List)):
            for e in tg.elts:
                if isinstance(e, ast.Name):
                    self.alias.pop(e.id, None)
                    self.consts.pop(e.id, None)
                    if e.id in TABLES:
                        self.shadowed.add(e.id)
        elif isinstance(tg, ast.Subscript) and isinstance(tg.value, ast.Name) and tg.value.id == "ANSWER":
            if isinstance(tg.slice, ast.Constant) and tg.slice.value == "type" and isinstance(value, ast.Constant):
                self.types.append(value.value)

    def _answer(self, value):
        if isinstance(value, ast.Dict):
            for k, v in zip(value.keys, value.values):
                if isinstance(k, ast.Constant) and k.value == "type":
                    t = v.value if isinstance(v, ast.Constant) else self.consts.get(getattr(v, "id", None), _src(v))
                    self.types.append(t)
                if isinstance(k, ast.Constant) and k.value == "answer":
                    self._final(v)

    def _final(self, v):
        """len(x) or x.shape[0] directly in the ANSWER: a row count of x."""
        for n in ast.walk(v):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "len" and n.args:
                t = self.root(n.args[0])
                if t:
                    self.aggs.append(("len", t, None))

    # --- expressions --------------------------------------------------------------------------------------------
    def visit_Name(self, node):
        if node.id in TABLES and node.id not in self.shadowed and isinstance(node.ctx, ast.Load):
            if node.id not in self.tables:
                self.tables.append(node.id)

    def visit_Subscript(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "T" and isinstance(node.slice, ast.Constant):
            if node.slice.value not in self.raw:
                self.raw.append(node.slice.value)
        c = self.column(node)
        if c:
            self._touch(c)
        if self._is_mask_index(node):
            self._mask(node.slice.elts[0] if isinstance(node.slice, ast.Tuple) else node.slice)
            if isinstance(node.slice, ast.Tuple):
                for e in node.slice.elts[1:]:
                    self.visit(e)
            self.visit(node.value)
            return
        self.generic_visit(node)

    def _is_mask_index(self, node):
        """X[mask] / X.loc[mask, ...] on a frame (not X["col"])."""
        s = node.slice
        base = node.value.value if isinstance(node.value, ast.Attribute) and node.value.attr == "loc" else node.value
        if not self.root(base) or isinstance(s, ast.Constant) or isinstance(s, (ast.List, ast.Slice)):
            return False
        return True

    def visit_Attribute(self, node):
        c = self.column(node)
        if c:
            self._touch(c)
        self.generic_visit(node)

    def _touch(self, c):
        if c[1] in _QTY_COLS:
            self.qty_cols.add(c[1])

    def visit_UnaryOp(self, node):
        if isinstance(node.op, (ast.Invert, ast.Not)):
            self._neg += 1
            self._mask(node.operand)
            self._neg -= 1
            return
        self.generic_visit(node)

    def visit_BinOp(self, node):
        if isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            self._mask(node.left)
            self._mask(node.right)
            return
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        for v in node.values:
            self._mask(v)

    def _mask(self, node):
        """A boolean expression used as a filter: record its column conditions."""
        if isinstance(node, ast.Name) and node.id in self.exprs and node.id not in self.alias:
            self.visit(node)  # a mask variable: its conditions were recorded where it was built
            return
        c = self.column(node)
        if c:  # L.counts, L.prescription: a boolean column used as a mask
            self._add_filter(c, "bool", True, False)
            self._touch(c)
            return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            f = node.func.attr
            if f in ("isin", "contains", "startswith", "endswith", "notna", "isna", "isnull", "notnull", "between",
                     "match", "fullmatch"):
                c = self.inner_column(node.func.value)
                if c:
                    op = {"notnull": "notna", "isnull": "isna"}.get(f, f)
                    val = self.value(node.args[0]) if node.args else None
                    if f == "between" and len(node.args) >= 2:
                        val = [self.value(node.args[0]), self.value(node.args[1])]
                    self._add_filter(c, op, val, False)
                    for a in node.args:
                        self.visit(a)
                    return
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "H" and f in MASK_HELPERS and node.args:
                c = self.inner_column(node.args[0]) or ((self.root(node.args[0]), None) if self.root(node.args[0]) else None)
                self.helpers.append(f)
                if c:
                    self._add_filter((c[0], c[1] or MASK_HELPERS[f]), MASK_HELPERS[f],
                                     self.value(node.args[1]) if len(node.args) > 1 else None, False)
                return
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "H" and f == "in_period" and node.args:
                c = self.inner_column(node.args[0])
                p = self.period_text(node.args[1]) if len(node.args) > 1 else "?"
                self.periods.append(p)
                self.helpers.append("in_period")
                if c:
                    self._add_filter(c, "in_period", p, False)
                return
        self.visit(node)

    def visit_Compare(self, node):
        left, ops, rights = node.left, node.ops, node.comparators
        for op, right in zip(ops, rights):
            c, val, flip = self.inner_column(left), right, False
            if not c:
                c, val, flip = self.inner_column(right), left, True
            if c:
                name, neg = {ast.Eq: ("==", False), ast.NotEq: ("==", True), ast.In: ("in", False),
                             ast.NotIn: ("in", True), ast.Is: ("==", False), ast.IsNot: ("==", True),
                             ast.Gt: (">", False), ast.GtE: (">=", False), ast.Lt: ("<", False),
                             ast.LtE: ("<=", False)}[type(op)]
                if flip and name in (">", ">=", "<", "<="):
                    name = {">": "<", ">=": "<=", "<": ">", "<=": ">="}[name]
                v = self.value(val)
                if name == "==" and v is False:  # X.counts == False
                    name, v, neg = "bool", True, not neg
                elif name == "==" and v is True:
                    name = "bool"
                self._add_filter(c, name, v, neg)
            left = right
        self.generic_visit(node)

    def _add_filter(self, c, op, value, neg):
        f = (c[0], c[1], op, value, bool(neg) ^ (self._neg % 2 == 1))
        if f not in self.filters:
            self.filters.append(f)

    def visit_Call(self, node):
        f = node.func
        if isinstance(f, ast.Name) and f.id == "len" and node.args:
            t = self.root(node.args[0])
            if t:
                self.aggs.append(("len", t, None))
        if isinstance(f, ast.Attribute):
            if isinstance(f.value, ast.Name) and f.value.id == "H":
                self.helpers.append(f.attr)
                if f.attr in ("unit_factor", "split_units"):
                    self.convert = True
                if f.attr not in PERIOD_HELPERS and f.attr not in MASK_HELPERS and f.attr != "in_period":
                    for a in node.args:  # H.stock_at(L, N, pk, day): the period of a helper that filters itself
                        p = self.period_text(a)
                        if any(f"H.{h}(" in p for h in PERIOD_HELPERS):
                            self.periods.append(p)
                if f.attr == "in_period" or f.attr in MASK_HELPERS:
                    self._mask(node)
                    return
            elif f.attr == "sum" and (_is_mask_expr(f.value) or isinstance(f.value, ast.Name) and f.value.id in self.masks):
                t = self.root(f.value.left if isinstance(f.value, ast.Compare) else f.value)
                self.aggs.append(("count_true", t, None))  # (daily >= x).sum(), m.sum(): a count of rows
                self._mask(f.value)
                return
            elif f.attr in REDUCERS:
                c = self.inner_column(f.value)
                t = self.root(f.value)
                if c or t:
                    self.aggs.append((f.attr, c[0] if c else t, c[1] if c else None))
                if f.attr in ("nlargest", "nsmallest") and node.args:
                    self.head.append(self.value(node.args[0]))
            elif f.attr == "groupby":
                for a in node.args[:1]:
                    for col in self._cols_of(a):
                        self.group_by.append(col)
                for k in node.keywords:
                    if k.arg == "by":
                        self.group_by.extend(self._cols_of(k.value))
            elif f.attr == "sort_values":
                by = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "by"), None)
                asc = next((k.value for k in node.keywords if k.arg == "ascending"), None)
                asc = asc.value if isinstance(asc, ast.Constant) else (None if asc is not None else True)
                self.sort.append((self.value(by) if by is not None else None, asc))
            elif f.attr == "head" and node.args:
                self.head.append(self.value(node.args[0]))
        if isinstance(f, ast.Name) and f.id in ("sorted", "max", "min") and node.args:
            if f.id == "sorted":
                rev = next((k.value for k in node.keywords if k.arg == "reverse"), None)
                self.sort.append((None, not (isinstance(rev, ast.Constant) and rev.value)))
            else:  # max(revenues, key=revenues.get): a pick of the largest / smallest
                self.aggs.append((f.id, self.root(node.args[0]), None))
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "np"                 and f.attr in ("argmax", "argmin", "max", "min") and node.args:
            self.aggs.append(({"argmax": "idxmax", "argmin": "idxmin"}.get(f.attr, f.attr), self.root(node.args[0]), None))
        if isinstance(f, ast.Attribute) and f.attr == "sort" and not node.args:  # list.sort(reverse=True)
            rev = next((k.value for k in node.keywords if k.arg == "reverse"), None)
            self.sort.append((None, not (isinstance(rev, ast.Constant) and rev.value)))
        self.generic_visit(node)

    def _cols_of(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, (ast.List, ast.Tuple)):
            return [c for e in node.elts for c in self._cols_of(e)]
        c = self.inner_column(node)
        if c:
            return [c[1]]
        return [_src(node)[:60]]


def _is_mask_expr(node):
    """A comparison, a & / | / ~ of masks, or an H mask helper call."""
    if isinstance(node, ast.Compare):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitAnd, ast.BitOr)):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        return True
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and         isinstance(node.func.value, ast.Name) and node.func.value.id == "H" and         (node.func.attr == "in_period" or node.func.attr in MASK_HELPERS)


def extract(code):
    """The IR of a program (see the module docstring); `ok` is False when it does not parse or reads nothing."""
    ir = {"ok": False, "tables": [], "raw_tables": [], "periods": [], "filters": [], "aggs": [], "group_by": [],
          "sort": [], "head": [], "unit": {"qty": [], "convert": False, "unit_filters": []}, "answer_type": [],
          "helpers": [], "error": None}
    if not code or not code.strip():
        ir["error"] = "no code"
        return ir
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        ir["error"] = f"SyntaxError: {e.msg} (line {e.lineno})"
        return ir
    r = _Reader()
    try:
        r.visit(tree)
    except RecursionError:
        ir["error"] = "RecursionError"
        return ir
    unit_filters = [f[3] for f in r.filters if f[1] in ("unit", "base_unit", "dvt")]
    ir.update(tables=r.tables, raw_tables=r.raw, periods=list(dict.fromkeys(r.periods)),
              filters=[list(f) for f in r.filters], aggs=[list(a) for a in dict.fromkeys(r.aggs)],
              group_by=list(dict.fromkeys(r.group_by)), sort=[list(s) for s in r.sort], head=r.head,
              unit={"qty": sorted(r.qty_cols), "convert": r.convert, "unit_filters": unit_filters},
              answer_type=list(dict.fromkeys(r.types)), helpers=list(dict.fromkeys(r.helpers)))
    ir["ok"] = bool(ir["answer_type"]) and bool(ir["tables"] or ir["raw_tables"] or ir["helpers"])
    if not ir["ok"]:
        ir["error"] = "no ANSWER type" if not ir["answer_type"] else "reads no table or helper"
    return ir


def key(ir):
    """A canonical string of what the program computes, for grouping votes: equal programs up to names / order.

    Filters on the period column and the 'counts' mask are part of the key; column order and duplicates are not."""
    if not ir.get("ok"):
        return "?"
    filt = sorted(json.dumps(f, ensure_ascii=False, default=str) for f in ir["filters"])
    aggs = sorted({json.dumps(a[:1] + a[2:], ensure_ascii=False, default=str) for a in ir["aggs"]})
    return json.dumps([sorted(ir["tables"]), sorted(ir["raw_tables"]), sorted(ir["periods"]), filt, aggs,
                       sorted(map(str, ir["group_by"])), bool(ir["sort"]), ir["unit"]["qty"], ir["unit"]["convert"],
                       ir["answer_type"]], ensure_ascii=False, default=str)


def period_helpers(ir):
    """Names of the H period helpers the program filters on: {'month', 'this_month', ...}."""
    out = set()
    for p in ir.get("periods", []):
        for h in PERIOD_HELPERS:
            if f"H.{h}(" in p:
                out.add(h)
    return out | {h for h in ir.get("helpers", []) if h in PERIOD_HELPERS}
