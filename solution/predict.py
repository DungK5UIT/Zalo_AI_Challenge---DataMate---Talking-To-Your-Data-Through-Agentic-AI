"""Answer every question of a split and write submission.jsonl + one log per question.

    python predict.py --split ../public_test/public_test --out ../result
    python predict.py --split ../train/train --out ../runs/v0 --per-biz 5      # quick dev sample

Answers are appended as soon as they are produced and already-answered ids are skipped, so a run that is
stopped can be resumed and a time-limit kill keeps everything written so far.
"""
import argparse
import json
import os
import pickle
import random
import re
import sys
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from datamate import agent, fulllog, manifest
from datamate import card, entities, normalize, rulebook as rb, selector, semantic, unrecorded, vilex, vilex2
from datamate.loader import load_cached, profile


def _read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


SELECT_ROUTES = {"off": (), "split": ("split vote",), "all": selector.ROUTES}


def prior_attempts(run_dir, qid):
    """P4 (--mix-from): the attempt logs of question qid in a finished run, or None when it has none."""
    if not run_dir:
        return None
    path = os.path.join(run_dir, "logs", qid + ".json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        lg = json.load(f)
    return lg.get("attempts") or None


def read_ids(spec):
    """Question ids named by --ids: 'file.json' (a list, or a dict of lists: every list), 'file.json:key' (one list
    of that dict), 'file.jsonl' (its id fields) or 'id1,id2'."""
    m = re.match(r"^(.*\.jsonl?)(?::(\w+))?$", spec)  # the key after the extension (a drive letter also has ':')
    path, key = (m[1], m[2] or "") if m else ("", "")
    if path.endswith(".jsonl"):
        return {r["id"] for r in _read_jsonl(path)}
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            lists = [d[key]] if key else [v for v in d.values() if isinstance(v, list)]
            return {i for v in lists for i in v}
        return set(d)
    return {i.strip() for i in spec.split(",") if i.strip()}


def prepare_business(bdir, cache):
    """What the agent needs about one shop (cleaned tables pickle, README, profiles, standard tables), or None
    when its files cannot be loaded (its questions then abstain instead of the whole run failing)."""
    b = os.path.basename(os.path.normpath(bdir))
    try:
        pk, tables = load_cached(bdir, cache)
    except Exception as e:
        print(f"[load] {b} failed: {type(e).__name__}: {e}", flush=True)
        return None
    readme_path = os.path.join(bdir, "README.md")
    readme = open(readme_path, encoding="utf-8").read() if os.path.exists(readme_path) else ""
    biz = {"pickle": os.path.abspath(pk), "readme": readme, "profile": profile(tables),
           "recorded": unrecorded.recorded(tables)}
    try:  # standard sales tables L / O / X, built once per shop
        sem = semantic.build(tables, readme)
    except Exception as e:  # the agent then works on the raw tables only
        print(f"[semantic] {b} failed: {type(e).__name__}: {e}", flush=True)
        sem = {}
    biz["unread"] = semantic.unread(sem)
    if biz["unread"]:
        print(f"[semantic] {b}: no sales or repair table recognised (--abstain-unread leaves its questions)", flush=True)
    if sem:
        sp = os.path.abspath(os.path.join(cache, b + ".sem.pkl"))
        with open(sp, "wb") as f:
            pickle.dump(sem, f)
        biz.update(semantic=sp, sem_profile=semantic.profile(sem), ranges=unrecorded.data_ranges(sem),
                   vocab=entities.vocab(sem))
    try:  # data card: capability list (unrecorded) + compact table profile (prompt), E1.2
        biz["caps"], biz["card"] = card.build(sem, tables, readme)
    except Exception as e:
        print(f"[card] {b} failed: {type(e).__name__}: {e}", flush=True)
    return biz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, help="dir with data/, rulebook.md, calendar.csv, questions.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.environ.get("DATAMATE_CACHE", "/tmp/datamate_cache"))
    ap.add_argument("--per-biz", type=int, default=0, help="dev: sample N questions per business (0 = all)")
    ap.add_argument("--ids", default="", help="answer only these question ids: a .json list / {key: list} (all keys, "
                                             "or key:name for one), a .jsonl with an id field, or a comma list")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--samples", type=int, default=1, help="code samples per question (majority vote)")
    ap.add_argument("--min-votes", type=int, default=1, help="abstain unless this many samples agree")
    ap.add_argument("--early-stop", action="store_true",
                    help="stop sampling a question once more samples cannot change its vote (same answers, faster)")
    ap.add_argument("--workers", type=int, default=1, help="questions answered in parallel (LLM server batches)")
    ap.add_argument("--shard", default="", help="i/n: answer only part i of n (split a run over machines)")
    ap.add_argument("--select", choices=["off", "split", "all"], default="off",
                    help="answer selector on split votes only, or also on votes that abstain (turns --early-stop off)")
    ap.add_argument("--lone", action="store_true",
                    help="below --min-votes, answer when all valid samples agree (turns --early-stop off)")
    ap.add_argument("--zero-unanimous", action="store_true",
                    help="keep a gated zero / empty answer when >= --min-votes samples gave it and none gave anything else")
    ap.add_argument("--verify", action="store_true",
                    help="E1.1: a gated or failing sample gets a data diagnosis and one repair round (verify.py)")
    ap.add_argument("--caps", action="store_true",
                    help="E1.2: unanswerable when the question needs a capability the shop's files lack (card.py)")
    ap.add_argument("--card", action="store_true", help="E1.2: show the shop's data card in the prompt")
    ap.add_argument("--vilex", action="store_true",
                    help="the prompt also shows the question with chat / dialect / typo words spelled out, the words "
                         "with two readings, and the hints of the rewritten question (datamate/vilex.py; vocabulary = "
                         "this split's rulebook + READMEs + datamate/vilex_vocab.json built from train questions)")
    ap.add_argument("--vilex2", action="store_true",
                    help="--vilex plus tiers 1-2 of datamate/vilex2.py (NFC, VNI, tone placement / i-y, English words, "
                         "number words and slang money as digits, more dialect words); implies --vilex")
    ap.add_argument("--structure", action="store_true",
                    help="the prompt also shows a few 'Question structure' lines read from the question's grammar "
                         "(datamate/structure.py: answer kind, thresholds, comparison, negation, 'hay', hedges)")
    ap.add_argument("--plan", action="store_true",
                    help="E1.4: the code starts with comment lines fixing level / period / filters / unit / type")
    ap.add_argument("--normalize", action="store_true",
                    help="N1: the prompt also shows the question with chat words spelled out (normalize.py)")
    ap.add_argument("--abstain-unread", action="store_true",
                    help="C2: abstain on every question of a shop whose sales / repair tables were not recognised "
                         "(semantic.unread): guessing on raw tables scored 5/73 on a renamed-column shop")
    ap.add_argument("--abstain-rule-mismatch", type=float, default=0.0, metavar="SHARE",
                    help="abstain on every question when the split's rulebook lacks at least this share of the lines "
                         "of the closest known rulebook (rulebook.diff removed_share; 0 = off). The deterministic "
                         "layer and the fine-tuned model follow the known rules: on the 2026-11-20 private split "
                         "(share 0.98) they answered ~5 of 54 questions right, train vs public is 0.07")
    ap.add_argument("--plan-gate", action="store_true",
                    help="P1/P2: after the first half of the samples, a hard question (samples disagree / fail / gated, "
                         "ambiguous wording, raw tables) gets one planner call and the other half is written from the "
                         "planner's prompt (plangate.py, planner.py; turns --early-stop off)")
    ap.add_argument("--plan-vote", choices=["table", "pool"], default="table",
                    help="P3: with --plan-gate, 'table' = two-group decision (unanimous groups win, two different "
                         "unanimous groups abstain), 'pool' = the ordinary vote over all samples")
    ap.add_argument("--hard-branch", choices=["planner", "harness", "both"], default="planner",
                    help="H3: with --plan-gate, what a gated question's second half runs: the planner's prompt, "
                         "harness.py tool runs, or harness runs that also get the planner's frame")
    ap.add_argument("--branch-samples", type=int, default=0,
                    help="H5: with --plan-gate, a gated question is re-sampled this many times on the hard branch and "
                         "decided by those samples alone (the first half only serves the gate)")
    ap.add_argument("--mix-from", default="",
                    help="P4: a finished run dir; each question's first-half samples are reused from its logs/<id>.json "
                         "instead of being generated (with --plan-gate only the planner half costs GPU time)")
    ap.add_argument("--full-log", action="store_true",
                    help="also write <out>/logs/full/<id>.json.gz: every LLM call with its complete prompt and reply, "
                         "every program run with its complete output (fulllog.py)")
    args = ap.parse_args()

    questions = _read_jsonl(os.path.join(args.split, "questions.jsonl"))
    if args.ids:
        keep = read_ids(args.ids)
        questions = [q for q in questions if q["id"] in keep]
    if args.per_biz:
        by = defaultdict(list)
        for q in questions:
            by[q["business_id"]].append(q)
        rng = random.Random(args.seed)
        questions = [q for b in sorted(by) for q in rng.sample(by[b], min(args.per_biz, len(by[b])))]
    if args.shard:  # "i/n": this machine answers the businesses of part i (whole businesses, balanced by count)
        i, n = map(int, args.shard.split("/"))
        counts = defaultdict(int)
        for q in questions:
            counts[q["business_id"]] += 1
        load, part = [0] * n, {}
        for b in sorted(counts, key=lambda b: (-counts[b], b)):
            k = load.index(min(load))
            part[b], load[k] = k, load[k] + counts[b]
        questions = [q for q in questions if part[q["business_id"]] == i]
    questions.sort(key=lambda q: q["business_id"])  # load each business once
    with open(os.path.join(args.split, "rulebook.md"), encoding="utf-8") as f:
        rulebook = f.read()
    calendar = os.path.abspath(os.path.join(args.split, "calendar.csv"))

    os.makedirs(os.path.join(args.out, "logs"), exist_ok=True)
    # rules of this split that no rulebook seen in development has: logged, shown to the model under their own
    # heading; with ABSTAIN_ON_RULE_DIFF=1 a question that visibly concerns one of them is left unanswered
    rule_diff = rb.report(rulebook, os.path.join(args.out, "logs", "_rulebook_diff.json"))
    new_rules = rb.render(rule_diff["added"])
    abstain_on_diff = os.environ.get("ABSTAIN_ON_RULE_DIFF", "0") == "1"
    print(f"[rulebook] closest known: {rule_diff['closest']}; new lines in sections "
          f"{ {k: len(v) for k, v in rule_diff['added'].items()} }; removed "
          f"{ {k: len(v) for k, v in rule_diff['removed'].items()} }; new sections {rule_diff['new_sections']}"
          f"{'; ABSTAIN_ON_RULE_DIFF on' if abstain_on_diff else ''}", flush=True)
    mismatch = 0 < args.abstain_rule_mismatch <= rule_diff["removed_share"]
    print(f"[rulebook] {rule_diff['removed_share']:.0%} of the closest known rulebook's lines are gone"
          f"{' >= --abstain-rule-mismatch: every question abstains' if mismatch else ''}", flush=True)
    sub_path = os.path.join(args.out, "submission.jsonl")
    done = {r["id"] for r in _read_jsonl(sub_path)} if os.path.exists(sub_path) else set()
    llm = agent.LLM()
    todo = [q for q in questions if q["id"] not in done]
    manifest.start(args.out, sys.argv, args.split, len(questions), args.ids, llm,
                   extra={"already_done": len(done), "todo": len(todo)})
    businesses = {}
    for b in sorted({q["business_id"] for q in todo}):  # load/clean each business once, before the threads start
        biz = prepare_business(os.path.join(args.split, "data", b), args.cache)
        if biz is not None:
            if args.normalize:
                biz["norm_vocab"] = normalize.vocabulary(rulebook, biz["readme"])
            businesses[b] = biz
    lex = vilex2.load(args.split) if args.vilex2 else vilex.load(args.split) if args.vilex else None
    lock, n_done = threading.Lock(), [0]

    def work(q):
        hit = rb.touches(q["question"], rule_diff["added"]) if abstain_on_diff else None
        unread = args.abstain_unread and businesses.get(q["business_id"], {}).get("unread")
        trace = fulllog.Trace(q["id"]) if args.full_log else None
        try:
            if mismatch or hit or unread:
                rec = {"id": q["id"], "type": "abstain"}
                why = ("rule_mismatch", rule_diff["removed_share"]) if mismatch else \
                    ("rule_diff", hit) if hit else ("unread", True)
                log = {"id": q["id"], "business_id": q["business_id"], "question": q["question"],
                       why[0]: why[1], "final": rec, "elapsed_s": 0}
            else:
                rec, log = agent.answer(llm, q, businesses[q["business_id"]], rulebook, calendar,
                                        samples=args.samples, min_votes=args.min_votes,
                                        early_stop=args.early_stop, select_routes=SELECT_ROUTES[args.select],
                                        lone=args.lone, new_rules=new_rules, verify=args.verify,
                                        use_caps=args.caps, use_card=args.card, plan=args.plan,
                                        zero_unanimous=args.zero_unanimous, trace=trace,
                                        plan_gate=args.plan_gate, plan_vote=args.plan_vote,
                                        prior=prior_attempts(args.mix_from, q["id"]),
                                        hard_branch=args.hard_branch, branch_samples=args.branch_samples,
                                        vilex=lex, structure=args.structure)
        except Exception as e:  # one broken question (LLM timeout, bad data) must not stop the other answers
            rec = {"id": q["id"], "type": "abstain"}
            log = {"id": q["id"], "final": rec, "error": f"{type(e).__name__}: {e}", "elapsed_s": None}
        if trace is not None:
            try:
                fulllog.write(args.out, trace)
            except OSError as e:  # a full log that cannot be written must not cost the answer
                print(f"[full-log] {q['id']}: {type(e).__name__}: {e}", flush=True)
        with open(os.path.join(args.out, "logs", q["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=1, default=str)
        with lock:
            sub.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sub.flush()
            n_done[0] += 1
            print(f"[{n_done[0]}/{len(todo)}] {q['id']} {q['business_id']} {rec['type']} "
                  f"{json.dumps(rec.get('answer'), ensure_ascii=False)[:60]} votes={log.get('votes')} "
                  f"{log['elapsed_s']}s", flush=True)

    try:
        with open(sub_path, "a", encoding="utf-8") as sub, ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(work, todo))  # list() re-raises the first worker exception
    finally:
        manifest.finish(args.out, n_done[0], len(todo))


if __name__ == "__main__":
    main()
