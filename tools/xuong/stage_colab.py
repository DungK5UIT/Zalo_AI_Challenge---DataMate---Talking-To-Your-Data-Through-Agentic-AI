"""Build the slim stage directory that kit/colab_run.py uploads for the P4/P5 Colab jobs.

    python tools/xuong/stage_colab.py ../_stage_x [--no-train]

Contents (nothing else: the competition dir itself is far too big to upload):
  config.yaml, solution/ (git archive HEAD: the frozen v38 code), tools/xuong/{sft_continue.py,colab_s14x.sh},
  train/train (for the hard/holdout evals), work/{hardset_v1_ids,xuong_smoke_ids}.json, work/tiengviet/suite, work/xuong/sft_*.jsonl,
  work/xuong/corpus/splits/* (synthetic DataMate-style splits), models/adapters/s14o/adapter.
Prints the size of every part so the upload is predictable.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def du(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage")
    ap.add_argument("--no-train", action="store_true", help="skip train/train (synthetic-only evals)")
    ap.add_argument("--corpus", default="work/xuong/corpus")
    args = ap.parse_args()
    stage = Path(args.stage).resolve()
    stage.mkdir(parents=True, exist_ok=True)
    parts = []
    if (ROOT / "config.yaml").exists():
        shutil.copy(ROOT / "config.yaml", stage / "config.yaml")
    else:   # kit/colab_run.py only needs a config.yaml to accept the folder (same as the earlier _stage_* dirs)
        (stage / "config.yaml").write_text("name: datamate\nmetric: penalized_accuracy\n", encoding="utf-8")
    sol = stage / "solution"
    if sol.exists():
        shutil.rmtree(sol)
    sol.mkdir()
    tar = subprocess.run(["git", "archive", "HEAD", "solution"], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(stage)], input=tar, check=True)
    parts.append(("solution (git HEAD)", du(sol)))
    tx = stage / "tools/xuong"
    tx.mkdir(parents=True, exist_ok=True)
    for f in ("sft_continue.py", "colab_s14x.sh", "harvest.py", "colab_teacher.sh"):
        shutil.copy(ROOT / "tools/xuong" / f, tx / f)
    if not args.no_train:
        dst = stage / "train/train"
        if not dst.exists():
            shutil.copytree(ROOT / "train/train", dst)
        parts.append(("train/train", du(dst)))
    (stage / "work/xuong").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "work/hardset_v1_ids.json", stage / "work/hardset_v1_ids.json")
    shutil.copy(ROOT / "work/xuong_smoke_ids.json", stage / "work/xuong_smoke_ids.json")
    tv = stage / "work/tiengviet/suite"
    if not tv.exists():
        shutil.copytree(ROOT / "work/tiengviet/suite", tv)
    parts.append(("work/tiengviet/suite", du(tv)))
    for f in sorted((ROOT / "work/xuong").glob("rft_*_ids.json")):   # Xưởng v2: ids for the teacher run
        shutil.copy(f, stage / "work/xuong" / f.name)
    for f in sorted((ROOT / "work/xuong").glob("sft_*.jsonl")):
        shutil.copy(f, stage / "work/xuong" / f.name)
        parts.append((f"work/xuong/{f.name}", du(f)))
    splits = ROOT / args.corpus / "splits"
    if splits.exists():
        dst = stage / "work/xuong/corpus/splits"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(splits, dst)
        parts.append(("corpus splits", du(dst)))
    else:
        print("WARNING: no corpus splits at", splits, file=sys.stderr)
    dst = stage / "models/adapters/s14o/adapter"
    if not dst.exists():
        shutil.copytree(ROOT / "models/adapters/s14o/adapter", dst)
    parts.append(("adapter s14o", du(dst)))
    fixed = 0
    for f in list(stage.rglob("*.sh")) + list(stage.rglob("*.py")):   # Windows checkout: bash on Colab breaks on CRLF
        b = f.read_bytes()
        if b"\r\n" in b:
            f.write_bytes(b.replace(b"\r\n", b"\n"))
            fixed += 1
    print(f"line endings: {fixed} scripts converted CRLF -> LF")
    for name, size in parts:
        print(f"{size / 1e6:9.1f} MB  {name}")
    print(f"{du(stage) / 1e6:9.1f} MB  total -> {stage}")


if __name__ == "__main__":
    main()
