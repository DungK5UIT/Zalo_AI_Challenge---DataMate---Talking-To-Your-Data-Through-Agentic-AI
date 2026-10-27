"""Score a sampled run at every vote threshold, using the candidates saved in its logs (no LLM needed).

    python scripts/vote_sweep.py ../train/train/answers.jsonl ../runs/e2_Qwen3-14B
"""
import glob
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate.agent import vote_key  # noqa: E402
from datamate.score import is_correct  # noqa: E402


def main(answers_path, run_dir):
    with open(answers_path, encoding="utf-8") as f:
        refs = {r["id"]: r for r in map(json.loads, f) if r}
    logs = [json.load(open(p, encoding="utf-8")) for p in glob.glob(os.path.join(run_dir, "logs", "*.json"))]
    samples = max((lg.get("votes") or [0, 1])[1] for lg in logs)
    print(f"{len(logs)} questions, {samples} samples each")
    print("min_votes      PA  correct  wrong  abstain")
    for k in range(1, samples + 1):
        right = wrong = 0
        for lg in logs:
            cands = lg.get("candidates") or []
            if not cands:
                continue
            best, n = Counter(vote_key(c) for c in cands).most_common(1)[0]
            if n < k:
                continue
            pick = next(c for c in cands if vote_key(c) == best)
            if is_correct(pick, refs[lg["id"]]):
                right += 1
            else:
                wrong += 1
        n_q = len(logs)
        print(f"{k:9d} {(right - wrong) / n_q:+.3f} {right:8d} {wrong:6d} {n_q - right - wrong:8d}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
