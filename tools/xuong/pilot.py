"""P2/P3 driver: shops -> projections -> IR samples -> Vietnamese questions -> validation records.

    python -m tools.xuong.pilot --occupations 5 --kinds 4 --shops-per-occupation 2 --per-projection 60 --out work/xuong/pilot

Every sample is validated through the real loader/semantic/executor and compared with the independent oracle computed
on the clean ledger *as the projection records it* (a projection that drops a book makes those questions
unanswerable, §7). Only KHỚP samples may later enter the training corpus; every other status is a map of where
the loader, the compiler or the definitions disagree.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import replace
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import pickle
import random
import time

from .ir import IR, Filter
from .compiler import compile_ir, COLUMNS
from .forbidden import Unsupported
from .oracle import answer
from .sampler import sample_ir, unanswerable_ir, sample_as_of, vocabulary, order_values
from .validator import prepare, run, is_correct, audit_sales, MATCH, LOADER, COMPILER, RUNTIME, ROOT
from .batch_exec import run_batch
from . import shops, projections, render_vi

CALENDAR = ROOT / "train/train/calendar.csv"
GENERATOR_FILES = ("shops.py", "projections.py", "sampler.py", "render_vi.py", "lexicon_vi.py", "surface_vi.py",
                   "oracle.py", "compiler.py", "ir.py", "forbidden.py", "ledger.py", "periods.py")


def generator_hash():
    h = sha256()
    for name in GENERATOR_FILES:
        p = ROOT / "tools/xuong" / name
        if p.exists():
            h.update(name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def load_calendar():
    with open(CALENDAR, encoding="utf-8") as f:
        return list(csv.DictReader(f))


ORDER_FIELDS = {"customer": "customer_key", "customer_group": "customer_group", "channel": "channel",
                "payment": "payment_method", "staff": "staff"}


def audit_orders(book, semantic, fields):
    """Order-level audit for projections without product lines: one row per order, revenue = sum of its lines,
    status, order date and the order-level fields the book records."""
    import pandas as pd
    orders = semantic.get("orders")
    if orders is None or not {"order_id", "ts", "status", "counts", "revenue"} <= set(orders):
        return ["standard order fields missing"]
    sales, statuses, revenue = book.sales(), book.statuses(), Counter()
    from .ledger import LineAdded, money
    for e in book.events:
        if isinstance(e, LineAdded):
            revenue[e.sale_id] += money(e.amount)
    expected = Counter((s.id, round(float(revenue[s.id]), 2), statuses[s.id], pd.Timestamp(s.ts)) for s in sales.values())
    actual = Counter((str(r.order_id), round(float(r.revenue), 2), r.status, r.ts) for r in orders.itertuples())
    issues = []
    if expected != actual:
        issues.append(f"order multiset differs: missing={list((expected - actual).items())[:3]}; extra={list((actual - expected).items())[:3]}")
    by_id = orders.set_index(orders.order_id.astype(str))
    for f in fields:
        col = ORDER_FIELDS[f]
        if col not in orders:
            issues.append(f"recorded field lost: {col}")
            continue
        for s in sales.values():
            want = {"customer": s.customer, "customer_group": s.customer_group if s.customer else "", "channel": s.channel,
                    "payment": s.payment, "staff": s.staff}[f]
            got = by_id[col].get(s.id) if s.id in by_id.index else None
            if (want in (None, "") and got not in (None, "") and not pd.isna(got)) or (want not in (None, "") and got != want):
                issues.append(f"field differs: {s.id}/{col}")
                break
    return issues


def audit_side_tables(book, semantic, recorded):
    """Whole-book totals of the side tables the projection says it records: expense book (E), purchase slips (N),
    customer payments (P). A missing or empty standard table, or a different count / sum, is a loader issue."""
    import pandas as pd
    from .ledger import ExpenseRecorded, StockReceived, PaymentReceived, money
    issues = []
    if "expenses" in recorded:
        E = semantic.get("expenses")
        want = [e for e in book.events if isinstance(e, ExpenseRecorded)]
        if E is None or not len(E):
            issues.append(f"expenses table empty: book has {len(want)} expense rows")
        elif len(E) != len(want) or round(float(pd.to_numeric(E.amount, errors="coerce").fillna(0).sum())) != round(float(sum(money(e.amount) for e in want))):
            issues.append(f"expenses differ: E {len(E)} rows / {float(E.amount.sum()):.0f} vs book {len(want)} / {float(sum(money(e.amount) for e in want)):.0f}")
    if "purchases" in recorded:
        N = semantic.get("purchases")
        want = [e for e in book.events if isinstance(e, StockReceived)]
        if N is None or not len(N):
            issues.append(f"purchases table empty: book has {len(want)} purchase lines")
        elif len(N) != len(want):
            issues.append(f"purchases differ: N {len(N)} lines vs book {len(want)}")
        elif "amount" in N and round(float(pd.to_numeric(N.amount, errors="coerce").fillna(0).sum())) != round(float(sum(money(e.amount) for e in want))):
            issues.append(f"purchases differ: N amount {float(pd.to_numeric(N.amount, errors='coerce').fillna(0).sum()):.0f} vs book {float(sum(money(e.amount) for e in want)):.0f}")
    if "payments" in recorded:
        P = semantic.get("payments")
        want = [e for e in book.events if isinstance(e, PaymentReceived)]
        if P is None or not len(P):
            issues.append(f"payments table empty: book has {len(want)} payments")
        elif round(float(pd.to_numeric(P.amount, errors="coerce").fillna(0).sum())) != round(float(sum(money(e.amount) for e in want))):
            issues.append(f"payments differ: P {len(P)} rows / {float(P.amount.sum()):.0f} vs book {len(want)} / {float(sum(money(e.amount) for e in want)):.0f}")
    return issues


def audit_debt_recognition(book):
    """§4: COD and marketplace orders are never customer debt. The frozen solution recognises them by the TEXT of the
    channel / payment method (helpers._NOT_DEBT); a marketplace or COD name it does not know (e.g. a food-delivery app)
    makes its debt helpers count those orders. That is a solution gap, reported as a loader issue for debt metrics."""
    import sys
    sys.path.insert(0, str(ROOT / "solution"))
    from datamate import helpers
    from .ledger import SaleCreated
    unknown = Counter()
    for e in book.events:
        if isinstance(e, SaleCreated) and (e.cod or e.marketplace):
            if not any(helpers._NOT_DEBT.search(helpers.unaccent(x or "")) for x in (e.channel, e.payment)):
                unknown[(e.channel, e.payment)] += 1
    if not unknown:
        return []
    return [f"debt: {sum(unknown.values())} COD/marketplace orders whose channel/payment {sorted(unknown)} the solution does not recognise as non-debt"]


def by_name(book):
    """§3 for a book that writes customer names but no codes: one customer per name (spelling variants merged).
    Returns the ledger with every sale's customer key replaced by shops.name_id(customer_name)."""
    from .ledger import SaleCreated
    events = [replace(e, customer=shops.name_id(e.customer_name)) if isinstance(e, SaleCreated) and e.customer else e
              for e in book.events]
    return replace(book, events=events)


