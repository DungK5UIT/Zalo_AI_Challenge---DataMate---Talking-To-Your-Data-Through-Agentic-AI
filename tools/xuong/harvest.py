"""Xưởng v2 — gặt (RFT on-policy): a run's own CORRECT programs -> chat examples, byte-for-byte what the model saw.

    python -m tools.xuong.harvest --split work/xuong/corpus_v2/splits/train_syn --run runs/v2_harvest_trainsyn \
        --out work/xuong/rft_student.jsonl --zero-out work/xuong/rft_zero_ids.json

For every question of the split: each sample (seed) whose FIRST attempt ran and whose answer matches the oracle
answer (datamate.score) is a candidate. The example is the exact message list of that LLM call, rebuilt from the
run's full log (logs/full/<id>.json.gz, contents addressed by sha256; the rebuilt list must hash to the call's
prompt_sha256 or it is skipped) + the exact reply. Repaired attempts are never used (the model did not get them
right by itself). Per question at most --per-question distinct programs; questions all samples got right are
"easy" and kept at most --easy-share of the output (they teach nothing new, they only anchor). Questions with no
correct sample go to --zero-out (for the teacher run). A teacher run is harvested the same way (--source teacher).
"""
import argparse
import collections
import gzip
import json
import os
from pathlib import Path
import random
import sys
import types

try:  # harvesting reads logs only; machines without the LLM client still run it
    import openai  # noqa: F401
except ImportError:
    sys.modules["openai"] = types.SimpleNamespace(OpenAI=object)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solution"))
from datamate import score as S  # noqa: E402
from datamate.agent import normalise  # noqa: E402
from datamate.fulllog import prompt_sha256  # noqa: E402


def read_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def full_calls(run, qid):
    """{seed: (messages, reply)} of the FIRST LLM call of each sample, rebuilt from the full log."""
    p = Path(run) / "logs" / "full" / f"{qid}.json.gz"
    if not p.exists():
        return {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        d = json.load(f)
    texts, out = d.get("texts", {}), {}
    for c in d.get("calls", []):
        seed = str(c.get("seed"))
        if seed in out or not str(c.get("stage", "")).startswith("sample"):
            continue
        msgs = c.get("messages") or []
        if isinstance(msgs, str):
            continue
        rebuilt = []
        for m in msgs:
            content = m.get("content") if "content" in m else texts.get(m.get("sha256"))
            if content is None:
                rebuilt = None
                break
            rebuilt.append({"role": m["role"], "content": content})
        if rebuilt is None or prompt_sha256(rebuilt) != c.get("prompt_sha256"):
            out[seed] = None            # cannot prove it is the exact prompt: never used
            continue
        out[seed] = (rebuilt, c.get("reply") or "")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, help="split dir with questions.jsonl / answers.jsonl (oracle answers)")
    ap.add_argument("--run", required=True, nargs="+", help="run dir(s) with logs/*.json and logs/full/")
    ap.add_argument("--out", required=True)
    ap.add_argument("--zero-out", default=None, help="json list of ids no sample got right")
    ap.add_argument("--per-question", type=int, default=2)
    ap.add_argument("--easy-share", type=float, default=0.3)
    ap.add_argument("--max-unanswerable-share", type=float, default=0.08)
    ap.add_argument("--source", default="student")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    refs = {r["id"]: r for r in read_jsonl(Path(a.split) / "answers.jsonl")}
    qs = {q["id"]: q for q in read_jsonl(Path(a.split) / "questions.jsonl")}
    hard, easy, zero, stats = [], [], [], collections.Counter()
    for run in a.run:
        for f in sorted((Path(run) / "logs").glob("*.json")):
            if f.name.startswith("_"):
                continue
            lg = json.loads(f.read_text(encoding="utf-8"))
            qid = lg.get("id")
            if qid not in refs:
                continue
            if "unrecorded" in lg:          # decided before the LLM: nothing to learn from
                stats["pre_llm"] += 1
                continue
            by_seed = collections.defaultdict(list)
            for at in lg.get("attempts", []):
                if "verify" not in at:
                    by_seed[str(at.get("seed"))].append(at)
            right = []
            for seed, ats in by_seed.items():
                first = ats[0]
                ans = normalise(first.get("answer")) if first.get("code") and not first.get("error") else None
                if ans is not None and S.score(ans, refs[qid]) > 0:
                    right.append((seed, first.get("code", "")))
            n = len(by_seed)
            stats[f"correct {len(right)}/{n}"] += 1
            if not right:
                zero.append(qid)
                continue
            calls = full_calls(run, qid)
            seen, picked = set(), []
            for seed, code in right:
                c = calls.get(seed)
                if c is None:
                    stats["no exact prompt"] += 1
                    continue
                key = " ".join(code.split())
                if key in seen:
                    continue
                seen.add(key)
                msgs, reply = c
                picked.append({"id": f"{qid}#{seed}", "business_id": lg.get("business_id"), "source": a.source,
                               "votes_right": f"{len(right)}/{n}", "answer_type": refs[qid].get("type"),
                               "messages": msgs + [{"role": "assistant", "content": reply}]})
                if len(picked) >= a.per_question:
                    break
            (easy if len(right) == n else hard).extend(picked)
    rng = random.Random(a.seed)
    k = int(a.easy_share / (1 - a.easy_share) * len(hard)) if a.easy_share < 1 else len(easy)
    easy = rng.sample(easy, min(k, len(easy)))
    rows = hard + easy
    ans = [r for r in rows if r["answer_type"] != "unanswerable"]
    una = [r for r in rows if r["answer_type"] == "unanswerable"]
    cap = int(a.max_unanswerable_share / (1 - a.max_unanswerable_share) * len(ans))
    rows = ans + rng.sample(una, min(cap, len(una)))
    rng.shuffle(rows)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fo:
        for r in rows:
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    if a.zero_out:
        Path(a.zero_out).write_text(json.dumps(sorted(set(zero)), ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"examples": len(rows), "hard(1..n-1 right)": len(hard), "easy kept": len(easy),
                      "unanswerable kept": len(rows) - len(ans), "zero (for the teacher)": len(set(zero)),
                      "by votes": dict(sorted(stats.items()))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
