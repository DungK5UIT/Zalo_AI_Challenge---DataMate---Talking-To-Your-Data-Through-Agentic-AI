"""P4 — one run dir out of a finished base run and a partial re-run of some of its questions (e.g. the planner
run of the gated questions, made with `predict.py --plan-gate --mix-from <base> --ids <gated>`), so ab.py can
compare the mix with the base over the whole set. No LLM.

    python scripts/mix_runs.py --base ../runs/s14m_ho --new ../runs/p1_ho --out ../runs/p1_ho_mix [--vote table|pool]

The base's logs and submission order are kept; every question the new run answered replaces the base's.
--vote pool: the "pooled" variant of the two-group vote (P3) re-decided offline: a question the table called a
conflict (both groups unanimous but different) gets the ordinary pooled vote's answer, which on a 3-3 tie is the
first group's (Counter order); every other verdict is the same under both rules.
"""
import argparse
import json
import os
import shutil
import sys


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def load_logs(run_dir):
    out = {}
    d = os.path.join(run_dir, "logs")
    for f in sorted(os.listdir(d)):
        if f.startswith("q_") and f.endswith(".json"):
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                lg = json.load(fh)
            out[lg["id"]] = lg
    return out


def _noid(rec):
    return {k: v for k, v in (rec or {}).items() if k != "id"}


def pooled_final(log):
    """The pooled-vote final of a planner question whose table verdict was a conflict (see module doc)."""
    if log.get("plan_vote") != "conflict" or not log.get("candidates"):
        return log["final"]
    rec = {"id": log["id"], **log["candidates"][0]}
    return rec


def mix(base, new, out, vote="table"):
    base_logs, new_logs = load_logs(base), load_logs(new)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    replaced, changed = [], []
    for qid, lg in base_logs.items():
        if qid in new_logs:
            lg = dict(new_logs[qid])
            if vote == "pool":
                lg["final"] = pooled_final(lg)
                lg["vote_variant"] = "pool"
            lg["mixed_from"] = new
            replaced.append(qid)
            if _noid(lg["final"]) != _noid(base_logs[qid].get("final")):
                changed.append(qid)
        with open(os.path.join(out, "logs", qid + ".json"), "w", encoding="utf-8") as f:
            json.dump(lg, f, ensure_ascii=False, indent=1, default=str)
    extra = [q for q in new_logs if q not in base_logs]  # answered only by the new run: appended
    for qid in extra:
        with open(os.path.join(out, "logs", qid + ".json"), "w", encoding="utf-8") as f:
            json.dump(new_logs[qid], f, ensure_ascii=False, indent=1, default=str)
    order = [r["id"] for r in read_jsonl(os.path.join(base, "submission.jsonl"))] if os.path.exists(
        os.path.join(base, "submission.jsonl")) else list(base_logs)
    order += [q for q in list(base_logs) + extra if q not in set(order)]
    finals = {**{q: lg["final"] for q, lg in base_logs.items()},
              **{q: (pooled_final(new_logs[q]) if vote == "pool" else new_logs[q]["final"]) for q in new_logs}}
    with open(os.path.join(out, "submission.jsonl"), "w", encoding="utf-8") as f:
        for qid in order:
            if qid in finals:
                f.write(json.dumps({"id": qid, **{k: v for k, v in finals[qid].items() if k != "id"}},
                                   ensure_ascii=False) + "\n")
    man = {"base": base, "new": new, "vote": vote, "replaced": replaced, "changed_final": changed, "extra": extra}
    for src in (base, new):
        p = os.path.join(src, "manifest.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                man[f"manifest_{os.path.basename(src.rstrip('/'))}"] = json.load(f)
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1, default=str)
    return man


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vote", choices=["table", "pool"], default="table")
    args = ap.parse_args(argv)
    if os.path.exists(args.out):
        shutil.rmtree(args.out)
    man = mix(args.base, args.new, args.out, args.vote)
    print(f"{args.out}: {len(man['replaced'])} questions from {args.new} ({len(man['changed_final'])} finals changed, "
          f"{len(man['extra'])} new ids), vote={args.vote}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
