"""Re-decide every answer from the candidates saved in run logs (no LLM needed).

    python scripts/rebuild_submission.py ../runs/p1_public --min-votes 3 --out ../submissions/v1.jsonl
    # pool several runs / shards (their samples vote together) and write every question of the split:
    python scripts/rebuild_submission.py ../runs/p2_* ../runs/p3_* --min-votes 3 \
        --questions ../public_test/public_test/questions.jsonl --out ../submissions/v2.jsonl

Questions without enough agreeing samples (or never answered) are written as abstain.
"""
import argparse
import json
import os
import pickle
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import unrecorded  # noqa: E402
from datamate.agent import month_answer, normalise, suspicious, vote_key  # noqa: E402


def decide(log, min_votes):
    if log.get("unrecorded"):  # decided before the LLM (rulebook §7)
        return {"type": "unanswerable", "reason": f"the shop's files do not record {log['unrecorded']}"}
    # today's format rules and gate, also for old logs
    cands = [month_answer(normalise(c), log.get("question")) for c in log.get("candidates") or []]
    cands = [c for c in cands if c is not None and not suspicious(c, log.get("question"))]
    if cands:
        best, n = Counter(vote_key(c) for c in cands).most_common(1)[0]
        if n >= min_votes:
            return next(c for c in cands if vote_key(c) == best)
    return None


def pooled_log(run_dirs, qid):
    """All candidates for one question across runs (a run that never reached it adds nothing)."""
    cands, why, question = [], None, None
    for d in run_dirs:
        p = os.path.join(d, "logs", qid + ".json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                log = json.load(f)
            cands += log.get("candidates") or []
            why = why or log.get("unrecorded")
            question = question or log.get("question")
    return {"candidates": cands, "unrecorded": why, "question": question}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--min-votes", type=int, required=True)
    ap.add_argument("--questions", help="write a line for every id of this questions.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ranges", help="pickle {business_id: data_ranges} to apply the out-of-range check (needs "
                                     "--questions)")
    ap.add_argument("--recorded", help="pickle {business_id: recorded column keys} to apply the unrecorded check "
                                       "to runs made before it existed (needs --questions)")
    ap.add_argument("--facts", help="pickle from scripts/shop_facts.py: recorded + ranges + capabilities per shop, "
                                    "applied like --recorded / --ranges plus the capability rule (needs --questions)")
    args = ap.parse_args()
    facts = None
    if args.facts:
        with open(args.facts, "rb") as f:
            facts = pickle.load(f)
    qs = {}
    if args.questions:
        with open(args.questions, encoding="utf-8") as f:
            qs = {q["id"]: q for q in (json.loads(line) for line in f if line.strip())}
        ids = list(qs)
    else:
        ids = []
        for d in args.run_dirs:
            with open(os.path.join(d, "submission.jsonl"), encoding="utf-8") as f:
                ids += [json.loads(line)["id"] for line in f if line.strip()]
        ids = list(dict.fromkeys(ids))
    cols = ranges = None
    if args.ranges:
        with open(args.ranges, "rb") as f:
            ranges = pickle.load(f)
    if args.recorded:
        with open(args.recorded, "rb") as f:
            cols = pickle.load(f)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    kinds = Counter()
    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        for qid in ids:
            log = pooled_log(args.run_dirs, qid)
            if cols is not None and qid in qs and qs[qid]["business_id"] in cols and not log["unrecorded"]:
                q = qs[qid]
                log["unrecorded"] = unrecorded.missing(q["question"], cols[q["business_id"]])
            if ranges is not None and qid in qs and qs[qid]["business_id"] in ranges and not log["unrecorded"]:
                q = qs[qid]
                log["unrecorded"] = unrecorded.out_of_range(q["question"], q["as_of_date"], ranges[q["business_id"]])
            if facts is not None and qid in qs and qs[qid]["business_id"] in facts and not log["unrecorded"]:
                q, fb = qs[qid], facts[qs[qid]["business_id"]]
                log["unrecorded"] = (unrecorded.missing(q["question"], fb["recorded"])
                                     or unrecorded.out_of_range(q["question"], q["as_of_date"], fb["ranges"])
                                     or unrecorded.missing_capability(q["question"], fb["caps"]))
            rec = decide(log, args.min_votes)
            rec = {"id": qid, **(rec or {"type": "abstain"})}
            kinds[rec["type"]] += 1
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{len(ids)} lines -> {args.out}  {dict(kinds)}")


if __name__ == "__main__":
    main()
