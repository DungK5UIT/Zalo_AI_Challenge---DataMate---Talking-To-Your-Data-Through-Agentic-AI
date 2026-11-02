"""The questions of a split whose prompt a lexicon flag changes compared with the one it extends, to re-run only them
on the GPU and mix the rest from the base run (scripts/mix_runs.py).

    python scripts/tv_changed_ids.py ../work/tiengviet/all --flag vilex2 --out ../work/tv_vilex2_all_ids.json
    python scripts/tv_changed_ids.py ../train/train --flag vilex2 --ids ../work/holdout10_ids.json --out ../work/tv_vilex2_ho_ids.json

--flag vilex2: ids where vilex2.load().rewrite() differs from vilex.load().rewrite() (text or ambiguous words).
--flag vilex: ids where vilex.load().rewrite() changes the question at all (as work/vx_*_ids.json were built).
Prints the count and the kinds of change; writes {"rule", "ids", "kinds": {kind: n}}.
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scripts.ab as ab  # noqa: E402
from datamate import vilex, vilex2  # noqa: E402


def changed(split, flag, ids=None):
    qs = ab.read_jsonl(os.path.join(split, "questions.jsonl"))
    if ids is not None:
        qs = [q for q in qs if q["id"] in ids]
    base = vilex.load(split)
    new = vilex2.load(split) if flag == "vilex2" else None
    out, kinds = [], Counter()
    for q in qs:
        a = base.rewrite(q["question"])
        if new is None:
            if a["changes"] or a["ambiguous"]:
                out.append(q["id"])
                kinds.update(k for _, _, k in a["changes"])
            continue
        b = new.rewrite(q["question"])
        if a["text"] != b["text"] or a["ambiguous"] != b["ambiguous"]:
            out.append(q["id"])
            seen = {c for c in a["changes"]}
            kinds.update(k for c in b["changes"] if c not in seen for k in [c[2]])
    return out, kinds


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("split")
    ap.add_argument("--flag", choices=["vilex", "vilex2"], default="vilex2")
    ap.add_argument("--ids", default="", help="restrict to these ids (file.json or file.json:key)")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    ids = ab.read_ids(args.ids) if args.ids else None
    out, kinds = changed(args.split, args.flag, ids)
    n_all = len(ids) if ids is not None else len(ab.read_jsonl(os.path.join(args.split, "questions.jsonl")))
    print(f"{len(out)}/{n_all} questions change under --{args.flag}: " + " · ".join(f"{k} {n}" for k, n in kinds.most_common()))
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"rule": f"tv_changed_ids.py {args.split} --flag {args.flag}" + (f" --ids {args.ids}" if args.ids else ""),
                       "ids": out, "kinds": dict(kinds)}, f, indent=0, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
