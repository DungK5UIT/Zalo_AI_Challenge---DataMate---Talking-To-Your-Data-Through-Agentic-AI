import pickle

import pandas as pd

from datamate import executor


def run(code, tmp_path):
    tables = {"ban_hang.csv": pd.DataFrame({"Tên hàng": ["Samsung A15", None, "iPhone 13"],
                                            "Ngày": pd.to_datetime(["2025-01-05", "2025-02-10", "2025-04-01"])})}
    pkl, cal = tmp_path / "t.pkl", tmp_path / "cal.csv"
    pkl.write_bytes(pickle.dumps(tables))
    pd.DataFrame({"date": ["2025-01-01"]}).to_csv(cal, index=False)
    return executor.run(code, str(pkl), str(cal), "2025-06-01")


def test_str_contains_on_blank_cells_still_masks(tmp_path):
    code = 'S = T["ban_hang"]\nANSWER = {"type": "number", "answer": len(S[S["Tên hàng"].str.contains("Samsung")])}'
    ans, _, err = run(code, tmp_path)
    assert err == "" and ans == {"type": "number", "answer": 1}


def test_in_period_between_two_periods(tmp_path):
    code = ('S = T["ban_hang"]\n'
            'm = H.in_period(S["Ngày"], (H.month(2025, 1), H.month(2025, 3)))\n'
            'ANSWER = {"type": "number", "answer": int(m.sum())}')
    ans, _, err = run(code, tmp_path)
    assert err == "" and ans == {"type": "number", "answer": 2}
