"""P3: full corpus = split plan (before generation) -> every occupation x projection kind -> dedup/caps ->
a DataMate-style split directory per subset (questions.jsonl / answers.jsonl / rulebook.md / calendar.csv / data/)
so predict.py and scripts/ab.py can run on dev_* and sealed_syn exactly like on a real split.

    python -m tools.xuong.corpus --shops-per-occupation 3 --per-projection 40 --out work/xuong/corpus
Parallel: run N shards (each a process, same arguments plus --shard i/N; they split the occupation x shop x kind
list and write samples_raw.shard<i>.jsonl), then --merge with the same arguments for dedupe / splits / report.
"""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import random
import shutil
import time

from .ir import IR
from .forbidden import check
from .sampler import sample_ir, sample_as_of, vocabulary, order_values
from .splits import plan, assign, dedupe, leakage, diversity, saturation, SPLITS
from .pilot import ProjectionChecker, render_context, draw, load_calendar, generator_hash, summarize, markdown, CALENDAR
from .validator import ROOT, MATCH
from . import shops, projections, render_vi, quirks as Q


# never sealed in v2: sealed v1 (its errors were read on 04-05/11) and every trade the real train / public shops already
# cover (private brings trades never seen: the sealed set must be such trades)
RETIRED = ("Gas, nước bình", "Giao hàng", "Tạp hoá", "Cà phê, trà sữa", "Quán ăn", "Nhà thuốc", "Vật liệu xây dựng",
           "Sửa xe", "Điện thoại, điện máy")


