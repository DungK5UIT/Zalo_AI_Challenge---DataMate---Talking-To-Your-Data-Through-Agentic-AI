"""Standard sales tables for one shop, built once from the roles of its columns (roles.py) and the rulebook.

`build(T, readme)` returns {"lines": DataFrame, "orders": DataFrame} (or {} when no sales table is found):

lines  one row per sold line, after the rulebook's file rules (§8): order-level blanks filled from the first line
       of the order, identical lines of the same order counted once.
       columns: order_id, ts (order date and time), status, counts (order counts in revenue: not cancelled, not
       returned), product_code, product_name, group, unit, qty, qty_base, unit_price, amount (line amount after
       line discount), cost, customer_id, customer_name, channel, payment_method, staff, staff_name, line_no
orders one row per order: order_id, ts, status, counts, revenue (sum of line amounts), n_lines, customer_id,
       customer_name, channel, payment_method, staff, staff_name, order_total, goods_total, order_discount, shipping,
       paid, debt

Statuses are 'done', 'cancelled', 'returned', 'shipping'. An order with any returned line, a returned quantity
in a lot table or a return slip is 'returned' as a whole (§1).
"""
import re

import numpy as np
import pandas as pd

from . import helpers as H
from . import parse
from . import roles as R

ORDER_ROLES = ["ts", "date", "datetime", "time", "status", "note", "customer_id", "customer_name", "customer_group", "channel",
               "payment_method", "staff", "order_total", "goods_total", "order_discount", "shipping", "paid", "debt",
               "trade_in"]
LINE_ROLES = ["product_code", "product_name", "group", "unit", "qty", "qty_base", "unit_price", "amount",
              "line_discount", "discount", "cost", "line_no", "returned_qty", "imei"]
_NOT_SALES = re.compile(r"nhap|giao ?hang|phieu ?giao|lo\b|_lo|lo_|banthelo|bantheolo|thanh ?toan|phieu ?thu|so ?quy|"
                        r"ton|han ?no|cong ?no|chi ?phi|quy ?doi|don ?vi|gia\b|bang ?gia|lich ?su")


def status_of(v):
    """'cancelled' / 'returned' / 'shipping' / 'done' for one status text; None when blank."""
    if v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "None", "nan"):
        return None
    k = H.unaccent(v)
    s = H.order_status(v)
    if s != "ok":
        return s
    if re.search(r"dang|cho giao|chua giao|ship|van chuyen|xu ly|gui", k):
        return "shipping"
    return "done"


def _tname(name):
    return H.unaccent(name.split("::")[-1] if "::" in name and not name.endswith("::*") else name.split("::")[0])


def _pick_lines(T, RL):
    best = None
    for n, r in RL.items():
        v = set(r.values())
        if not ({"product_name", "product_code"} & v and {"qty", "qty_base"} & v and {"amount", "unit_price"} & v):
            continue
        if "purchase_id" in v or "supplier" in v or _NOT_SALES.search(_tname(n).replace("_", " ")):
            continue
        if best is None or len(T[n]) > len(T[best]):
            best = n
    return best


def _pick_orders(T, RL, lines_name):
    best = None
    for n, r in RL.items():
        v = set(r.values())
        if n == lines_name or "order_id" not in v or {"product_name", "product_code"} & v:
            continue
        if "payment_id" in v or "purchase_id" in v or _NOT_SALES.search(_tname(n).replace("_", " ")):
            continue
        if not ({"date", "datetime", "status", "order_total"} & v):
            continue
        if best is None or len(T[n]) > len(T[best]):
            best = n
    return best


def _frame(df, roles, wanted):
    """Columns of df renamed to their roles (first column of each role wins)."""
    out = {}
    for c, r in roles.items():
        if r in wanted and r not in out:
            out[r] = df[c]
            if r in _CODES and df[c].dtype == object:  # "SP0017  " and " SP0017" are one code
                out[r] = df[c].map(lambda v: v.strip() if isinstance(v, str) else v)
    return pd.DataFrame(out, index=df.index)


_CODES = {"order_id", "product_code", "customer_id", "purchase_id", "payment_id", "supplier", "staff"}


def _time_of_day(df, roles):
    """Time of day for each row from a datetime column of the table that has no role, when the roled date /
    datetime columns carry none (a POS export: "Thời gian" = the day, "Thời gian tạo" = the moment the order was
    created). The column must fall on the same day as the roled date on nearly every row, so a birthday, an expiry
    or a payment date is never taken. None when there is no such column."""
    dated = [c for c, r in roles.items() if r in ("datetime", "date") and pd.api.types.is_datetime64_any_dtype(df[c])]
    if not dated:
        return None
    base = df[dated[0]]
    if base.notna().sum() == 0 or (base.dropna().dt.hour != 0).any():
        return None  # the roled column has the time already
    for c in df.columns:
        if c in roles or not pd.api.types.is_datetime64_any_dtype(df[c]):
            continue
        both = df[c].notna() & base.notna()
        if both.sum() < 10 or (df[c][both].dt.hour != 0).mean() < 0.3:
            continue
        if (df[c][both].dt.normalize() == base[both].dt.normalize()).mean() >= 0.95:
            return df[c] - df[c].dt.normalize()
    return None


def _timestamp(f):
    ts = None
    for c in ("datetime", "date"):
        if c in f and pd.api.types.is_datetime64_any_dtype(f[c]):
            ts = f[c] if ts is None else ts.fillna(f[c])
    if ts is None:
        return pd.Series(pd.NaT, index=f.index)
    if "tod" in f and ts.notna().any() and (ts.dropna().dt.hour == 0).all():  # see _time_of_day
        ts = ts.dt.normalize() + f["tod"].fillna(pd.Timedelta(0))
    if "time" in f and ts.notna().any() and (ts.dt.hour == 0).all():
        t = f["time"]
        if pd.api.types.is_datetime64_any_dtype(t):
            ts = ts.dt.normalize() + (t - t.dt.normalize())
        else:
            ts = ts.dt.normalize() + pd.to_timedelta(t.astype(str).str.strip().where(
                t.astype(str).str.contains(":"), None).map(lambda s: s if s is None or s.count(":") == 2 else s + ":00"),
                errors="coerce").fillna(pd.Timedelta(0))
    return ts


def _fill_orders(f, cols):
    """§8: blanks in order-level columns on later lines of an order take the value of the order's first line."""
    if "order_id" not in f:
        return f
    f["order_id"] = f["order_id"].ffill()
    for c in cols:
        if c in f and c != "order_id":
            f[c] = f[c].fillna(f.groupby("order_id")[c].transform("first"))
    return f


def unread(S):
    """True when build() recognised no sales or repair record at all (no lines, orders or repair slips): the
    agent would then work on raw tables it was never trained on (scripts/perturb_shops.py cols: 5/73 right)."""
    S = S or {}
    return all(S.get(k) is None or not len(S[k]) for k in ("lines", "orders", "repairs"))


