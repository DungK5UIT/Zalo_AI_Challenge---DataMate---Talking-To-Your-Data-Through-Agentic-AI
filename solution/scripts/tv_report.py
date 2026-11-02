"""Báo cáo bộ thử độ bền tiếng Việt (scripts/tv_suite.py) trên một run.

    python scripts/tv_report.py run ../work/tiengviet ../runs/tv_all --orig ../runs/vx_ho_on_mix [--examples 10] [--json out.json]
        độ bền: PA câu biến thể so với PA câu gốc (--orig: run trên holdout, cùng học sinh / cờ) theo hiện tượng, theo tầng,
        theo ngành; độ ổn định: % nhóm (câu gốc + K cách nói) mà mọi cách nói ra cùng đáp án (không cần nhãn), theo ngành và
        theo hiện tượng (tỉ lệ cách nói mang hiện tượng đó trùng đáp án câu gốc); ví dụ mỗi hiện tượng.
    python scripts/tv_report.py ab ../work/tiengviet ../runs/tv_all ../runs/tv_flag [--json out.json]
        A/B hai run trên cùng bộ thử (cổng của một cờ): Δ theo hiện tượng, theo tầng, theo ngành; độ ổn định hai bên.

Run thiếu log của một câu thì câu đó tính là bỏ (abstain) và được đếm riêng.
"""
import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scripts.ab as ab  # noqa: E402
from datamate.score import is_correct  # noqa: E402

MISS = {"final": {"type": "abstain"}, "biz": "?", "elapsed": 0, "n_samples": 0, "n_ran": 0}


def load_split(d):
    qs = ab.read_jsonl(os.path.join(d, "questions.jsonl"))
    refs = {r["id"]: r for r in ab.read_jsonl(os.path.join(d, "answers.jsonl"))}
    return qs, refs


def pa(run, i, refs):
    return ab.pa((run.get(i) or MISS)["final"], refs[i])


def same_answer(a, b):
    """Two finals give the same answer: both abstain, or one is 'correct' with the other as reference."""
    ta, tb = a.get("type", "abstain"), b.get("type", "abstain")
    if ta == "abstain" or tb == "abstain":
        return ta == tb
    if ta != tb:
        return False
    if ta == "unanswerable":
        return True
    return is_correct(a, {"type": tb, "answer": b.get("answer")})


def paired(rows):
    """rows: [(x, y)] scores in {-1,0,1}: mean delta y-x, SE, wins (y>x), losses."""
    n = len(rows)
    if not n:
        return {"n": 0, "PA_A": float("nan"), "PA_B": float("nan"), "delta": float("nan"), "se": float("nan"), "wins": 0, "losses": 0}
    d = [y - x for x, y in rows]
    m = sum(d) / n
    se = math.sqrt(sum((v - m) ** 2 for v in d) / (n - 1) / n) if n > 1 else float("nan")
    return {"n": n, "PA_A": sum(x for x, _ in rows) / n, "PA_B": sum(y for _, y in rows) / n, "delta": m, "se": se,
            "wins": sum(v > 0 for v in d), "losses": sum(v < 0 for v in d)}


def robustness(qs, refs, run, orig_run):
    """Per kind / tier / industry: PA of the original (orig_run, under the variant's id) vs PA of the variant (run)."""
    rows = []
    for q in qs:
        x = ab.pa((orig_run.get(q["original_id"]) or MISS)["final"], refs[q["id"]]) if orig_run else 0
        y = pa(run, q["id"], refs)
        rows.append((q, x, y))
    out = {"kind": {}, "tier": {}, "industry": {}, "tier_industry": {}, "all": paired([(x, y) for _, x, y in rows])}
    for key, field in (("kind", "kind"), ("tier", "tier"), ("industry", "industry")):
        groups = defaultdict(list)
        for q, x, y in rows:
            groups[q.get(field, "?")].append((x, y))
        out[key] = {k: paired(v) for k, v in sorted(groups.items(), key=lambda kv: str(kv[0]))}
    groups = defaultdict(list)
    for q, x, y in rows:
        groups[(q.get("tier", "?"), q.get("industry", "?"))].append((x, y))
    out["tier_industry"] = {f"{t}|{i}": paired(v) for (t, i), v in sorted(groups.items(), key=lambda kv: str(kv[0]))}
    out["missing"] = sum(1 for q in qs if q["id"] not in run)
    return out


