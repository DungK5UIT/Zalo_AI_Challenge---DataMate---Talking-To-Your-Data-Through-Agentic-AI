"""A/B of two runs on labelled questions: the acceptance gate of the V3 plan (work/PROMPT_KE_HOACH_V3.md).

    python scripts/ab.py ../runs/s14m_ho ../runs/s14o_ho [--answers ../train/train/answers.jsonl]
        [--ids ../work/hardset_v1_ids.json] [--control ../work/hardset_v1_ids.json:control_ids] [--json out.json]

For the questions both runs answered (a missing log counts as abstain when --ids names it): PA of each run, the
paired delta with its standard error, a bootstrap sigma that resamples SHOPS (questions of one shop share the
data, so they are not independent), wins / losses, control questions that went right -> wrong, precision of the
"unanswerable" verdicts, abstain rate, share of samples whose code ran, and time per question. The gate line at
the end applies the common gate: delta >= +0.01 on the main set, no control question lost, unanswerable precision
not lower, time <= 1.5x.
"""
import argparse
import json
import math
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.score import is_correct  # noqa: E402

GATE_DELTA = 0.01
GATE_TIME = 1.5


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def read_ids(spec):
    """'file.json' (list or dict of lists: every list) / 'file.json:key' (one list) -> set of ids; '' -> None."""
    if not spec:
        return None
    path, _, key = spec.partition(".json:")
    path = path + ".json" if key else spec
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if key:
        return set(d[key])
    if isinstance(d, dict):
        return {i for v in d.values() if isinstance(v, list) for i in v}
    return set(d)


def load_run(run_dir):
    """{id: {score fields}} from the run's logs (final answers, samples, time)."""
    out = {}
    logs = os.path.join(run_dir, "logs")
    for f in sorted(os.listdir(logs)):
        if not f.startswith("q_") or not f.endswith(".json"):
            continue
        with open(os.path.join(logs, f), encoding="utf-8") as fh:
            lg = json.load(fh)
        att = [a for a in lg.get("attempts") or [] if "verify" not in a]
        out[lg["id"]] = {"final": lg.get("final") or {"type": "abstain"}, "biz": lg.get("business_id", "?"),
                         "elapsed": float(lg.get("elapsed_s") or 0), "n_samples": len(att),
                         "n_ran": sum(1 for a in att if a.get("code") and not a.get("error"))}
    return out


def pa(rec, ref):
    t = rec.get("type")
    if t in (None, "abstain"):
        return 0
    return 1 if is_correct(rec, ref) else -1


def bootstrap_sigma(d_by_shop, n_boot=2000, seed=0):
    """Sigma of the mean paired delta when whole shops are resampled (questions of a shop are correlated)."""
    shops = list(d_by_shop)
    if len(shops) < 2:
        return float("nan")
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        pick = [d_by_shop[rng.choice(shops)] for _ in shops]
        tot = sum(sum(x) for x in pick)
        n = sum(len(x) for x in pick)
        means.append(tot / n if n else 0.0)
    m = sum(means) / len(means)
    return math.sqrt(sum((x - m) ** 2 for x in means) / (len(means) - 1))


