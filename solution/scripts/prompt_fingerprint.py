"""sha256 of the generation prompt (user turn, fixed README / profile stand-ins) of 50 train questions, so a change
behind a flag can prove the prompt is byte-identical with the flag off (tests/test_vilex.py).

    python scripts/prompt_fingerprint.py ../train/train/questions.jsonl > tests/data/prompt_sha_50.json
"""
import hashlib
import json
import random
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
from datamate import prompt  # noqa: E402

N, SEED = 50, 0


def sample(questions_path):
    with open(questions_path, encoding="utf-8") as f:
        qs = [json.loads(l) for l in f if l.strip()]
    return random.Random(SEED).sample(qs, N)


def fingerprint(q, **kw):
    text = prompt.user_prompt("README", "PROFILE", q["question"], q["as_of_date"], "SEM", "NAMES", card="CARD", **kw)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    out = {q["id"]: fingerprint(q) for q in sample(sys.argv[1])}
    json.dump(out, sys.stdout, indent=0, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