def stability(qs, refs, run, orig_run=None):
    """Groups of one original (__s0) and its rewordings (__s1..): stable = every final gives the same answer."""
    groups = defaultdict(list)
    for q in qs:
        groups[q["original_id"]].append(q)
    per_group, by_ind, by_kind = [], defaultdict(list), defaultdict(list)
    noise = []
    for oid, items in groups.items():
        items.sort(key=lambda q: int(q["id"].rsplit("__s", 1)[1]))
        finals = [(run.get(q["id"]) or MISS)["final"] for q in items]
        base = finals[0]
        stable = all(same_answer(base, f) for f in finals[1:])
        correct = all(pa(run, q["id"], refs) > 0 for q in items)
        per_group.append({"id": oid, "industry": items[0].get("industry", "?"), "stable": stable, "all_correct": correct,
                          "n": len(items), "agree": [same_answer(base, f) for f in finals[1:]],
                          "kinds": [q.get("kinds", []) for q in items[1:]]})
        by_ind[items[0].get("industry", "?")].append(stable)
        for q, f in zip(items[1:], finals[1:]):
            for k in q.get("kinds", []):
                by_kind[k].append(same_answer(base, f))
        if orig_run and oid in orig_run:
            noise.append((ab.pa(orig_run[oid]["final"], refs[items[0]["id"]]), pa(run, items[0]["id"], refs)))
    n = len(per_group)
    return {"n_groups": n, "stable": sum(g["stable"] for g in per_group) / n if n else float("nan"),
            "stable_and_correct": sum(g["stable"] and g["all_correct"] for g in per_group) / n if n else float("nan"),
            "industry": {i: {"n": len(v), "stable": sum(v) / len(v)} for i, v in sorted(by_ind.items())},
            "kind": {k: {"n": len(v), "agree": sum(v) / len(v)} for k, v in sorted(by_kind.items())},
            "s0_vs_orig": paired(noise) if noise else None, "groups": per_group}


def examples(qs, refs, run, orig_run, n):
    """Per kind: up to n variants, the ones the original got right and the variant wrong first."""
    out = defaultdict(list)
    for q in qs:
        x = ab.pa((orig_run.get(q["original_id"]) or MISS)["final"], refs[q["id"]]) if orig_run else 0
        y = pa(run, q["id"], refs)
        out[q["kind"]].append((0 if (x > 0 and y <= 0) else 1 if y <= 0 else 2, q, x, y))
    res = {}
    for k, rows in out.items():
        rows.sort(key=lambda r: (r[0], r[1]["id"]))
        res[k] = [{"id": q["id"], "industry": q.get("industry"), "original": q["original"], "variant": q["question"],
                   "pa_orig": x, "pa_var": y, "answer": (run.get(q["id"]) or MISS)["final"],
                   "ref": {"type": refs[q["id"]]["type"], "answer": refs[q["id"]].get("answer")}}
                  for _, q, x, y in rows[:n]]
    return res


def _f(v, w=7):
    return f"{v:+{w}.4f}" if isinstance(v, float) and not math.isnan(v) else f"{'–':>{w}s}"


def fmt_pairs(table, name_a, name_b, label):
    lines = [f"{label:28s} {'n':>5s} {name_a:>9s} {name_b:>9s} {'Δ':>8s} {'± SE':>7s} {'B>':>4s} {'A>':>4s}"]
    for k, r in table.items():
        lines.append(f"{str(k)[:28]:28s} {r['n']:5d} {_f(r['PA_A'], 9)} {_f(r['PA_B'], 9)} {_f(r['delta'], 8)} "
                     f"{r['se']:7.4f} {r['wins']:4d} {r['losses']:4d}" if r["n"] else f"{str(k)[:28]:28s} {0:5d}")
    return "\n".join(lines)


def fmt_run(rob, stab, ex, kinds_meta):
    out = ["# Độ bền (câu biến thể so với câu gốc; PA = đúng +1 / sai −1 / bỏ 0)", ""]
    out.append(fmt_pairs(rob["kind"], "gốc", "biến thể", "hiện tượng"))
    out.append("")
    out.append(fmt_pairs(rob["tier"], "gốc", "biến thể", "tầng"))
    out.append("")
    out.append(fmt_pairs(rob["industry"], "gốc", "biến thể", "ngành"))
    out.append("")
    out.append(fmt_pairs({"tất cả": rob["all"]}, "gốc", "biến thể", ""))
    if rob["missing"]:
        out.append(f"(thiếu log: {rob['missing']} câu, tính là bỏ)")
    out += ["", "# Tầng × ngành (Δ biến thể − gốc)"]
    tiers = sorted({k.split("|")[0] for k in rob["tier_industry"]})
    inds = sorted({k.split("|")[1] for k in rob["tier_industry"]})
    out.append(f"{'tầng':6s} " + " ".join(f"{i[:12]:>12s}" for i in inds))
    for t in tiers:
        out.append(f"{t:6s} " + " ".join(_f(rob["tier_industry"].get(f'{t}|{i}', {'delta': float('nan')})['delta'], 12) for i in inds))
    if stab:
        out += ["", "# Độ ổn định (câu gốc + K cách nói ra cùng đáp án; không cần nhãn)",
                f"nhóm {stab['n_groups']}: ổn định {stab['stable']:.3f} · ổn định và đúng hết {stab['stable_and_correct']:.3f}"]
        out.append("ngành: " + " · ".join(f"{i} {v['stable']:.3f} ({v['n']})" for i, v in stab["industry"].items()))
        out.append("trùng đáp án câu gốc theo hiện tượng (cách nói mang hiện tượng đó): "
                   + " · ".join(f"{k} {v['agree']:.2f} ({v['n']})" for k, v in stab["kind"].items()))
        if stab.get("s0_vs_orig"):
            s = stab["s0_vs_orig"]
            out.append(f"nhiễu lượt chạy (câu gốc chạy lại trong job này so với --orig): n={s['n']} Δ {_f(s['delta'])} "
                       f"± {s['se']:.4f}, khác {s['wins'] + s['losses']} câu")
    if ex:
        out += ["", "# Ví dụ (gốc đúng, biến thể sai trước)"]
        for k, rows in ex.items():
            out.append(f"\n## {k} ({kinds_meta.get(k, '')})")
            for r in rows:
                out.append(f"- [{r['industry']}] gốc {r['pa_orig']:+d} → biến thể {r['pa_var']:+d}\n    {r['original']}\n"
                           f"    -> {r['variant']}\n    trả lời: {json.dumps(r['answer'], ensure_ascii=False)[:160]} | "
                           f"đáp án: {json.dumps(r['ref'], ensure_ascii=False)[:120]}")
    return "\n".join(out)


