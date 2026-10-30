"""Re-vote the abstains of finished runs with the current vote key (offline, no LLM).

A run's log keeps every candidate; when the vote key changes (tables keyed without column names) a question that
abstained on a 4-2 split may now have a plain majority. Only abstains are touched: a decision the selector made
stays. Usage:
    python scripts/revote.py <run_dir>... --questions ../public_test/public_test/questions.jsonl --out ../submissions/x.jsonl
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402


def revote(log, min_votes):
    cands = [c for c in log.get("candidates") or [] if c and c.get("answer") is not None]
    if not cands:
        return None
    counts = Counter(vote_key(c) for c in cands)
    (top, n), *rest = counts.most_common()
    if n < min_votes or (rest and rest[0][1] == n):
        return None
    return next(c for c in cands if vote_key(c) == top)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-votes", type=int, default=3)
    args = ap.parse_args()
    ids = [json.loads(l)["id"] for l in open(args.questions, encoding="utf-8") if l.strip()]
    recs, changed = {}, []
    for d in args.run_dirs:
        for line in open(os.path.join(d, "submission.jsonl"), encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            if r["id"] in recs and recs[r["id"]]["type"] != "abstain":
                continue
            if r["type"] == "abstain":
                p = os.path.join(d, "logs", r["id"] + ".json")
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        new = revote(json.load(f), args.min_votes)
                    if new is not None:
                        r = {"id": r["id"], **new}
                        changed.append(r["id"])
            recs[r["id"]] = r
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        for qid in ids:
            r = recs.get(qid) or {"type": "abstain"}
            out.write(json.dumps({"id": qid, **{k: v for k, v in r.items() if k != "id"}}, ensure_ascii=False) + "\n")
    kinds = Counter(r["type"] for r in recs.values())
    print(f"{len(ids)} lines -> {args.out}  {dict(kinds)}  re-voted abstains: {len(changed)} {changed}")


if __name__ == "__main__":
    main()