def build(T, readme):
    RL = R.assign(T, readme)
    ln = _pick_lines(T, RL)
    status = {}  # side table -> "ok" | "absent" | "error: ..." (see _safe)
    if ln is None:
        rep = _safe(_repairs, T, RL, status=status, name="repairs")
        if rep is not None:
            return {"lines": None, "orders": None, "repairs": rep,
                    "staff": _safe(_staff, T, RL, status=status, name="staff"), "status": status}
        out = _orders_only(T, RL)
        if out:
            out["status"] = status
        return out
    f = _frame(T[ln], RL[ln], ["order_id"] + LINE_ROLES + ORDER_ROLES)
    tod = _time_of_day(T[ln], RL[ln])
    if tod is not None:
        f["tod"] = tod
    f = _drop_footers(f)
    f = _fill_orders(f, ORDER_ROLES + ["tod"])
    if "order_id" in f:  # identical lines of the same order: export error, count once (§8); after the fill,
        rest = [c for c in T[ln].columns  # so continuation lines of different orders are not taken as copies
                if not str(c).endswith("__raw") and c not in ("_sheet", "_file") and c not in RL[ln]]
        f = pd.concat([f, T[ln].loc[f.index, rest]], axis=1).drop_duplicates().drop(columns=rest)

    on = _pick_orders(T, RL, ln)
    if on is not None and "order_id" in f:
        ro = dict(RL[on])
        if "order_discount" not in ro.values():  # the order list's one discount column is the order's discount
            ro = {c: ("order_discount" if r == "discount" else r) for c, r in ro.items()}
        o = _frame(T[on], ro, ["order_id"] + ORDER_ROLES)
        tod = _time_of_day(T[on], RL[on])
        if tod is not None:
            o["tod"] = tod
        o = o.drop_duplicates("order_id")
        o["order_id"] = o["order_id"].astype(str)
        f["order_id"] = f["order_id"].astype(str)
        f = f.drop(columns=[c for c in o.columns if c != "order_id" and c in f]).merge(o, on="order_id", how="left")

    f["ts"] = _timestamp(f)
    f = f.drop(columns=["tod"], errors="ignore")
    st = f["status"].map(status_of) if "status" in f else pd.Series(None, index=f.index, dtype=object)
    if "note" in f:  # §8: a book without a status column writes the status in the note
        st = st.fillna(f["note"].map(lambda v: status_of(v) if status_of(v) in ("cancelled", "returned", "shipping")
                                     else None))
    f["status"] = st.fillna("done")
    if "qty" in f and "order_id" in f:  # returned goods written as negative quantities on the same order
        neg = f.loc[pd.to_numeric(f["qty"], errors="coerce") < 0, "order_id"].unique()
        f.loc[f["order_id"].isin(neg), "status"] = f.loc[f["order_id"].isin(neg), "status"].where(
            lambda s: s == "cancelled", "returned")
    if "order_id" in f:
        returned = _returned_orders(T, RL, f)
        f.loc[f["order_id"].isin(returned) & (f["status"] != "cancelled"), "status"] = "returned"
        rank = {"cancelled": 3, "returned": 2, "shipping": 1, "done": 0}
        worst = f.groupby("order_id")["status"].agg(lambda s: max(s, key=rank.get))
        f["status"] = f["order_id"].map(worst)
    f["counts"] = ~f["status"].isin(["cancelled", "returned"])

    if "amount" not in f:
        f["amount"] = f["qty"] * f["unit_price"] - f.get("line_discount", 0)
    derived_qb = "qty_base" not in f
    if derived_qb:
        f["qty_base"] = f["qty"] * _factors(T, RL, readme, f)
    has_orders = "order_id" in f
    if not has_orders:  # a book without order codes: every line is its own record (§8 "Bảng không ghi theo đơn")
        f["order_id"] = ["L%d" % i for i in range(len(f))]
    f = _expand_abbr(T, RL, f)
    f = _split_toppings(f)
    f = _join_catalogs(T, RL, f, ln)
    f = _group_from_names(f, readme, status)
    f = _flag_fees(f)
    f = _join_staff(T, RL, f)
    if "base_unit" in f and "unit" in f:  # §10: a unit with no conversion row is the base unit (factor 1)
        own = f["base_unit"].isna() & (f["qty_base"] == f["qty"])
        f.loc[own, "base_unit"] = f.loc[own, "unit"]
    f = _join_drugs(T, RL, f)
    extras = None
    if "qty" in f and "product_name" in f:  # Voucher / Dùng điểm / Phí ship lines carry no quantity: not goods
        nongoods = f["qty"].isna() & f["product_name"].notna()
        if nongoods.any():
            extras, f = f[nongoods].reset_index(drop=True), f[~nongoods]
    f["customer_key"] = customer_key(f)
    f = _canonical_names(f)
    f = _phone_lines(f)
    lines = f.reset_index(drop=True)
    orders = _orders(lines)
    orders = _safe(lambda: _join_credit_terms(T, RL, orders, {ln, on}), status=status, name="credit_terms") \
        if orders is not None and len(orders) else orders
    if orders is None:
        orders = _orders(lines)
    payments, installments = _safe(_payments, T, RL, orders, {ln, on}, status=status, name="payments"), None
    if payments is None:
        books = _safe(_credit_books, T, orders, status=status, name="credit_books")
        if books:
            orders, payments, installments = books
            status["payments"] = "ok"
        else:
            notes = _safe(_payments_from_notes, lines, orders, status=status, name="payments_from_notes")
            if notes is not None:
                payments, status["payments"] = notes, "ok"
    ti = _safe(_join_trade_in, T, RL, orders, {ln, on}, status=status, name="trade_in")
    orders = ti if ti is not None else orders
    orders, payments = _finish_credit(orders, payments, status)
    purchases = _safe(lambda: _names_from_lines(_purchases(T, RL), lines), status=status, name="purchases")
    conversions = _safe(_conversions, T, RL, readme, lines, purchases, not derived_qb, status=status,
                        name="conversions")
    if derived_qb and conversions is not None and "unit" in lines:  # one code path, keyed by product_key
        lines["qty_base"] = pd.to_numeric(lines["qty"], errors="coerce") * _purchase_factors(lines, conversions)
        if "base_unit" in lines:
            base = conversions[conversions["factor"] == 1.0].drop_duplicates("product_key").set_index("product_key")["unit"]
            big = lines["qty_base"] != lines["qty"]
            lines.loc[big, "base_unit"] = lines.loc[big, "product_key"].map(base).fillna(lines.loc[big, "base_unit"])
    if purchases is not None and "qty" in purchases and "qty_base" not in purchases:  # purchase units -> base
        purchases["qty_base"] = pd.to_numeric(purchases["qty"], errors="coerce") * (
            _purchase_factors(purchases, conversions) if "unit" in purchases else 1.0)
    return {"lines": lines, "orders": orders, "has_order_ids": has_orders, "extras": extras,
            "payments": payments, "purchases": purchases,
            "prices": _safe(lambda: _names_from_lines(_prices(T, RL, lines), lines), status=status, name="prices"),
            "deliveries": _safe(_deliveries, T, RL, ln, status=status, name="deliveries"),
            "aliases": _safe(_aliases, T, RL, status=status, name="aliases"),
            "stock": _safe(_stock, T, RL, lines, purchases, orders, status=status, name="stock"),
            "lots": _safe(_lots, T, RL, purchases, status=status, name="lots"),
            "warranty": _safe(_warranty, T, status=status, name="warranty"),
            "expenses": _safe(_expenses, T, RL, status=status, name="expenses"),
            "conversions": conversions,
            "installments": installments, "status": status}


_CONV_EQ = re.compile(r"1\s+([^\W\d_]+(?: [^\W\d_]+)?)\s*=\s*([\d.,]+)\s*([^\W\d_]+)")
_CONV_NUM_UNIT = re.compile(r"^\s*([\d.,]+)\s*([^\W\d_]+(?: [^\W\d_]+)?)\s*$")


def _conversion_cell(cell, big_unit):
    """One conversion cell -> [(unit, n, ref)]: "24" -> [(big, 24, None)]; "15 vỉ" -> [(big, 15, "vỉ")] (15 of
    the unit right below, not base units); "1 thùng = 4 bịch; 1 lốc = 12 hộp" -> [("thùng", 4, "bịch"), ...]."""
    if cell is None or (isinstance(cell, float) and cell != cell):
        return []
    s = str(cell).strip()
    found = _CONV_EQ.findall(s)
    if found:
        return [(u, float(n.replace(",", ".")), ref) for u, n, ref in found]
    m = _CONV_NUM_UNIT.match(s)
    if m and big_unit is not None:
        return [(str(big_unit), float(m.group(1).replace(",", ".")), m.group(2))]
    fac = pd.to_numeric(s.replace(",", "."), errors="coerce")
    return [(str(big_unit), float(fac), None)] if big_unit is not None and fac == fac else []


def _resolve_chain(entries):
    """{unit: base units} from (unit, n, ref) rows of one product: n counts `ref` units (or base units when ref
    is None or unknown), so factor(unit) = n x factor(ref)."""
    by = {}
    for unit, n, ref in entries:
        by.setdefault(H.unaccent(unit).lower().strip(), (unit, n, H.unaccent(ref).lower().strip() if ref else None))

    def fac(key, depth=0):
        unit, n, ref = by[key]
        if ref is None or ref not in by or ref == key or depth > 4:
            return n
        return n * fac(ref, depth + 1)
    return {unit: fac(k) for k, (unit, _, _) in by.items()}


def _purchase_factors(purchases, U):
    """Base units per purchase unit of each purchase line, from U (1.0 when the unit is unknown there)."""
    if U is None or not len(U) or "product_key" not in purchases:
        return 1.0
    fac = {(pk, u): f for pk, u, f in zip(U["product_key"], U["unit_norm"], U["factor"])}
    uniq = {v: (H.unaccent(str(v)).lower().strip() if isinstance(v, str) else "") for v in purchases["unit"].unique()}
    units = purchases["unit"].map(uniq)
    return pd.Series([fac.get((pk, u), 1.0) for pk, u in zip(purchases["product_key"], units)],
                     index=purchases.index)


def _conversions(T, RL, readme, lines, purchases, ratio_ok=True):
    """U: base units per unit of each product (product_key, unit, factor, source); the base unit itself is 1.
    From the conversion tables (product + big unit + factor, or product code + unit + factor), the README list
    ("X: 1 thùng = 24 lon"), the base units of the lists, the ratios qty_base / qty observed on sales and
    purchase lines, and pack sizes written in product names ("hộp 3 vỉ x 10 viên"). First source wins."""
    rows = {}

    def put(pk, unit, fac, src):
        try:
            fac = float(fac)
        except (TypeError, ValueError):
            return
        if pk is None or (isinstance(pk, float) and pk != pk) or unit is None or fac != fac or fac <= 0:
            return
        key = (pk, H.unaccent(str(unit)).lower().strip())
        if key[1] and key not in rows:
            rows[key] = (fac, H.norm(str(unit)), src)

    key_of, code_key, names = {}, {}, {}
    for df in (lines, purchases):
        if df is None or "product_key" not in df:
            continue
        if "product_name" in df:
            for n, k in df[["product_name", "product_key"]].drop_duplicates().itertuples(index=False):
                if isinstance(n, str) and k is not None:
                    key_of.setdefault(H.name_key(n), k)
                    names.setdefault(k, n)
        if "product_code" in df:
            for c, k in df[["product_code", "product_key"]].drop_duplicates().itertuples(index=False):
                if c is not None and k is not None:
                    code_key.setdefault(str(c).strip(), k)

    def pk_of(row, v):
        for role in ("product_name", "name"):
            if role in v and isinstance(row[v[role]], str):
                return key_of.get(H.name_key(row[v[role]]))
        if "product_code" in v:
            return code_key.get(str(row[v["product_code"]]).strip())
        return None

    for n, r in RL.items():
        v = _role_cols(r)
        unit_col = v.get("big_unit") or v.get("unit")
        if "factor" not in v:
            continue
        raw_col = v["factor"] + "__raw" if v["factor"] + "__raw" in T[n] else v["factor"]
        entries = {}  # pk -> [(unit, n, ref unit or None)]
        for _, row in T[n].iterrows():
            pk = pk_of(row, v)
            if pk is None:
                continue
            big = row[unit_col] if unit_col else None
            for unit, fac, ref in _conversion_cell(row[raw_col], big):
                entries.setdefault(pk, []).append((unit, fac, ref))
        for pk, ents in entries.items():
            for unit, fac in _resolve_chain(ents).items():
                put(pk, unit, fac, "table")
    for m in re.finditer(r"^\s*- (.+?): 1 (.+?) = ([\d.,]+) (.+)$", readme, re.M):
        put(key_of.get(H.name_key(m.group(1))), m.group(2), m.group(3).replace(",", "."), "readme")
    for (n, u), fac in H.readme_bundles(readme, list(names.values())).items():
        put(key_of.get(H.name_key(n)), u, fac, "readme")
    for df in (lines, purchases):
        if df is not None and {"base_unit", "product_key"} <= set(df.columns):
            for pk, bu in df.dropna(subset=["base_unit"]).drop_duplicates("product_key")[
                    ["product_key", "base_unit"]].itertuples(index=False):
                put(pk, bu, 1.0, "base")
    if lines is not None and not ratio_ok and {"product_key", "unit"} <= set(lines.columns):
        for pk, u in lines[["product_key", "unit"]].dropna().drop_duplicates().itertuples(index=False):
            put(pk, u, 1.0, "base")  # rulebook 10: a unit with no conversion row is the base unit
    for df in ((lines if ratio_ok else None), purchases):  # ratios of a real qty_base column only
        if df is None or not {"product_key", "unit", "qty", "qty_base"} <= set(df.columns):
            continue
        d = df.dropna(subset=["product_key", "unit", "qty", "qty_base"])
        d = d[pd.to_numeric(d["qty"], errors="coerce") > 0]
        if not len(d):
            continue
        ratio = (pd.to_numeric(d["qty_base"], errors="coerce") / pd.to_numeric(d["qty"], errors="coerce")).round(6)
        for (pk, u), fac in ratio.groupby([d["product_key"], d["unit"]]).agg(lambda s: s.mode().iloc[0]).items():
            put(pk, u, fac, "lines")
    for pk, n in names.items():
        for unit, fac in H.factors_from_name(n).items():
            put(pk, unit, fac, "name")
    if not rows:
        return None
    return pd.DataFrame([{"product_key": pk, "product_name": names.get(pk), "unit": u, "unit_norm": un, "factor": f,
                          "source": s} for (pk, un), (f, u, s) in rows.items()]
                        ).sort_values(["product_key", "factor"]).reset_index(drop=True)


