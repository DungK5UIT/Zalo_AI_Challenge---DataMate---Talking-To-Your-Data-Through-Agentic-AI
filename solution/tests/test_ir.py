"""Program IR read back from code (datamate/ir.py, V1)."""
from datamate import ir


def _filters(code):
    return [tuple(f) for f in ir.extract(code)["filters"]]


def test_line_revenue_program():
    r = ir.extract('p = H.month(2025, 9)\n'
                   'm = L.counts & H.in_period(L.ts, p) & (L.product_name == "Topping Kem cheese")\n'
                   'ANSWER = {"type": "number", "answer": int(round(L.loc[m, "amount"].sum()))}\n')
    assert r["ok"] and r["tables"] == ["L"]
    assert r["periods"] == ["H.month(2025, 9)"]
    assert ("L", "counts", "bool", True, False) in map(tuple, r["filters"])
    assert ("L", "product_name", "==", "Topping Kem cheese", False) in map(tuple, r["filters"])
    assert r["aggs"] == [["sum", "L", "amount"]]
    assert r["answer_type"] == ["number"]


def test_alias_and_row_count():
    r = ir.extract('p = H.today(AS_OF)\no = O[O.counts & H.in_period(O.ts, p)]\n'
                   'ANSWER = {"type": "number", "answer": int(len(o))}')
    assert ["len", "O", None] in r["aggs"]
    assert ("O", "ts", "in_period", "H.today(AS_OF)", False) in map(tuple, r["filters"])
    assert ir.period_helpers(r) >= {"today"}


def test_negations():
    code = ('m = ~L.fee & (L.channel != "Shopee") & ~L.product_name.isin(["A", "B"]) & (L.counts == False)\n'
            'ANSWER = {"type": "number", "answer": L.loc[m, "amount"].sum()}')
    f = _filters(code)
    assert ("L", "fee", "bool", True, True) in f
    assert ("L", "channel", "==", "Shopee", True) in f
    assert ("L", "product_name", "isin", ["A", "B"], True) in f
    assert ("L", "counts", "bool", True, True) in f


def test_double_negation_is_positive():
    f = _filters('m = ~(L.channel != "Zalo")\nANSWER = {"type": "number", "answer": L[m].amount.sum()}')
    assert ("L", "channel", "==", "Zalo", False) in f


def test_helper_wrapped_column_and_local_constant():
    code = ('st = "cancelled"\no = O[H.order_status(O.status) == st]\n'
            'ANSWER = {"type": "percent", "answer": H.pct(len(o), len(O))}')
    assert ("O", "status", "==", "cancelled", False) in _filters(code)


def test_groupby_sort_head_units():
    r = ir.extract('l = L[L.counts & (L.base_unit == "thùng")]\n'
                   'q = H.unit_factor(U, "x", "thùng")\n'
                   't = l.groupby("product_name")["qty_base"].sum().sort_values(ascending=False).head(3)\n'
                   'ANSWER = {"type": "list", "answer": t.index.tolist()}')
    assert r["group_by"] == ["product_name"]
    assert r["sort"] == [[None, False]]
    assert r["head"] == [3]
    assert r["unit"] == {"qty": ["qty_base"], "convert": True, "unit_filters": ["thùng"]}
    assert ["sum", "L", "qty_base"] in r["aggs"]


def test_shadowed_table_name_and_substituted_period():
    r = ir.extract('D = pd.Timestamp("2026-08-02")\nN = 30\nafter = H.next_n_days(N, D)\nbefore = H.before(after)\n'
                   'a = L[L.counts & H.in_period(L.ts, before)].qty_base.sum()\n'
                   'ANSWER = {"type": "percent", "answer": a}')
    assert r["tables"] == ["L"]  # D and N are local values here, not the deliveries / purchases tables
    assert r["periods"] == ["H.before(H.next_n_days(30, pd.Timestamp('2026-08-02')))"]
    assert ir.period_helpers(r) >= {"before", "next_n_days"}


def test_frame_helper_columns_count_true_and_loops():
    r = ir.extract('debt = H.debt_at(O, P, H.up_to("2026-02-27"))\ndebt = debt[debt.age > 15]\n'
                   'n = (debt.owed > 0).sum()\nout = []\n'
                   'for p in [H.month(2025, 9), H.month(2025, 10)]:\n'
                   '    out.append(L[H.in_period(L.ts, p)].amount.sum())\n'
                   'ANSWER = {"type": "list", "answer": out}')
    assert ("H:debt_at", "age", ">", 15, False) in map(tuple, r["filters"])
    assert ["count_true", "H:debt_at", None] in r["aggs"]
    assert 'H.up_to(\'2026-02-27\')' in r["periods"]
    assert "[H.month(2025, 9), H.month(2025, 10)]" in r["periods"]
    assert ir.period_helpers(r) >= {"month", "up_to"}


def test_shift_mask_is_a_filter():
    f = _filters('m = O.counts & H.shift_mask(O.ts, "afternoon")\n'
                 'ANSWER = {"type": "number", "answer": O.loc[m, "revenue"].sum()}')
    assert ("O", "ts", "shift", "afternoon", False) in f


def test_raw_table_columns():
    r = ir.extract('t = T["BaoCaoTonKho.xlsx"]\nANSWER = {"type": "number", "answer": t["Tồn cuối kỳ"].sum()}')
    assert r["ok"] and r["raw_tables"] == ["BaoCaoTonKho.xlsx"]
    assert ["sum", "T:BaoCaoTonKho.xlsx", "Tồn cuối kỳ"] in r["aggs"]


def test_failures_are_reported_not_raised():
    assert ir.extract("")["error"] == "no code"
    bad = ir.extract('ANSWER = {"type": "number", "answer": (1}')
    assert not bad["ok"] and bad["error"].startswith("SyntaxError")
    assert ir.extract("x = 1")["error"] == "no ANSWER type"
    assert ir.key(bad) == "?"


def test_key_ignores_names_and_order():
    a = ('p = H.month(2025, 9)\nm = L.counts & H.in_period(L.ts, p) & (L.group == "điện")\n'
         'ANSWER = {"type": "number", "answer": L.loc[m, "amount"].sum()}')
    b = ('per = H.month(2025, 9)\nx = L[(L.group == "điện") & H.in_period(L.ts, per) & L.counts]\n'
         'ANSWER = {"type": "number", "answer": x["amount"].sum()}')
    c = a.replace('"amount"', '"qty_base"')
    assert ir.key(ir.extract(a)) == ir.key(ir.extract(b))
    assert ir.key(ir.extract(a)) != ir.key(ir.extract(c))
