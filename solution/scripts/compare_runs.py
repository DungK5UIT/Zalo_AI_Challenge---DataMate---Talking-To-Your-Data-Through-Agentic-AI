"""Paired comparison of two sampled runs on the questions both answered, at each vote threshold.

    python scripts/compare_runs.py ../train/train/answers.jsonl ../runs/e5_Qwen3-14B ../runs/e6_Qwen3-14B

Per question the score is +1 / 0 / −1 (correct / abstain / wrong). Δ = mean(B − A) with its paired standard
error; |Δ| < 2·SE is noise. "B wins" / "A wins" count questions where one run scored higher.
"""
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rebuild_submission import decide  # noqa: E402
from datamate.score import is_correct  # noqa: E402


def scores(run_dir, refs, k):
    out = {}
    for p in glob.glob(os.path.join(run_dir, "logs", "*.json")):
        lg = json.load(open(p, encoding="utf-8"))
        rec = decide(lg, k)
        out[lg["id"]] = 0 if rec is None else (1 if is_correct(rec, refs[lg["id"]]) else -1)
    return out


def main(answers, run_a, run_b):
    refs = {r["id"]: r for r in map(json.loads, open(answers, encoding="utf-8")) if r}
    print(f"A = {run_a}\nB = {run_b}")
    print("min_votes    n   PA(A)   PA(B)       Δ      SE  B wins  A wins")
    for k in (1, 2, 3):
        a, b = scores(run_a, refs, k), scores(run_b, refs, k)
        ids = sorted(set(a) & set(b))
        d = [b[i] - a[i] for i in ids]
        n = len(d)
        mean = sum(d) / n
        se = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
        print(f"{k:9d} {n:4d} {sum(a[i] for i in ids) / n:+.3f}  {sum(b[i] for i in ids) / n:+.3f}  "
              f"{mean:+.3f}  {se:.3f}  {sum(x > 0 for x in d):6d}  {sum(x < 0 for x in d):6d}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