def _stock(T, RL, lines, purchases=None, orders=None):
    """K: the shop's stock, in base units, in one of three forms (stock_at reads all three):
    - snapshot (no ts column): one row per product, qty_base = stock at the end of the last day with data
      (README convention for 'Tồn cuối kỳ' / 'Tồn thực' reports);
    - ledger (ts column): one row per stock movement with qty_base = the balance AFTER it (a stock card such
      as the_kho.TonCuoi); the stock at a time is the last row of the product up to that time;
    - lot ledger (ts column), built when the shop sells from numbered lots (a lot-sales table: order, lot,
      quantity, quantity returned) and has no report: receipts of each lot (N) minus lot sales net of returns,
      cumulated per product. Columns: product_key, [product_code, product_name, unit,] [ts,] qty_base."""
    best = None
    for n, r in RL.items():
        v = _role_cols(r)
        if "stock" not in v or not ({"product_name", "product_code", "name"} & set(v)):
            continue
        f = _frame(T[n], r, ["product_code", "product_name", "name", "base_unit", "unit", "stock", "date", "datetime"])
        if "name" in f and "product_name" not in f:
            f = f.rename(columns={"name": "product_name"})
        f = f.rename(columns={"stock": "qty_base"})
        if "base_unit" in f and "unit" not in f:
            f = f.rename(columns={"base_unit": "unit"})
        f["qty_base"] = pd.to_numeric(f["qty_base"], errors="coerce")
        f = f.dropna(subset=["qty_base"])
        if not ({"date", "datetime"} & set(f.columns)):  # a stock card's movement time may carry no role
            dt = [c for c in T[n].columns if c not in r and pd.api.types.is_datetime64_any_dtype(T[n][c])]
            if dt:
                f["datetime"] = T[n].loc[f.index, dt[0]]
        if {"date", "datetime"} & set(f.columns):
            f["ts"] = _timestamp(f)
            key = "product_code" if "product_code" in f else "product_name"
            if f[key].duplicated().any() and f["ts"].notna().any():  # a stock card: balance after each movement
                f = f.sort_values("ts", kind="stable")
            else:
                f = f.drop(columns="ts")
        if len(f) and (best is None or len(f) > len(best)):
            best = f
    if best is None:
        best = _lot_ledger(T, RL, lines, purchases, orders)
        if best is None:
            return None
    best = _names_from_lines(best.reset_index(drop=True), lines)
    keep = [c for c in ("product_key", "product_code", "product_name", "unit", "ts", "qty_base") if c in best]
    return best[keep]


def _lot_sales(T, RL):
    """Lot sales table (lot, order_id, qty, ret): what was sold from each lot per order and what came back."""
    for n, r in RL.items():
        v = set(r.values())
        if "lot" in v and "order_id" in v and ({"qty", "lot_qty", "qty_base"} & v) and not ({"product_name", "product_code", "purchase_id"} & v):
            vc = _role_cols(r)
            t = T[n]
            qty_col = vc.get("lot_qty") or vc.get("qty_base") or vc["qty"]
            s = pd.DataFrame({"lot": t[vc["lot"]].astype(str).str.strip(), "order_id": t[vc["order_id"]].astype(str).str.strip(),
                              "qty": pd.to_numeric(t[qty_col], errors="coerce").fillna(0)})
            s["ret"] = pd.to_numeric(t[vc["returned_qty"]], errors="coerce").fillna(0) if "returned_qty" in vc else 0.0
            return s
    return None


def _lots(T, RL, purchases):
    """LOT: one row per numbered lot (rulebook pharmacy rules): lot, product_key, product_name, expiry, received_ts
    (receipt day), received (base units), sold, returned, remaining = received - sold + returned (returns go back
    to their lot), cost_base (purchase price per base unit of that lot). sold / returned / remaining are NaN when
    the shop has no lot-sales table. None without lot numbers on the purchase lines."""
    if purchases is None or "lot" not in purchases or purchases["lot"].isna().all():
        return None
    rec = purchases[~purchases["cancelled"].fillna(False).astype(bool)] if "cancelled" in purchases else purchases
    rec = rec[rec["lot"].notna()]
    qcol = "qty_base" if "qty_base" in rec else "qty"
    g = pd.DataFrame({"lot": rec["lot"].astype(str).str.strip(), "product_key": rec.get("product_key"),
                      "_q": pd.to_numeric(rec[qcol], errors="coerce").fillna(0),
                      "_a": pd.to_numeric(rec["amount"], errors="coerce") if "amount" in rec else np.nan, "ts": rec["ts"]})
    for c in ("product_name", "expiry"):
        if c in rec:
            g[c] = rec[c]
    spec = {"product_key": ("product_key", "first"), "received_ts": ("ts", "min"), "received": ("_q", "sum"), "_a": ("_a", "sum")}
    if "product_name" in g:
        spec["product_name"] = ("product_name", "first")
    if "expiry" in g:
        spec["expiry"] = ("expiry", "first")
    lot = g.groupby("lot", sort=False).agg(**spec)
    lot["cost_base"] = (lot["_a"] / lot["received"]).where(lot["received"] > 0)
    sales = _lot_sales(T, RL)
    if sales is not None:
        s = sales.groupby("lot")[["qty", "ret"]].sum()
        lot["sold"] = lot.index.map(s["qty"]).fillna(0.0)
        lot["returned"] = lot.index.map(s["ret"]).fillna(0.0)
        lot["remaining"] = lot["received"] - lot["sold"] + lot["returned"]
    else:
        lot["sold"] = lot["returned"] = lot["remaining"] = np.nan
    cols = [c for c in ("lot", "product_key", "product_name", "expiry", "received_ts", "received", "sold", "returned",
                        "remaining", "cost_base") if c in lot.reset_index()]
    return lot.reset_index()[cols]


def _warranty(T):
    """W: warranty visits from a 'Bảo hành' sheet: ts (day received), customer_name, phone, model, imei, bought_ts
    (day the device was sold), issue, action. None without such a sheet."""
    for n, t in T.items():
        if not re.search(r"bao ?hanh", _tname(n).replace("_", " "), re.I):
            continue
        keys = {R._key(c): c for c in t.columns if not str(c).endswith("__raw")}

        def col(*ks):
            return next((keys[k] for k in ks if k in keys), None)
        recv = col("ngaynhan", "ngaytiepnhan", "ngaybaohanh", "ngay")
        if recv is None:
            continue
        W = pd.DataFrame({"ts": pd.to_datetime(t[recv], errors="coerce")})
        for name, ks in (("customer_name", ("khach", "tenkhach", "khachhang", "tenkh")), ("phone", ("sdt", "sodienthoai", "dienthoai")),
                         ("model", ("may", "dongmay", "sanpham", "hang", "xe")), ("imei", ("imei",)),
                         ("bought_ts", ("ngaymua", "ngayban")), ("issue", ("loi", "mota", "trieuchung", "tinhtrang")),
                         ("action", ("xuly", "ketqua", "cachxuly", "huong xu ly"))):
            c = col(*ks)
            if c is not None:
                W[name] = pd.to_datetime(t[c], errors="coerce") if name == "bought_ts" else t[c]
        return W.dropna(subset=["ts"]).reset_index(drop=True)
    return None


