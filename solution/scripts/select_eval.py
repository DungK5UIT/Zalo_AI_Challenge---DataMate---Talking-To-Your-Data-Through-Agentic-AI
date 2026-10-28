"""Experiment E2: re-decide saved runs with the answer selector on ambiguous questions only (needs the LLM server).

    python scripts/select_eval.py --split ../train/train --runs ../runs/e18_Qwen3-14B --samples 6 --min-votes 3 \
        --out ../runs/e2_dev_r1
    # pool shards / runs: their attempts vote together, as in rebuild_submission.py
    python scripts/select_eval.py --split ../public_test/public_test --runs ../runs/p21_* ../runs/p22_* \
        --samples 12 --min-votes 6 --out ../runs/e2_pub_r1

Writes <out>/selection.jsonl (one line per question: route, choice, reply, vote and selector decisions),
<out>/submission_vote.jsonl and <out>/submission_e2.jsonl. No reference answer is read here.
--dump-contexts writes the generation prompt of every routed question (no LLM; the shop files are then not needed
on the GPU machine) and --contexts reads it back.
"""
import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import agent, entities, prompt, selector, semantic  # noqa: E402
from datamate.loader import load_cached, profile  # noqa: E402


def _read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def pooled(run_dirs):
    """{id: log with the attempts of every run} (unrecorded verdicts kept from the first run that has one)."""
    out = {}
    for d in run_dirs:
        for name in sorted(os.listdir(os.path.join(d, "logs"))):
            with open(os.path.join(d, "logs", name), encoding="utf-8") as f:
                log = json.load(f)
            if "question" not in log:  # a question whose worker crashed: nothing to pool
                continue
            cur = out.setdefault(log["id"], {k: log.get(k) for k in ("id", "business_id", "question", "unrecorded")})
            cur.setdefault("attempts", []).extend(log.get("attempts") or [])
            cur["unrecorded"] = cur["unrecorded"] or log.get("unrecorded")
    return out


def business(split, b, cache):
    """README, raw profile, standard-table profile and name vocabulary: the context the generation prompt had."""
    bdir = os.path.join(split, "data", b)
    _, tables = load_cached(bdir, cache)
    readme_path = os.path.join(bdir, "README.md")
    readme = open(readme_path, encoding="utf-8").read() if os.path.exists(readme_path) else ""
    biz = {"readme": readme, "profile": profile(tables), "sem_profile": "", "vocab": None}
    try:
        sem = semantic.build(tables, readme)
    except Exception as e:  # the generation prompt had no standard tables either
        print(f"[semantic] {b} failed: {type(e).__name__}: {e}", flush=True)
        sem = {}
    if sem:
        biz.update(sem_profile=semantic.profile(sem), vocab=entities.vocab(sem))
    return biz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--samples", type=int, required=True, help="attempts per question in the pooled runs")
    ap.add_argument("--min-votes", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default="/tmp/datamate_cache")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--dump-contexts", help="write {id: user prompt} of the routed questions here and stop")
    ap.add_argument("--contexts", help="user prompts written by --dump-contexts (instead of the shop files)")
    args = ap.parse_args()

    qs = {q["id"]: q for q in _read_jsonl(os.path.join(args.split, "questions.jsonl"))}
    logs = pooled(args.runs)
    with open(os.path.join(args.split, "rulebook.md"), encoding="utf-8") as f:
        system = prompt.system_prompt(f.read())
    todo = sorted((i for i in logs if i in qs), key=lambda i: (qs[i]["business_id"], i))
    routed_biz = {qs[i]["business_id"] for i in todo if not logs[i]["unrecorded"] and selector.route(
        selector.groups(logs[i]["attempts"], qs[i]["question"]), args.min_votes)}
    if args.contexts:
        with open(args.contexts, encoding="utf-8") as f:
            contexts = json.load(f)
    else:
        businesses = {b: business(args.split, b, args.cache) for b in sorted(routed_biz)}
        contexts = {}
        for i in todo:
            q, biz = qs[i], businesses.get(qs[i]["business_id"])
            if biz and not logs[i]["unrecorded"] and selector.route(selector.groups(logs[i]["attempts"], q["question"]),
                                                                     args.min_votes):
                contexts[i] = prompt.user_prompt(biz["readme"], biz["profile"], q["question"], q["as_of_date"],
                                                 biz["sem_profile"], entities.hint_text(q["question"], biz["vocab"]))
    if args.dump_contexts:
        with open(args.dump_contexts, "w", encoding="utf-8", newline="\n") as f:
            json.dump(contexts, f, ensure_ascii=False)
        print(f"{len(contexts)} routed prompts -> {args.dump_contexts}")
        return
    os.makedirs(args.out, exist_ok=True)
    llm, lock, rows = agent.LLM(), threading.Lock(), {}

    def work(i):
        q, log = qs[i], logs[i]
        t0 = time.time()
        if log["unrecorded"]:  # decided before the LLM; the selector never sees these
            rec = {"type": "unanswerable", "reason": f"the shop's files do not record {log['unrecorded']}"}
            row = {"routed": None, "vote": rec, "e2": rec}
        else:
            vote = selector.baseline(log["attempts"], q["question"], args.min_votes)
            grps = selector.groups(log["attempts"], q["question"])
            if selector.route(grps, args.min_votes):
                msgs = [{"role": "system", "content": system}, {"role": "user", "content": contexts[i]}]
                try:
                    rec, slog = selector.select(llm, msgs, log["attempts"], q["question"], args.samples,
                                                args.min_votes)
                except Exception as e:  # server error: the vote decides, as without E2
                    rec, slog = vote, {"routed": "error", "fallback": f"{type(e).__name__}: {e}"}
            else:
                rec, slog = vote, {"routed": None}
            row = {**slog, "vote": vote, "e2": rec}
        row = {"id": i, "business_id": q["business_id"], **row, "elapsed_s": round(time.time() - t0, 2)}
        with lock:
            rows[i] = row
            if row.get("routed"):
                print(f"[{len(rows)}/{len(todo)}] {i} {row['routed']} choice={row.get('choice')} "
                      f"{row['elapsed_s']}s", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(work, todo))
    with open(os.path.join(args.out, "selection.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for i in todo:
            f.write(json.dumps(rows[i], ensure_ascii=False, default=str) + "\n")
    for key in ("vote", "e2"):
        with open(os.path.join(args.out, f"submission_{key}.jsonl"), "w", encoding="utf-8", newline="\n") as f:
            for i in todo:
                f.write(json.dumps({"id": i, **(rows[i][key] or {"type": "abstain"})}, ensure_ascii=False) + "\n")
    n = sum(1 for r in rows.values() if r.get("routed"))
    print(f"{len(todo)} questions, {n} routed -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
