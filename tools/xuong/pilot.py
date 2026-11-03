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


class ProjectionChecker:
    """One projection of one shop: loader output prepared once, loader audit computed once."""

    def __init__(self, book, meta, projection, cache):
        self.book, self.meta, self.projection = book, meta, projection
        recorded = set(projection.get("recorded_fields") or book.recorded)
        self.view = replace(book, recorded=book.recorded & recorded) if hasattr(book, "__dataclass_fields__") else book
        self.biz = prepare(projection["path"], cache)
        self.semantic = None
        self.audit = ["loader/semantic did not produce standard tables"]
        if self.biz and self.biz.get("semantic"):
            with open(self.biz["semantic"], "rb") as f:
                self.semantic = pickle.load(f)
            probe = IR("revenue", filters=tuple(Filter(f, ("x",)) for f in sorted(self.view.recorded) if f in COLUMNS and f != "product_name"))
            self.audit = audit_sales(book, self.semantic, probe) if "sales" in self.view.recorded else []
            if "sales" in self.view.recorded:
                self.audit += [i for i in audit_sales(book, self.semantic, IR("cancelled_count")) if "status" in i]
        self.audit_fields = {i.split("/")[-1] for i in self.audit if "field differs" in i or "recorded field lost" in i}
        self.audit_fields |= {COLUMNS[f] for f in ("product", "product_name") if "sales multiset" in " ".join(self.audit) or "order date" in " ".join(self.audit)}

    def relevant_audit(self, ir):
        """Loader issues that can change this IR's answer."""
        if not self.semantic:
            return self.audit
        text = " ".join(self.audit)
        hits = [i for i in self.audit if "sales multiset" in i or "order date" in i or "standard sales fields" in i]
        if ir.metric in {"cancel_rate", "cancelled_count"}:
            hits += [i for i in self.audit if "status" in i]
        wanted = {COLUMNS[f.field] for f in (*ir.filters, *ir.denominator_filters, *(x.predicate for x in ir.exclusions)) if f.field != "shift"}
        if ir.group_by in {"product", "customer", "staff"}:
            wanted.add(COLUMNS[ir.group_by])
        if ir.metric == "customer_count" or ir.mean_per == "customer":
            wanted.add("customer_key")
        if ir.metric in {"gross_profit", "net_profit"}:
            hits += [i for i in self.audit if "cost" in i]
        hits += [i for i in self.audit if any(w in i for w in wanted)]
        return hits

    def check(self, ir, as_of, question, calendar):
        expected = answer(ir, self.view, as_of, calendar)
        program = compile_ir(ir)
        if not self.biz or not self.semantic:
            return expected, None, program, LOADER, list(self.audit)
        actual, stdout, error = run(program, self.biz["pickle"], str(CALENDAR), as_of, semantic_path=self.biz["semantic"], question=question)
        if actual is not None and not error and is_correct(actual, expected):
            return expected, actual, program, MATCH, []
        issues = self.relevant_audit(ir)
        if issues:
            return expected, actual, program, LOADER, issues[:5] + ([error] if error else [])
        if error or actual is None:
            return expected, actual, program, RUNTIME, [error, (stdout or "")[-300:]]
        return expected, actual, program, COMPILER, ["audited sales rows agree; compiled answer differs"]


def render_context(book, meta, vocab):
    return {"occupation": meta.get("occupation") if isinstance(meta, dict) else getattr(meta, "occupation", ""),
            "products": vocab["product_name"], "groups": vocab["group"], "channels": vocab["channel"],
            "payments": vocab["payment"], "staff": vocab["staff"], "customer_groups": vocab["customer_group"],
            "units": vocab["base_unit"], "meta": meta if isinstance(meta, dict) else getattr(meta, "__dict__", {})}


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
    occupations = args.occupation_names or [o for o in shops.occupation_names()][:args.occupations]
    kinds = args.kind_names or list(projections.KINDS)[:args.kinds]
    families = list(render_vi.FAMILIES)
    gen_hash = generator_hash()
    records, t0 = [], time.time()
    sample_no = 0
    for oi, occupation in enumerate(occupations):
        for si in range(args.shops_per_occupation):
            shop_seed = args.seed * 100000 + oi * 1000 + si
            book, meta = shops.generate_shop(occupation, shop_seed, scale=args.scale)
            shop_id = f"syn_{shop_seed:07d}"
            vocab, values = vocabulary(book), order_values(book)
            ctx = render_context(book, meta, vocab)
            for ki, kind in enumerate(kinds):
                proj = projections.project(book, meta, kind, out / "shops" / shop_id, shop_seed * 10 + ki)
                checker = ProjectionChecker(book, meta, proj, out / "cache")
                rng = random.Random(f"{shop_seed}:{kind}:{args.seed}")
                made = 0
                while made < args.per_projection:
                    as_of = sample_as_of(book, rng)
                    ir, why = draw(book, as_of, rng, vocab, values, calendar, args.unanswerable_share)
                    if ir is None:
                        break
                    family = families[(sample_no + made) % len(families)]
                    question = render_vi.render(ir, as_of, ctx, family, random.Random(f"{shop_seed}:{made}"))
                    expected, actual, program, status, diagnostics = checker.check(ir, as_of, question, calendar)
                    records.append({"sample_id": f"{shop_id}_{kind}_{made:04d}", "shop_id": shop_id, "occupation": occupation,
                                    "projection_id": proj.get("projection_id", f"{shop_id}__{kind}"), "projection_kind": kind,
                                    "ir": ir.to_dict(), "ir_hash": ir.ir_hash, "skeleton_hash": ir.skeleton_hash, "family": ir.family,
                                    "surface_family": family, "surface_template": render_vi.surface_template_id(ir, family, question),
                                    "question": question, "as_of_date": as_of, "program": program,
                                    "answer_type": expected["type"], "oracle_answer": expected, "actual": actual,
                                    "intended_unanswerable": why, "status": status, "diagnostics": diagnostics, "split": None,
                                    "seed": shop_seed, "provenance": {"generator": gen_hash, "projection_path": str(proj["path"])}})
                    made += 1
                sample_no += made
                done = Counter(r["status"] for r in records if r["projection_kind"] == kind and r["shop_id"] == shop_id)
                print(f"{occupation} {shop_id} {kind}: {dict(done)} ({time.time() - t0:.0f}s)", flush=True)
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
