"""Precision / recall of the IR checks (verify.ir_check, V2) against the train labels.

Usage: python scripts/ir_check_eval.py ../runs/s14m_ho ../runs/s14m_hard [--answers ../train/train/answers.jsonl]
       [--examples RULE] [--max-false-alarm 0.2]
Population: the valid samples of every labelled question (those the vote counts: ran, normalised, passed the
gates). A sample is wrong when the scorer gives its answer -1. For each rule: samples flagged, wrong among them
(precision), share of all wrong samples flagged (recall), and the verdict keep / drop (false alarms = right samples
among the flagged > --max-false-alarm). --examples RULE prints the flagged samples of one rule.
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datamate import ir, score, verify  # noqa: E402
from datamate.agent import month_answer, normalise, suspicious  # noqa: E402


def load_answers(path):
    with open(path, encoding="utf-8") as f:
        return {x["id"]: x for x in map(json.loads, filter(str.strip, f))}


def valid_samples(log):
    """[(attempt index, normalised record, code)] of the samples a question's vote counts (as selector.groups)."""
    out = []
    for i, a in enumerate(log.get("attempts") or []):
        if a.get("error") or a.get("answer") is None:
            continue
        rec = normalise(a["answer"])
        rec = month_answer(rec, log["question"]) if rec is not None else None
        if rec is None or suspicious(rec, log["question"]):
            continue
        out.append((i, rec, a.get("code") or ""))
    return out


def labelled_samples(runs, ref):
    """Every valid sample of the labelled questions: dict(run, id, question, rec, code, ir, wrong, violations)."""
    for run in runs:
        for f in sorted(glob.glob(os.path.join(run, "logs", "q_*.json"))):
            with open(f, encoding="utf-8") as fh:
                log = json.load(fh)
            if log["id"] not in ref:
                continue
            for i, rec, code in valid_samples(log):
                r = ir.extract(code)
                yield {"run": os.path.basename(run.rstrip("/\\")), "id": log["id"], "question": log["question"],
                       "i": i, "rec": rec, "code": code, "ir": r, "wrong": score.score(rec, ref[log["id"]]) == -1,
                       "violations": verify.ir_check(log["question"], r)}


def table(samples, max_false_alarm):
    """{rule: (flagged, wrong flagged, precision, recall, questions flagged, keep)} plus the totals."""
    n_wrong = sum(s["wrong"] for s in samples)
    fired, hit, qs = Counter(), Counter(), defaultdict(set)
    for s in samples:
        for name in dict.fromkeys(v[0] for v in s["violations"]):
            fired[name] += 1
            hit[name] += s["wrong"]
            qs[name].add(s["id"])
    out = {}
    for name, *_ in verify.IR_RULES:
        f, h = fired[name], hit[name]
        prec = h / f if f else None
        out[name] = (f, h, prec, h / n_wrong if n_wrong else None, len(qs[name]),
                     bool(f) and (1 - prec) <= max_false_alarm)
    return out, len(samples), n_wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--answers", default=os.path.join(os.path.dirname(__file__), "..", "..", "train", "train",
                                                      "answers.jsonl"))
    ap.add_argument("--max-false-alarm", type=float, default=0.2)
    ap.add_argument("--examples", help="print the flagged samples of this rule")
    args = ap.parse_args()
    samples = list(labelled_samples(args.runs, load_answers(args.answers)))
    rows, n, n_wrong = table(samples, args.max_false_alarm)
    print(f"valid samples {n}, wrong {n_wrong} ({n_wrong / max(n, 1):.1%})")
    print(f"{'rule':<12}{'flagged':>9}{'wrong':>7}{'precision':>11}{'recall':>8}{'questions':>11}  verdict")
    for name, (f, h, p, r, q, keep) in rows.items():
        ps = f"{p:.3f}" if p is not None else "-"
        rs = f"{r:.3f}" if r is not None else "-"
        print(f"{name:<12}{f:>9}{h:>7}{ps:>11}{rs:>8}{q:>11}  {'keep' if keep else 'drop'}")
    any_f = [s for s in samples if s["violations"]]
    print(f"{'any':<12}{len(any_f):>9}{sum(s['wrong'] for s in any_f):>7}")
    if args.examples:
        for s in samples:
            if any(v[0] == args.examples for v in s["violations"]):
                print(f"\n==== [{'WRONG' if s['wrong'] else 'right'}] {s['id']} {s['question']}\n{s['code'].strip()}")


if __name__ == "__main__":
    main()
