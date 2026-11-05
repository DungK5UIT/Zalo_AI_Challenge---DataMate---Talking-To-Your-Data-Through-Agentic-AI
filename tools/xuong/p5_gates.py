"""P5: s14x (B) against s14o (A) with the gates of work/PROMPT_XUONG_v3.md, on runs that used the same predict.py flags.

    python -m tools.xuong.p5_gates --a-tag s14o_base --b-tag s14x_full [--runs runs] [--out tools/xuong/reports/p5.json]

Sets (run dir = <runs>/<tag>_<set>):
  ho     10 real holdout shops (train labels)        delta >= -0.003, no industry delta < -0.01
  hard   hard 226 + control 200 (train labels)       delta >= -0.003, no industry delta < -0.01, control right->wrong = 0
  tv     Vietnamese robustness suite (holdout shops) delta >= +0.01
  sealed sealed_syn (oracle answers, unseen)        delta >= +0.02
Every set: unanswerable precision not lower, time per question <= 1.3x. |delta| < 2*sigma_shop -> "chưa kết luận".
Breakdowns: industry (work/shop_groups.json, tools only), TV kind, sealed family / book kind / surface (corpus metadata).
Scoring reuses solution/scripts/ab.py (load_run, compare): no second scorer.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solution/scripts"))
sys.path.insert(0, str(ROOT / "solution"))
import ab  # noqa: E402

TIME_X = 1.3
SETS = {
    "ho": {"answers": "train/train/answers.jsonl", "ids": None, "min_delta": -0.003, "industry": True},
    "hard": {"answers": "train/train/answers.jsonl", "ids": "work/hardset_v1_ids.json", "control": "work/hardset_v1_ids.json:control_ids",
             "min_delta": -0.003, "industry": True},
    "tv": {"answers": "work/tiengviet/suite/answers.jsonl", "questions": "work/tiengviet/suite/questions.jsonl", "ids": None,
           "min_delta": 0.01, "by": ("kind", "industry")},
    "sealed": {"answers": "work/xuong/corpus/splits/sealed_syn/answers.jsonl", "ids": None, "min_delta": 0.02,
               "meta": "work/xuong/corpus/samples.jsonl", "by": ("family", "projection_kind", "occupation", "surface")},
}


def read_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def load_run(run_dir):
    """ab.load_run for any log file name: ab.py only reads q_*.json, the synthetic ids are <shop>__<kind>_<n>."""
    out = {}
    for f in sorted(Path(run_dir, "logs").glob("*.json")):
        if f.name.startswith("_"):
            continue
        lg = json.loads(f.read_text(encoding="utf-8"))
        if "id" not in lg:
            continue
        att = [a for a in lg.get("attempts") or [] if "verify" not in a]
        out[lg["id"]] = {"final": lg.get("final") or {"type": "abstain"}, "biz": lg.get("business_id", "?"),
                         "elapsed": float(lg.get("elapsed_s") or 0), "n_samples": len(att),
                         "n_ran": sum(1 for a in att if a.get("code") and not a.get("error"))}
    return out


def pa(rec, ref):
    return ab.pa(rec["final"], ref) if rec else 0


def group_delta(a, b, refs, ids, key_of):
    g = defaultdict(list)
    for i in ids:
        if i in refs:
            g[key_of(i)].append(pa(b.get(i), refs[i]) - pa(a.get(i), refs[i]))
    return {k: {"n": len(v), "delta": sum(v) / len(v)} for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}


def meta_sealed(path):
    out = {}
    for s in read_jsonl(path):
        if s.get("split") in ("sealed_syn", "dev_unseen_occupation", "dev_unseen_composition"):
            out[s["sample_id"]] = {"family": s["family"].split("/")[0], "projection_kind": s["projection_kind"],
                                   "occupation": s["occupation"], "surface": s["surface_family"]}
    return out


def evaluate(name, cfg, run_a, run_b):
    refs = {x["id"]: x for x in read_jsonl(ROOT / cfg["answers"])}
    a, b = load_run(run_a), load_run(run_b)
    ids = ab.read_ids(str(ROOT / cfg["ids"])) if cfg.get("ids") else None
    control = ab.read_ids(str(ROOT / cfg["control"])) if cfg.get("control") else None
    r = ab.compare(a, b, refs, ids, control)
    if not r.get("n"):
        return {"set": name, "n": 0, "verdict": "không có câu chung"}
    used = [i for i in (sorted(ids) if ids is not None else sorted(set(a) & set(b))) if i in refs]
    shop = {i: (a.get(i) or b.get(i) or {}).get("biz", "?") for i in used}
    groups = {}
    if cfg.get("industry") or "industry" in cfg.get("by", ()):
        ind = {k: v["type"] for k, v in json.loads((ROOT / "work/shop_groups.json").read_text(encoding="utf-8"))["train"].items()}
        groups["industry"] = group_delta(a, b, refs, used, lambda i: ind.get(shop[i], "?"))
    if cfg.get("questions"):
        qs = {q["id"]: q for q in read_jsonl(ROOT / cfg["questions"])}
        for f in cfg["by"]:
            if f != "industry":
                groups[f] = group_delta(a, b, refs, used, lambda i, f=f: (qs.get(i) or {}).get(f, "?"))
    if cfg.get("meta"):
        meta = meta_sealed(ROOT / cfg["meta"])
        for f in cfg["by"]:
            groups[f] = group_delta(a, b, refs, used, lambda i, f=f: (meta.get(i) or {}).get(f, "?"))
    gate = {"delta": r["delta"] >= cfg["min_delta"],
            "unanswerable_precision": math.isnan(r["unans_precision_A"]) or math.isnan(r["unans_precision_B"])
            or r["unans_precision_B"] >= r["unans_precision_A"],
            "time": not (r["time_A"] > 0 and r["time_B"] > 0) or r["time_B"] <= TIME_X * r["time_A"]}
    if cfg.get("industry"):
        gate["industry"] = all(v["delta"] >= -0.01 for v in groups["industry"].values())
    if control is not None:
        gate["control"] = not r["control_lost"]
    sig = r["sigma_shop"]
    conclusive = not (isinstance(sig, float) and not math.isnan(sig) and abs(r["delta"]) < 2 * sig)
    return {"set": name, "run_a": str(run_a), "run_b": str(run_b), **{k: v for k, v in r.items() if k not in ("gate", "changed")},
            "changed": r["changed"], "groups": groups, "gate": gate, "pass": all(gate.values()),
            "verdict": ("ĐẠT" if all(gate.values()) else "KHÔNG ĐẠT") + ("" if conclusive else " (chưa kết luận: |Δ| < 2σ_shop)")}


def show(res):
    if not res.get("n"):
        return f"[{res['set']}] {res['verdict']}"
    lines = [f"[{res['set']}] n={res['n']}  PA A {res['PA_A']:+.4f}  B {res['PA_B']:+.4f}  Δ {res['delta']:+.4f} ± {res['se']:.4f} (SE)"
             f"  σ_shop {res['sigma_shop']:.4f}  B> {res['wins']} A> {res['losses']}",
             f"    abstain {res['abstain_A']:.3f}→{res['abstain_B']:.3f}  unans prec {res['unans_precision_A']:.2f}({res['unans_n_A']})"
             f"→{res['unans_precision_B']:.2f}({res['unans_n_B']})  time {res['time_A']:.1f}s→{res['time_B']:.1f}s"
             + (f"  control lost {len(res['control_lost'])}" if res.get("control_n") else ""),
             f"    gate {res['gate']} -> {res['verdict']}"]
    for g, rows in res["groups"].items():
        lines.append(f"    {g}: " + " · ".join(f"{k} {v['delta']:+.3f} ({v['n']})" for k, v in rows.items()))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a-tag", required=True)
    ap.add_argument("--b-tag", required=True)
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--sets", default="ho hard tv sealed")
    ap.add_argument("--out", default="")
    ap.add_argument("--min-delta", nargs="*", default=[], metavar="SET=X",
                    help="override a set's delta gate, e.g. tv=-0.003 sealed=0 (code-only changes: v44)")
    ap.add_argument("--corpus", default="work/xuong/corpus",
                    help="corpus whose sealed_syn / dev sets are gated (Xưởng v2: work/xuong/corpus_v2)")
    args = ap.parse_args()
    if args.corpus != "work/xuong/corpus":
        SETS["sealed"] = {**SETS["sealed"], "answers": f"{args.corpus}/splits/sealed_syn/answers.jsonl",
                          "meta": f"{args.corpus}/samples.jsonl"}
        for name, split in (("devocc", "dev_unseen_occupation"), ("devcomp", "dev_unseen_composition")):
            SETS[name] = {**SETS["sealed"], "answers": f"{args.corpus}/splits/{split}/answers.jsonl", "min_delta": -0.003}
    for kv in args.min_delta:
        k, v = kv.split("=")
        SETS[k] = {**SETS[k], "min_delta": float(v)}
    runs = (ROOT / args.runs) if not Path(args.runs).is_absolute() else Path(args.runs)
    out = []
    for s in args.sets.split():
        ra, rb = runs / f"{args.a_tag}_{s}", runs / f"{args.b_tag}_{s}"
        if not (ra / "logs").exists() or not (rb / "logs").exists():
            out.append({"set": s, "n": 0, "verdict": f"thiếu run ({ra.name if not (ra / 'logs').exists() else rb.name})"})
        else:
            out.append(evaluate(s, SETS[s], ra, rb))
        print(show(out[-1]))
    ok = all(r.get("pass") for r in out)
    print("P5 GATES:" if not args.min_delta else f"GATES ({' '.join(args.min_delta)}):", "ĐẠT" if ok else "KHÔNG ĐẠT")
    if args.out:
        Path(args.out).write_text(json.dumps({"sets": out, "pass": ok}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