def skeleton_catalogue(seed=0, draws=4000):
    """Skeleton hashes the sampler can produce (value-free), from a few representative books."""
    rng = random.Random(f"catalogue-{seed}")
    found = set()
    for occ in shops.OCCUPATIONS[:6]:
        book, meta = shops.generate_shop(occ.name, 999, scale="small")
        vocab, values = vocabulary(book), order_values(book)
        for _ in range(draws // 6):
            as_of = sample_as_of(book, rng)
            ir = sample_ir(book, as_of, rng, vocab, values)
            if ir is not None and not check(ir):
                found.add(ir.skeleton_hash)
    return sorted(found)


def generate(args, p, out, calendar, shard=(0, 1)):
    families = list(render_vi.FAMILIES)
    records, t0 = [], time.time()
    kinds = list(projections.KINDS)
    unit = 0
    for oi, occ in enumerate(shops.OCCUPATIONS):
        for si in range(args.shops_per_occupation):
            shop_seed = args.seed * 100000 + oi * 1000 + si
            book = None
            for ki, kind in enumerate(kinds):
                unit += 1
                sample_no = unit * 1000            # deterministic family rotation per projection, independent of sharding
                if (unit - 1) % shard[1] != shard[0]:
                    continue
                probe = {"occupation": occ.name, "projection_kind": kind, "skeleton_hash": "", "surface_family": "standard"}
                if assign(probe, p) is None:
                    continue                       # sealed kind on a non-sealed shop: never generated
                if book is None:
                    book, meta = shops.generate_shop(occ.name, shop_seed, scale=random.Random(shop_seed).choice(["small", "small", "medium"]))
                    shop_id = f"{meta['slug']}_s{meta['seed']}"
                    vocab, values = vocabulary(book), order_values(book)
                    ctx = render_context(book, meta, vocab)
                proj = projections.project(book, meta, kind, out / "data", shop_seed * 10 + ki)
                book_quirks = []
                if getattr(args, "v2", False):   # Xưởng v2: 1-2 distortions on most books; sealed-only ones on sealed shops
                    qr = random.Random(f"quirks:{shop_seed}:{kind}:{args.seed}")
                    sealed_shop = occ.name in p["sealed_occupations"]
                    pool = [q for q in Q.QUIRKS if sealed_shop or q not in p.get("sealed_quirks", [])]
                    if sealed_shop and p.get("sealed_quirks") and qr.random() < .5:
                        book_quirks = [qr.choice(p["sealed_quirks"])]
                    elif qr.random() < args.quirk_share:
                        book_quirks = qr.sample(pool, qr.choice([1, 1, 2]))
                    if book_quirks:
                        Q.apply(proj["path"], book_quirks, qr)
                proj["quirks"] = book_quirks
                checker = ProjectionChecker(book, meta, proj, out / "cache")
                pvocab = vocabulary(checker.view)   # filters only on fields this projection records
                rng = random.Random(f"{shop_seed}:{kind}:{args.seed}")
                items, tries = [], 0
                while len(items) < args.per_projection and tries < args.per_projection * 4:
                    tries += 1
                    as_of = sample_as_of(book, rng)
                    ir, why = draw(book, as_of, rng, pvocab, values, calendar, args.unanswerable_share)
                    if ir is None:
                        break
                    family = families[(sample_no + len(items)) % len(families)]
                    split = assign({"occupation": occ.name, "projection_kind": kind, "skeleton_hash": ir.skeleton_hash,
                                    "surface_family": family}, p)
                    if split is None:
                        continue                   # sealed skeleton outside the sealed shops: never generated
                    question = render_vi.render(ir, as_of, ctx, family, random.Random(f"{shop_seed}:{len(items)}:{tries}"))
                    items.append((ir, as_of, question, family, why, split))
                checked = checker.check_many([(ir, as_of, q) for ir, as_of, q, _, _, _ in items], calendar)
                for n, ((ir, as_of, question, family, why, split), (expected, actual, program, status, diagnostics)) in enumerate(zip(items, checked)):
                    records.append({"sample_id": f"{proj['projection_id']}_{n:04d}", "shop_id": shop_id, "occupation": occ.name,
                                    "projection_id": proj["projection_id"], "projection_kind": kind,
                                    "ir": ir.to_dict(), "ir_hash": ir.ir_hash, "skeleton_hash": ir.skeleton_hash, "family": ir.family,
                                    "surface_family": family, "surface_template": render_vi.surface_template_id(ir, family, question),
                                    "question": question, "as_of_date": as_of, "program": program,
                                    "answer_type": expected["type"], "oracle_answer": expected, "actual": actual,
                                    "intended_unanswerable": why, "status": status, "diagnostics": diagnostics, "split": split,
                                    "quirks": proj["quirks"], "seed": shop_seed, "provenance": {"generator": generator_hash(), "projection_path": str(proj["path"])}})
                done = Counter(r["status"] for r in records[-len(items):]) if items else {}
                print(f"{occ.name} {shop_id} {kind}: {dict(done)} ({time.time() - t0:.0f}s)", flush=True)
    return records


def write_split(out, records, name):
    """A DataMate split directory for one subset; business_id = projection_id (its data dir already exists)."""
    rs = [r for r in records if r["split"] == name]
    d = out / "splits" / name
    (d / "data").mkdir(parents=True, exist_ok=True)
    shutil.copy(CALENDAR, d / "calendar.csv")
    shutil.copy(ROOT / "train/train/rulebook.md", d / "rulebook.md")
    for pid in sorted({r["projection_id"] for r in rs}):
        target = d / "data" / pid
        if not target.exists():
            shutil.copytree(out / "data" / pid, target)
    with (d / "questions.jsonl").open("w", encoding="utf-8") as fq, (d / "answers.jsonl").open("w", encoding="utf-8") as fa:
        for r in rs:
            fq.write(json.dumps({"id": r["sample_id"], "business_id": r["projection_id"], "question": r["question"],
                                 "as_of_date": r["as_of_date"]}, ensure_ascii=False) + "\n")
            fa.write(json.dumps({"id": r["sample_id"], **r["oracle_answer"]}, ensure_ascii=False) + "\n")
    return len(rs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shops-per-occupation", type=int, default=3)
    ap.add_argument("--per-projection", type=int, default=40)
    ap.add_argument("--unanswerable-share", type=float, default=.08)
    ap.add_argument("--cap-per-skeleton", type=int, default=80)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="work/xuong/corpus")
    ap.add_argument("--shard", default=None, help="i/N: generate only this shard of the projections, write samples_raw.shard<i>.jsonl and stop")
    ap.add_argument("--merge", action="store_true", help="skip generation; merge samples_raw*.jsonl present in --out")
    ap.add_argument("--v2", action="store_true", help="Xưởng v2: quirks.py distortions + the v2 split plan (fresh sealed set)")
    ap.add_argument("--quirk-share", type=float, default=.7, help="v2: share of non-sealed books that get 1-2 distortions")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    (out / "data").mkdir(parents=True, exist_ok=True)
    calendar = load_calendar()
    # 1. the plan, before any question exists (deterministic in the seed: every shard computes the same plan)
    catalogue = skeleton_catalogue(args.seed)
    if args.v2:   # sealed v1 (Gas, nước bình / Giao hàng) was read on 04-05/11: retired, 3 fresh sealed trades + 2 sealed quirks
        p = plan([o.name for o in shops.OCCUPATIONS], list(projections.KINDS), catalogue, list(render_vi.FAMILIES), seed=args.seed,
                 sealed_occupations=3, retired=RETIRED, quirks=Q.QUIRKS, sealed_quirks=2)
    else:
        p = plan([o.name for o in shops.OCCUPATIONS], list(projections.KINDS), catalogue, list(render_vi.FAMILIES), seed=args.seed)
    plan_path = out / "plan.json"
    if plan_path.exists():
        old = json.loads(plan_path.read_text(encoding="utf-8"))
        old.pop("skeleton_catalogue_size", None)
        if old != p:
            raise SystemExit("plan.json differs from the plan of these arguments; use a fresh --out")
    plan_path.write_text(json.dumps({**p, "skeleton_catalogue_size": len(catalogue)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("plan:", {k: v for k, v in p.items() if "skeleton" not in k}, "sealed skeletons", len(p["sealed_skeletons"]), "dev skeletons", len(p["dev_skeletons"]), flush=True)
    # 2. generate + validate
    if args.shard:
        i, n = (int(x) for x in args.shard.split("/"))
        records = generate(args, p, out, calendar, shard=(i, n))
        (out / f"samples_raw.shard{i}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        print(f"shard {i}/{n}: {len(records)} records, {dict(Counter(r['status'] for r in records))}")
        return
    if args.merge:
        records = []
        for f in sorted(out.glob("samples_raw.shard*.jsonl")):
            records += [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()]
        print(f"merged {len(records)} records from shards", flush=True)
    else:
        records = generate(args, p, out, calendar)
    (out / "samples_raw.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    # 3. only KHỚP samples are corpus material (and intentional unanswerables that matched); dedupe/caps per split
    matched = [r for r in records if r["status"] == MATCH]
    kept, dropped = dedupe(matched, cap_per_skeleton=args.cap_per_skeleton, seed=args.seed)
    problems = leakage(kept, p)
    (out / "samples.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8")
    align = ROOT / "work/xuong/p1_alignment_v2/records.jsonl"
    train_skeletons = {json.loads(l).get("skeleton_hash") for l in align.read_text(encoding="utf-8").splitlines()} if align.exists() else set()
    report = {"n_generated": len(records), "by_status": dict(Counter(r["status"] for r in records)), "n_matched": len(matched),
              "dropped_by_dedupe": dropped, "n_kept": len(kept), "leakage": problems,
              "splits": {s: write_split(out, kept, s) for s in SPLITS},
              "diversity": diversity(kept, train_skeletons), "saturation_train_syn": saturation(kept),
              "validation": summarize(records), "plan": p}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# Kho P3 — {date.today().isoformat()}", "",
          f"Sinh {len(records)} mẫu → KHỚP {len(matched)} → sau khử trùng/trần {len(kept)}; rò: {problems or 'không'}", "",
          "| tập | n | unique IR | unique skeleton | unique surface | tiệm | nghề | kiểu sổ | skeleton mới so với train | max/skeleton |", "|---|---|---|---|---|---|---|---|---|---|"]
    for s, dv in report["diversity"].items():
        md.append(f"| {s} | {dv['n']} | {dv['unique_ir']} | {dv['unique_skeleton']} | {dv['unique_surface_template']} | {dv['shops']} | {dv['occupations']} | {dv['kinds']} | {dv['skeletons_not_in_train_alignment']:.0%} | {dv['max_per_skeleton']} |")
    md += ["", "Bão hoà skeleton (train_syn): " + ", ".join(f"{n}→{u}" for n, u in report["saturation_train_syn"]), ""]
    md.append(markdown(report["validation"], argparse.Namespace(occupations=len(shops.OCCUPATIONS), kinds=len(projections.KINDS),
                                                              shops_per_occupation=args.shops_per_occupation, per_projection=args.per_projection,
                                                              seed=args.seed, scale="mixed")))
    (ROOT / "tools/xuong/reports" / f"{date.today().isoformat()}_corpus.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("n_generated", "by_status", "n_matched", "dropped_by_dedupe", "n_kept", "leakage", "splits")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
