"""How much datamate/normalize.py (N1) changes the questions of a split, with examples to read by hand.

    python scripts/normalize_report.py ../train/train ../public_test/public_test [--examples 40] [--seed 0]

Per split: questions with a change / with an ambiguous word, the most frequent rewrites and marks, then random
examples (question -> spelled out). The vocabulary is what predict.py would build: the split's rulebook + the
shop's README + the built-in common words. No labels are read.
"""
import argparse
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datamate import normalize as N  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def run(split):
    with open(os.path.join(split, "rulebook.md"), encoding="utf-8") as f:
        rulebook = f.read()
    with open(os.path.join(split, "questions.jsonl"), encoding="utf-8") as f:
        qs = [json.loads(x) for x in f if x.strip()]
    vocabs, out = {}, []
    for q in qs:
        b = q["business_id"]
        if b not in vocabs:
            with open(os.path.join(split, "data", b, "README.md"), encoding="utf-8") as f:
                vocabs[b] = N.vocabulary(rulebook, f.read())
        out.append((q, N.normalize(q["question"], vocabs[b])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("splits", nargs="+")
    ap.add_argument("--examples", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    for split in args.splits:
        res = run(split)
        n = len(res)
        ch = [(q, r) for q, r in res if r["changes"]]
        am = [(q, r) for q, r in res if r["ambiguous"]]
        print(f"\n## {split}: {n} questions · changed {len(ch)} ({len(ch) / n:.1%}) · ambiguous {len(am)} "
              f"({len(am) / n:.1%})")
        print("rewrites: " + ", ".join(f"{a}->{b} {k}" for (a, b), k in
                                       Counter((a.lower(), b) for _, r in ch for a, b in r["changes"]).most_common(40)))
        print("marks:    " + ", ".join(f"{a} ({b}) {k}" for (a, b), k in
                                       Counter((a.lower(), b) for _, r in am for a, b in r["ambiguous"]).most_common(20)))
        for q, r in random.Random(args.seed).sample(ch, min(args.examples, len(ch))):
            print(f"  {q['question']}\n    -> {r['text']}" + (f"   [?: {r['ambiguous']}]" if r["ambiguous"] else ""))


if __name__ == "__main__":
    main()
