"""Independent, strict CSV importer for a small, documented subset of train books.

Uses README descriptions and raw CSV cells, not datamate, pandas or semantic caches.
Unknown schemas/cells reject the shop; labels never affect conversion.
"""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import csv
import json
import re
import unicodedata

from .ledger import Ledger, Product, SaleCreated, LineAdded, money
from .oracle import answer
from .ir import IR
from .invariants import require


def key(value):
    s = unicodedata.normalize("NFC", value).lower()
    return "".join(c for c in s if c.isalnum())


def product_key(value):
    """README names and accentless export aliases; distinct accented README collisions are rejected."""
    s = unicodedata.normalize("NFD", key(value)).replace("đ", "d")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def number(value):
    s = value.strip()
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+", s) or re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(",", "").replace(".", "")
    elif re.fullmatch(r"-?\d+(?:[.,]\d+)?", s):
        s = s.replace(",", ".")
    else:
        raise ValueError("unsupported numeric cell: " + repr(value))
    return str(money(s))


def timestamp(value):
    s = value.strip()
    m = re.fullmatch(r"(\d{1,2}) thg (\d{1,2}) (\d{4})", s)
    if m:
        return datetime(int(m[3]), int(m[2]), int(m[1])).isoformat()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).isoformat()
        except ValueError:
            pass
    raise ValueError("unsupported date cell: " + repr(value))


STATUS = {"xong": "done", "hoànthành": "done", "đanggiao": "shipping", "huỷ": "cancelled",
          "hủy": "cancelled", "đãhuỷ": "cancelled", "đãhủy": "cancelled", "trảhàng": "returned",
          "hoàntrả": "returned", "hủyđơn": "cancelled", "huỷđơn": "cancelled"}
STATUS["đổitrả"] = "returned"
DESCRIPTIONS = {"đơn giá": "price", "trạng thái đơn": "status", "tên hàng": "product", "ngày bán": "date",
                "đơn vị tính": "unit", "số lượng": "qty", "thành tiền sau giảm": "amount",
                "số lượng đã đổi ra đơn vị cơ bản": "qty_base", "mã đơn": "order"}