class ProjectionChecker:
    """One projection of one shop: loader output prepared once, loader audit computed once."""

    def __init__(self, book, meta, projection, cache):
        if projection.get("customers_by_name"):
            book = by_name(book)        # the oracle and the audit read this book as the shop wrote it (§3)
        self.book, self.meta, self.projection = book, meta, projection
        recorded = set(projection.get("recorded_fields") or book.recorded)
        self.view = replace(book, recorded=book.recorded & recorded) if hasattr(book, "__dataclass_fields__") else book
        self.biz = prepare(projection["path"], cache)
        self.semantic = None
        self.audit = ["loader/semantic did not produce standard tables"]
        if self.biz and self.biz.get("semantic"):
            with open(self.biz["semantic"], "rb") as f:
                self.semantic = pickle.load(f)
            fields = [f for f in sorted(self.view.recorded) if f in COLUMNS and f != "product_name"]
            if "product" in self.view.recorded and self.semantic.get("lines") is not None:
                probe = IR("revenue", filters=tuple(Filter(f, ("x",)) for f in fields))
                self.audit = audit_sales(book, self.semantic, probe)
                self.audit += [i for i in audit_sales(book, self.semantic, IR("cancelled_count")) if "status" in i]
            else:
                self.audit = audit_orders(book, self.semantic, [f for f in fields if f in ORDER_FIELDS])
            self.audit += audit_side_tables(book, self.semantic, self.view.recorded)
            self.audit += audit_debt_recognition(book)
        self.audit_fields = {i.split("/")[-1] for i in self.audit if "field differs" in i or "recorded field lost" in i}
        self.audit_fields |= {COLUMNS[f] for f in ("product", "product_name") if "sales multiset" in " ".join(self.audit) or "order date" in " ".join(self.audit)}

    def relevant_audit(self, ir):
        """Loader issues that can change this IR's answer."""
        if not self.semantic:
            return self.audit
        text = " ".join(self.audit)
        hits = [i for i in self.audit if "multiset" in i or "order date" in i or "standard sales fields" in i or "standard order fields" in i]
        if ir.metric in {"cancel_rate", "cancelled_count"}:
            hits += [i for i in self.audit if "status" in i]
        wanted = {COLUMNS[f.field] for f in (*ir.filters, *ir.denominator_filters, *(x.predicate for x in ir.exclusions)) if f.field != "shift"}
        if ir.group_by in {"product", "customer", "staff"}:
            wanted.add(COLUMNS[ir.group_by])
        if ir.metric == "customer_count" or ir.mean_per == "customer":
            wanted.add("customer_key")
        if ir.metric == "qty_in_unit":
            wanted.add("base_unit")
        if ir.metric in {"qty_base", "qty_in_unit"} or ir.group_by == "product":
            wanted.add("qty_base")
        if ir.metric in {"gross_profit", "net_profit"}:
            hits += [i for i in self.audit if "cost" in i]
        if ir.metric.startswith("debt_"):
            hits += [i for i in self.audit if i.startswith("debt:")]
        if ir.metric == "net_profit":
            hits += [i for i in self.audit if i.startswith("expenses")]
        if ir.metric == "purchase_spend":
            hits += [i for i in self.audit if i.startswith("purchases")]
        if ir.metric in {"debt_at", "debt_added", "debt_repaid"}:
            hits += [i for i in self.audit if i.startswith("payments")]
        hits += [i for i in self.audit if any(w in i for w in wanted)]
        return hits

    def classify(self, ir, expected, actual, stdout, error):
        if actual is not None and not error and is_correct(actual, expected):
            return MATCH, []
        issues = self.relevant_audit(ir)
        if issues:
            return LOADER, issues[:5] + ([error] if error else [])
        if error or actual is None:
            return RUNTIME, [error, (stdout or "")[-300:]]
        return COMPILER, ["audited sales rows agree; compiled answer differs"]

    def check_many(self, items, calendar):
        """items: list of (ir, as_of, question). Returns list of (expected, actual, program, status, diagnostics)."""
        expected = [answer(ir, self.view, as_of, calendar) for ir, as_of, _ in items]
        programs = [compile_ir(ir) for ir, _, _ in items]
        if not self.biz or not self.semantic:
            return [(e, None, pr, LOADER, list(self.audit)) for e, pr in zip(expected, programs)]
        results = run_batch([{"code": pr, "as_of": as_of, "question": q} for pr, (_, as_of, q) in zip(programs, items)],
                            self.biz["pickle"], str(CALENDAR), self.biz["semantic"])
        out = []
        for (ir, _, _), e, pr, (actual, stdout, error) in zip(items, expected, programs, results):
            status, diagnostics = self.classify(ir, e, actual, stdout, error)
            out.append((e, actual, pr, status, diagnostics))
        return out


