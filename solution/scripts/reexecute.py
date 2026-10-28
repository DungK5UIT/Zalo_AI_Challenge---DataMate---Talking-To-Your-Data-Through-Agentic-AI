"""Re-run the failed attempts of a run with today's executor/helpers (no LLM) and rebuild its candidates.

    python scripts/reexecute.py ../runs/e9_Qwen3-14B ../train/train --out ../runs/e9_Qwen3-14B_rx
    # also re-run attempts that ran but whose code uses a helper fixed since (e.g. a balance taken on a Period):
    python scripts/reexecute.py ../runs/p18_public_0 ../public_test/public_test --match "debt_at|installments_at" --out ...

The code an LLM wrote does not depend on the executor, so a draft that crashed before and runs now is exactly what
the current pipeline would have produced for that sample (it would have stopped there, without a repair).
Successful attempts are kept as logged. Writes logs/<id>.json with the new "candidates" (normalised, ungated:
rebuild_submission.py applies the gate) — use the out dir with rebuild_submission.py / compare_runs.py.
"""
import argparse
import glob
import json
import os
import pickle
import sys
import tempfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import re  # noqa: E402

from datamate import executor, loader, semantic  # noqa: E402
from datamate.agent import normalise  # noqa: E402

_NOT_EXECUTION = ("no ```python block", "ANSWER invalid")


def sample_result(attempts, rerun, match=None):
    """Normalised answer of one sample: the first attempt that now gives a valid answer, else None."""
    for a in attempts:
        again = match is not None and a.get("code") and match.search(a["code"])
        if again or (a.get("error") and not a["error"].startswith(_NOT_EXECUTION) and a.get("code")):
            ans, _, err = rerun(a["code"])
            norm = normalise(ans) if not err else None
        else:
            norm = normalise(a.get("answer")) if not a.get("error") else None
        if norm is not None:
            return norm
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("split_dir", help="folder with questions.jsonl, calendar.csv and data/")
    ap.add_argument("--out", required=True)
    ap.add_argument("--match", help="also re-run attempts that ran, when their code matches this regex")
    args = ap.parse_args()
    match = re.compile(args.match) if args.match else None
    with open(os.path.join(args.split_dir, "questions.jsonl"), encoding="utf-8") as f:
        qs = {q["id"]: q for q in map(json.loads, filter(str.strip, f))}
    calendar = os.path.join(args.split_dir, "calendar.csv")
    logs = sorted(glob.glob(os.path.join(args.run_dir, "logs", "*.json")))
    by_biz = defaultdict(list)
    for p in logs:
        with open(p, encoding="utf-8") as f:
            log = json.load(f)
        log["id"] = os.path.basename(p)[:-5]  # logs of a question that raised have only id / error
        by_biz[qs[log["id"]]["business_id"]].append(log)
    os.makedirs(os.path.join(args.out, "logs"), exist_ok=True)
    reran = rescued = 0
    with tempfile.TemporaryDirectory() as td:
        for biz, items in sorted(by_biz.items()):
            if match is not None:  # only questions with a matching attempt are re-run; the rest keep their log
                hit = [lg for lg in items if any(match.search(a.get("code") or "") for a in lg.get("attempts", []))]
                for lg in items:
                    if lg not in hit:
                        keep = {k: lg[k] for k in ("id", "business_id", "question", "candidates", "unrecorded")
                                if k in lg}
                        with open(os.path.join(args.out, "logs", lg["id"] + ".json"), "w", encoding="utf-8") as f:
                            json.dump(keep, f, ensure_ascii=False)
                items = hit
                if not items:
                    continue
            pkl, sem = os.path.join(td, biz + ".pkl"), os.path.join(td, biz + ".sem.pkl")
            bdir = os.path.join(args.split_dir, "data", biz)
            tables = loader.load_business(bdir)
            with open(pkl, "wb") as f:
                pickle.dump(tables, f)
            with open(os.path.join(bdir, "README.md"), encoding="utf-8") as f:
                S = semantic.build(tables, f.read())
            with open(sem, "wb") as f:
                pickle.dump(S, f)
            del tables, S
            for log in items:
                as_of = qs[log["id"]]["as_of_date"]

                def rerun(code):
                    nonlocal reran
                    reran += 1
                    return executor.run(code, pkl, calendar, as_of, semantic_path=sem)

                seeds = defaultdict(list)
                for a in log.get("attempts", []):
                    seeds[a["seed"]].append(a)
                cands = [r for r in (sample_result(seeds[s], rerun, match) for s in sorted(seeds)) if r is not None]
                rescued += max(0, len(cands) - len(log.get("candidates") or []))
                out = {"id": log["id"], "business_id": biz, "question": qs[log["id"]]["question"]}
                out["candidates"] = cands
                with open(os.path.join(args.out, "logs", log["id"] + ".json"), "w", encoding="utf-8") as f:
                    json.dump(out, f, ensure_ascii=False)
            print(f"{biz}: {len(items)} questions, attempts re-run so far {reran}", flush=True)
    with open(os.path.join(args.out, "submission.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for log in logs:
            f.write(json.dumps({"id": os.path.basename(log)[:-5], "type": "abstain"}) + "\n")
    print(f"{len(logs)} questions, {reran} attempts re-run, about {rescued} more candidates -> {args.out}")


if __name__ == "__main__":
    main()
