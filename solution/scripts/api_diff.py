"""Compare an API audit run (scripts/api_eval.py) with a reference submission and list the disagreements.

    python scripts/api_diff.py ../runs/api_ds4_pub ../submissions/v28_ref27b_32k.jsonl \
        --questions ../public_test/public_test/questions.jsonl [--ref-run ../runs/pub28] [--code]

The API answers are for diagnosis only (which questions to look at by hand): they are never training data.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402


def load(p):
    with open(p, encoding="utf-8") as f:
        return {json.loads(l)["id"]: json.loads(l) for l in f if l.strip()}


def final_code(run, qid):
    """The program of the attempt whose answer became the final answer, and the tail of what it printed."""
    p = os.path.join(run, "logs", qid + ".json")
    if not os.path.exists(p):
        return "", ""
    with open(p, encoding="utf-8") as f:
        lg = json.load(f)
    fin = lg.get("final") or {}
    for a in lg.get("attempts", []):
        if isinstance(a, dict) and a.get("answer") and str(a["answer"].get("answer")) == str(fin.get("answer")):
            return a.get("code") or "", (a.get("stdout") or "")[-300:]
    return "", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", help="API run directory (submission.jsonl + logs/)")
    ap.add_argument("reference", help="reference submission.jsonl")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--ref-run", help="run directory of the reference, to print its programs with --code")
    ap.add_argument("--code", action="store_true", help="print both programs for every disagreement")
    args = ap.parse_args()
    api, ref, qs = load(os.path.join(args.run, "submission.jsonl")), load(args.reference), load(args.questions)
    same = diff = api_abs = ref_abs = both_un = 0
    rows = []
    for i in qs:
        a, r = api.get(i, {"type": "abstain"}), ref.get(i, {"type": "abstain"})
        if a.get("type") == "abstain":
            api_abs += 1
        elif r.get("type") == "abstain":
            ref_abs += 1
            rows.append((qs[i]["business_id"], i, "ref-abstain", a, r))
        elif a.get("type") == "unanswerable" and r.get("type") == "unanswerable":
            both_un += 1
        elif vote_key(a) == vote_key(r):
            same += 1
        else:
            diff += 1
            rows.append((qs[i]["business_id"], i, "DIFF", a, r))
    print(f"same {same} both-unanswerable {both_un} diff {diff} api-abstain {api_abs} ref-abstain {ref_abs}")
    for biz, i, tag, a, r in sorted(rows, key=lambda x: (x[0], x[1])):
        print(f"\n### {biz} {i} [{tag}] api={a.get('type')} {str(a.get('answer'))[:60]} | ref={r.get('type')} "
              f"{str(r.get('answer'))[:60]}\n   Q: {qs[i]['question'][:120]}")
        if args.code:
            c1, o1 = final_code(args.run, i)
            c2, o2 = final_code(args.ref_run, i) if args.ref_run else ("", "")
            print("--- api program:\n" + c1 + ("\n   out: " + o1 if o1 else ""))
            print("--- reference program:\n" + c2 + ("\n   out: " + o2 if o2 else ""))


if __name__ == "__main__":
    main()
