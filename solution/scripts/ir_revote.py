"""Offline re-decision of split votes with the program IR (V3), scored through the common gate.

Usage: python scripts/ir_revote.py ../runs/s14m_ho ../runs/s14m_hard [--public ../runs/s14m_public]
       [--answers ../train/train/answers.jsonl] [--hard-ids ../work/hardset_v1_ids.json] [--rules all|kept|none]
       [--low-weight 0.5] [--min-votes 3]

Only the questions the selector was routed to (selector.route: the leader below --min-votes, or >= 2 samples
disagreeing with it) are re-decided; every other question keeps its logged final answer. Methods:
- old: the logged final answer (the vote + the answer selector of the run);
- abstain: routed questions abstain;
- ir_vote: each valid sample votes with weight 1, or --low-weight when its program breaks an IR check
  (verify.ir_check; --rules kept = the rules that passed scripts/ir_check_eval.py, all = every rule) or has no IR;
  the leading answer is kept when its weight reaches --min-votes and is strictly ahead of the next one, else abstain.
Report per run (method vs old): PA, paired delta +- bootstrap SE over shops, wins / losses, control questions
right -> wrong (hardset control_ids), precision of the unanswerable answers, abstain rate. --public: only how many
answers each method changes (no labels there).
"""
import argparse
import glob
import json
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datamate import ir, selector, verify  # noqa: E402
from datamate.agent import vote_key  # noqa: E402
from datamate.score import score  # noqa: E402

# rules kept by scripts/ir_check_eval.py on s14m_ho + s14m_hard (02/11): none passed the 20 % false-alarm bar
KEPT_RULES = ()


def logs(run_dir):
    for f in sorted(glob.glob(os.path.join(run_dir, "logs", "q_*.json"))):
        with open(f, encoding="utf-8") as fh:
            yield json.load(fh)


def ir_vote(log, rules, low, min_votes):
    """(record or None, why) from the IR-weighted vote of a question's valid samples."""
    weight, first = defaultdict(float), {}
    for i, a in enumerate(log.get("attempts") or []):
        if a.get("error") or a.get("answer") is None:
            continue
        g = selector.groups([a], log["question"])
        if not g:
            continue
        rec = g[0][0]
        r = ir.extract(a.get("code") or "")
        bad = (not r["ok"]) or bool(verify.ir_check(log["question"], r, rules)) if rules != () else not r["ok"]
        k = vote_key(rec)
        weight[k] += low if bad else 1.0
        first.setdefault(k, rec)
    if not weight:
        return None, "no valid sample"
    ranked = sorted(weight, key=lambda k: -weight[k])  # stable: first seen wins nothing on a tie (abstain below)
    top = weight[ranked[0]]
    second = weight[ranked[1]] if len(ranked) > 1 else 0.0
    if top >= min_votes and top > second:
        return first[ranked[0]], f"weight {top:g} vs {second:g}"
    return None, f"weight {top:g} vs {second:g}: abstain"


def decide(log, method, rules, low, min_votes):
    """The method's final record for a logged question (abstain = None)."""
    fin = log.get("final") or {"type": "abstain"}
    fin = None if fin.get("type") == "abstain" else fin
    if method == "old" or "attempts" not in log or (fin or {}).get("type") == "unanswerable":
        return fin
    if not selector.route(selector.groups(log["attempts"], log["question"]), min_votes):
        return fin
    if method == "abstain":
        return None
    return ir_vote(log, rules, low, min_votes)[0]


def bootstrap_se(deltas_by_shop, n_boot=2000, seed=0):
    """SE of the mean paired delta, resampling shops (questions of one shop move together)."""
    shops = list(deltas_by_shop)
    if len(shops) < 2:
        return float("nan")
    rnd, means = random.Random(seed), []
    for _ in range(n_boot):
        pick = [rnd.choice(shops) for _ in shops]
        vals = [d for s in pick for d in deltas_by_shop[s]]
        means.append(sum(vals) / len(vals))
    m = sum(means) / len(means)
    return (sum((x - m) ** 2 for x in means) / (len(means) - 1)) ** 0.5


