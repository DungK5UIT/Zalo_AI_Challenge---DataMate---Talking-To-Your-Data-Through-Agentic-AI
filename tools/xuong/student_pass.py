"""Run the student-style programs (student.py) on real books and keep only those that are right.

    python -m tools.xuong.student_pass train  work/xuong/p1_alignment_v4 --out work/xuong/student_train.json
    python -m tools.xuong.student_pass corpus work/xuong/corpus

train : every supported train question of the P1 alignment, on its real train book, against the official label.
corpus: every kept corpus sample, on the same projection, against the oracle answer (unanswerable samples get the data
        check that the oracle's §7 reason names). Writes <corpus>/samples_student.jsonl (sample + program_student +
        student_status) and prints the counts by split / kind / family. sft_export uses program_student.
Programs run through batch_exec (the executor's own child code) and are scored with datamate.score.is_correct.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import pickle

from .ir import IR
from .student import compile_student
from .batch_exec import run_batch
from .validator import prepare, is_correct, ROOT
from .pilot import CALENDAR


def _frame(biz):
    with open(biz["semantic"], "rb") as f:
        sem = pickle.load(f) or {}
    return "L" if sem.get("lines") is not None else "O"


def _run_group(shop_path, cache, items):
    """items: list of (key, ir, as_of, question, unanswerable_reason_or_None, reference). Returns {key: (program, actual, ok, error)}."""
    biz = prepare(shop_path, cache)
    out = {}
    if not biz or not biz.get("semantic"):
        return {k: (None, None, False, "no prepared business") for k, *_ in items}
    frame = _frame(biz)
    jobs, keys, programs = [], [], []
    for key, ir, as_of, question, reason, reference in items:
        try:
            program = compile_student(ir, frame, unanswerable=reason)
        except (ValueError, KeyError) as e:
            out[key] = (None, None, False, f"compile: {e}")
            continue
        jobs.append({"code": program, "as_of": as_of, "question": question})
        keys.append((key, reference))
        programs.append(program)
    results = run_batch(jobs, biz["pickle"], str(CALENDAR), biz["semantic"])
    for (key, reference), program, (actual, stdout, error) in zip(keys, programs, results):
        ok = actual is not None and not error and is_correct(actual, reference)
        out[key] = (program, actual, ok, error or "")
    return out


def run_train(args):
    src = Path(args.src)
    records = [json.loads(l) for l in (src / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    records = [r for r in records if r["supported"]]
    qs = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "train/train/questions.jsonl").read_text(encoding="utf-8").splitlines()}
    groups = defaultdict(list)
    skipped = Counter()
    for r in records:
        if r["reference"]["type"] == "unanswerable":
            skipped["label unanswerable (natural-language reason, no §7 field)"] += 1
            continue
        q = qs[r["id"]]
        groups[r["business_id"]].append((r["id"], IR.from_dict(r["ir"]), q["as_of_date"], q["question"], None, r["reference"]))
    cache = str(ROOT / "work/xuong/student_cache")
    with ThreadPoolExecutor(args.workers) as ex:
        parts = list(ex.map(lambda kv: (kv[0], _run_group(ROOT / "train/train/data" / kv[0], cache, kv[1])), groups.items()))
    fam = {r["id"]: r["family"] for r in records}
    by_family, wrong = defaultdict(Counter), []
    for biz, res in parts:
        for key, (program, actual, ok, error) in res.items():
            by_family[fam[key]]["right" if ok else "wrong"] += 1
            if not ok:
                wrong.append({"id": key, "business_id": biz, "family": fam[key], "actual": actual, "error": error[-400:], "program": program})
    total = Counter()
    for c in by_family.values():
        total.update(c)
    report = {"total": dict(total), "skipped": dict(skipped), "by_family": {k: dict(v) for k, v in sorted(by_family.items())}, "wrong": wrong}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("total", "skipped")}, ensure_ascii=False))
    for k, v in report["by_family"].items():
        if v.get("wrong"):
            print("  ", k, v)


def run_corpus(args):
    corpus = Path(args.src).resolve()
    samples = [json.loads(l) for l in (corpus / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    groups = defaultdict(list)
    for s in samples:
        reason = s["oracle_answer"].get("reason") if s["oracle_answer"]["type"] == "unanswerable" else None
        groups[s["provenance"]["projection_path"]].append((s["sample_id"], IR.from_dict(s["ir"]), s["as_of_date"], s["question"], reason,
                                                            s["oracle_answer"]))
    cache = str(corpus / "cache")
    with ThreadPoolExecutor(args.workers) as ex:
        parts = list(ex.map(lambda kv: _run_group(kv[0], cache, kv[1]), groups.items()))
    res = {}
    for p in parts:
        res.update(p)
    stats = defaultdict(Counter)
    with (corpus / "samples_student.jsonl").open("w", encoding="utf-8", newline="\n") as fo:
        for s in samples:
            program, actual, ok, error = res[s["sample_id"]]
            blocked = any(x in (error or "") for x in ("QualifierMissing", "LiteralMismatch", "FeeLines", "MonthOnly", "PrecedenceError"))
            status = "KHỚP" if ok else ("LỖI_SINH" if program is None else ("BỊ_CHẶN" if blocked else "LỆCH"))
            for axis in ("split", "projection_kind", "family", "answer_type"):
                stats[f"{axis}:{s[axis]}"][status] += 1
            stats["all"][status] += 1
            fo.write(json.dumps({**s, "program_student": program, "student_status": status, "student_actual": actual,
                                 "student_error": (error or "")[-400:]}, ensure_ascii=False) + "\n")
    print("all", dict(stats["all"]))
    for k in sorted(stats):
        if k != "all" and set(stats[k]) - {"KHỚP"}:
            print("  ", k, dict(stats[k]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["train", "corpus"])
    ap.add_argument("src")
    ap.add_argument("--out", default="work/xuong/student_train.json")
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args()
    (run_train if args.mode == "train" else run_corpus)(args)


if __name__ == "__main__":
    main()
