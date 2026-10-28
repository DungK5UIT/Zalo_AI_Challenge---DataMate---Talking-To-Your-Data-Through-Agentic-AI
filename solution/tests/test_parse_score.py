import pandas as pd
import pytest

from datamate.parse import to_date, to_num
from datamate.score import is_correct, norm_str, score


@pytest.mark.parametrize("raw,want", [
    ("5tr520", 5_520_000), ("5tr5", 5_500_000), ("3,045tr", 3_045_000), ("90k", 90_000), ("1,5k", 1_500),
    ("1.500đ", 1_500), ("105.000đ", 105_000), ("92,286.0000", 92_286), ("18.6", 18.6), ("-12.5", -12.5),
    ("2 cái", 2), ("1 bao 25kg", 1), ("-1 cây", -1), (45000, 45000), ("3 m3", 3), ("1 m", 1), ("5 m2", 5),
    ("3m5", 3_500_000),
])
def test_to_num(raw, want):
    assert to_num(raw) == pytest.approx(want)


@pytest.mark.parametrize("raw", ["51C-750.95", "ORD000001", "", None, "abc"])
def test_to_num_rejects(raw):
    assert to_num(raw) is None


@pytest.mark.parametrize("raw,year,serial,want", [
    ("1 thg 7 2025", None, False, "2025-07-01"), ("01/07/2025", None, False, "2025-07-01"),
    ("1/1", 2025, False, "2025-01-01"), ("23/07/2025 14:05", None, False, "2025-07-23 14:05"),
    ("2025-03-04 10:22:01", None, False, "2025-03-04 10:22:01"), (45658, None, True, "2025-01-01"),
    ("45658", None, True, "2025-01-01"),
])
def test_to_date(raw, year, serial, want):
    assert to_date(raw, year, serial=serial) == pd.Timestamp(want)


@pytest.mark.parametrize("raw,year", [("1.5", 2025), ("1/1", None), (45658, None), ("30/2/2025", None)])
def test_to_date_rejects(raw, year):
    assert to_date(raw, year) is None


def test_norm_str_keeps_diacritics():
    assert norm_str("  Sting   dâu-330ml ") == "sting dâu 330ml"
    assert norm_str("Sting dầu 330ml") != norm_str("Sting dâu 330ml")


def test_string_alias_and_code():
    ref = {"type": "string", "answer": "Sting dâu 330ml", "alias": ["SP0042"]}
    assert is_correct({"type": "string", "answer": "STING DÂU 330ML"}, ref)
    assert is_correct({"type": "string", "answer": "sp0042"}, ref)
    assert not is_correct({"type": "string", "answer": ["Sting dâu 330ml"]}, ref)


def test_number_percent_format():
    assert is_correct({"type": "number", "answer": 48250000}, {"type": "number", "answer": 48250000})
    assert not is_correct({"type": "number", "answer": "48250000"}, {"type": "number", "answer": 48250000})
    assert is_correct({"type": "percent", "answer": -12.449}, {"type": "percent", "answer": -12.45})
    assert not is_correct({"type": "percent", "answer": 12.45}, {"type": "percent", "answer": -12.45})
    assert not is_correct({"type": "number", "answer": 12.45}, {"type": "percent", "answer": 12.45})


def test_list_is_ordered():
    ref = {"type": "list", "answer": ["A", "B"], "alias": [["SP1"], ["SP2"]]}
    assert is_correct({"type": "list", "answer": ["a", "sp2"]}, ref)
    assert not is_correct({"type": "list", "answer": ["B", "A"]}, ref)


def test_table_rows_as_set_columns_by_name():
    ref = {"type": "table", "answer": {"columns": ["khach_hang", "so_tien_no"], "rows": [["Lan", 3], ["Tú", 1]]},
           "alias": [["KH1"], ["KH2"]]}
    pred = {"type": "table", "answer": {"columns": ["so_tien_no", "khach_hang"], "rows": [[1, "KH2"], [3, "Lan"]]}}
    assert is_correct(pred, ref)
    pred["answer"]["rows"][0][0] = 2
    assert not is_correct(pred, ref)


def test_score_values():
    ref = {"type": "unanswerable", "answer": None}
    assert score({"type": "unanswerable"}, ref) == 1
    assert score({"type": "abstain"}, ref) == 0
    assert score(None, ref) == 0
    assert score({"type": "number", "answer": 0}, ref) == -1


def test_month_answers_written_as_text_become_dates():
    from datamate.agent import _as_date
    for s in ("thang 7/2025", "Tháng 07 năm 2025", "T7/2025", "07/2025"):
        assert _as_date(s) == "2025-07"


def test_nan_answer_is_invalid_not_a_crash():
    from datamate.agent import normalise
    assert normalise({"type": "number", "answer": float("nan")}) is None
    assert normalise({"type": "percent", "answer": float("inf")}) is None
    assert normalise({"type": "percent", "answer": 12.3456}) == {"type": "percent", "answer": 12.35}
    assert normalise({"type": "list", "answer": [1, float("nan")]}) == {"type": "list", "answer": [1, None]}


def test_codes_and_text_lose_surrounding_spaces():
    from datamate.loader import _convert
    df = pd.DataFrame({"Ma don": [" ORD000002", "ORD000003 ", "  ORD000004"], "Ten": [" Cà phê ", "Trà", None]})
    out = _convert(df, 2025)
    assert out["Ma don"].tolist() == ["ORD000002", "ORD000003", "ORD000004"]
    assert out["Ten"].tolist()[:2] == ["Cà phê", "Trà"]
