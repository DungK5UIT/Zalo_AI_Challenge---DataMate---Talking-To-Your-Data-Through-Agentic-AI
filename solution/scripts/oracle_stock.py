"""Check the stock helpers (rulebook §5) against the train answers, without an LLM.

    python scripts/oracle_stock.py ../train/train [--cache ../work/cache] [--show 3]

Picks the "stock of product X at the end of day D" questions (one product, in a unit or as "N big units and
M base units") with a regex, computes them with H.stock_at / H.unit_factor / H.split_units from
semantic.build() and reports per shop how many match the reference. The product is the longest name of L / N
found in the question (H.find_names); the day is as_of_date unless the question names a day; the unit asked is
the unit word after "bao nhiêu / mấy"; "mấy <big> chẵn" splits by that big unit.
"""
import argparse
import json
import os
import pickle
import re
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import helpers as H, loader, semantic  # noqa: E402
from datamate.hints import time_hints  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

_STOCK = re.compile(r"ton kho|trong kho|kho con|con ton|ton cuoi|hang ton|con (lai )?(bao nhieu|bn|bnhiu|may|nhieu) |"
                    r"(hop|thung|vi|loc|cay|cuon|xe|bao|tui|goi|bo) (chan|nguyen)\b")
_UNIT = r"([a-z0-9.]+(?: [0-9.]+m3| [0-9.]+m)?)"
_ASK = re.compile(r"(?:bao nhieu|bao nhiu|bn|bnhiu|nhiu|may|nhieu|dc may|duoc may) " + _UNIT + r"\b")
_SPLIT = re.compile(r"(?:may|bao nhieu|bao nhiu|bn|bnhiu|nhiu|nhieu|dc may|duoc may) " + _UNIT + r" (?:chan|nguyen)\b")
_NOT = re.compile(r"gia tri|tien|het han|han dung|hsd|ton it|ton nhieu nhat|nhung|nao|mat hang nao|sp nao|san pham nao|"
                  r"liet ke|top|cac mat hang|ban cham|het hang")


def _sem(split, b, cache):
    pk, tables = loader.load_cached(os.path.join(split, "data", b), cache)
    rp = os.path.join(split, "data", b, "README.md")
    readme = open(rp, encoding="utf-8").read() if os.path.exists(rp) else ""
    return semantic.build(tables, readme)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split_dir")
    ap.add_argument("--cache", default="../work/cache")
    ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    with open(os.path.join(args.split_dir, "questions.jsonl"), encoding="utf-8") as f:
        qs = [json.loads(line) for line in f if line.strip()]
    with open(os.path.join(args.split_dir, "answers.jsonl"), encoding="utf-8") as f:
        refs = {r["id"]: r for r in map(json.loads, filter(str.strip, f))}
    by = defaultdict(list)
    for q in qs:
        u = H.unaccent(q["question"]).lower()
        if _STOCK.search(u) and not _NOT.search(u) and refs[q["id"]]["type"] in ("number", "list"):
            by[q["business_id"]].append(q)
    tot_ok = tot_n = 0
    for b in sorted(by):
        if args.only and b not in args.only.split(","):
            continue
        S = _sem(args.split_dir, b, args.cache) or {}
        L, N, K, U = S.get("lines"), S.get("purchases"), S.get("stock"), S.get("conversions")
        if L is None:
            print(f"{b}: no L"); continue
        names = pd.unique(pd.concat([L["product_name"].dropna()] + ([N["product_name"].dropna()] if N is not None and "product_name" in N else [])))
        ok = n = 0
        shown = 0
        for q in by[b]:
            r = refs[q["id"]]
            found = H.find_names(names, q["question"])
            if not found:
                continue
            p = found[0]
            keys = L.loc[L["product_name"] == p, "product_key"]
            if not len(keys) and N is not None:
                keys = N.loc[N["product_name"] == p, "product_key"]
            if not len(keys):
                continue
            pk = keys.iloc[0]
            day = pd.Timestamp(q["as_of_date"])
            for _, expr in time_hints(q["question"]):
                if expr.startswith("H.day("):
                    try:
                        day = eval(expr, {"H": H, "AS_OF": day}).start  # noqa: S307 -- our own expression
                    except Exception:  # noqa: BLE001
                        pass
            s = H.stock_at(L, N, pk, day, K)
            u = H.unaccent(q["question"]).lower()
            got = None
            m = _SPLIT.search(u)
            if m and r["type"] == "list":
                fac = H.unit_factor(U, pk, m.group(1))
                got = H.split_units(s, fac) if fac else None
            else:
                m = _ASK.search(u)
                unit = m.group(1) if m else None
                fac = H.unit_factor(U, pk, unit) if unit else 1.0
                got = int(s // fac) if fac else None
            n += 1
            hit = got is not None and (got == r["answer"] or (r["type"] == "number" and isinstance(got, (int, float)) and abs(got - r["answer"]) < 1e-6))
            ok += hit
            if not hit and shown < args.show:
                shown += 1
                print(f"  {b} MISS {q['question'][:80]} | ref {r['answer']} | got {got} (s={s}, product={p[:30]!r}, unit={m.group(1) if m else None})")
        tot_ok += ok
        tot_n += n
        print(f"{b}: {ok}/{n}" + ("  (K)" if K is not None else "  (no stock table)"))
    print(f"TOTAL {tot_ok}/{tot_n}")


if __name__ == "__main__":
    main()
