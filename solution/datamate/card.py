"""Data card of a shop (E1.2): what its files record, as a capability list with evidence, plus a compact profile
of the standard tables. Deterministic, built once per shop from the standard tables S (semantic.build) and the
raw tables T. The capability list feeds unrecorded.missing_capability (a question about something the shop does
not record is unanswerable, rulebook §7) and the prompt (so the model does not look for what is not there).
"""
import re

import pandas as pd

from . import roles as R
from .unrecorded import side_absent

MAX_CHARS = 4500  # ~1,500 tokens in the prompt


def _key(c):
    from .helpers import unaccent
    return re.sub(r"[^a-z0-9]", "", unaccent(str(c)).lower())


def _share(df, col):
    """Share of rows where df[col] is filled, 0 when absent."""
    if df is None or col not in df or not len(df):
        return 0.0
    s = df[col]
    return float((s.notna() & (s.astype(str).str.strip() != "")).mean())


def _roles(T, readme):
    try:
        return R.assign(T, readme)
    except Exception:  # noqa: BLE001
        return {}


def capabilities(S, T, readme=""):
    """{capability: (has, evidence)} for the shop. `has` is True only on positive evidence (a filled column, a
    table found), False when nothing records it; a side table that failed to read ("error") counts as unknown
    and is reported as True with that note, so no question is called unanswerable on a reading failure."""
    S = S or {}
    L, O, N, P = S.get("lines"), S.get("orders"), S.get("purchases"), S.get("payments")
    RL = _roles(T, readme)
    all_roles = {r for v in RL.values() for r in v.values()}
    col_keys = {_key(c) for df in T.values() for c in df.columns if not str(c).endswith("__raw")}
    st = S.get("status") or {}
    out = {}

    def put(name, has, evidence):
        out[name] = (bool(has), evidence)

    put("orders", O is not None and len(O) > 0, f"{len(O)} orders" if O is not None else "no sales table")
    put("lines", L is not None and len(L) > 0, f"{len(L)} sold lines" if L is not None else "no line table")
    if O is not None and "ts" in O and O["ts"].notna().any():
        hours = float((O["ts"].dropna().dt.hour != 0).mean())
        put("time_of_day", hours > 0.2, f"{hours:.0%} of orders have a time of day" if hours > 0.2
            else "order dates only, no time of day (shift / hour questions cannot be answered)")
    else:
        put("time_of_day", False, "no timestamps")
    ck = _share(O, "customer_key")
    Rp = S.get("repairs")
    if Rp is not None and len(Rp):
        rc = max(_share(Rp, c) for c in ("plate", "customer_name", "customer_key", "customer_id", "vehicle"))
        put("customer_identity", rc > 0, f"{rc:.0%} of repair slips identify the vehicle / customer")
    else:
        put("customer_identity", ck > 0, f"{ck:.0%} of orders name a customer (customer_key)" if ck > 0
            else "no customer code or name on orders (walk-in only): customers cannot be counted or ranked")
    for name, col, what in (("customer_group", "customer_group", "customer group / type"),
                            ("channel", "channel", "sales channel"), ("payment_method", "payment_method", "payment method"),
                            ("staff", "staff", "staff on orders")):
        sh = _share(O, col)
        put(name, sh > 0, f"{what}: {sh:.0%} of orders filled" + (f", values {O[col].dropna().astype(str).unique()[:6].tolist()}" if sh > 0 else ""))
    # §3 "nhóm hàng theo cột nhóm hàng": a group, category or trade column anywhere counts as recording it
    # (a kind column is a grouping too: a phone shop's "Loại" = máy mới / máy cũ / phụ kiện, L.product_type)
    gcol = [k for k in col_keys if (k.startswith("nhom") and not k.startswith("nhomkhach")) or
            k.startswith(("loaihang", "loaisanpham", "loaisp", "loaimay", "danhmuc", "nganhhang", "category")) or
            k == "loai"]
    has_group = (_share(L, "group") > 0 or _share(L, "product_type") > 0 or bool({"group", "product_type"} & all_roles)
                 or bool(gcol))
    put("product_group", has_group, "product groups recorded" if has_group
        else "no product group (nhóm hàng) column: questions about a product group cannot be answered")
    put("cost", (_share(L, "cost") > 0) or "cost" in all_roles,
        "cost of goods on lines / in the catalog" if (_share(L, "cost") > 0 or "cost" in all_roles) else "no cost price")
    put("expiry", "expiry" in all_roles, "expiry dates recorded" if "expiry" in all_roles else "no expiry date")
    put("lot", "lot" in all_roles, "lot numbers recorded" if "lot" in all_roles else "no lot numbers")
    has_stock = "stock" in all_roles or any("tonkho" in k or k.startswith("ton") and "kho" in k for k in col_keys)
    put("stock_table", has_stock, "a stock (tồn kho) table / column" if has_stock else "no stock table")
    n_lines = N is not None and len(N) > 0 and ({"product_name", "product_key", "product_code"} & set(N.columns)) and (
        {"unit_price", "amount"} & set(N.columns))
    if N is not None and len(N):
        put("purchases", True, f"{len(N)} purchase lines, columns {list(N.columns)[:10]}")
    elif st.get("purchases", "").startswith("error"):
        put("purchases", True, "purchase table present but could not be read")
    else:
        put("purchases", False, "no purchase (nhập hàng) records: purchase spend, purchase prices, stock from "
                                "purchases minus sales cannot be computed")
    put("purchase_lines", bool(n_lines) or st.get("purchases", "").startswith("error"),
        "purchase lines with product and price" if n_lines else "purchases without product lines / prices")
    put("supplier", (N is not None and _share(N, "supplier") > 0) or "supplier" in all_roles,
        "suppliers recorded" if ((N is not None and _share(N, "supplier") > 0) or "supplier" in all_roles) else "no supplier")
    has_debt = (P is not None and len(P) > 0) or _share(O, "debt") > 0 or _share(O, "paid") > 0 or "debt" in all_roles \
        or "paid" in all_roles  # credit terms (due_date) alone are not debt amounts
    if not has_debt and (st.get("payments", "").startswith("error") or st.get("credit_books", "").startswith("error")):
        has_debt, note = True, "payment / debt table present but could not be read"
    else:
        note = ("customer payments / amounts paid / debt recorded" if has_debt
                else "no payments, amounts paid or debt columns: debt questions cannot be answered")
    put("debt", has_debt, note)
    put("installments", S.get("installments") is not None, "instalment book" if S.get("installments") is not None else "no instalment records")
    has_status = O is not None and "status" in O and (O["status"] != "done").any()
    put("returns_cancellations", bool(has_status) or "returned_qty" in all_roles,
        f"order statuses {O['status'].value_counts().to_dict()}" if has_status else "no cancelled / returned orders recorded")
    reason = [k for k in col_keys if "lydo" in k or "nguyennhan" in k or k.startswith("reason")]
    if "reason" in all_roles and not reason:
        reason = ["reason"]
    put("reasons", bool(reason), f"reason columns {reason[:3]}" if reason else "no reason (lý do) column for cancellations / returns")
    put("prices", S.get("prices") is not None, "price history" if S.get("prices") is not None else "no price history")
    put("deliveries", S.get("deliveries") is not None, "delivery rounds" if S.get("deliveries") is not None else "no delivery records")
    put("repairs", S.get("repairs") is not None, "repair slips" if S.get("repairs") is not None else "")
    return out


