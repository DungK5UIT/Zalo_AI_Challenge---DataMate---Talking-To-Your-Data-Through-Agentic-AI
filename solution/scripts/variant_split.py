"""A split of re-worded questions (work/vi_lex/make_variants.py: no accents, chat, central / southern dialect, telex
typos, no accents + chat) of the held-out shops, to measure --vilex. The answer of a variant is its original's.

    python scripts/variant_split.py ../work/vi_lex/train_variants.jsonl ../train/train ../work/vi_lex/split_variants \
        [--per-kind 150] [--seed 0] [--shops biz_104,...]

Writes questions.jsonl (id "<original id>__<kind slug>", plus "original_id", "kind"), answers.jsonl, ids.json, and
copies rulebook.md, calendar.csv and the shops' data/ from the train split.
"""
import argparse
import json
import os
import random
import shutil
import sys

KINDS = {"bỏ dấu": "bodau", "chat": "chat", "miền Trung": "trung", "miền Nam": "nam", "gõ sót telex": "telex",
         "bỏ dấu + chat": "bodau_chat"}
HOLDOUT = "biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130"


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def pick(variants, shops, per_kind, seed):
    """per_kind variants of each kind from the shops (all of them when fewer), in a fixed order."""
    rng = random.Random(seed)
    out = []
    for kind in KINDS:
        rows = [v for v in variants if v["kind"] == kind and v["business_id"] in shops]
        rows.sort(key=lambda v: v["id"])
        out += rng.sample(rows, per_kind) if len(rows) > per_kind else rows
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("variants")
    ap.add_argument("train_split")
    ap.add_argument("out")
    ap.add_argument("--per-kind", type=int, default=150)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--shops", default=HOLDOUT)
    args = ap.parse_args(argv)
    shops = set(args.shops.split(","))
    rows = pick(read_jsonl(args.variants), shops, args.per_kind, args.seed)
    answers = {a["id"]: a for a in read_jsonl(os.path.join(args.train_split, "answers.jsonl"))}
    os.makedirs(os.path.join(args.out, "data"), exist_ok=True)
    qs, ans = [], []
    for v in rows:
        vid = f"{v['id']}__{KINDS[v['kind']]}"
        qs.append({"id": vid, "business_id": v["business_id"], "as_of_date": v["as_of_date"], "question": v["question"],
                   "original_id": v["id"], "kind": KINDS[v["kind"]]})
        ans.append({**answers[v["id"]], "id": vid})
    for name, recs in (("questions.jsonl", qs), ("answers.jsonl", ans)):
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in recs)
    by_kind = {}
    for q in qs:
        by_kind.setdefault(q["kind"], []).append(q["id"])
    with open(os.path.join(args.out, "ids.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"rule": f"variant_split.py --per-kind {args.per_kind} --seed {args.seed} over {sorted(shops)}",
                   "ids": [q["id"] for q in qs], **{f"{k}_ids": v for k, v in by_kind.items()}}, f, indent=0)
    for name in ("rulebook.md", "calendar.csv"):
        shutil.copy(os.path.join(args.train_split, name), args.out)
    for b in sorted(shops):
        dst = os.path.join(args.out, "data", b)
        if not os.path.exists(dst):
            shutil.copytree(os.path.join(args.train_split, "data", b), dst)
    print(f"{len(qs)} questions -> {args.out}  " + " · ".join(f"{k} {len(v)}" for k, v in by_kind.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
