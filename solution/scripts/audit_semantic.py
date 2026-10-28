"""Self-consistency audit of the standard tables of each shop, without answers (for the public / private shops).

    python scripts/audit_semantic.py ../public_test/public_test [--cache ../work/cache] [--only dev_001,dev_002]

Per shop it prints the roles found for each table, columns left without a role, the size and time range of each
standard table, blank rates of key columns, the status mix, and checks that hold for a correct sales table:
line revenue vs the order's goods total, quantities converted to base units, one display name per product key.
A shop that looks wrong here gives wrong answers whatever the LLM does.
"""
import argparse
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import loader, roles, semantic  # noqa: E402


def _pct(x):
    return f"{100 * x:.1f}%"


def audit(biz, d, cache):
    pk = os.path.join(cache, biz + ".pkl")
    T = pickle.load(open(pk, "rb")) if os.path.exists(pk) else loader.load_business(d)
    readme = open(os.path.join(d, "README.md"), encoding="utf-8").read()
    print(f"\n===== {biz}: {len(T)} tables")
    R = roles.assign(T, readme)
    for n, df in T.items():
        r = R.get(n, {})
        free = [c for c in df.columns if not c.endswith("__raw") and c not in r]
        print(f"  {n} {df.shape}: {r}" + (f"\n      no role: {free}" if free else ""))
    S = semantic.build(T, readme)
    if not S:
        print("  !! no standard tables")
        return
    L, O = S.get("lines"), S.get("orders")
    for k in ("lines", "orders", "extras", "payments", "purchases", "prices", "deliveries"):
        v = S.get(k)
        if v is not None and len(v):
            ts = f", ts {v['ts'].min()} .. {v['ts'].max()}" if "ts" in v else ""
            print(f"  {k}: {len(v)} rows{ts}")
    if L is not None:
        for c in ("order_id", "ts", "product_name", "qty", "qty_base", "amount", "customer_key"):
            if c in L:
                print(f"    blank {c}: {_pct(L[c].isna().mean())}", end="")
        print()
        print("    status:", O["status"].value_counts(dropna=False).to_dict())
        if "qty_base" in L and "qty" in L:
            conv = (L["qty_base"] != L["qty"]).mean()
            print(f"    lines with qty_base != qty: {_pct(conv)}; units: {L['unit'].value_counts().head(6).to_dict() if 'unit' in L else '-'}")
        if "goods_total" in O:
            o = O.dropna(subset=["goods_total"])
            ok = ((o["revenue"] - o["goods_total"]).abs() <= 1).mean()
            print(f"    order revenue == goods_total: {_pct(ok)} of {len(o)}")
        if "product_key" in L:
            names = L.groupby("product_key")["product_name"].nunique()
            print(f"    products {L['product_key'].nunique()}, keys with >1 name: {(names > 1).sum()}")
        neg = (L["amount"] < 0).mean() if "amount" in L else 0
        print(f"    negative amounts: {_pct(neg)}")
    elif O is not None:
        print("    orders only; status:", O["status"].value_counts(dropna=False).to_dict())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split_dir")
    ap.add_argument("--cache", default="../work/cache")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    data = os.path.join(a.split_dir, "data")
    for biz in sorted(os.listdir(data)):
        if a.only and biz not in a.only.split(","):
            continue
        try:
            audit(biz, os.path.join(data, biz), a.cache)
        except Exception as e:  # noqa: BLE001 -- report and go on to the next shop
            print(f"\n===== {biz}: audit failed: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