def report(run_dir, ref, controls, methods, rules, low, min_votes):
    rows = [lg for lg in logs(run_dir) if lg["id"] in ref]
    base = {lg["id"]: decide(lg, "old", rules, low, min_votes) for lg in rows}
    n = len(rows)
    print(f"\n## {os.path.basename(run_dir.rstrip('/'))}: {n} labelled questions, "
          f"{sum(1 for lg in rows if 'attempts' in lg and selector.route(selector.groups(lg['attempts'], lg['question']), min_votes))} routed")
    print(f"{'method':<10}{'PA':>8}{'delta':>9}{'± SE':>8}{'wins':>6}{'losses':>7}{'changed':>8}{'ctrl R->W':>10}"
          f"{'unans prec':>11}{'abstain':>9}")
    for m in methods:
        sc, by_shop, wins, losses, changed, ctrl, un_n, un_ok, ab = 0, defaultdict(list), 0, 0, 0, 0, 0, 0, 0
        for lg in rows:
            r = ref[lg["id"]]
            rec = decide(lg, m, rules, low, min_votes)
            s, s0 = score(rec, r), score(base[lg["id"]], r)
            sc += s
            by_shop[lg["business_id"]].append(s - s0)
            wins += s > s0
            losses += s < s0
            changed += (vote_key(rec) if rec else None) != (vote_key(base[lg["id"]]) if base[lg["id"]] else None)
            ctrl += lg["id"] in controls and s0 == 1 and s < 1
            ab += rec is None
            if rec and rec.get("type") == "unanswerable":
                un_n += 1
                un_ok += s == 1
        d = sum(x for v in by_shop.values() for x in v) / n
        print(f"{m:<10}{sc / n:>8.4f}{d:>+9.4f}{bootstrap_se(by_shop):>8.4f}{wins:>6}{losses:>7}{changed:>8}{ctrl:>10}"
              f"{(un_ok / un_n if un_n else float('nan')):>11.3f}{ab / n:>9.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--public")
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    ap.add_argument("--answers", default=os.path.join(root, "train", "train", "answers.jsonl"))
    ap.add_argument("--hard-ids", default=os.path.join(root, "work", "hardset_v1_ids.json"))
    ap.add_argument("--rules", choices=("kept", "all", "none"), default="kept")
    ap.add_argument("--low-weight", type=float, default=0.5)
    ap.add_argument("--min-votes", type=int, default=3)
    args = ap.parse_args()
    with open(args.answers, encoding="utf-8") as f:
        ref = {x["id"]: x for x in map(json.loads, filter(str.strip, f))}
    with open(args.hard_ids, encoding="utf-8") as f:
        controls = set(json.load(f)["control_ids"])
    rules = {"kept": KEPT_RULES, "all": None, "none": ()}[args.rules]
    print(f"rules: {args.rules} {list(KEPT_RULES) if args.rules == 'kept' else ''}  low weight {args.low_weight}  "
          f"min votes {args.min_votes}")
    methods = ("old", "abstain", "ir_vote")
    for run in args.runs:
        report(run, ref, controls, methods, rules, args.low_weight, args.min_votes)
    if args.public:
        rows = list(logs(args.public))
        print(f"\n## {os.path.basename(args.public.rstrip('/'))} (no labels): answers changed vs old")
        for m in methods[1:]:
            ch = sum((vote_key(a) if (a := decide(lg, m, rules, args.low_weight, args.min_votes)) else None)
                     != (vote_key(b) if (b := decide(lg, "old", rules, args.low_weight, args.min_votes)) else None)
                     for lg in rows)
            print(f"{m:<10} {ch} of {len(rows)}")


if __name__ == "__main__":
    main()