def compare(run_a, run_b, refs, ids=None, control=None):
    ids = sorted(ids if ids is not None else (set(run_a) & set(run_b))) if ids is not None else sorted(set(run_a) & set(run_b))
    ids = [i for i in ids if i in refs]
    miss = {"type": "abstain"}
    rows = []
    for i in ids:
        a = run_a.get(i) or {"final": miss, "biz": "?", "elapsed": 0, "n_samples": 0, "n_ran": 0}
        b = run_b.get(i) or {"final": miss, "biz": "?", "elapsed": 0, "n_samples": 0, "n_ran": 0}
        rows.append((i, a, b, pa(a["final"], refs[i]), pa(b["final"], refs[i])))
    n = len(rows)
    if not n:
        return {"n": 0}
    sa, sb = [r[3] for r in rows], [r[4] for r in rows]
    d = [y - x for x, y in zip(sa, sb)]
    mean = sum(d) / n
    se = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
    by_shop = defaultdict(list)
    for (i, a, b, x, y) in rows:
        by_shop[a["biz"] if a["biz"] != "?" else b["biz"]].append(y - x)
    sigma = bootstrap_sigma(by_shop)

    def unans_precision(side):
        verdicts = [r for r in rows if r[side]["final"].get("type") == "unanswerable"]
        if not verdicts:
            return float("nan"), 0
        return sum(refs[r[0]]["type"] == "unanswerable" for r in verdicts) / len(verdicts), len(verdicts)

    def ran_share(side):
        tot = sum(r[side]["n_samples"] for r in rows)
        return (sum(r[side]["n_ran"] for r in rows) / tot) if tot else float("nan")

    def t_mean(side):
        xs = [r[side]["elapsed"] for r in rows if r[side]["elapsed"] > 0]
        return (sum(xs) / len(xs)) if xs else float("nan")

    ctrl_lost = [r[0] for r in rows if control and r[0] in control and r[3] > 0 and r[4] < 0]
    ctrl_n = sum(1 for r in rows if control and r[0] in control)
    pu_a, nu_a = unans_precision(1)
    pu_b, nu_b = unans_precision(2)
    out = {"n": n, "PA_A": sum(sa) / n, "PA_B": sum(sb) / n, "delta": mean, "se": se, "sigma_shop": sigma,
           "wins": sum(x > 0 for x in d), "losses": sum(x < 0 for x in d),
           "abstain_A": sum(x == 0 for x in sa) / n, "abstain_B": sum(x == 0 for x in sb) / n,
           "wrong_A": sum(x < 0 for x in sa), "wrong_B": sum(x < 0 for x in sb),
           "unans_precision_A": pu_a, "unans_n_A": nu_a, "unans_precision_B": pu_b, "unans_n_B": nu_b,
           "ran_A": ran_share(1), "ran_B": ran_share(2), "time_A": t_mean(1), "time_B": t_mean(2),
           "control_n": ctrl_n, "control_lost": ctrl_lost,
           "changed": [(r[0], r[3], r[4]) for r in rows if r[3] != r[4]]}
    t_ok = not (out["time_A"] > 0 and out["time_B"] > 0) or out["time_B"] <= GATE_TIME * out["time_A"]
    pu_ok = math.isnan(pu_a) or math.isnan(pu_b) or pu_b >= pu_a
    out["gate"] = {"delta_ok": mean >= GATE_DELTA, "control_ok": not ctrl_lost, "unans_ok": pu_ok, "time_ok": t_ok}
    out["gate"]["pass"] = all(out["gate"].values())
    return out


def fmt(r, name_a, name_b):
    if not r.get("n"):
        return "no common labelled question"
    g = r["gate"]
    lines = [f"A = {name_a}", f"B = {name_b}",
             f"n={r['n']}  PA(A) {r['PA_A']:+.4f}  PA(B) {r['PA_B']:+.4f}  delta {r['delta']:+.4f} ± {r['se']:.4f} (paired SE)"
             f"  σ_shop {r['sigma_shop']:.4f} (bootstrap over shops)  B> {r['wins']}  A> {r['losses']}",
             f"abstain A {r['abstain_A']:.3f} B {r['abstain_B']:.3f} | wrong A {r['wrong_A']} B {r['wrong_B']} | "
             f"unanswerable precision A {r['unans_precision_A']:.2f} ({r['unans_n_A']}) B {r['unans_precision_B']:.2f} ({r['unans_n_B']})",
             f"code ran A {r['ran_A']:.3f} B {r['ran_B']:.3f} | time/question A {r['time_A']:.1f}s B {r['time_B']:.1f}s",
             f"control n={r['control_n']} right->wrong: {len(r['control_lost'])} {r['control_lost'][:10]}",
             "GATE " + ("PASS" if g["pass"] else "FAIL") + f": delta>=+{GATE_DELTA} {g['delta_ok']}, control {g['control_ok']}, "
             f"unanswerable precision {g['unans_ok']}, time<={GATE_TIME}x {g['time_ok']}"]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--answers", default="../train/train/answers.jsonl")
    ap.add_argument("--ids", default="", help="score only these ids (file.json or file.json:key); default: common ids")
    ap.add_argument("--control", default="", help="control ids (file.json:key): none may go right -> wrong")
    ap.add_argument("--json", default="", help="write the full result (incl. changed ids) here")
    args = ap.parse_args(argv)
    refs = {x["id"]: x for x in read_jsonl(args.answers)}
    a, b = load_run(args.run_a), load_run(args.run_b)
    r = compare(a, b, refs, read_ids(args.ids), read_ids(args.control))
    print(fmt(r, args.run_a, args.run_b))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    return 0 if r.get("gate", {}).get("pass") else 1


if __name__ == "__main__":
    sys.exit(main())
