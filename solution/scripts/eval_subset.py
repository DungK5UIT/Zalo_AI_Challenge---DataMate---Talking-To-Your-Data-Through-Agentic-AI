"""Run the pipeline on the hard set (and / or its control set) and report by error group and question kind.

    python scripts/eval_subset.py --split ../train/train --out ../runs/h1_27B --set both \
        [--ids ../work/hardset_v1_ids.json --labels ../work/hardset_v1.jsonl] [-- predict.py args...]
    python scripts/eval_subset.py --split ../train/train --out ../runs/h1_27B --report-only   # an existing run

predict.py answers only the chosen ids (--set hard | control | both) with the arguments after "--" (default: the
predict.sh configuration: 6 samples, 3 votes, selector on split votes, lone); a run that was stopped resumes.
Then hard_report.py scores every chosen id (missing = abstain). Compare two runs with hard_report.py directly.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOL = os.path.dirname(HERE)
DEFAULT_ARGS = ["--samples", "6", "--min-votes", "3", "--select", "split", "--lone", "--workers", "16"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--set", choices=["hard", "control", "both"], default="both")
    ap.add_argument("--ids", default=os.path.join(SOL, "..", "work", "hardset_v1_ids.json"))
    ap.add_argument("--labels", default=os.path.join(SOL, "..", "work", "hardset_v1.jsonl"))
    ap.add_argument("--cache", default=os.environ.get("DATAMATE_CACHE", "/tmp/datamate_cache"))
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("rest", nargs="*", help="predict.py arguments after --")
    args = ap.parse_args()
    ids = args.ids if args.set == "both" else f"{args.ids}:{args.set}_ids"
    if not args.report_only:
        cmd = [sys.executable, os.path.join(SOL, "predict.py"), "--split", args.split, "--out", args.out,
               "--cache", args.cache, "--ids", ids] + (args.rest or DEFAULT_ARGS)
        print("[eval_subset]", " ".join(cmd), flush=True)
        rc = subprocess.call(cmd)
        if rc:
            print(f"[eval_subset] predict.py exit {rc} (reporting what was answered)", flush=True)
    subprocess.call([sys.executable, os.path.join(HERE, "hard_report.py"), args.split, args.out,
                     "--ids", ids, "--labels", args.labels])


if __name__ == "__main__":
    main()