def _expenses(T, RL):
    """E: the expense book (sổ chi phí): ts, amount, group, note. None without an expense column."""
    for n, r in RL.items():
        v = _role_cols(r)
        t = T[n]
        keys = {R._key(c): c for c in t.columns if not str(c).endswith("__raw")}
        by_name = bool(re.search(r"chi ?phi", _tname(n).replace("_", " "), re.I))
        if ("expense" not in v and not by_name) or "product_name" in v or "qty" in v or "order_id" in v:
            continue
        amount = v.get("expense") or v.get("amount") or next((keys[k] for k in ("tienchi", "sotienchi", "sotien", "thanhtien", "tien") if k in keys), None)
        date_col = v.get("date") or v.get("datetime") or next(
            (c for c in t.columns if not str(c).endswith("__raw") and pd.api.types.is_datetime64_any_dtype(t[c])), None)
        if amount is None or date_col is None:
            continue
        E = pd.DataFrame({"ts": pd.to_datetime(t[date_col], errors="coerce"), "amount": pd.to_numeric(t[amount], errors="coerce")})
        group = v.get("group") or next((keys[k] for k in ("muc", "nhom", "loai", "khoan", "hangmuc") if k in keys), None)
        if group is not None:
            E["group"] = t[group]
        note = v.get("note") or next((keys[k] for k in ("ghichu", "luuy", "noidung") if k in keys), None)
        if note is not None:
            E["note"] = t[note]
        return E.dropna(subset=["ts", "amount"]).reset_index(drop=True)
    return None


def _lot_ledger(T, RL, lines, purchases, orders):
    """Stock ledger from numbered lots: +qty of each lot on its receipt day (N), −(sold − returned) of each lot
    sale on the order's day; qty_base = running balance per product. None without a lot-sales table."""
    if purchases is None or not {"lot", "product_key", "ts"} <= set(purchases.columns) or orders is None:
        return None
    sales = _lot_sales(T, RL)
    if sales is None:
        return None
    lot_product = dict(zip(purchases["lot"].dropna().astype(str).str.strip(), purchases.loc[purchases["lot"].notna(), "product_key"]))
    order_ts = dict(zip(orders["order_id"].astype(str), orders["ts"]))
    sales["product_key"] = sales["lot"].map(lot_product)
    sales["ts"] = sales["order_id"].map(order_ts)
    sales = sales.dropna(subset=["product_key", "ts"])
    out_rows = pd.DataFrame({"product_key": sales["product_key"], "ts": sales["ts"], "delta": -(sales["qty"] - sales["ret"])})
    qcol = "qty_base" if "qty_base" in purchases else "qty"
    rec = purchases[~purchases["cancelled"].fillna(False).astype(bool)] if "cancelled" in purchases else purchases
    in_rows = pd.DataFrame({"product_key": rec["product_key"], "ts": rec["ts"],
                            "delta": pd.to_numeric(rec[qcol], errors="coerce").fillna(0)}).dropna(subset=["product_key", "ts"])
    led = pd.concat([in_rows, out_rows]).sort_values("ts", kind="stable").reset_index(drop=True)
    led["qty_base"] = led.groupby("product_key")["delta"].cumsum()
    if "product_name" in purchases:
        names = dict(zip(purchases["product_key"], purchases["product_name"]))
        led["product_name"] = led["product_key"].map(names)
    return led.drop(columns="delta")


def _model_groups(models):
    """{written model: model} where spellings that differ only in case, spaces, 'α' or by abbreviation (a prefix,
    a suffix, the initials: 'ab' = 'air blade', 'ex' = 'exciter', 'rsx' = 'wave rsx', 'vision' = 'vision 110')
    are one model (rulebook: "chỉ khác hoa/thường hoặc ghi tắt là cùng một dòng"). The display name is the
    usual spelling of the full form."""
    def k(m):
        return re.sub(r"\s+", "", H.unaccent(str(m)).replace("α", "alpha").lower())

    count = models.value_counts()
    keys = {}
    for m, n in count.items():
        keys.setdefault(k(m), []).append((n, m))
    words = {kk: H.unaccent(v[0][1].replace("α", "alpha")).lower().split() for kk, v in keys.items()}

    def parent(kk):
        longer = [o for o in keys if o != kk and len(o) > len(kk) and (
            o.startswith(kk) or o.endswith(kk) or "".join(w[0] for w in words[o]) == kk)]
        return max(longer, key=lambda o: sum(n for n, _ in keys[o])) if longer else None

    root = {}
    for kk in keys:
        r, seen = kk, set()
        while parent(r) and r not in seen:
            seen.add(r)
            r = parent(r)
        root[kk] = r
    name = {r: max(keys[r])[1] for r in set(root.values())}  # the full (unabbreviated) form, its usual spelling
    return {m: name[root[k(m)]] for m in count.index}


def _repairs(T, RL):
    """R: one row per repair slip (a vehicle visit): ts, model (spellings merged), plate, jobs (text as written),
    mechanic (full name from the staff list when the book writes a nickname), amount, warranty (slip noted as
    warranty: free return visit), paid (amount > 0)."""
    for n, r in RL.items():
        v = _role_cols(r)
        if "vehicle" not in v or not ({"date", "datetime"} & set(v)):
            continue
        f = _frame(T[n], r, ["date", "datetime", "vehicle", "jobs", "mechanic", "order_total", "amount", "note"])
        f["ts"] = _timestamp(f)
        if "amount" not in f:
            f = f.rename(columns={"order_total": "amount"})
        car = f["vehicle"].astype(str).str.strip().str.extract(r"^(.*?)\s*([0-9]{2}[A-Za-z]{1,2}[0-9]?[-. ]?[0-9.]{4,7})$")
        f["plate"] = car[1].str.upper().str.replace(r"[^0-9A-Z]", "", regex=True)
        f["model"] = car[0].where(car[0].notna() & (car[0] != ""), f["vehicle"]).str.strip()
        f["model"] = f["model"].map(_model_groups(f["model"]))
        if "mechanic" in f:
            names = [x for x in (_staff(T, RL) or {}).get("name", []) if isinstance(x, str)]

            def full(nick):
                if not isinstance(nick, str):
                    return nick
                short = re.sub(r"^(a|anh|chị|chi|c|em|e)[ .]+", "", nick.strip(), flags=re.I).strip()
                hit = [x for x in names if H.name_key(x).split()[-1] == H.name_key(short)]
                return hit[0] if len(hit) == 1 else short
            f["mechanic"] = f["mechanic"].map(full)
        note = f["note"].map(lambda x: H.unaccent(str(x)).lower() if isinstance(x, str) else "") if "note" in f else ""
        f["warranty"] = note.str.contains("bao hanh") if "note" in f else f["amount"].eq(0)
        f["paid"] = f["amount"].fillna(0) > 0
        f["counts"] = True  # every slip counts (the book keeps no cancelled slips); models write R.counts like L.counts
        keep = ["ts", "model", "plate", "jobs", "mechanic", "amount", "warranty", "paid", "counts", "note"]
        return f[[c for c in keep if c in f]].sort_values("ts").reset_index(drop=True)
    return None


def _staff(T, RL):
    """Staff list: {"name": [...], "commission_pct": [...]} (commission on the month's slips they did)."""
    for n, r in RL.items():
        v = _role_cols(r)
        if "staff_name" in v:
            out = {"name": T[n][v["staff_name"]].tolist()}
            if "commission_pct" in v:
                out["commission_pct"] = T[n][v["commission_pct"]].tolist()
            return out
    return None


def _aliases(T, RL):
    """{other name as customers type it: product name} from a catalog column of alternative names
    ("similac 2, similac số 2")."""
    out = {}
    for n, r in RL.items():
        v = _role_cols(r)
        pname = v.get("product_name") or v.get("name")
        if "alias" not in v or not pname:
            continue
        for name, al in zip(T[n][pname], T[n][v["alias"]]):
            if isinstance(name, str) and isinstance(al, str):
                for a in al.split(","):
                    if a.strip():
                        out[a.strip()] = name
    return out or None


def _deliveries(T, RL, ln):
    """D: one row per delivered line: order_id, ts (delivery day), round (delivery run of the order, 1, 2, ...),
    product_name, qty_base. A delivery run = one (order_id, round)."""
    for n, r in RL.items():
        v = _role_cols(r)
        if n == ln or "order_id" not in v or not ({"date", "datetime"} & set(v)):
            continue
        if "delivery_round" not in v and not re.search(r"giao", _tname(n)):
            continue
        f = _frame(T[n], r, ["order_id", "date", "datetime", "delivery_round", "product_name", "qty_base", "qty"])
        f["ts"] = _timestamp(f)
        f = f.rename(columns={"delivery_round": "round"})
        if "qty_base" not in f and "qty" in f:
            f = f.rename(columns={"qty": "qty_base"})
        if "round" not in f:  # no run number: one run per order and day
            f["round"] = f.groupby("order_id")["ts"].rank(method="dense").astype(int)
        keep = [c for c in ("order_id", "ts", "round", "product_name", "qty_base") if c in f]
        return f[keep].reset_index(drop=True)
    return None


def _names_from_lines(df, lines):
    """Give a side table keyed by product_code the product_name / product_key / group of the sales lines, so a
    product is found the same way in every table."""
    if df is None:
        return df
    if "product_code" not in df or lines is None or "product_code" not in lines:
        if "product_name" in df and "product_key" not in df:
            by_name = {}
            if lines is not None and {"product_name", "product_key"} <= set(lines.columns):
                for n, k in zip(lines["product_name"], lines["product_key"]):  # the lines' key (a code when
                    if isinstance(n, str) and k is not None:                 # the shop has codes) by name
                        by_name.setdefault(H.name_key(n), k)
            df["product_key"] = df["product_name"].map(
                lambda v: by_name.get(H.name_key(v), H.name_key(v)) if isinstance(v, str) else None)
        return df
    cols = [c for c in ("product_name", "product_key", "group") if c in lines]
    ref = lines.dropna(subset=["product_code"]).drop_duplicates("product_code").set_index("product_code")[cols]
    ref.index = ref.index.astype(str)
    code = df["product_code"].astype(str)
    for c in cols:
        got = code.map(ref[c])
        df[c] = df[c].fillna(got) if c in df else got
    if "product_key" not in df and "product_name" in df:
        df["product_key"] = df["product_name"].map(lambda v: H.name_key(v) if isinstance(v, str) else None)
    return df


