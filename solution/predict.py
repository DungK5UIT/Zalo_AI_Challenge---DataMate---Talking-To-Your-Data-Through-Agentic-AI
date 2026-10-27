"""Answer every question of a split and write submission.jsonl + one log per question.

    python predict.py --split ../public_test/public_test --out ../result
    python predict.py --split ../train/train --out ../runs/v0 --per-biz 5      # quick dev sample

Answers are appended as soon as they are produced and already-answered ids are skipped, so a run that is
stopped can be resumed and a time-limit kill keeps everything written so far.
"""
import argparse
import json
import os
import random
from collections import defaultdict

from datamate import agent
from datamate.loader import load_cached, profile


def _read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, help="dir with data/, rulebook.md, calendar.csv, questions.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.environ.get("DATAMATE_CACHE", "/tmp/datamate_cache"))
    ap.add_argument("--per-biz", type=int, default=0, help="dev: sample N questions per business (0 = all)")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    questions = _read_jsonl(os.path.join(args.split, "questions.jsonl"))
    if args.per_biz:
        by = defaultdict(list)
        for q in questions:
            by[q["business_id"]].append(q)
        rng = random.Random(args.seed)
        questions = [q for b in sorted(by) for q in rng.sample(by[b], min(args.per_biz, len(by[b])))]
    questions.sort(key=lambda q: q["business_id"])  # load each business once
    with open(os.path.join(args.split, "rulebook.md"), encoding="utf-8") as f:
        rulebook = f.read()
    calendar = os.path.abspath(os.path.join(args.split, "calendar.csv"))

    os.makedirs(os.path.join(args.out, "logs"), exist_ok=True)
    sub_path = os.path.join(args.out, "submission.jsonl")
    done = {r["id"] for r in _read_jsonl(sub_path)} if os.path.exists(sub_path) else set()
    llm = agent.LLM()
    businesses = {}
    with open(sub_path, "a", encoding="utf-8") as sub:
        for i, q in enumerate(questions):
            if q["id"] in done:
                continue
            b = q["business_id"]
            if b not in businesses:
                bdir = os.path.join(args.split, "data", b)
                pk, tables = load_cached(bdir, args.cache)
                readme_path = os.path.join(bdir, "README.md")
                readme = open(readme_path, encoding="utf-8").read() if os.path.exists(readme_path) else ""
                businesses = {b: {"pickle": os.path.abspath(pk), "readme": readme, "profile": profile(tables)}}
            rec, log = agent.answer(llm, q, businesses[b], rulebook, calendar)
            sub.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sub.flush()
            with open(os.path.join(args.out, "logs", q["id"] + ".json"), "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=1, default=str)
            print(f"[{i + 1}/{len(questions)}] {q['id']} {b} {rec['type']} "
                  f"{json.dumps(rec.get('answer'), ensure_ascii=False)[:60]} {log['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
