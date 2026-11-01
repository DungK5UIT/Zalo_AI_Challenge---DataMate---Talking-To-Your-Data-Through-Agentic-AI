"""Coverage of the program IR (datamate/ir.py) over the samples of some runs, plus examples to read.

Usage: python scripts/ir_report.py ../runs/s14m_ho ../runs/s14m_hard ../runs/s14m_public [--examples 20] [--seed 0]
Prints, per run, how many programs parse and yield an IR (ok), the reasons for the others, then random examples
(question, code, IR) to check by eye.
"""
import argparse
import glob
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datamate import ir  # noqa: E402


def programs(run_dir):
    """(question, code) of every sample and repair of a run's per-question logs."""
    for f in sorted(glob.glob(os.path.join(run_dir, "logs", "q_*.json"))):
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        for a in d.get("attempts", []):
            if a.get("code"):
                yield d["question"], a["code"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--examples", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    examples, total, ok = [], 0, 0
    for run in args.runs:
        n, k, why = 0, 0, Counter()
        for q, code in programs(run):
            r = ir.extract(code)
            n += 1
            k += r["ok"]
            if not r["ok"]:
                why[r["error"].split(" (")[0][:60]] += 1
            examples.append((q, code, r))
        total, ok = total + n, ok + k
        print(f"{os.path.basename(run.rstrip('/')):<16} programs {n:>6}  IR ok {k:>6} ({k / max(n, 1):.1%})  "
              f"failures {dict(why.most_common(5))}")
    print(f"{'all':<16} programs {total:>6}  IR ok {ok:>6} ({ok / max(total, 1):.1%})")
    random.seed(args.seed)
    for q, code, r in random.sample(examples, min(args.examples, len(examples))):
        print(f"\n==== {q}\n{code.strip()}\n--> " +
              json.dumps({k: v for k, v in r.items() if v and k not in ("ok", "helpers")}, ensure_ascii=False,
                         default=str))


if __name__ == "__main__":
    main()