def _safe(fn, *args, status=None, name=None):
    """Side tables are optional: a shop whose files do not fit leaves that table None (raw T still works).
    `status[name]` records why: "ok", "absent" (the builder found no such table: the shop does not record it)
    or "error: <exception>" (the files have it but reading failed: never a reason to call a question unanswerable)."""
    try:
        out = fn(*args)
    except Exception as e:  # noqa: BLE001 -- any layout surprise must not cost the sales tables
        if status is not None:
            status[name] = f"error: {type(e).__name__}: {e}"[:300]
        return None
    if status is not None:
        status[name] = "ok" if out is not None else "absent"
    return out


_PURCHASE_ROLES = ["purchase_id", "date", "datetime", "supplier", "status", "note", "purchase_total",
                   "product_code", "product_name", "name", "unit", "qty", "unit_price", "amount", "lot", "expiry"]


def _purchases(T, RL):
    """N: one row per purchase line: purchase_id, ts, supplier, product_code, product_name, unit, qty,
    unit_price, amount (line cost), lot, expiry, cancelled (slip cancelled), purchase_total (whole slip)."""
    heads, lines = [], []
    for n, r in RL.items():
        tn = _tname(n).replace("_", " ")
        if not (re.search(r"nhap", tn) or "purchase_id" in r.values()) or re.search(r"\blo ?hang|ton", tn):
            continue
        r = {c: ("purchase_id" if role == "order_id" else role) for c, role in r.items()}
        if "purchase_id" not in r.values() and not ({"product_name", "product_code"} & set(r.values())):
            continue
        f = _frame(T[n], r, _PURCHASE_ROLES)
        if "name" in f and "product_name" not in f:
            f = f.rename(columns={"name": "product_name"})
        (lines if {"product_name", "product_code"} & set(f.columns) else heads).append(f)
    if not lines:
        return None
    N = max(lines, key=len)
    if heads and "purchase_id" in N:
        h = max(heads, key=len).drop_duplicates("purchase_id")
        N = N.drop(columns=[c for c in h.columns if c != "purchase_id" and c in N]).merge(h, on="purchase_id", how="left")
    if "purchase_id" in N:
        N = _fill_orders(N.rename(columns={"purchase_id": "order_id"}), ["date", "datetime", "supplier", "status",
                                                                      "note", "purchase_total"])
        N = N.rename(columns={"order_id": "purchase_id"})
    N["ts"] = _timestamp(N)
    st = N["status"].map(status_of) if "status" in N else pd.Series(None, index=N.index)
    if "note" in N:
        st = st.fillna(N["note"].map(lambda v: "cancelled" if status_of(v) == "cancelled" else None))
    N["cancelled"] = st.eq("cancelled")
    if "amount" not in N and {"qty", "unit_price"} <= set(N.columns):
        N["amount"] = N["qty"] * N["unit_price"]
    return N.reset_index(drop=True)


def _prices(T, RL, lines):
    """PR: price history, one row per price change: product_code, product_name, ts (first day of the price),
    price (per base unit), old_price. Rows sorted by product then date."""
    for n, r in RL.items():
        v = _role_cols(r)
        if "price" not in v or not ({"date", "datetime"} & set(v)) or "order_id" in v:
            continue
        f = _frame(T[n], r, ["product_code", "product_name", "name", "date", "datetime", "price", "old_price"])
        if "name" in f and "product_name" not in f:
            f = f.rename(columns={"name": "product_name"})
        f["ts"] = _timestamp(f)
        if "product_name" not in f and "product_code" in f and lines is not None and {
                "product_code", "product_name"} <= set(lines.columns):
            names = lines.dropna(subset=["product_name"]).drop_duplicates("product_code").set_index(
                "product_code")["product_name"]
            f["product_name"] = f["product_code"].astype(str).map(names)
        keep = [c for c in ("product_code", "product_name", "ts", "price", "old_price") if c in f]
        return f[keep].sort_values([c for c in ("product_code", "product_name") if c in f][:1] + ["ts"]).reset_index(
            drop=True)
    return None


_PAY_TABLE = re.compile(r"thanh ?toan|phieu ?thu|so ?quy|payment")


def _payments(T, RL, orders, skip):
    """P: one row per customer payment (order_id, ts, amount, method), found by its values: a column of the
    shop's order codes, a date-time column and an amount (README: 'mỗi lần khách trả tiền cho một đơn là một dòng')."""
    if orders is None or not len(orders):
        return None
    ids = set(orders["order_id"].astype(str))
    for n, df in T.items():
        if n in skip or not _PAY_TABLE.search(_tname(n).replace("_", " ")):
            continue
        r = RL.get(n, {})
        cols = [c for c in df.columns if not str(c).endswith("__raw") and c not in ("_sheet", "_file")]
        oc = next((c for c in cols if df[c].dtype == object and df[c].astype(str).isin(ids).mean() > 0.5), None)
        tc = next((c for c in cols if pd.api.types.is_datetime64_any_dtype(df[c])), None)
        nums = [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) and c != oc]
        ac = next((c for c in nums if r.get(c) == "amount"), None) or next(
            (c for c in nums if re.search(r"tien|tri|amount", H.unaccent(c))), None) or (nums[0] if nums else None)
        if not (oc and tc and ac):
            continue
        mc = next((c for c in cols if r.get(c) == "payment_method" or re.search(
            r"phuong ?thuc|pttt|httt|hinh ?thuc|loai ?tt|^tt$", H.unaccent(c))), None)
        P = pd.DataFrame({"order_id": df[oc].astype(str), "ts": df[tc], "amount": pd.to_numeric(df[ac], errors="coerce")})
        if mc:
            P["method"] = df[mc]
        return P.dropna(subset=["amount"]).reset_index(drop=True)
    return None


_NOTE_DEBT = re.compile(r"\bno\b|ghi so|thieu")
_NOTE_SETTLED = re.compile(r"tra du|tra het|ck du|du roi|het roi|da thanh toan du")
_NOTE_AMOUNT = r"(\d[\d.,]*\s*(?:(?:tr\s*\d*|trieu|nghin|ngan|k|d|dong|vnd)\b)?)"


def _note_amount(text):
    """'20.000d' / '150 nghin' / '79k' (unaccented note text) -> 20000 / 150000 / 79000."""
    return parse.to_num(re.sub(r"\s*(?:d|dong|vnd)$", "đ", text.strip(" .,")))


def _note_debt(note, total):
    """(amount left unpaid on the purchase day, settled by the end of the data) from an order note such as
    'ghi nợ 280k, đã trả đủ', 'khách đưa trước 200k, còn thiếu 150 nghìn', 'nợ cả đơn'; None if no debt."""
    u = H.unaccent(str(note)).lower()
    if not _NOTE_DEBT.search(u):
        return None
    settled = bool(_NOTE_SETTLED.search(u))
    m = re.search(r"(?:\bno|ghi so|thieu(?: lai)?)\s+" + _NOTE_AMOUNT, u)
    if m and _note_amount(m.group(1)):
        return min(_note_amount(m.group(1)), total), settled
    m = re.search(r"(?:dua|tra|ck)(?: truoc)?\s+" + _NOTE_AMOUNT, u)
    if m and _note_amount(m.group(1)) and re.search(r"con lai|ghi so|\bno\b", u):
        return max(total - _note_amount(m.group(1)), 0.0), settled
    return total, settled  # "nợ cả đơn", "nợ, đã trả đủ": the whole order


def _payments_from_notes(lines, orders):
    """P for a shop that writes debt only in the order note (README: 'ghi chú nợ là tình trạng của đơn tính đến
    hết ngày cuối dữ liệu'). Every order is paid in full on its day except the unpaid part of a debt order; a
    debt the note says is settled is paid at the end of the data (its day is not written)."""
    if "note" not in lines or "order_total" not in orders or "paid" in orders or "debt" in orders:
        return None
    notes = lines.groupby("order_id", sort=False)["note"].first()
    end = orders["ts"].max().normalize() + pd.Timedelta(hours=23, minutes=59)
    rows = []
    for oid, ts, total in zip(orders["order_id"], orders["ts"], orders["order_total"]):
        if total != total:
            continue
        d = _note_debt(notes.get(oid), total) if notes.get(oid) is not None else None
        owed, settled = d if d else (0.0, False)
        if total - owed > 0:
            rows.append((str(oid), ts, total - owed))
        if owed > 0 and settled:
            rows.append((str(oid), end, owed))
    if not any(_note_debt(n, 1.0) for n in notes.dropna()):
        return None
    return pd.DataFrame(rows, columns=["order_id", "ts", "amount"])


