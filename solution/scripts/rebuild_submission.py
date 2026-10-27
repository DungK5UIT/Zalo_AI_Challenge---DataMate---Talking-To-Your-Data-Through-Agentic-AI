"""Re-decide every answer of a sampled run at a new vote threshold, from its logs (no LLM needed).

    python scripts/rebuild_submission.py ../runs/p1_public --min-votes 3 --out ../submissions/v1.jsonl

Every question id of the run's submission.jsonl gets exactly one line; questions without enough agreeing
samples (or that errored) are written as abstain.
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import suspicious, vote_key  # noqa: E402


def decide(log, min_votes):
    cands = [c for c in log.get("candidates") or [] if not suspicious(c)]  # same gate as the agent today
    if cands:
        best, n = Counter(vote_key(c) for c in cands).most_common(1)[0]
        if n >= min_votes:
            return next(c for c in cands if vote_key(c) == best)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--min-votes", type=int, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(os.path.join(args.run_dir, "submission.jsonl"), encoding="utf-8") as f:
        ids = [json.loads(line)["id"] for line in f if line.strip()]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    kinds = Counter()
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        for qid in ids:
            path = os.path.join(args.run_dir, "logs", qid + ".json")
            log = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
            rec = decide(log, args.min_votes)
            rec = {"id": qid, **(rec or {"type": "abstain"})}
            kinds[rec["type"]] += 1
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{len(ids)} lines -> {args.out}  {dict(kinds)}")


if __name__ == "__main__":
    main()