def convert(shop):
    """§§1,3,8,10; only a single flat CSV with an explicit README column dictionary."""
    shop = Path(shop)
    files = [p for p in shop.iterdir() if p.suffix.lower() in {".csv", ".xlsx", ".sqlite"}]
    if len(files) != 1 or files[0].suffix != ".csv":
        raise ValueError("independent converter supports one flat CSV only")
    readme = (shop / "README.md").read_text(encoding="utf-8")
    columns = {}
    for col, desc in re.findall(r"^- \*\*(.*?)\*\*: (.*)$", readme, re.M):
        desc = desc.strip().rstrip(".")
        role = DESCRIPTIONS.get(desc)
        if desc.startswith("tên khách"):
            role = "customer"
        if role:
            if role in columns:
                raise ValueError("ambiguous README column role")
            columns[role] = col
    if not {"order", "date", "status", "product", "qty", "qty_base", "amount", "unit"} <= set(columns):
        raise ValueError("flat CSV lacks required explicit column descriptions")
    rows = list(csv.DictReader(files[0].open(encoding="utf-8-sig", newline="")))
    by_order = defaultdict(list)
    for raw in rows:
        if not raw[columns["order"]].strip():
            raise ValueError("blank order id not supported by independent importer")
        by_order[raw[columns["order"]].strip()].append(dict(raw))
    conversions, base_units, canonical_names = defaultdict(dict), {}, {}
    for name, unit, factor, base in re.findall(r"^\s*- (.+?): 1 (.+?) = ([\d.]+) (.+?)\s*$", readme, re.M):
        pid = product_key(name)
        if pid in canonical_names and key(canonical_names[pid]) != key(name):
            raise ValueError("ambiguous accentless product alias in README")
        canonical_names[pid] = name
        if pid in base_units and base_units[pid] != base:
            raise ValueError("conflicting conversion base units")
        base_units[pid] = base
        conversions[pid][unit] = number(factor)
    events, products, dates = [], {}, []
    for oid, group in by_order.items():
        for role in ("date", "status", "customer"):
            if role not in columns:
                continue
            col = columns[role]
            values = {r[col].strip() for r in group if r[col].strip()}
            if len(values) != 1:
                raise ValueError("missing/conflicting order field " + role)
            first = next(iter(values))
            for r in group:
                if not r[col].strip():
                    r[col] = first
        dedup, seen = [], set()
        for r in group:
            signature = tuple(sorted(r.items()))
            if signature not in seen:
                seen.add(signature)
                dedup.append(r)
        first = dedup[0]
        ts = timestamp(first[columns["date"]])
        dates.append(ts[:10])
        state = STATUS.get(key(first[columns["status"]]))
        if state is None:
            raise ValueError("unsupported status: " + first[columns["status"]])
        customer_name = first[columns["customer"]].strip() if "customer" in columns else ""
        customer = key(customer_name)
        if customer in {"", "kháchlẻ", "kl", "vãnglai"}:
            customer = None
        total = sum((money(number(r[columns["amount"]])) for r in dedup), money(0))
        # Placeholder total is never exposed to debt oracle: payments capability is absent.
        events.append(SaleCreated(oid, ts, str(total), customer, customer_name, status=state))
        for i, r in enumerate(dedup):
            name, unit = r[columns["product"]].strip(), r[columns["unit"]].strip()
            pid = product_key(name)
            qty, qty_base = money(number(r[columns["qty"]])), money(number(r[columns["qty_base"]]))
            base = base_units.get(pid, unit)
            factor = money(1 if unit == base else conversions[pid].get(unit, 0))
            if qty * factor != qty_base:
                raise ValueError(f"raw base quantity disagrees with README conversion: {name!r}, {unit!r}, qty={qty}, base_qty={qty_base}, factor={factor}")
            p = Product(pid, name, base, conversions=conversions[pid], fee=key(name) == "phíphụcvụ")
            if pid in products:
                previous = products[pid]
                if (previous.base_unit, previous.conversions, previous.fee) != (p.base_unit, p.conversions, p.fee):
                    raise ValueError("conflicting units for one product identity")
            else:
                products[pid] = p
            events.append(LineAdded(f"{oid}:line:{i}", oid, pid, str(qty), unit, number(r[columns["amount"]])))
    result = Ledger(list(products.values()), events, min(dates), max(dates),
                    {"sales", "product", "base_unit"} | ({"customer"} if "customer" in columns else set()))
    require(result)
    return result


def main():
    from .align_train import ROOT, SEALED
    from datamate.score import is_correct  # scoring only; independent converter and oracle never call datamate
    import sys
    out = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "work/xuong/p1_alignment")
    records = [json.loads(s) for s in (out / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    eligible = {r["id"] for r in records}
    qs = {q["id"]: q for q in map(json.loads, (ROOT / "train/train/questions.jsonl").read_text(encoding="utf-8").splitlines())
          if q["id"] in eligible and q["business_id"] not in SEALED}
    books, conversion, results = {}, {}, []
    for b in sorted({r["business_id"] for r in records}):
        try:
            books[b] = convert(ROOT / "train/train/data" / b)
            conversion[b] = {"converted": True, "events": len(books[b].events)}
        except ValueError as exc:
            conversion[b] = {"converted": False, "reason": str(exc)}
    for r in records:
        if not r["supported"] or r["business_id"] not in books:
            continue
        ir = IR.from_dict(r["ir"])
        # Entity keys from teacher programs belong to semantic; never translate them using semantic here.
        if ir.filters or ir.exclusions:
            continue
        expected = answer(ir, books[r["business_id"]], qs[r["id"]]["as_of_date"])
        results.append({"id": r["id"], "business_id": r["business_id"], "family": ir.family,
                        "oracle_answer": expected, "reference": r["reference"], "correct": is_correct(expected, r["reference"])})
    families = {}
    for r in results:
        f = families.setdefault(r["family"], {"n": 0, "correct": 0})
        f["n"] += 1
        f["correct"] += r["correct"]
    report = {"shops": conversion, "families": families, "evaluated": len(results),
              "pass": bool(results) and all(f["correct"] / f["n"] >= .99 for f in families.values())}
    (out / "oracle_records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    (out / "oracle_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