def ab_tables(qs, refs, run_a, run_b):
    rows = [(q, pa(run_a, q["id"], refs), pa(run_b, q["id"], refs)) for q in qs]
    out = {"all": paired([(x, y) for _, x, y in rows])}
    for field in ("kind", "tier", "industry"):
        groups = defaultdict(list)
        for q, x, y in rows:
            groups[q.get(field, "?")].append((x, y))
        out[field] = {k: paired(v) for k, v in sorted(groups.items(), key=lambda kv: str(kv[0]))}
    out["changed"] = [(q["id"], x, y) for q, x, y in rows if x != y]
    out["time_A"] = ab.compare(run_a, run_b, refs, {q["id"] for q in qs})["time_A"] if rows else float("nan")
    out["time_B"] = ab.compare(run_a, run_b, refs, {q["id"] for q in qs})["time_B"] if rows else float("nan")
    return out


def fmt_ab(t, st_a, st_b, name_a, name_b, gate_ind=-0.01):
    out = [f"A = {name_a}\nB = {name_b}", "", fmt_pairs(t["kind"], "A", "B", "hiện tượng"), "",
           fmt_pairs(t["tier"], "A", "B", "tầng"), "", fmt_pairs(t["industry"], "A", "B", "ngành"), "",
           fmt_pairs({"tất cả": t["all"]}, "A", "B", "")]
    worst = min(((r["delta"], k) for k, r in t["industry"].items() if r["n"]), default=(float("nan"), "?"))
    out.append(f"time/q A {t['time_A']:.1f}s B {t['time_B']:.1f}s")
    if st_a and st_b:
        out.append(f"ổn định A {st_a['stable']:.3f} B {st_b['stable']:.3f} (ổn định và đúng hết A {st_a['stable_and_correct']:.3f} "
                   f"B {st_b['stable_and_correct']:.3f})")
    out.append(f"ngành kém nhất: {worst[1]} {_f(worst[0])} ({'OK' if worst[0] >= gate_ind else 'TỤT > 0.01'})")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["run", "ab"])
    ap.add_argument("tv_dir", help="work/tiengviet (suite/ and stab/ inside)")
    ap.add_argument("run")
    ap.add_argument("run_b", nargs="?")
    ap.add_argument("--orig", default="", help="run of the original questions (holdout), same student and flags")
    ap.add_argument("--examples", type=int, default=10)
    ap.add_argument("--json", default="")
    args = ap.parse_args(argv)
    suite, refs_s = load_split(os.path.join(args.tv_dir, "suite"))
    stab_q, refs_t = load_split(os.path.join(args.tv_dir, "stab")) if os.path.exists(os.path.join(args.tv_dir, "stab")) else ([], {})
    run = ab.load_run(args.run)
    kinds_meta = {}
    try:
        import scripts.tv_suite as tv
        kinds_meta = {k[0]: f"tầng {k[1]} · {k[2]}" for k in tv.KINDS}
    except Exception:  # noqa: BLE001
        pass
    if args.mode == "run":
        orig = ab.load_run(args.orig) if args.orig else {}
        rob = robustness(suite, refs_s, run, orig)
        st = stability(stab_q, refs_t, run, orig) if stab_q else None
        ex = examples(suite, refs_s, run, orig, args.examples) if args.examples else {}
        print(fmt_run(rob, st, ex, kinds_meta))
        res = {"robustness": rob, "stability": st, "examples": ex}
    else:
        run_b = ab.load_run(args.run_b)
        t = ab_tables(suite, refs_s, run, run_b)
        st_a = stability(stab_q, refs_t, run) if stab_q else None
        st_b = stability(stab_q, refs_t, run_b) if stab_q else None
        print(fmt_ab(t, st_a, st_b, args.run, args.run_b))
        res = {"ab": t, "stability_A": st_a, "stability_B": st_b}
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
