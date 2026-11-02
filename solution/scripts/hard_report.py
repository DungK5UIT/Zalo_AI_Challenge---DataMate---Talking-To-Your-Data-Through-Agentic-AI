"""Score one run, or compare two, by the error group and question kind of the hard set (work/hardset_v1.jsonl)
and by the industry of the shop (work/shop_groups.json).

    python scripts/hard_report.py ../train/train ../runs/h1_27B [../runs/h2_27B] \
        --ids ../work/hardset_v1_ids.json --labels ../work/hardset_v1.jsonl

Every id of --ids counts (hard_ids and control_ids): a question the run never answered is an abstain, not
dropped. Per group: PA = mean(+1 correct / 0 abstain / -1 wrong), coverage = answered / n, precision = correct /
answered, oracle@k = share of questions where at least one of the k samples ran to the right answer.
With two runs: paired delta = mean(B - A) +- its standard error (|delta| < 2*SE is noise), B wins / A wins, and
the control questions that went right -> wrong (the plan accepts a change only when there are none).
"""
import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from predict import read_ids  # noqa: E402
from datamate.agent import month_answer, normalise  # noqa: E402
from datamate.score import is_correct  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def _jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _attempt_answer(a):
    ans = a.get("answer")
    if isinstance(ans, str):  # older logs stored repr(dict)
        try:
            ans = eval(ans, {"nan": float("nan"), "inf": float("inf")})  # noqa: S307 -- our own logs
        except Exception:  # noqa: BLE001
            return None
    return ans


def load_run(run_dir, ids, refs):
    """{id: (score, final record, oracle hit, n samples)} for every id; a missing log is an abstain."""
    out = {}
    for i in ids:
        p = os.path.join(run_dir, "logs", i + ".json")
        if not os.path.exists(p):
            out[i] = (0, {"type": "abstain"}, False, 0)
            continue
        with open(p, encoding="utf-8") as f:
            lg = json.load(f)
        fin = lg.get("final") or {"type": "abstain"}
        s = 0 if fin.get("type") == "abstain" else (1 if is_correct(fin, refs[i]) else -1)
        hit, n = False, 0
        for a in lg.get("attempts") or []:
            n += 1
            ans = _attempt_answer(a)
            rec = month_answer(normalise(ans), lg.get("question")) if ans is not None else None
            if rec is not None and is_correct(rec, refs[i]):
                hit = True
        if lg.get("unrecorded") and refs[i]["type"] == "unanswerable":
            hit = True
        out[i] = (s, fin, hit, n)
    return out


def industries(split, groups_path):
    """{id: industry} from the questions' shops and the 'train' section of work/shop_groups.json ({} if missing);
    a rewritten shop 'biz_104__cols' (scripts/perturb_shops.py) counts as biz_104."""
    if not groups_path or not os.path.exists(groups_path):
        return {}
    with open(groups_path, encoding="utf-8") as f:
        types = {b: v.get("type", "?") for b, v in json.load(f).get("train", {}).items()}
    return {q["id"]: types.get(q["business_id"].split("__")[0], "?")
            for q in _jsonl(os.path.join(split, "questions.jsonl"))}


def groups_of(ids, id_sets, labels, refs, industry=None):
    """{group name: [ids]}: ALL, set:*, type:*, industry:*, then category:* and kind:* from the hard-set labels."""
    g = defaultdict(list)
    for i in ids:
        g["ALL"].append(i)
        if industry and i in industry:
            g["industry:" + industry[i]].append(i)
        for name, s in id_sets.items():
            if i in s:
                g["set:" + name].append(i)
        g["type:" + refs[i]["type"]].append(i)
        for cat in sorted({r["category"] for r in labels.get(i, [])}):
            g["category:" + cat].append(i)
        for kind in sorted({r["kind"] for r in labels.get(i, [])}):
            g["kind:" + kind].append(i)
    return g


def stats(run, ids):
    sc = [run[i][0] for i in ids]
    n, c, w = len(sc), sum(s > 0 for s in sc), sum(s < 0 for s in sc)
    ans = c + w
    ks = [run[i][3] for i in ids if run[i][3]]
    return {"n": n, "PA": (c - w) / n if n else float("nan"), "correct": c, "abstain": n - ans, "wrong": w,
            "coverage": ans / n if n else 0, "precision": c / ans if ans else float("nan"),
            "oracle": sum(run[i][2] for i in ids) / n if n else float("nan"), "k": max(ks) if ks else 0}


