"""Fine-tuning data from a teacher model's runs on the TRAINING split (distillation; never on test data, Rule 6).

    python scripts/sft_data.py ../train/train ../runs/t38_0 ../runs/t38_1 --out ../work/sft_t38.jsonl

For every training question, each sample of the teacher whose final answer is correct (scored against
answers.jsonl) gives one chat example: the generation prompt the agent sends, then the teacher's code as the reply.
A sample that needed a repair gives the repair turn instead (the failed code and its error, then the fixed code).
At most --per-question distinct programs per question, so easy questions do not dominate.
--vilex2: the prompt is the one predict.sh sends (--vilex --vilex2: the rewritten question and merged hints under the
question line), so the student trains on what it will see.  --primary-first: the first run dir is the student's own
run; its correct programs (at most --primary-per-question) are used, and the later (teacher) runs are read only for
the questions where the student has none (on-policy self-distillation with the teacher filling the gaps).
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import agent, prompt, vilex2  # noqa: E402
from datamate.agent import month_answer, normalise  # noqa: E402
from datamate.score import is_correct  # noqa: E402
from predict import prepare_business  # noqa: E402


def _reply(code):
    return f"```python\n{code}\n```"


def examples(msgs, attempts, question, ref, per_question):
    """Chat examples from the correct samples of one question (attempts grouped by seed, in order)."""
    by_seed = defaultdict(list)
    for a in attempts:
        by_seed[a["seed"]].append(a)
    out, seen = [], set()
    for seed in sorted(by_seed):
        turns = by_seed[seed]
        last = turns[-1]
        if last.get("error") or last.get("answer") is None or not last.get("code"):
            continue
        rec = normalise(last["answer"])
        rec = month_answer(rec, question) if rec is not None else None
        if rec is None or not is_correct(rec, ref) or last["code"] in seen:
            continue
        seen.add(last["code"])
        conv = list(msgs)
        for t in turns[:-1]:  # failed tries of this sample, each followed by the repair request
            conv += [{"role": "assistant", "content": _reply(t.get("code") or "")},
                     {"role": "user", "content": prompt.repair_prompt(t.get("code") or "", t.get("stdout") or "",
                                                                      t.get("error") or "")}]
        out.append(conv + [{"role": "assistant", "content": _reply(last["code"])}])
        if len(out) >= per_question:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", help="training split dir (questions.jsonl, answers.jsonl, rulebook.md, data/)")
    ap.add_argument("runs", nargs="+", help="teacher run dirs with logs/")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default="/tmp/dm_cache")
    ap.add_argument("--per-question", type=int, default=2)
    ap.add_argument("--vilex2", action="store_true", help="build the prompt with --vilex --vilex2 (predict.sh)")
    ap.add_argument("--primary-first", action="store_true",
                    help="runs[0] is the student's own run: later runs only fill the questions it never got right")
    ap.add_argument("--primary-per-question", type=int, default=1, help="cap for runs[0] under --primary-first")
    args = ap.parse_args()

    def jl(p):
        with open(p, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    qs = {q["id"]: q for q in jl(os.path.join(args.split, "questions.jsonl"))}
    refs = {r["id"]: r for r in jl(os.path.join(args.split, "answers.jsonl"))}
    with open(os.path.join(args.split, "rulebook.md"), encoding="utf-8") as f:
        rulebook = f.read()
    logs = defaultdict(list)
    for k, run in enumerate(args.runs):
        for p in glob.glob(os.path.join(run, "logs", "*.json")):
            with open(p, encoding="utf-8") as f:
                lg = json.load(f)
            if lg.get("attempts") and lg["id"] in qs:
                lg["_primary"] = k == 0
                logs[qs[lg["id"]]["business_id"]].append(lg)
    lex = vilex2.load(args.split) if args.vilex2 else None
    n_q = n_ex = n_primary = 0
    with open(args.out, "w", encoding="utf-8", newline="\n") as fo:
        for b in sorted(logs):
            biz = prepare_business(os.path.join(args.split, "data", b), args.cache)
            if biz is None:
                continue
            covered = set()                                   # questions the primary run already answered correctly
            for lg in logs[b]:
                q = qs[lg["id"]]
                if args.primary_first and not lg["_primary"] and q["id"] in covered:
                    continue
                vx = agent.vilex_view(lex, q["question"]) if lex is not None else None
                cap = args.primary_per_question if args.primary_first and lg["_primary"] else args.per_question
                ex = examples(agent.messages(q, biz, rulebook, vx=vx), lg["attempts"], q["question"], refs[q["id"]], cap)
                if ex and lg["_primary"]:
                    covered.add(q["id"])
                    n_primary += len(ex)
                n_q += bool(ex)
                n_ex += len(ex)
                for conv in ex:
                    fo.write(json.dumps({"id": q["id"], "business_id": b, "messages": conv}, ensure_ascii=False) + "\n")
            print(f"{b}: {len(logs[b])} questions, examples so far {n_ex}", flush=True)
    print(f"{n_ex} examples from {n_q} questions ({n_primary} from the primary run) -> {args.out}")


if __name__ == "__main__":
    main()
