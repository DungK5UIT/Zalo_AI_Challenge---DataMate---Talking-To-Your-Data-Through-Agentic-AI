"""Paired comparison of two sampled runs over every question of the manifest, at each vote threshold.

    python scripts/compare_runs.py ../train/train/answers.jsonl ../runs/e5_Qwen3-14B ../runs/e6_Qwen3-14B
    python scripts/compare_runs.py ../train/train/answers.jsonl A B --ids ../work/hardset_v1_ids.json

Per question the score is +1 / 0 / −1 (correct / abstain / wrong); a question a run has no log for is an abstain
(a run that answers fewer questions is not flattered). Δ = mean(B − A) with its paired standard error;
|Δ| < 2·SE is noise. "B wins" / "A wins" count questions where one run scored higher. --ids restricts the
manifest (file formats as predict.py --ids); --both scores only the questions both runs reached, as before.
"""
import argparse
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from predict import read_ids  # noqa: E402
from rebuild_submission import decide  # noqa: E402
from datamate.score import is_correct  # noqa: E402


def scores(run_dir, refs, k):
    out = {}
    for p in glob.glob(os.path.join(run_dir, "logs", "*.json")):
        with open(p, encoding="utf-8") as f:
            lg = json.load(f)
        rec = decide(lg, k)
        out[lg["id"]] = 0 if rec is None else (1 if is_correct(rec, refs[lg["id"]]) else -1)
    return out


def main(answers, run_a, run_b, ids_spec="", both=False):
    with open(answers, encoding="utf-8") as f:
        refs = {r["id"]: r for r in map(json.loads, filter(str.strip, f))}
    print(f"A = {run_a}\nB = {run_b}")
    print("min_votes    n   PA(A)   PA(B)       Δ      SE  B wins  A wins")
    for k in (1, 2, 3):
        a, b = scores(run_a, refs, k), scores(run_b, refs, k)
        ids = sorted(set(a) & set(b) if both else (read_ids(ids_spec) & set(refs) if ids_spec else set(refs)))
        a, b = {i: a.get(i, 0) for i in ids}, {i: b.get(i, 0) for i in ids}
        d = [b[i] - a[i] for i in ids]
        n = len(d)
        if not n:
            print(f"{k:9d}    0  (no question in common)")
            continue
        mean = sum(d) / n
        se = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
        print(f"{k:9d} {n:4d} {sum(a[i] for i in ids) / n:+.3f}  {sum(b[i] for i in ids) / n:+.3f}  "
              f"{mean:+.3f}  {se:.3f}  {sum(x > 0 for x in d):6d}  {sum(x < 0 for x in d):6d}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("answers")
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--ids", default="", help="score only these ids (file as predict.py --ids)")
    ap.add_argument("--both", action="store_true", help="only questions both runs have a log for")
    args = ap.parse_args()
    main(args.answers, args.run_a, args.run_b, args.ids, args.both)
