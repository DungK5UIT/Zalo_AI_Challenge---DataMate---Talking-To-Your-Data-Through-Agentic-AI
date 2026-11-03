"""Rebuild a submission by voting the base answers against automated API runs (rule added 2026-11-03:
third-party LLM APIs may generate or modify the final submission.jsonl). Same rule for every question, no LLM,
no per-id logic, no hand edits.

    python scripts/api_merge.py ../submissions/v38_n2_rules.jsonl \
        --voter ../submissions/v32_ref27b_hints.jsonl --voter ../runs/api_ds4_pub/submission.jsonl \
        --voter ../runs/api_q24t_pub/submission.jsonl+../runs/api_q24t_pub2/submission.jsonl \
        --questions ../public_test/public_test/questions.jsonl --out ../submissions/v39_api_vote.jsonl

A voter given as a+b reads a, then b's answers replace a's (a partial re-run). Decision per question: the
answer with the most votes among base + voters wins; abstain and missing are not votes; a tie keeps the base
answer; the winner needs at least --min-votes votes, otherwise the base answer stays (or abstain if none).
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402


def read(path):
    out = {}
    for p in path.split("+"):
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    out[r["id"]] = r
    return out


def decide(base, others, min_votes):
    """Return the chosen record: plurality over base + others (abstain ignored), base wins ties."""
    recs = [r for r in [base] + others if r and r.get("type") != "abstain"]
    if not recs:
        return {"type": "abstain"}
    counts = Counter(vote_key(r) for r in recs)
    first = {}
    for r in recs:
        first.setdefault(vote_key(r), r)
    base_key = vote_key(base) if base and base.get("type") != "abstain" else None
    top = max(counts.values())
    if base_key is not None and counts[base_key] == top:
        return base
    winners = [k for k, c in counts.items() if c == top]
    if len(winners) > 1 or top < min_votes:
        return base if base_key is not None else {"type": "abstain"}
    return first[winners[0]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--voter", action="append", required=True)
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-votes", type=int, default=2)
    args = ap.parse_args()
    base, voters = read(args.base), [read(v) for v in args.voter]
    with open(args.questions, encoding="utf-8") as f:
        ids = [json.loads(l)["id"] for l in f if l.strip()]
    changed, kinds = [], Counter()
    with open(args.out, "w", encoding="utf-8") as f:
        for i in ids:
            b = base.get(i)
            r = decide(b, [v.get(i) for v in voters], args.min_votes)
            rec = {"id": i, **{k: v for k, v in r.items() if k != "id" and k != "alias"}}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            bk = vote_key(b) if b and b.get("type") != "abstain" else None
            rk = vote_key(r) if r.get("type") != "abstain" else None
            if bk != rk:
                kinds["filled abstain" if bk is None else "changed"] += 1
                changed.append((i, b, r))
    print(f"{len(ids)} questions, {dict(kinds)} -> {args.out}")
    for i, b, r in changed:
        print(f"{i}: {str((b or {}).get('answer', 'abstain'))[:50]} -> {r.get('type')} {str(r.get('answer'))[:50]}")


if __name__ == "__main__":
    main()