def _credit_books(T, orders):
    """A shop that keeps a debt book and an installment book next to its sales book (phone shops: 'Sổ nợ',
    'Trả góp'), linked by the order number. The sales book's 'Khách trả' is what the customer owes for the whole
    order. Returns (orders with order_total, P, G) or None:
    P: every order paid on its day except the part written in a book, then each later repayment / instalment
    (kind 'repay'); G: one row per instalment (order_id, ts of the purchase, k, due, amount): due on the instalment day of the k-th
    month after the purchase month (rulebook: an instalment unpaid by its due day is debt, overdue after it)."""
    if orders is None or not len(orders) or "paid" not in orders or "order_total" in orders:
        return None
    keyed = {n: {R._key(c): c for c in df.columns if not str(c).endswith("__raw")} for n, df in T.items()}
    inst = next((n for n, k in keyed.items() if {"soky", "gopthang", "dagop", "ngaygop"} <= set(k)), None)
    debt = next((n for n, k in keyed.items() if {"no", "datra", "ngaytra"} <= set(k)), None)
    if inst is None and debt is None:
        return None
    ids = {}
    for oid in orders["order_id"]:
        v = parse.to_num(str(oid))
        if v is not None:
            ids[v] = oid

    def order_of(v):
        n = parse.to_num(re.sub(r"[^\d.]", "", str(v))) if v is not None and v == v else None
        return ids.get(n)

    o = orders.copy()
    o["order_total"] = o["paid"]
    total = dict(zip(o["order_id"], o["order_total"]))
    ts = dict(zip(o["order_id"], o["ts"]))
    pay, sched, booked = [], [], {}
    if inst is not None:
        k, df = keyed[inst], T[inst]
        oid = df[k["stt"]].map(order_of) if "stt" in k else None
        if oid is not None:
            for o_id, g in df.assign(_o=oid).dropna(subset=["_o"]).groupby("_o", sort=False):
                head = g.iloc[0]
                n, per, day = head[k["soky"]], head[k["gopthang"]], head[k.get("hangopngay", k["soky"])]
                if not (n == n and per == per):
                    continue
                booked[o_id] = float(n) * float(per)
                start = ts[o_id].normalize().replace(day=1)
                for j in range(1, int(n) + 1):
                    m = start + pd.DateOffset(months=j)
                    due = m + pd.Timedelta(days=min(int(day), m.days_in_month) - 1) if day == day else m
                    sched.append((o_id, ts[o_id], j, due, float(per)))
                for d, a in zip(g[k["ngaygop"]], g[k["dagop"]]):
                    if a == a and d == d:
                        pay.append((o_id, d, float(a), "repay"))
    if debt is not None:
        k, df = keyed[debt], T[debt]
        link = k.get("ghichu") or k.get("stt")
        if link:
            oid = df[link].map(order_of).ffill()
            for o_id, g in df.assign(_o=oid).dropna(subset=["_o"]).groupby("_o", sort=False):
                owed = g[k["no"]].dropna()
                if o_id in booked or owed.empty:
                    continue
                booked[o_id] = float(owed.iloc[0])
                for d, a in zip(g[k["ngaytra"]], g[k["datra"]]):
                    if a == a and d == d:
                        pay.append((o_id, d, float(a), "repay"))
    for o_id, t in total.items():
        if t == t and t - booked.get(o_id, 0.0) > 0:
            pay.append((o_id, ts[o_id], t - booked.get(o_id, 0.0), "purchase"))
    P = pd.DataFrame(pay, columns=["order_id", "ts", "amount", "kind"])
    P["order_id"] = P["order_id"].astype(str)
    G = pd.DataFrame(sched, columns=["order_id", "ts", "k", "due", "amount"])
    G["order_id"] = G["order_id"].astype(str)
    if len(G):
        info = o.assign(order_id=o["order_id"].astype(str)).set_index("order_id")
        for c in ("customer_key", "customer_name"):
            if c in info:
                G[c] = G["order_id"].map(info[c])
    return o, P, (G if len(G) else None)


_WALK_IN = re.compile(r"^(khach\s*)?(le|vang\s*lai)$|^kl$|^none$|^nan$|^$")


name_key = H.name_key


_CAPACITY = re.compile(r"\s+\d+\s*(?:GB|TB)\b.*$", re.I)


def _phone_lines(f):
    """Phone shops (names carry a capacity, "Xiaomi Redmi Note 14 128GB Đen"): model_line = the name before the
    capacity, or the whole name without one; maker = its first word, "iPhone" being Apple (rulebook §6)."""
    if "product_name" not in f:
        return f
    names = f["product_name"].astype("string")
    if not names.str.contains(_CAPACITY, na=False).any():
        return f
    f["model_line"] = names.str.replace(_CAPACITY, "", regex=True).str.strip()
    first = f["model_line"].str.split().str[0]
    f["maker"] = first.where(first.str.lower() != "iphone", "Apple")
    return f


def _canonical_names(f):
    """product_key (product code, else the name key) and one display name per product / customer: the spelling
    the shop uses most (every spelling in the file is accepted as an answer)."""
    if "product_name" in f:
        f["product_name_raw"] = f["product_name"]
        keys = f["product_name"].map(name_key)
        if "product_code" in f and f["product_code"].notna().any():
            keys = f["product_code"].where(f["product_code"].notna() & (f["product_code"].astype(str) != "nan"), keys)
        f["product_key"] = keys
        best = f.groupby("product_key")["product_name"].agg(lambda s: s.value_counts().index[0] if s.notna().any() else None)
        f["product_name"] = f["product_key"].map(best).fillna(f["product_name"])
    elif "product_code" in f:
        f["product_key"] = f["product_code"]
    if "customer_name" in f and f["customer_key"].notna().any():
        best = f.groupby("customer_key")["customer_name"].agg(lambda s: s.value_counts().index[0] if s.notna().any() else None)
        f["customer_name"] = f["customer_key"].map(best).where(f["customer_key"].notna(), f["customer_name"])
    return f


def customer_key(f):
    """§3: one customer per customer code; without codes, per name written the same way (case, spaces and
    punctuation ignored). Walk-in orders (no code, "Khách lẻ", "kl", "vãng lai", blank) have no customer: None."""
    if "customer_id" in f and f["customer_id"].notna().any():
        k = f["customer_id"].map(lambda v: None if v is None or (isinstance(v, float) and v != v)
                                 or str(v).strip() in ("", "None", "nan") else str(v).strip())
        return k
    if "customer_name" in f:
        def key(v):  # spaces dropped too: "An 0327988481" and "An - 0327 988 481" differ only in writing
            n = name_key(v)
            return None if n is None or _WALK_IN.match(n) else n.replace(" ", "")
        return f["customer_name"].map(key)
    return pd.Series(None, index=f.index, dtype=object)


def _role_cols(r):
    return {role: c for c, role in reversed(list(r.items()))}


def _join_catalogs(T, RL, f, ln):
    """Fill product name / code / group / base unit from the product list, customer name / group from the
    customer list (lines often carry only the code)."""
    for n, r in RL.items():
        if n == ln:
            continue
        v = _role_cols(r)
        tn = _tname(n).replace("_", " ")
        is_cust = "customer_id" in v and re.search(r"khach|customer|\bkh\b", tn)
        if is_cust and "customer_id" in f:
            name = v.get("name") or v.get("customer_name")
            c = T[n][[v["customer_id"]] + [x for x in (name, v.get("customer_group"), v.get("phone")) if x]].copy()
            c.columns = ["customer_id"] + [k for k, x in (("cust_name", name), ("cust_group", v.get(
                "customer_group")), ("phone", v.get("phone"))) if x]
            c["customer_id"] = c["customer_id"].astype(str)
            f["customer_id"] = f["customer_id"].where(f["customer_id"].isna(), f["customer_id"].astype(str))
            f = f.merge(c.drop_duplicates("customer_id"), on="customer_id", how="left")
            if "cust_name" in f:
                f["customer_name"] = f["customer_name"].fillna(f["cust_name"]) if "customer_name" in f else f["cust_name"]
                f = f.drop(columns="cust_name")
            if "cust_group" in f:
                f["customer_group"] = f["customer_group"].fillna(f["cust_group"]) if "customer_group" in f else f["cust_group"]
                f = f.drop(columns="cust_group")
            continue
        has_prod = {"product_code", "product_name", "name"} & set(v)
        if not has_prod or is_cust or "purchase_id" in v or "order_id" in v or (
                "price" in v and {"date", "datetime"} & set(v)):  # a list with a selling price is a catalog; with dates, price history
            continue  # a list that also carries the stock (Tồn cuối) is still a catalog
        if not ({"group", "base_unit", "list_price", "cost", "name", "brand", "size"} & set(v)):
            continue
        p = pd.DataFrame({"pc": T[n][v["product_code"]].astype(str)} if "product_code" in v else {}, index=T[n].index)
        pname = v.get("name") or v.get("product_name")
        if pname:
            p["pn"] = T[n][pname]
        for role in ("group", "base_unit", "brand", "size"):
            if role in v:
                p[role] = T[n][v[role]]
        if "base_unit" not in v and "unit" in v:  # a product list's one unit is the unit it counts stock in
            p["base_unit"] = T[n][v["unit"]]
        if "cost" in v and "cost" not in f:
            p["cat_cost"] = T[n][v["cost"]]
        if "pc" in p and "product_code" in f:
            f["product_code"] = f["product_code"].astype(str)
            f = f.merge(p.drop_duplicates("pc"), left_on="product_code", right_on="pc", how="left").drop(columns="pc")
        elif "pn" in p and "product_name" in f:
            p["_k"] = p["pn"].map(name_key)
            f["_k"] = f["product_name"].map(name_key)
            f = f.merge(p.drop_duplicates("_k"), on="_k", how="left").drop(columns="_k")
            if "pc" in f:  # lines named by text only: take the list's code, so code-keyed lists join too
                f["product_code"] = f["pc"] if "product_code" not in f else f["product_code"].fillna(f["pc"])
                f = f.drop(columns="pc")
        else:
            continue
        if "pn" in f:
            f["product_name"] = f["product_name"].fillna(f["pn"]) if "product_name" in f else f["pn"]
            f = f.drop(columns="pn")
        for role in ("group", "base_unit", "brand", "size", "cat_cost"):  # a second list must not overwrite the first
            if role + "_x" in f:
                f[role] = f[role + "_x"].fillna(f[role + "_y"])
                f = f.drop(columns=[role + "_x", role + "_y"])
    # L.size is the DataFrame's cell count, so `L.size == "Số 4"` silently compared an int: name the column apart
    return f.rename(columns={"size": "size_label"})


