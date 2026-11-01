"""How the planner gate (datamate/plangate.py) would behave on finished runs, from their logs (no GPU).

    python scripts/gate_report.py ../runs/s14m_ho ../runs/s14m_hard [--answers ../train/train/answers.jsonl]
        [--ids ../work/hardset_v1_ids.json] [--out ../work/gate_ids.json]

For every logged question: the gate reasons from samples 0-2, and whether the run's final answer (6 samples) was
wrong or abstained. Reports the trigger rate, the recall of wrong / abstained finals among triggered questions
(what the planner gets a chance to fix), the precision (share of triggered questions that were actually
wrong), and the same per reason. --out writes {run: [triggered ids]} for mix_runs.py.
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import plangate  # noqa: E402
from datamate.score import is_correct  # noqa: E402


def read_ids(spec):
    if not spec:
        return None
    with open(spec, encoding="utf-8") as f:
        d = json.load(f)
    return {i for v in d.values() if isinstance(v, list) for i in v} if isinstance(d, dict) else set(d)


def report(run_dir, refs, ids=None):
    rows = []
    logs = os.path.join(run_dir, "logs")
    for f in sorted(os.listdir(logs)):
        if not f.startswith("q_"):
            continue
        with open(os.path.join(logs, f), encoding="utf-8") as fh:
            lg = json.load(fh)
        q = lg["id"]
        if ids is not None and q not in ids or q not in refs:
            continue
        if lg.get("unrecorded"):
            continue  # decided before any sample: the gate never sees it
        rs = plangate.reasons(plangate.sample_records(lg.get("attempts"), lg.get("question")), lg.get("question"))
        fin = lg.get("final") or {"type": "abstain"}
        bad = fin.get("type") == "abstain" or not is_correct(fin, refs[q])
        rows.append((q, rs, bad, fin.get("type") == "abstain"))
    n = len(rows)
    trig = [r for r in rows if r[1]]
    bad = [r for r in rows if r[2]]
    caught = [r for r in trig if r[2]]
    out = {"n": n, "triggered": len(trig), "trigger_rate": len(trig) / n if n else 0, "bad": len(bad),
           "recall": len(caught) / len(bad) if bad else float("nan"),
           "precision": len(caught) / len(trig) if trig else float("nan"),
           "by_reason": {}, "triggered_ids": [r[0] for r in trig]}
    for reason in ("disagree", "error", "gated", "ambiguous", "raw_tables", "ir"):
        rr = [r for r in rows if reason in r[1]]
        out["by_reason"][reason] = {"n": len(rr), "bad": sum(r[2] for r in rr)}
    out["missed"] = [r[0] for r in bad if not r[1]]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--answers", default="../train/train/answers.jsonl")
    ap.add_argument("--ids", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    with open(args.answers, encoding="utf-8") as f:
        refs = {x["id"]: x for x in map(json.loads, filter(str.strip, f))}
    ids = read_ids(args.ids)
    allout = {}
    for run in args.runs:
        r = report(run, refs, ids)
        allout[run] = r["triggered_ids"]
        print(f"== {run}: n={r['n']} triggered {r['triggered']} ({r['trigger_rate']:.1%}) | wrong-or-abstain finals {r['bad']}"
              f" | recall {r['recall']:.2f} precision {r['precision']:.2f}")
        for k, v in r["by_reason"].items():
            if v["n"]:
                print(f"   {k:10s} n={v['n']:4d} of which bad {v['bad']}")
        print(f"   missed (bad but not triggered): {len(r['missed'])} {r['missed'][:8]}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(allout, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
