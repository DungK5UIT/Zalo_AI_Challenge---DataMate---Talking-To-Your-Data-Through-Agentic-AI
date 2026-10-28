"""Standard sales tables for one shop, built once from the roles of its columns (roles.py) and the rulebook.

`build(T, readme)` returns {"lines": DataFrame, "orders": DataFrame} (or {} when no sales table is found):

lines  one row per sold line, after the rulebook's file rules (§8): order-level blanks filled from the first line
       of the order, identical lines of the same order counted once.
       columns: order_id, ts (order date and time), status, counts (order counts in revenue: not cancelled, not
       returned), product_code, product_name, group, unit, qty, qty_base, unit_price, amount (line amount after
       line discount), cost, customer_id, customer_name, channel, payment_method, staff, line_no
orders one row per order: order_id, ts, status, counts, revenue (sum of line amounts), n_lines, customer_id,
       customer_name, channel, payment_method, staff, order_total, goods_total, order_discount, shipping, paid, debt

Statuses are 'done', 'cancelled', 'returned', 'shipping'. An order with any returned line, a returned quantity
in a lot table or a return slip is 'returned' as a whole (§1).
"""
import re

import numpy as np
import pandas as pd

from . import helpers as H
from . import roles as R

ORDER_ROLES = ["ts", "date", "datetime", "time", "status", "note", "customer_id", "customer_name", "channel",
               "payment_method", "staff", "order_total", "goods_total", "order_discount", "shipping", "paid", "debt"]
LINE_ROLES = ["product_code", "product_name", "group", "unit", "qty", "qty_base", "unit_price", "amount",
              "line_discount", "discount", "cost", "line_no", "returned_qty"]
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
    return pd.DataFrame(out, index=df.index)


def _timestamp(f):
    ts = None
    for c in ("datetime", "date"):
        if c in f and pd.api.types.is_datetime64_any_dtype(f[c]):
            ts = f[c] if ts is None else ts.fillna(f[c])
    if ts is None:
        return pd.Series(pd.NaT, index=f.index)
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


def build(T, readme):
    RL = R.assign(T, readme)
    ln = _pick_lines(T, RL)
    if ln is None:
        return _orders_only(T, RL)
    f = _frame(T[ln], RL[ln], ["order_id"] + LINE_ROLES + ORDER_ROLES)
    f = _fill_orders(f, ORDER_ROLES)
    if "order_id" in f:  # identical lines of the same order: export error, count once (§8); after the fill,
        rest = [c for c in T[ln].columns  # so continuation lines of different orders are not taken as copies
                if not str(c).endswith("__raw") and c not in ("_sheet", "_file") and c not in RL[ln]]
        f = pd.concat([f, T[ln][rest]], axis=1).drop_duplicates().drop(columns=rest)

    on = _pick_orders(T, RL, ln)
    if on is not None and "order_id" in f:
        o = _frame(T[on], RL[on], ["order_id"] + ORDER_ROLES).drop_duplicates("order_id")
        o["order_id"] = o["order_id"].astype(str)
        f["order_id"] = f["order_id"].astype(str)
        f = f.drop(columns=[c for c in o.columns if c != "order_id" and c in f]).merge(o, on="order_id", how="left")

    f["ts"] = _timestamp(f)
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
    if "qty_base" not in f:
        f["qty_base"] = f["qty"] * _factors(T, RL, readme, f)
    has_orders = "order_id" in f
    if not has_orders:  # a book without order codes: every line is its own record (§8 "Bảng không ghi theo đơn")
        f["order_id"] = ["L%d" % i for i in range(len(f))]
    lines = f.reset_index(drop=True)
    return {"lines": lines, "orders": _orders(lines), "has_order_ids": has_orders}


def _orders_only(T, RL):
    """A shop that lists orders without their lines: revenue of an order is its goods total (§1)."""
    on = _pick_orders(T, RL, None)
    if on is None or "goods_total" not in RL[on].values():
        return {}
    o = _frame(T[on], RL[on], ["order_id"] + ORDER_ROLES).drop_duplicates("order_id")
    o["ts"] = _timestamp(o)
    o["status"] = (o["status"].map(status_of) if "status" in o else pd.Series(None, index=o.index)).fillna("done")
    o["counts"] = ~o["status"].isin(["cancelled", "returned"])
    o["revenue"] = o["goods_total"]
    keep = ["order_id", "ts", "status", "counts", "revenue"] + [c for c in o.columns if c in (
        "customer_id", "customer_name", "channel", "payment_method", "staff", "order_total", "goods_total",
        "order_discount", "shipping", "paid", "debt")]
    return {"lines": None, "orders": o[keep].reset_index(drop=True)}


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
    unit = f["unit"] if "unit" in f else pd.Series("", index=f.index)
    return pd.Series([conv.get((H.norm(a), H.norm(b)), 1.0) for a, b in zip(name, unit)], index=f.index)


def _orders(lines):
    if "order_id" not in lines:
        return pd.DataFrame()
    g = lines.groupby("order_id", sort=False)
    o = g.agg(ts=("ts", "first"), status=("status", "first"), counts=("counts", "first"),
              revenue=("amount", "sum"), n_lines=("amount", "size"))
    for c in ["customer_id", "customer_name", "channel", "payment_method", "staff", "order_total", "goods_total",
              "order_discount", "shipping", "paid", "debt"]:
        if c in lines:
            o[c] = g[c].first()
    return o.reset_index()