_GROUP_WORDS = re.compile(r"cát đá|gạch|sắt thép|xi măng|\bđiện\b|\bsơn\b|ống nước")


def _group_from_names(f, readme, status):
    """A book whose lists have no group column: the group is read from the product name (H.group_domain: the
    trade's rule set that covers at least 90% of the products - building materials, cafés); status["group"]
    says so."""
    if "product_name" not in f or ("group" in f and f["group"].notna().any()):
        return f
    found = H.group_domain(f["product_name"].dropna().unique())
    if found is None:
        return f
    domain, g = found
    f["group"] = f["product_name"].map(g)
    status["group"] = f"from product names ({domain} rules; the lists have no group column)"
    return f


def _join_credit_terms(T, RL, orders, skip):
    """O.due_date / O.term_days from a credit book (order code + the day the order must be settled and/or the days
    allowed): only orders sold on credit have a row. Returns None (status "absent") without such a table."""
    for n, r in RL.items():
        if n in skip:
            continue
        v = _role_cols(r)
        if "order_id" not in v or not ({"due_date", "term_days"} & set(v)) or "product_name" in v or "amount" in v:
            continue
        t = pd.DataFrame({"order_id": T[n][v["order_id"]].astype(str)})
        if "due_date" in v:
            t["due_date"] = pd.to_datetime(T[n][v["due_date"]], errors="coerce")
        if "term_days" in v:
            t["term_days"] = pd.to_numeric(T[n][v["term_days"]], errors="coerce")
        t = t.dropna(subset=["order_id"]).drop_duplicates("order_id")
        o = orders.copy()
        o["order_id"] = o["order_id"].astype(str)
        return o.merge(t, on="order_id", how="left")
    return None


_FEE = re.compile(r"^(phí|phi) (phục vụ|phuc vu|dịch vụ|dich vu|ship|giao|vận chuyển|van chuyen)")


def _flag_fees(f):
    """L.fee: a service-fee line (Phí phục vụ on cold-room orders, rulebook §3): revenue yes, never an item to
    rank or count."""
    if "product_name" not in f:
        return f
    fee = f["product_name"].map(lambda v: bool(_FEE.match(H.norm(v))) if isinstance(v, str) else False)
    if "group" in f:
        fee |= f["group"].map(lambda v: isinstance(v, str) and H.norm(v).startswith(("phí", "phi ")))
    f["fee"] = fee.astype(bool)
    return f


def _drop_footers(f):
    """Rows of a hand-written sheet that are notes, not lines: no order code, no product, no quantity, no amount
    (a sheet footer "Ghi chú: số liệu ghi tay"); dropped before blanks are filled from the order above."""
    cols = [c for c in ("order_id", "product_name", "product_code", "qty", "amount") if c in f]
    if len(cols) < 3:
        return f
    return f[f[cols].notna().any(axis=1)]


def _join_trade_in(T, RL, orders, skip):
    """O.trade_in from a trade-in book (phone shops: 'Thu máy cũ' with the money taken for the old phone and the
    number of the sales-book line it is deducted from); None without one (status "absent")."""
    if orders is None or not len(orders):
        return None
    for n, r in RL.items():
        if n in skip:
            continue
        v = _role_cols(r)
        if "trade_in" not in v or "product_name" in v:
            continue
        keys = {R._key(c): c for c in T[n].columns if not str(c).endswith("__raw")}
        link = v.get("order_id") or next((c for k, c in keys.items() if "stt" in k or "sodon" in k or "madon" in k), None)
        if link is None:
            continue
        ids = {}
        for oid in orders["order_id"]:
            num = parse.to_num(str(oid))
            if num is not None:
                ids[num] = oid
        by_id = dict(zip(orders["order_id"].astype(str), orders["order_id"]))

        def order_of(x):
            if x is None or x != x:
                return None
            s = str(x).strip()
            if s in by_id:
                return by_id[s]
            num = parse.to_num(re.sub(r"[^\d.]", "", s))
            return ids.get(num)
        t = pd.DataFrame({"_o": T[n][link].map(order_of), "trade_in": pd.to_numeric(T[n][v["trade_in"]], errors="coerce")})
        t = t.dropna(subset=["_o"]).groupby("_o")["trade_in"].sum()
        o = orders.copy()
        o["trade_in"] = o["order_id"].map(t).fillna(0.0) if "trade_in" not in o else o["trade_in"].fillna(0.0)
        return o
    return None


def _payments_from_columns(orders):
    """P for a shop whose sales book has what the customer paid per order (Khách trả / Đã thu) and no payment
    list: one payment per order on its day for the amount paid (the rest, if any, is its debt at the end of the
    data)."""
    if orders is None or "paid" not in orders or "ts" not in orders:
        return None
    paid = pd.to_numeric(orders["paid"], errors="coerce")
    o = orders[paid > 0]
    return pd.DataFrame({"order_id": o["order_id"].astype(str), "ts": o["ts"], "amount": paid[paid > 0]}).reset_index(drop=True)


def _finish_credit(orders, payments, status):
    """order_total = paid + debt when the book has no total column (what the customer must pay for the whole
    order: what was paid plus what is still owed; no debt column = paid in full), and P from the paid column
    when there is no payment list, so H.debt_at / H.debt_flows work."""
    if orders is None or not len(orders):
        return orders, payments
    if "order_total" not in orders and "paid" in orders:
        paid = pd.to_numeric(orders["paid"], errors="coerce")
        debt = pd.to_numeric(orders["debt"], errors="coerce").fillna(0) if "debt" in orders else 0.0
        orders = orders.copy()
        orders["order_total"] = paid + debt
        status["order_total"] = "paid + debt"
    if payments is None and "paid" in orders:
        payments = _payments_from_columns(orders)
        if payments is not None:
            status["payments"] = "ok (from the paid column: one payment per order on its day)"
    if "trade_in" in orders:
        orders = orders.copy()
        orders["trade_in"] = pd.to_numeric(orders["trade_in"], errors="coerce").fillna(0.0)
    return orders, payments


def _join_staff(T, RL, f):
    """staff_name from a staff list (code -> name) when the sales book writes staff codes (NV001): the question
    may name the person ("nhân viên Bùi Dũng Lan"). `staff` stays the code: it is what the book writes and what
    answers use."""
    if "staff" not in f or f["staff"].isna().all():
        return f
    for n, r in RL.items():
        v = _role_cols(r)
        if "staff" not in v or "order_id" in v or {"product_name", "product_code"} & set(v):
            continue
        name = v.get("staff_name") or v.get("name")
        if not name or name == v["staff"]:
            continue
        t = T[n]
        m = {str(k).strip(): x for k, x in zip(t[v["staff"]], t[name]) if isinstance(x, str) and x.strip()}
        if m:
            f["staff_name"] = f["staff"].map(lambda c: m.get(str(c).strip()) if c is not None else None)
            return f
    return f


def _expand_abbr(T, RL, f):
    """Books that write goods by abbreviation ("CL 9D") with a lookup sheet (abbreviation -> full name, kind of
    goods): product_name becomes the full name, product_type the kind (new phone / used phone / accessory)."""
    if "product_name" not in f:
        return f
    for n, r in RL.items():
        v = _role_cols(r)
        pname = v.get("product_name") or v.get("name")
        if "abbr" not in v or not pname:
            continue
        t = T[n]
        full = {name_key(a): b for a, b in zip(t[v["abbr"]], t[pname]) if name_key(a) and isinstance(b, str)}
        full.update({name_key(b): b for b in t[pname] if isinstance(b, str)})
        names = f["product_name"].map(lambda x: full.get(name_key(x), x) if isinstance(x, str) else x)
        f["product_name"] = names
        if "product_type" in v:
            kind = {name_key(b): k for b, k in zip(t[pname], t[v["product_type"]]) if isinstance(b, str)}
            f["product_type"] = names.map(lambda x: kind.get(name_key(x)) if isinstance(x, str) else None)
        return f
    return f


_TOPPING = re.compile(r"\s\+\s*(?:(\d+)\s+)?([^+()]+?)\s*\(([\d.,]{4,})\s*(?:đ|d|vnđ|vnd)?\)")


def _split_toppings(f):
    """Toppings written in the dish cell ("Trà chanh (M) + 2 Trân châu đen (14.000đ)") are separate goods
    (rulebook): the dish keeps the line's quantity, price and unit and the line amount minus the toppings; each
    topping becomes its own line (portions before its name, default 1; its money in brackets), named like the
    shop's own topping lines ("Topping Trân châu đen") when it has them."""
    if "product_name" not in f or "amount" not in f:
        return f
    names = f["product_name"].astype(str)
    hit = names.str.contains(_TOPPING.pattern, regex=True, na=False)
    if not hit.any():
        return f
    known = {name_key(n): n for n in names[~hit].unique() if name_key(n)}
    tops = []
    for i in f.index[hit]:
        name = names[i]
        found = list(_TOPPING.finditer(name))
        money = 0.0
        for m in found:
            n = int(m.group(1) or 1)
            v = parse.to_num(m.group(3) + "đ") or 0.0
            money += v
            t = m.group(2).strip()
            row = f.loc[i].copy()
            row["product_name"] = known.get(name_key("Topping " + t)) or known.get(name_key(t)) or "Topping " + t
            for c in ("product_code", "cost"):
                if c in row:
                    row[c] = None
            for c in ("unit", "base_unit"):
                if c in row:
                    row[c] = "phần"
            row["qty"] = row["qty_base"] = float(n)
            if "unit_price" in row:
                row["unit_price"] = v / n
            row["amount"] = v
            tops.append(row)
        f.loc[i, "product_name"] = name[:found[0].start()].strip()
        f.loc[i, "amount"] = f.loc[i, "amount"] - money
    return pd.concat([f, pd.DataFrame(tops)], ignore_index=True)


