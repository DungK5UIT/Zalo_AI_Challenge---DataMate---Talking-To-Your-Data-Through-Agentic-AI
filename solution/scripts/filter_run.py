"""A run dir restricted to some of its questions (submission.jsonl + logs/ + logs/full/), e.g. to mix only the questions
whose prompt a flag still changes after the flag was fixed (scripts/mix_runs.py takes the result as --new). No LLM.

    python scripts/filter_run.py ../runs/tv2_all --ids ../work/tv2b_ids.json:all.changed --drop ../work/tv2b_ids.json:all.rerun --out ../runs/tv2_keep_all

--ids / --drop: file.json or file.json:key (key may be dotted, e.g. all.changed), or a .jsonl with an "id" field.
"""
import argparse
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scripts.ab as ab  # noqa: E402


def read_ids(spec):
    path, _, key = spec.partition(":")
    if not key:
        return set(ab.read_ids(path))
    with open(path, encoding="utf-8") as f:
        obj = json.load(f)
    for k in key.split("."):
        obj = obj[k]
    return set(obj)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--ids", required=True)
    ap.add_argument("--drop", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    keep = read_ids(args.ids) - (read_ids(args.drop) if args.drop else set())
    os.makedirs(os.path.join(args.out, "logs"), exist_ok=True)
    n = 0
    with open(os.path.join(args.run, "submission.jsonl"), encoding="utf-8") as f, \
            open(os.path.join(args.out, "submission.jsonl"), "w", encoding="utf-8", newline="\n") as g:
        for line in f:
            if line.strip() and json.loads(line)["id"] in keep:
                g.write(line if line.endswith("\n") else line + "\n")
                n += 1
    for sub in ("", "full"):
        src = os.path.join(args.run, "logs", sub)
        if not os.path.isdir(src):
            continue
        dst = os.path.join(args.out, "logs", sub)
        os.makedirs(dst, exist_ok=True)
        for fn in os.listdir(src):
            if fn.startswith("q_") and fn.split(".")[0] in keep:
                shutil.copy2(os.path.join(src, fn), os.path.join(dst, fn))
    for fn in ("manifest.json",):
        if os.path.exists(os.path.join(args.run, fn)):
            shutil.copy2(os.path.join(args.run, fn), os.path.join(args.out, fn))
    print(f"{args.out}: {n} of {len(keep)} wanted questions kept from {args.run}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