def _table_card(name, df, cols):
    if df is None or not len(df):
        return []
    out = [f"{name}: {len(df)} rows"]
    for c in cols:
        if c not in df:
            continue
        s = df[c]
        nn = s.dropna()
        if not len(nn):
            out.append(f"  {c}: empty")
            continue
        if pd.api.types.is_datetime64_any_dtype(s):
            out.append(f"  {c}: {nn.min().date()} .. {nn.max().date()}, {len(nn)} filled")
        elif pd.api.types.is_numeric_dtype(s) and s.dtype != bool:
            out.append(f"  {c}: min {nn.min():g}, max {nn.max():g}, {len(nn)} filled")
        else:
            vc = nn.astype(str).value_counts()
            top = ", ".join(f"{v[:25]!r}×{n}" for v, n in vc.head(4).items())
            out.append(f"  {c}: {len(vc)} distinct, {len(nn)} filled; top {top}")
    return out


def text(caps, S):
    """The card as prompt text (<= MAX_CHARS)."""
    S = S or {}
    has = [f"- {k}: {ev}" for k, (h, ev) in caps.items() if h and ev]
    not_ = [f"- {k}: {ev}" for k, (h, ev) in caps.items() if not h and ev]
    out = ["## What this shop records", *has]
    if not_:
        out += ["## What this shop does NOT record (a question that needs it is unanswerable, rulebook §7)", *not_]
    out += ["## Table card"]
    L, O = S.get("lines"), S.get("orders")
    if O is not None and len(O):
        out += _table_card("O (orders)", O, ["ts", "status", "customer_key", "customer_group", "channel", "payment_method", "staff", "order_total", "paid", "debt"])
        if "order_id" in O and L is not None and "order_id" in L:
            out.append(f"  one row per order ({O['order_id'].nunique()} distinct order_id); L has {len(L)} lines for them")
    if L is not None and len(L):
        out += _table_card("L (lines)", L, ["product_key", "group", "unit", "base_unit", "qty", "qty_base", "amount", "cost"])
    for k, nm in (("purchases", "N (purchases)"), ("payments", "P (payments)")):
        df = S.get(k)
        if df is not None and len(df):
            out += _table_card(nm, df, ["ts", "supplier", "product_key", "unit", "qty", "unit_price", "amount", "method"])
    s = "\n".join(out)
    return s[:MAX_CHARS]


def build(S, T, readme=""):
    """(capabilities dict, card text)."""
    caps = capabilities(S, T, readme)
    return caps, text(caps, S)
