import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from reexecute import sample_result  # noqa: E402

NUM = {"type": "number", "answer": 5}


def test_draft_that_runs_now_is_the_sample_answer_and_the_repair_is_skipped():
    attempts = [{"code": "draft", "error": "KeyError", "answer": None},
                {"code": "repair", "error": "", "answer": {"type": "number", "answer": 9}}]
    assert sample_result(attempts, lambda code: (NUM, "", "")) == NUM


def test_draft_still_failing_falls_back_to_the_logged_repair():
    attempts = [{"code": "draft", "error": "KeyError", "answer": None},
                {"code": "repair", "error": "", "answer": {"type": "number", "answer": 9}}]
    assert sample_result(attempts, lambda code: (None, "", "KeyError")) == {"type": "number", "answer": 9}


def test_successful_and_non_execution_failures_are_not_rerun():
    calls = []
    rerun = lambda code: calls.append(code) or (NUM, "", "")  # noqa: E731
    assert sample_result([{"code": "", "error": "no ```python block in reply", "answer": None}], rerun) is None
    assert sample_result([{"code": "ok", "error": "", "answer": NUM}], rerun) == NUM
    assert calls == []
