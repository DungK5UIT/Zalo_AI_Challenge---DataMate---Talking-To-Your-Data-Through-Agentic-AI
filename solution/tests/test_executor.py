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


def test_series_compared_with_a_period_means_what_the_code_says(tmp_path):
    code = ('d = T["ban_hang"]["Ngày"]\n'
            'jan = H.month(2025, 1)\n'
            'ANSWER = {"type": "list", "answer": [int((d <= jan).sum()), int((d < jan).sum()), int((d > jan).sum()),\n'
            '          int((d == jan).sum()), int(d.between(H.month(2025, 2), H.month(2025, 4)).sum()), int((d == d).sum())]}')
    ans, _, err = run(code, tmp_path)
    assert err == "" and ans == {"type": "list", "answer": [1, 0, 2, 1, 2, 3]}


def test_reading_a_shop_file_by_name_gets_the_cleaned_table(tmp_path):
    code = ('S = pd.read_excel("ban_hang.csv")\n'
            'ANSWER = {"type": "number", "answer": len(S)}')
    ans, _, err = run(code, tmp_path)
    assert err == "" and ans == {"type": "number", "answer": 3}
