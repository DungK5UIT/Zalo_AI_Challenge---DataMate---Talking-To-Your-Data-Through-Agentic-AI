"""IR checks by error family (verify.ir_check, V2) and the offline IR re-vote (scripts/ir_revote.py, V3)."""
import os
import sys

import pytest

from datamate import ir, verify

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import ir_revote  # noqa: E402

_SUM = 'p = H.month(2025, 9)\nm = L.counts & H.in_period(L.ts, p)\nANSWER = {"type": "number", "answer": L.loc[m, "amount"].sum()}'
_LEN = 'p = H.month(2025, 9)\no = O[O.counts & H.in_period(O.ts, p)]\nANSWER = {"type": "number", "answer": len(o)}'

CASES = [
    # (question, code, rules expected to fire)
    ("tháng 9/2025 có mấy đơn", _LEN, []),
    ("tháng 9/2025 có mấy đơn", _SUM, ["count"]),
    ("tháng 9/2025 có mấy đơn có doanh thu từ 500.000 trở lên", _SUM, ["count"]),  # money is a filter here
    ("doanh thu tháng 9/2025 bao nhiêu tiền", _SUM, []),
    ("doanh thu tháng 9/2025 bao nhiêu tiền", _LEN, ["money"]),
    ("tháng này dthu bao nhiêu", _SUM, ["period"]),  # 'tháng này' = H.this_month, not H.month(2025, 9)
    ("tháng 9/2025 bán được mấy ly", _LEN, ["unit count"]),
    ("tháng 9/2025 tổng cộng bao nhiêu tiền", _SUM, []),  # 'bao' of 'bao nhiêu' is no unit
    ("tháng 9/2025 bán được mấy thùng bia",
     'm = L.counts & H.in_period(L.ts, H.month(2025, 9))\nANSWER = {"type": "number", "answer": L.loc[m, "qty_base"].sum()}',
     ["pack unit"]),
    ("tháng 9/2025 bán được mấy thùng bia",
     'm = L.counts & H.in_period(L.ts, H.month(2025, 9))\nf = H.unit_factor(U, "x", "thùng")\n'
     'ANSWER = {"type": "number", "answer": L.loc[m, "qty_base"].sum() / f}', []),
    ("tháng 9/2025 món nào bán chạy nhất",
     'm = L.counts & H.in_period(L.ts, H.month(2025, 9))\nANSWER = {"type": "string", "answer": L.loc[m, "product_name"].iloc[0]}',
     ["rank"]),
    ("bao nhiêu khách mua ít nhất 3 đơn trong tháng 9/2025", _LEN, []),  # a threshold, not a rank
    ("tháng 9/2025 doanh thu không tính phí ship", _SUM, ["negation"]),
    ("tháng 9/2025 doanh thu không tính phí ship",
     'm = L.counts & H.in_period(L.ts, H.month(2025, 9)) & ~L.fee\nANSWER = {"type": "number", "answer": L.loc[m, "amount"].sum()}',
     []),
]


@pytest.mark.parametrize("question, code, expected", CASES)
def test_rule_table(question, code, expected):
    assert [name for name, _ in verify.ir_check(question, ir.extract(code))] == expected


def test_rule_subset_and_no_ir():
    assert verify.ir_check("tháng 9/2025 có mấy đơn", ir.extract(_SUM), rules={"money"}) == []
    assert verify.ir_check("tháng 9/2025 có mấy đơn", ir.extract("x = (")) == []


def _log(answers, final, question="tháng 9/2025 có mấy đơn"):
    atts = [{"code": _LEN, "error": "", "answer": {"type": "number", "answer": a}} for a in answers]
    return {"id": "q", "business_id": "b", "question": question, "attempts": atts, "final": final}


def test_ir_vote_weights_and_abstains_on_ties():
    rec, why = ir_revote.ir_vote(_log([5, 5, 5, 7, 7, 7], None), (), 0.5, 3)
    assert rec is None and "abstain" in why  # 3 vs 3
    rec, _ = ir_revote.ir_vote(_log([5, 5, 5, 5, 7, 7], None), (), 0.5, 3)
    assert rec == {"type": "number", "answer": 5}


def test_decide_keeps_unrouted_questions():
    fin = {"id": "q", "type": "number", "answer": 5}
    lg = _log([5] * 6, fin)
    assert ir_revote.decide(lg, "abstain", (), 0.5, 3) == fin  # unanimous: not routed
    lg = _log([5, 5, 5, 7, 7, 9], fin)
    assert ir_revote.decide(lg, "abstain", (), 0.5, 3) is None
    assert ir_revote.decide(lg, "old", (), 0.5, 3) == fin