def _join_drugs(T, RL, f):
    """Pharmacies: active_ingredient (as written, combinations kept whole) and prescription (bool) from the
    drug list, by product code. Products missing from the list are not prescription drugs (rulebook)."""
    if "product_code" not in f:
        return f
    for n, r in RL.items():
        v = _role_cols(r)
        if "product_code" not in v or not ({"active_ingredient", "prescription"} & set(v)):
            continue
        d = pd.DataFrame({"product_code": T[n][v["product_code"]].astype(str)})
        if "active_ingredient" in v:
            d["active_ingredient"] = T[n][v["active_ingredient"]].where(T[n][v["active_ingredient"]].notna(), None)
        if "prescription" in v:
            d["prescription"] = T[n][v["prescription"]].map(
                lambda x: H.norm(x) in ("1", "1.0", "true", "co", "có", "x", "yes"))
        d = d.drop_duplicates("product_code")
        f = f.drop(columns=[c for c in d.columns if c != "product_code" and c in f])
        code = f["product_code"].where(f["product_code"].isna(), f["product_code"].astype(str))
        f = f.assign(product_code=code).merge(d, on="product_code", how="left")
        if "prescription" in f:
            f["prescription"] = f["prescription"].eq(True)
        return f
    return f


def _orders_only(T, RL):
    """A shop that lists orders without their lines: revenue of an order is its goods total (§1)."""
    on = _pick_orders(T, RL, None)
    if on is None or "goods_total" not in RL[on].values():
        return {}
    o = _frame(T[on], RL[on], ["order_id"] + ORDER_ROLES)
    tod = _time_of_day(T[on], RL[on])
    if tod is not None:
        o["tod"] = tod
    o = o.drop_duplicates("order_id")
    o["ts"] = _timestamp(o)
    o["status"] = (o["status"].map(status_of) if "status" in o else pd.Series(None, index=o.index)).fillna("done")
    o["counts"] = ~o["status"].isin(["cancelled", "returned"])
    o["revenue"] = o["goods_total"]
    o["customer_key"] = customer_key(o)
    o = _join_staff(T, RL, o)
    keep = ["order_id", "ts", "status", "counts", "revenue"] + [c for c in o.columns if c in (
        "customer_key", "customer_id", "customer_name", "customer_group", "channel", "payment_method", "staff", "staff_name",
        "order_total", "goods_total", "order_discount", "shipping", "paid", "debt", "trade_in")]
    status = {}
    o, payments = _finish_credit(o[keep].reset_index(drop=True), None, status)
    return {"lines": None, "orders": o, "payments": payments, "status": status}


def _returned_orders(T, RL, f):
    """Orders with a returned quantity in a lot table, or a return slip."""
    out = set()
    for n, r in RL.items():
        v = {role: c for c, role in r.items()}
        if "order_id" in v and "returned_qty" in v:
            q = pd.to_numeric(T[n][v["returned_qty"]], errors="coerce").fillna(0)
            out |= set(T[n].loc[q > 0, v["order_id"]].astype(str))
    for n in T:  # POS return slips (tra_hang)
        if re.search(r"tra_?hang$", H.unaccent(n.split("::")[-1])):
            col = next((c for c in T[n].columns if re.sub(r"[^a-z]", "", H.unaccent(c)) in ("mahoadon", "madon")), None)
            if col:
                out |= set(T[n][col].astype(str))
    return out


def _factors(T, RL, readme, f):
    """Base units per line unit, from a conversion table or the README list ('X: 1 thùng = 24 lon')."""
    conv = {}
    for m in re.finditer(r"^\s*- (.+?): 1 (.+?) = ([\d.,]+) (.+)$", readme, re.M):
        conv[(H.norm(m.group(1)), H.norm(m.group(2)))] = float(m.group(3).replace(",", "."))
    for n, r in RL.items():
        v = {role: c for c, role in r.items()}
        if "factor" in v and "big_unit" in v and ({"product_name", "product_code"} & set(v)):
            key = v.get("product_name") or v.get("product_code")
            for _, row in T[n].iterrows():
                fac = pd.to_numeric(row[v["factor"]], errors="coerce")
                if fac == fac:
                    conv[(H.norm(row[key]), H.norm(row[v["big_unit"]]))] = float(fac)
    name = f["product_name"] if "product_name" in f else f.get("product_code")
    if "product_name" in f:  # sentences naming products: "A, B bán theo bó, 1 bó = 10 cây"
        for (n, u), fac in H.readme_bundles(readme, f["product_name"].dropna().unique()).items():
            conv.setdefault((H.norm(n), u), fac)
    unit = f["unit"] if "unit" in f else pd.Series("", index=f.index)
    return pd.Series([conv.get((H.norm(a), H.norm(b)), 1.0) for a, b in zip(name, unit)], index=f.index)


def _orders(lines):
    if "order_id" not in lines:
        return pd.DataFrame()
    g = lines.groupby("order_id", sort=False)
    # an order's time is its earliest line, not its first row: an order split over two monthly sheets otherwise
    # changes month with the sheet order (perturb_shops order, biz_117); on every real shop first == min
    o = g.agg(ts=("ts", "min"), status=("status", "first"), counts=("counts", "first"),
              revenue=("amount", "sum"), n_lines=("amount", "size"))
    for c in ["customer_key", "customer_id", "customer_name", "customer_group", "phone", "channel", "payment_method", "staff",
              "staff_name", "order_total", "goods_total", "order_discount", "shipping", "paid", "debt", "trade_in"]:
        if c in lines:
            o[c] = g[c].first()
    return o.reset_index()


def _sample(df, n=3):
    return df.head(n).to_string(index=False, max_colwidth=40)


def profile(S):
    """Text shown to the LLM: what L / O / X hold for this shop."""
    out = []
    L, O, X = S.get("lines"), S.get("orders"), S.get("extras")
    if L is not None:
        cols = [c for c in L.columns if c not in ("date", "datetime", "time", "note", "discount", "cat_cost")]
        out.append(f"L: {len(L)} sold lines, ts {L['ts'].min()} .. {L['ts'].max()}; columns {cols}")
        if str(S.get("status", {}).get("group", "")).startswith("from product names"):
            out.append("  group: read from the product names (the shop's lists have no group column): "
                       + str(L.drop_duplicates("product_key").groupby("group")["product_name"].apply(list).to_dict()))
        out.append("  status counts (orders): " + str(O["status"].value_counts().to_dict()))
        if not S.get("has_order_ids", True):
            out.append("  this book has no order codes: every line is its own record (order counts are not available)")
        out.append(_sample(L[cols]))
    if O is not None:
        out.append(f"O: {len(O)} orders; columns {list(O.columns)}")
        if L is None:
            out.append("  no line table in this shop (no products / quantities); revenue = goods total of the order")
            out.append(_sample(O))
    N = S.get("purchases")
    if N is not None:
        out.append(f"N: {len(N)} purchase lines; columns {list(N.columns)}")
    PR = S.get("prices")
    if PR is not None:
        out.append(f"PR: {len(PR)} price changes; columns {list(PR.columns)}")
    Rp = S.get("repairs")
    if Rp is not None:
        out.append(f"R: {len(Rp)} repair slips (vehicle visits), ts {Rp['ts'].min()} .. {Rp['ts'].max()}; columns "
                   f"{list(Rp.columns)}; models: {Rp['model'].value_counts().to_dict()}")
        out.append(_sample(Rp))
        st = S.get("staff")
        if st:
            out.append("Staff list (full names" + (", commission % of the amount of the month's slips they did"
                                                   if "commission_pct" in st else "") + "): "
                       + str(dict(zip(st["name"], st.get("commission_pct", [None] * len(st["name"]))))))
    D = S.get("deliveries")
    if D is not None:
        out.append(f"D: {len(D)} delivered lines; columns {list(D.columns)}")
    LOT = S.get("lots")
    if LOT is not None:
        out.append(f"LOT: {len(LOT)} lots; columns {list(LOT.columns)}"
                   + ("" if LOT["remaining"].notna().any() else " (no lot-sales table: remaining unknown)"))
    W = S.get("warranty")
    if W is not None:
        out.append(f"W: {len(W)} warranty visits, ts {W['ts'].min()} .. {W['ts'].max()}; columns {list(W.columns)}")
    E = S.get("expenses")
    if E is not None:
        out.append(f"E: {len(E)} expense rows, ts {E['ts'].min()} .. {E['ts'].max()}; columns {list(E.columns)}")
    A = S.get("aliases")
    if A:
        out.append("Other names customers use for products (alias -> product_name): "
                   + "; ".join(f"{a} -> {p}" for a, p in A.items()))
    Pm = S.get("payments")
    if Pm is not None:
        out.append(f"P: {len(Pm)} customer payments; columns {list(Pm.columns)}")
    G = S.get("installments")
    if G is not None:
        out.append(f"G: {len(G)} instalments of installment orders; columns {list(G.columns)}")
    if X is not None and len(X):
        out.append(f"X: {len(X)} non-goods lines (vouchers, points, shipping fees); columns {list(X.columns)}")
        out.append("  values in product_name: " + str(X["product_name"].astype(str).str.replace(r"\d+", "<n>",
                                                                                             regex=True).value_counts().head(5).to_dict()))
    return "\n".join(out)
