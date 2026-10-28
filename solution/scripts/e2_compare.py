"""Experiment E2 report: vote vs vote+selector on the same candidates, scored with datamate.score.

    python scripts/e2_compare.py ../train/train/answers.jsonl ../runs/e2sel_dev_r1 [--rerun ../runs/e2sel_dev_r2]

Prints PA with correct / abstain / wrong counts, the per-question transitions, the paired difference with a
shop-level bootstrap interval (questions of one shop are correlated), per-shop results and, with --rerun, how
many selector decisions the second run reproduced.
"""
import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402
from datamate.score import score  # noqa: E402

_NAME = {1: "correct", 0: "abstain", -1: "wrong"}


def _rows(d):
    with open(os.path.join(d, "selection.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _key(rec):
    return "abstain" if rec is None else vote_key(rec)


def shop_bootstrap(diffs_by_shop, n=10000, seed=0):
    """95% interval of the mean per-question difference, resampling whole shops."""
    rng, shops = random.Random(seed), sorted(diffs_by_shop)
    means = []
    for _ in range(n):
        pick = [rng.choice(shops) for _ in shops]
        vals = [x for s in pick for x in diffs_by_shop[s]]
        means.append(sum(vals) / len(vals))
    means.sort()
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("answers")
    ap.add_argument("run")
    ap.add_argument("--rerun")
    args = ap.parse_args()
    with open(args.answers, encoding="utf-8") as f:
        refs = {r["id"]: r for r in map(json.loads, filter(str.strip, f))}
    rows = [r for r in _rows(args.run) if r["id"] in refs]
    n = len(rows)
    tot = {"vote": Counter(), "e2": Counter()}
    trans, diffs, by_shop = Counter(), defaultdict(list), defaultdict(lambda: [0, 0, 0])
    for r in rows:
        s = {k: score(r[k], refs[r["id"]]) for k in ("vote", "e2")}
        for k in s:
            tot[k][_NAME[s[k]]] += 1
        if r.get("routed"):
            trans[(_NAME[s["vote"]], _NAME[s["e2"]])] += 1
        diffs[r["business_id"]].append(s["e2"] - s["vote"])
        b = by_shop[r["business_id"]]
        b[0] += 1
        b[1] += s["vote"]
        b[2] += s["e2"]
    routed = [r for r in rows if r.get("routed")]
    print(f"{n} questions, {len(routed)} routed ({Counter(r['routed'] for r in routed)}), "
          f"{sum(1 for r in routed if r.get('fallback'))} fallbacks, "
          f"choices {Counter(str(r.get('choice')) for r in routed)}")
    for k in ("vote", "e2"):
        c = tot[k]
        print(f"  {k:<5} PA {(c['correct'] - c['wrong']) / n:+.4f}   correct {c['correct']}  abstain {c['abstain']}"
              f"  wrong {c['wrong']}")
    print("  routed transitions (vote -> e2):", dict(sorted(trans.items())))
    flat = [x for v in diffs.values() for x in v]
    mean = sum(flat) / n
    sd = (sum((x - mean) ** 2 for x in flat) / (n - 1)) ** 0.5
    lo, hi = shop_bootstrap(diffs)
    print(f"  paired Δ PA {mean:+.4f} ± {sd / n ** 0.5:.4f} (question se)   shop bootstrap 95% [{lo:+.4f}, {hi:+.4f}]"
          f"   better {sum(x > 0 for x in flat)} / worse {sum(x < 0 for x in flat)}")
    print("  per shop (n, vote, e2) where they differ:",
          {b: v for b, v in sorted(by_shop.items()) if v[1] != v[2]})
    secs = [r["elapsed_s"] for r in routed]
    if secs:
        print(f"  selector time: {sum(secs):.0f}s summed over routed questions, median {sorted(secs)[len(secs) // 2]}s")
    if args.rerun:
        again = {r["id"]: r for r in _rows(args.rerun)}
        same = sum(1 for r in routed if r["id"] in again and _key(r["e2"]) == _key(again[r["id"]]["e2"]))
        print(f"  rerun: {same}/{len(routed)} routed decisions identical")


if __name__ == "__main__":
    main()