def render_context(book, meta, vocab):
    """ShopCtx for the renderer: IR filter values are the ledger's own spellings, so the maps are identity maps."""
    ident = lambda xs: {x: x for x in xs}
    occupation = meta.get("occupation") if isinstance(meta, dict) else getattr(meta, "occupation", "default")
    return render_vi.ShopCtx(occupation=occupation or "default", product_names=ident(vocab["product_name"]),
                             product_units={p.name: p.base_unit for p in book.products},
                             group_names=ident(vocab["group"]), channel_names=ident(vocab["channel"]),
                             payment_names=ident(vocab["payment"]), staff_names=ident(vocab["staff"]),
                             customer_group_names=ident(vocab["customer_group"]), unit_names=ident(vocab["base_unit"]))


def draw(book, as_of, rng, vocab, values, calendar, unanswerable_share):
    """An IR with a defined oracle answer on the clean book, or an intentionally unanswerable one."""
    if rng.random() < unanswerable_share:
        ir, why = unanswerable_ir(book, as_of, rng, vocab)
        return ir, why
    for _ in range(40):
        ir = sample_ir(book, as_of, rng, vocab, values)
        if ir is None:
            continue
        try:
            answer(ir, book, as_of, calendar)
            return ir, None
        except Unsupported:
            continue
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--occupations", type=int, default=5)
    ap.add_argument("--occupation-names", nargs="*", default=None)
    ap.add_argument("--kinds", type=int, default=4)
    ap.add_argument("--kind-names", nargs="*", default=None)
    ap.add_argument("--shops-per-occupation", type=int, default=2)
    ap.add_argument("--per-projection", type=int, default=50)
    ap.add_argument("--unanswerable-share", type=float, default=.08)
    ap.add_argument("--scale", default="small")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="work/xuong/pilot")
    ap.add_argument("--report", default=None, help="markdown report path (default tools/xuong/reports/<date>_pilot.md)")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    (out / "shops").mkdir(parents=True, exist_ok=True)
    calendar = load_calendar()
    occupations = args.occupation_names or [o.name for o in shops.OCCUPATIONS][:args.occupations]
    kinds = args.kind_names or list(projections.KINDS)[:args.kinds]
    families = list(render_vi.FAMILIES)
    gen_hash = generator_hash()
    records, t0 = [], time.time()
    sample_no = 0
    for oi, occupation in enumerate(occupations):
        for si in range(args.shops_per_occupation):
            shop_seed = args.seed * 100000 + oi * 1000 + si
            book, meta = shops.generate_shop(occupation, shop_seed, scale=args.scale)
            shop_id = f"{meta['slug']}_s{meta['seed']}"
            vocab, values = vocabulary(book), order_values(book)
            ctx = render_context(book, meta, vocab)
            for ki, kind in enumerate(kinds):
                proj = projections.project(book, meta, kind, out / "shops" / shop_id, shop_seed * 10 + ki)
                t1 = time.time()
                checker = ProjectionChecker(book, meta, proj, out / "cache")
                vocab = vocabulary(checker.view)   # filters only on fields this projection records
                t_prepare = time.time() - t1
                rng = random.Random(f"{shop_seed}:{kind}:{args.seed}")
                made, items = 0, []
                while made < args.per_projection:
                    as_of = sample_as_of(book, rng)
                    ir, why = draw(book, as_of, rng, vocab, values, calendar, args.unanswerable_share)
                    if ir is None:
                        break
                    family = families[(sample_no + made) % len(families)]
                    question = render_vi.render(ir, as_of, ctx, family, random.Random(f"{shop_seed}:{made}"))
                    items.append((ir, as_of, question, family, why))
                    made += 1
                t2 = time.time()
                checked = checker.check_many([(ir, as_of, q) for ir, as_of, q, _, _ in items], calendar)
                t_check = time.time() - t2
                for made, ((ir, as_of, question, family, why), (expected, actual, program, status, diagnostics)) in enumerate(zip(items, checked)):
                    records.append({"sample_id": f"{shop_id}_{kind}_{made:04d}", "shop_id": shop_id, "occupation": occupation,
                                    "projection_id": proj.get("projection_id", f"{shop_id}__{kind}"), "projection_kind": kind,
                                    "ir": ir.to_dict(), "ir_hash": ir.ir_hash, "skeleton_hash": ir.skeleton_hash, "family": ir.family,
                                    "surface_family": family, "surface_template": render_vi.surface_template_id(ir, family, question),
                                    "question": question, "as_of_date": as_of, "program": program,
                                    "answer_type": expected["type"], "oracle_answer": expected, "actual": actual,
                                    "intended_unanswerable": why, "status": status, "diagnostics": diagnostics, "split": None,
                                    "seed": shop_seed, "provenance": {"generator": gen_hash, "projection_path": str(proj["path"])}})
                sample_no += len(items)
                done = Counter(r["status"] for r in records if r["projection_kind"] == kind and r["shop_id"] == shop_id)
                print(f"{occupation} {shop_id} {kind}: {dict(done)} prepare {t_prepare:.0f}s sample {t2 - t1 - t_prepare:.0f}s "
                      f"check {t_check:.0f}s ({time.time() - t0:.0f}s total)", flush=True)
    (out / "samples.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    summary = summarize(records)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    report = Path(args.report or ROOT / "tools/xuong/reports" / f"{date.today().isoformat()}_pilot.md")
    report.write_text(markdown(summary, args), encoding="utf-8")
    print(json.dumps(summary["by_status"], ensure_ascii=False))
    print("report:", report)


def summarize(records):
    by = lambda key: {k: dict(Counter(r["status"] for r in rs)) for k, rs in group(records, key).items()}
    loader = defaultdict(Counter)
    for r in records:
        if r["status"] == LOADER:
            for d in r["diagnostics"][:3]:
                loader[r["projection_kind"]][str(d)[:90]] += 1
    return {"n": len(records), "by_status": dict(Counter(r["status"] for r in records)),
            "by_kind": by("projection_kind"), "by_occupation": by("occupation"), "by_family": by("family"),
            "by_surface": by("surface_family"), "by_answer_type": by("answer_type"),
            "unique_ir": len({r["ir_hash"] for r in records}), "unique_skeleton": len({r["skeleton_hash"] for r in records}),
            "unique_surface_template": len({r["surface_template"] for r in records}),
            "loader_issues_by_kind": {k: dict(c.most_common(8)) for k, c in loader.items()},
            "match_rate": round(sum(r["status"] == MATCH for r in records) / max(1, len(records)), 4)}


def group(records, key):
    out = defaultdict(list)
    for r in records:
        out[r[key]].append(r)
    return out


def markdown(s, args):
    def table(title, d):
        statuses = [MATCH, LOADER, COMPILER, RUNTIME]
        lines = [f"### {title}", "", "| nhóm | n | " + " | ".join(statuses) + " |", "|---|---|" + "---|" * len(statuses)]
        for k, c in sorted(d.items()):
            n = sum(c.values())
            lines.append(f"| {k} | {n} | " + " | ".join(str(c.get(x, 0)) for x in statuses) + " |")
        return "\n".join(lines) + "\n"
    out = [f"# Pilot xưởng — {date.today().isoformat()}", "",
           f"Tham số: occupations={args.occupations} kinds={args.kinds} shops/occ={args.shops_per_occupation} per-projection={args.per_projection} seed={args.seed} scale={args.scale}",
           "", f"Mẫu: **{s['n']}** · KHỚP **{s['match_rate']:.1%}** · unique IR {s['unique_ir']} · unique skeleton {s['unique_skeleton']} · unique surface template {s['unique_surface_template']}",
           "", f"Theo trạng thái: {s['by_status']}", "",
           table("Theo kiểu sổ", s["by_kind"]), table("Theo nghề", s["by_occupation"]), table("Theo họ IR", s["by_family"]),
           table("Theo họ bề mặt", s["by_surface"]), "### LỆCH_LOADER theo kiểu sổ (chẩn đoán hay gặp)", ""]
    for k, c in s["loader_issues_by_kind"].items():
        out.append(f"- **{k}**")
        for d, n in c.items():
            out.append(f"  - {n} × `{d}`")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    main()
