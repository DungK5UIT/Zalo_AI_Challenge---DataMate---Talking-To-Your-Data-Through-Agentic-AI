"""P4 data: KHỚP synthetic samples -> chat examples with EXACTLY the prompt the student sees at run time.

    python -m tools.xuong.sft_export work/xuong/corpus --split train_syn --out work/xuong/sft_syn.jsonl
    python -m tools.xuong.sft_export work/xuong/corpus --split dev_unseen_composition --out work/xuong/sft_dev_comp.jsonl

The prompt is `agent.messages(q, biz, rulebook, vx=vilex_view(lex, question))` with the vilex2 lexicon built from the
split directory (its rulebook + the synthetic shop READMEs), i.e. the `--vilex --vilex2` path of predict.sh that
scripts/sft_data.py --vilex2 also uses. The reply is the oracle-matching program in a ```python block.
Records: {"id", "business_id", "messages", "skeleton_hash", "split", "surface_family"} (sft_train reads the first three).
"""
import argparse
import json
import os
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solution"))
from datamate import agent, vilex2  # noqa: E402
from .validator import MATCH, prepare  # noqa: E402  (content-addressed: reuses the corpus loader cache)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus")
    ap.add_argument("--split", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--max-per-skeleton", type=int, default=None)
    ap.add_argument("--max-unanswerable-share", type=float, default=None,
                    help="keep every answerable sample and a seeded random subset of unanswerable ones up to this share "
                         "(train labels: 2.3%% unanswerable; the synthetic books leave many fields unrecorded)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--style", choices=["student", "verified"], default="student",
                    help="student: the short student-style program (student_pass.py, must also match the oracle); "
                         "verified: the defensive compiler program")
    args = ap.parse_args()
    corpus = Path(args.corpus).resolve()
    split_dir = corpus / "splits" / args.split
    source = corpus / ("samples_student.jsonl" if args.style == "student" else "samples.jsonl")
    samples = [json.loads(l) for l in source.read_text(encoding="utf-8").splitlines()]
    samples = [s for s in samples if s["split"] == args.split and s["status"] == MATCH]
    if args.style == "student":
        n0 = len(samples)
        samples = [dict(s, program=s["program_student"]) for s in samples if s["student_status"] == MATCH]
        print(f"student-style programs: {len(samples)} of {n0} matched samples also match with the short program")
    if args.max_unanswerable_share is not None:
        ans = [s for s in samples if s["answer_type"] != "unanswerable"]
        una = sorted((s for s in samples if s["answer_type"] == "unanswerable"), key=lambda r: r["sample_id"])
        k = min(len(una), int(args.max_unanswerable_share / (1 - args.max_unanswerable_share) * len(ans)))
        keep = random.Random(args.seed).sample(una, k)
        print(f"unanswerable: kept {k} of {len(una)} (answerable {len(ans)})")
        samples = ans + keep
    rulebook = (split_dir / "rulebook.md").read_text(encoding="utf-8")
    lex = vilex2.load(str(split_dir))
    cache = args.cache or str(corpus / "cache")
    per_skeleton, n, biz_cache = {}, 0, {}
    with open(args.out, "w", encoding="utf-8", newline="\n") as fo:
        for s in sorted(samples, key=lambda r: r["sample_id"]):
            if args.max_per_skeleton and per_skeleton.get(s["skeleton_hash"], 0) >= args.max_per_skeleton:
                continue
            bid = s["projection_id"]
            if bid not in biz_cache:
                biz_cache[bid] = prepare(split_dir / "data" / bid, cache)
            biz = biz_cache[bid]
            if biz is None:
                continue
            q = {"id": s["sample_id"], "business_id": bid, "question": s["question"], "as_of_date": s["as_of_date"]}
            vx = agent.vilex_view(lex, q["question"])
            msgs = agent.messages(q, biz, rulebook, vx=vx) + [{"role": "assistant", "content": f"```python\n{s['program'].rstrip()}\n```"}]
            fo.write(json.dumps({"id": q["id"], "business_id": bid, "messages": msgs, "skeleton_hash": s["skeleton_hash"],
                                 "split": args.split, "surface_family": s["surface_family"]}, ensure_ascii=False) + "\n")
            per_skeleton[s["skeleton_hash"]] = per_skeleton.get(s["skeleton_hash"], 0) + 1
            n += 1
    print(f"{n} examples from {len(samples)} matched samples of {args.split} -> {args.out}")


if __name__ == "__main__":
    main()
