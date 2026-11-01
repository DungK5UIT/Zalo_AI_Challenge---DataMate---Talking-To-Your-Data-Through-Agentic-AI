"""Build <root>/train_ho (the 10 held-out shops of the distillation, as colab_sft.sh does) from <root>/train/train.

    python scripts/holdout_split.py <root> [--shops biz_104,...]
"""
import argparse
import json
import os
import shutil
import sys

HOLDOUT = "biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130"


def build(root, shops=HOLDOUT):
    keep = set(shops.split(","))
    src, dst = os.path.join(root, "train", "train"), os.path.join(root, "train_ho")
    os.makedirs(os.path.join(dst, "data"), exist_ok=True)
    for f in ("calendar.csv", "rulebook.md"):
        shutil.copy(os.path.join(src, f), dst)
    n = 0
    with open(os.path.join(src, "questions.jsonl"), encoding="utf-8") as f, \
            open(os.path.join(dst, "questions.jsonl"), "w", encoding="utf-8") as g:
        for l in f:
            if l.strip() and json.loads(l)["business_id"] in keep:
                g.write(l if l.endswith("\n") else l + "\n")
                n += 1
    for b in sorted(keep):
        if not os.path.exists(os.path.join(dst, "data", b)):
            shutil.copytree(os.path.join(src, "data", b), os.path.join(dst, "data", b))
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--shops", default=HOLDOUT)
    args = ap.parse_args(argv)
    print(f"train_ho: {build(args.root, args.shops)} questions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
