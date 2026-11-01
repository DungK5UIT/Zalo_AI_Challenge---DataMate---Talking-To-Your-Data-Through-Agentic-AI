import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import private_check as pc  # noqa: E402


def test_key_equates_what_the_scorer_equates():
    assert pc.key(None) is None and pc.key({"type": "abstain"}) is None
    assert pc.key({"type": "percent", "answer": 12.344}) == pc.key({"type": "percent", "answer": 12.34})
    assert pc.key({"type": "percent", "answer": 12.344}) != pc.key({"type": "percent", "answer": 12.35})
    assert pc.key({"type": "string", "answer": "Áo Thun  Nam"}) == pc.key({"type": "string", "answer": "áo thun nam"})
    assert pc.key({"type": "number", "answer": 1.00000001}) == pc.key({"type": "number", "answer": 1.0})
    assert pc.key({"type": "number", "answer": 1}) != pc.key({"type": "string", "answer": "1"})
    t1 = {"type": "table", "answer": {"columns": ["Thợ", "Hoa hồng"], "rows": [["A", 1], ["B", 2]]}}
    t2 = {"type": "table", "answer": {"columns": ["tho", "hoa_hong"], "rows": [["B", 2], ["a", 1]]}}
    assert pc.key(t1) == pc.key(t2)  # column names ignored, rows as a set, cells normalised
    assert pc.key({"type": "list", "answer": ["X", 2]}) == pc.key({"type": "list", "answer": ["x", 2]})
    assert pc.key({"type": "unanswerable", "reason": "a"}) == pc.key({"type": "unanswerable", "reason": "b"})


def test_expected_scores_follow_agreement_with_the_reference():
    ref = {"q1": {"type": "number", "answer": 5}, "q2": {"type": "number", "answer": 5}, "q3": {"type": "abstain"}}
    cand = {"q1": {"type": "number", "answer": 5}, "q2": {"type": "number", "answer": 6},
            "q3": {"type": "number", "answer": 1}, "q4": {"type": "abstain"}}
    p, w = 0.96, 0.6
    out = pc.expected_scores(cand, ref, ["q1", "q2", "q3", "q4"], p, w)
    assert out["q1"] == 2 * p - 1  # agrees with the reference
    assert out["q2"] == -w and out["q3"] == -w  # disagrees / answers where the reference abstains
    assert out["q4"] == 0.0  # abstains
    prec, cov = pc.ref_precision(ref, ["q1", "q2", "q3"], lb=0.9)
    assert cov == 2 / 3 and abs(prec - (0.9 / cov + 1) / 2) < 1e-12
