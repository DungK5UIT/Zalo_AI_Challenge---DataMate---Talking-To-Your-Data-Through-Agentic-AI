"""Build datamate/vilex_vocab.json: the accented words and pairs of accented words of the TRAIN questions, with
counts, in first-seen order (datamate/vilex.py). Train data only; never run it on a test split.

    python scripts/build_vilex_vocab.py ../train/train/questions.jsonl [--exclude-shops biz_104,...] [--out PATH]

--exclude-shops leaves out the questions of some shops (to measure how much the held-out shops' own questions help).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import vilex  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("questions")
    ap.add_argument("--exclude-shops", default="")
    ap.add_argument("--out", default=vilex.VOCAB_PATH)
    args = ap.parse_args(argv)
    skip = set(filter(None, args.exclude_shops.split(",")))
    with open(args.questions, encoding="utf-8") as f:
        qs = [json.loads(l) for l in f if l.strip()]
    qs = [q["question"] for q in qs if q["business_id"] not in skip]
    entries = vilex.question_entries(qs)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"source": "train questions" + (f" without {sorted(skip)}" if skip else ""), "questions": len(qs),
                   "entries": entries}, f, ensure_ascii=False, indent=0)
        f.write("\n")
    print(f"{len(qs)} questions -> {len(entries)} entries -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