def paired(a, b, ids):
    d = [b[i][0] - a[i][0] for i in ids]
    n = len(d)
    mean = sum(d) / n if n else float("nan")
    se = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
    return mean, se, sum(x > 0 for x in d), sum(x < 0 for x in d)


def id_sets_of(spec):
    """{set name: ids} when --ids is a dict of lists (hard_ids -> 'hard'), else {}."""
    path = spec.split(".json")[0] + ".json" if ".json:" in spec else spec
    if not path.endswith(".json"):
        return {}
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return {k.replace("_ids", ""): set(v) for k, v in d.items() if isinstance(v, list)} if isinstance(d, dict) else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", help="split dir with answers.jsonl")
    ap.add_argument("runs", nargs="+", help="one run dir, or two (A then B) for a paired comparison")
    ap.add_argument("--ids", required=True, help="ids file as predict.py --ids (a dict of lists gives the set names)")
    ap.add_argument("--labels", default="", help="hardset jsonl with category / kind per id")
    ap.add_argument("--min-n", type=int, default=5, help="hide groups smaller than this")
    ap.add_argument("--groups", default=os.path.join(os.path.dirname(__file__), "..", "..", "work", "shop_groups.json"),
                    help="shop -> industry (its 'train' section); groups industry:*")
    args = ap.parse_args()
    refs = {r["id"]: r for r in _jsonl(os.path.join(args.split, "answers.jsonl"))}
    id_sets = id_sets_of(args.ids)
    ids = sorted(i for i in read_ids(args.ids) if i in refs)
    labels = defaultdict(list)
    if args.labels:
        for r in _jsonl(args.labels):
            labels[r["id"]].append(r)
    runs = [load_run(r, ids, refs) for r in args.runs]
    g = groups_of(ids, id_sets, labels, refs, industries(args.split, args.groups))
    names = [k for k in g if len(g[k]) >= args.min_n or k == "ALL" or k.startswith("set:")]
    if len(runs) == 1:
        print(f"run = {args.runs[0]}")
        print(f"{'group':<48}{'n':>5}{'PA':>8}{'ok':>5}{'abs':>5}{'bad':>5}{'cover':>7}{'prec':>7}{'oracle@k':>10}")
        for k in names:
            s = stats(runs[0], g[k])
            print(f"{k[:47]:<48}{s['n']:>5}{s['PA']:>+8.3f}{s['correct']:>5}{s['abstain']:>5}{s['wrong']:>5}"
                  f"{s['coverage']:>7.2f}{s['precision']:>7.2f}{s['oracle']:>8.2f}@{s['k']}")
        return
    a, b = runs[0], runs[1]
    print(f"A = {args.runs[0]}\nB = {args.runs[1]}")
    print(f"{'group':<48}{'n':>5}{'PA(A)':>8}{'PA(B)':>8}{'delta':>8}{'SE':>7}{'B>':>4}{'A>':>4}"
          f"{'orc A':>7}{'orc B':>7}")
    for k in names:
        sa, sb = stats(a, g[k]), stats(b, g[k])
        mean, se, bw, aw = paired(a, b, g[k])
        flag = " *" if abs(mean) > 2 * se else ""
        print(f"{k[:47]:<48}{sa['n']:>5}{sa['PA']:>+8.3f}{sb['PA']:>+8.3f}{mean:>+8.3f}{se:>7.3f}{bw:>4}{aw:>4}"
              f"{sa['oracle']:>7.2f}{sb['oracle']:>7.2f}{flag}")
    ctl = g.get("set:control", [])
    broke = [i for i in ctl if a[i][0] > 0 and b[i][0] < 0]
    print(f"\ncontrol right -> wrong: {len(broke)} {broke[:10]}")
    changed = [i for i in ids if a[i][0] != b[i][0]]
    print(f"changed: {len(changed)} of {len(ids)}   "
          f"{Counter((a[i][0], b[i][0]) for i in changed).most_common()}")


if __name__ == "__main__":
    main()
