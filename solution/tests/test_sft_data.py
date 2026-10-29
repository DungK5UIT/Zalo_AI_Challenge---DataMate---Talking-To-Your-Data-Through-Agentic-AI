import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from sft_data import examples  # noqa: E402

MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]
REF = {"id": "q1", "type": "number", "answer": 10}


def att(seed, code, answer=None, error=""):
    return {"seed": seed, "code": code, "stdout": "", "error": error, "answer": answer}


def test_only_correct_samples_become_examples_and_repairs_keep_their_turns():
    attempts = [att(0, "a", {"type": "number", "answer": 10}),
                att(1, "b", {"type": "number", "answer": 11}),
                att(2, "c", error="KeyError: 'x'"), att(2, "d", {"type": "number", "answer": 10})]
    ex = examples(MSGS, attempts, "bao nhiêu?", REF, per_question=5)
    assert [e[-1]["content"] for e in ex] == ["```python\na\n```", "```python\nd\n```"]
    assert len(ex[0]) == 3 and len(ex[1]) == 5 and "KeyError" in ex[1][3]["content"]


def test_same_program_counted_once_and_capped():
    attempts = [att(k, "a" if k < 2 else f"z{k}", {"type": "number", "answer": 10}) for k in range(5)]
    ex = examples(MSGS, attempts, "bao nhiêu?", REF, per_question=2)
    assert [e[-1]["content"] for e in ex] == ["```python\na\n```", "```python\nz2\n```"]
