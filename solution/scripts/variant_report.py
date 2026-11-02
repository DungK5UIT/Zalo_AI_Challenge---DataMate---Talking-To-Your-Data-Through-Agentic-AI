"""--vilex on the re-worded questions (scripts/variant_split.py), kind by kind, with ab.py's measures.

    python scripts/variant_report.py ../work/vi_lex/split_variants ../runs/vx_var_base ../runs/vx_var_on \
        --orig ../runs/s14o_ho [--json out.json]

Three comparisons per kind (and over all): flag on vs off on the variants (the gate), and the original question
(--orig, a run on the train split) vs each variant run: how much the student loses when the question is re-worded
("fragility") and how much of it the flag gives back.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scripts.ab as ab  # noqa: E402

GATE_KIND = -0.01


def as_variants(orig_run, questions):
    """The original question's result under each variant's id."""
    return {q["id"]: orig_run[q["original_id"]] for q in questions if q["original_id"] in orig_run}


def report(split, base, on, orig=None):
    qs = ab.read_jsonl(os.path.join(split, "questions.jsonl"))
    refs = {r["id"]: r for r in ab.read_jsonl(os.path.join(split, "answers.jsonl"))}
    run_b, run_o = ab.load_run(base), ab.load_run(on)
    run_g = as_variants(ab.load_run(orig), qs) if orig else None
    kinds = list(dict.fromkeys(q["kind"] for q in qs))
    rows = {}
    for k in kinds + ["all"]:
        ids = {q["id"] for q in qs if k == "all" or q["kind"] == k}
        r = {"on_vs_off": ab.compare(run_b, run_o, refs, ids)}
        if run_g is not None:
            r["orig_vs_off"] = ab.compare(run_g, run_b, refs, ids)
            r["orig_vs_on"] = ab.compare(run_g, run_o, refs, ids)
        rows[k] = r
    return rows


def fmt(rows):
    has_orig = "orig_vs_off" in rows["all"]
    head = f"{'kind':11s} {'n':>4s} {'PA off':>7s} {'PA on':>7s} {'Δ on−off':>9s} {'± SE':>6s} {'σ_shop':>6s} {'on>':>4s} {'off>':>4s}"
    if has_orig:
        head += f" {'PA orig':>8s} {'off−orig':>9s} {'on−orig':>8s}"
    out = [head]
    for k, r in rows.items():
        a = r["on_vs_off"]
        line = (f"{k:11s} {a['n']:4d} {a['PA_A']:+7.4f} {a['PA_B']:+7.4f} {a['delta']:+9.4f} {a['se']:6.4f} "
                f"{a['sigma_shop']:6.4f} {a['wins']:4d} {a['losses']:4d}")
        if has_orig:
            g, h = r["orig_vs_off"], r["orig_vs_on"]
            line += f" {g['PA_A']:+8.4f} {g['delta']:+9.4f} {h['delta']:+8.4f}"
        out.append(line)
    a = rows["all"]["on_vs_off"]
    worst = min((r["on_vs_off"]["delta"], k) for k, r in rows.items() if k != "all")
    ok = a["delta"] >= ab.GATE_DELTA and worst[0] >= GATE_KIND
    out.append(f"variant gate: Δ all {a['delta']:+.4f} (>= +{ab.GATE_DELTA}) and worst kind {worst[1]} {worst[0]:+.4f} "
               f"(>= {GATE_KIND}) -> {'PASS' if ok else 'FAIL'} | time/q off {a['time_A']:.1f}s on {a['time_B']:.1f}s"
               f" | unanswerable precision off {a['unans_precision_A']:.2f} on {a['unans_precision_B']:.2f}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("split")
    ap.add_argument("base")
    ap.add_argument("on")
    ap.add_argument("--orig")
    ap.add_argument("--json")
    args = ap.parse_args(argv)
    rows = report(args.split, args.base, args.on, args.orig)
    print(fmt(rows))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
