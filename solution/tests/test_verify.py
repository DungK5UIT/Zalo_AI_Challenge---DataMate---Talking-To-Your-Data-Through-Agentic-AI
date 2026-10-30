import pickle

import pandas as pd

from datamate import agent, executor, semantic, verify
from tests.test_semantic import README, _T


def _shop(tmp_path):
    rows = [["HD1", "2025-06-02", "Hoàn thành", "Lan", "Nếp cái hoa vàng", 2, "kg", 50000],
            ["HD2", "2025-06-03", "Hoàn thành", "Lan", "Nếp cái hoa vàng", 3, "kg", 75000],
            ["HD3", "2025-06-04", "Đã huỷ", "Lan", "Nếp cái hoa vàng", 9, "kg", 225000],
            ["HD4", "2025-05-04", "Hoàn thành", "Lan", "Bia Tiger", 1, "thùng", 300000]]
    T = _T(rows)
    S = semantic.build(T, README)
    pkl, spk, cal = tmp_path / "t.pkl", tmp_path / "s.pkl", tmp_path / "cal.csv"
    pkl.write_bytes(pickle.dumps(T))
    spk.write_bytes(pickle.dumps(S))
    pd.DataFrame({"date": ["2025-01-01"]}).to_csv(cal, index=False)
    from datamate import entities
    return {"pickle": str(pkl), "semantic": str(spk), "readme": README, "profile": "", "vocab": entities.vocab(S)}, str(cal)


def test_diagnosis_reports_names_periods_and_row_counts(tmp_path):
    biz, cal = _shop(tmp_path)
    code = ('p = H.month(2025, 6)\n'
            'm = L.counts & H.in_period(L.ts, p) & (L.product_name == "Nep cai hoa vang")\n'
            'ANSWER = {"type": "number", "answer": float(L.loc[m, "qty_base"].sum())}')
    d = verify.diagnose(code, "thang 6/2025 ban ra bnhiu kg nep cai hoa vang", biz, cal, "2025-07-01", executor.run)
    assert "L.product_name == 'Nếp cái hoa vàng': 3 rows, 2 in counting orders" in d
    assert "period: 'thang 6/2025' = H.month(2025, 6) -> 2025-06-01..2025-06-30: 2 counting lines, 2 counting orders" in d
    assert "units of 'Nếp cái hoa vàng': unit=kg" in d
    assert "line 2: m = mask, 0 of 4 True" in d  # the misspelled name matches nothing: that is the bug
    assert "L: 4 rows, columns" in d
    assert len(d.splitlines()) <= verify.MAX_LINES


class _LLM:
    """First reply: code with the misspelled name (gated zero). On the verify prompt: the corrected code."""

    def __init__(self):
        self.calls = []

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        self.calls.append((messages[-1]["content"][:40], temperature))
        if "LiteralMismatch" in messages[-1]["content"]:  # the executor named the real value
            assert "'Nếp cái hoa vàng'" in messages[-1]["content"]
            return ('```python\np = H.month(2025, 6)\nm = L.counts & H.in_period(L.ts, p) & (L.product_name == '
                    '"Nếp cái hoa vàng")\nANSWER = {"type": "number", "answer": float(L.loc[m, "qty_base"].sum())}\n```')
        if "rejected" in messages[-1]["content"]:
            assert "3 rows, 2 in counting orders" in messages[-1]["content"]  # the diagnosis reached the model
            return ('```python\np = H.month(2025, 6)\nm = L.counts & H.in_period(L.ts, p) & (L.product_name == '
                    '"Nếp cái hoa vàng")\nANSWER = {"type": "number", "answer": float(L.loc[m, "qty_base"].sum())}\n```')
        return ('```python\np = H.month(2025, 6)\nm = L.counts & H.in_period(L.ts, p) & (L.product_name == '
                '"Nep cai hoa vang")\nANSWER = {"type": "number", "answer": float(L.loc[m, "qty_base"].sum())}\n```')


def test_verify_round_replaces_the_gated_sample(tmp_path):
    biz, cal = _shop(tmp_path)
    q = {"id": "q1", "business_id": "b", "question": "thang 6/2025 ban ra bnhiu kg nep cai hoa vang",
         "as_of_date": "2025-07-01"}
    llm = _LLM()
    rec, log = agent.answer(llm, q, biz, "", cal, samples=1, verify=True)
    assert rec == {"id": "q1", "type": "number", "answer": 5}
    # the typed literal matched no row: the executor reports it (LiteralMismatch) and the ordinary repair fixes it
    assert "LiteralMismatch" in log["attempts"][0]["error"] and log["attempts"][1]["error"] == ""
    assert [a.get("verify") for a in log["attempts"]] == [None, None]
    assert "gated" not in log
    rec0, log0 = agent.answer(_LLM(), q, biz, "", cal, samples=1)  # without --verify the repair happens too
    assert rec0 == {"id": "q1", "type": "number", "answer": 5} and "gated" not in log0
