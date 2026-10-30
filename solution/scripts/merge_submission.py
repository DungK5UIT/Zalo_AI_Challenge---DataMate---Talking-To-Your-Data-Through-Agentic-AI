"""Merge the submission.jsonl of several shards into one file with a line for every question.

    python scripts/merge_submission.py ../runs/pub16_0 ../runs/pub16_1 \
        --questions ../public_test/public_test/questions.jsonl --out ../submissions/v16.jsonl \
        [--compare ../submissions/v15_ref27b_fixes.jsonl]

A question no shard answered is written as abstain. The final decisions of the runs are kept as they are
(votes, gates and the split-vote selector already ran inside predict.py). With --compare, prints how many
answered questions agree with the other submission, by answer type, and the questions that changed.
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--compare", help="another submission to report the overlap with")
    args = ap.parse_args()
    ids = [q["id"] for q in read_jsonl(args.questions)]
    recs = {}
    for d in args.run_dirs:
        for r in read_jsonl(os.path.join(d, "submission.jsonl")):
            if r["id"] in recs and recs[r["id"]]["type"] != "abstain":
                continue  # first non-abstain decision wins
            recs[r["id"]] = r
    kinds = Counter()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        for qid in ids:
            r = recs.get(qid) or {"type": "abstain"}
            r = {"id": qid, **{k: v for k, v in r.items() if k != "id"}}
            kinds[r["type"]] += 1
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    missing = [q for q in ids if q not in recs]
    print(f"{len(ids)} lines -> {args.out}  {dict(kinds)}  (never reached: {len(missing)})")
    if args.compare:
        other = {r["id"]: r for r in read_jsonl(args.compare)}
        same, diff = Counter(), Counter()
        changed = []
        for qid in ids:
            a, b = recs.get(qid) or {"type": "abstain"}, other.get(qid) or {"type": "abstain"}
            if a["type"] == "abstain" and b["type"] == "abstain":
                continue
            if a["type"] == b["type"] and vote_key(a) == vote_key(b):
                same[a["type"]] += 1
            else:
                diff[f'{b["type"]}->{a["type"]}'] += 1
                changed.append(qid)
        print(f"same as {os.path.basename(args.compare)}: {sum(same.values())} {dict(same)}")
        print(f"different: {sum(diff.values())} {dict(diff)}")
        print("changed ids:", " ".join(changed))


if __name__ == "__main__":
    main()
