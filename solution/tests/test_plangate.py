from datamate import plangate


def _att(seed, answer, error=""):
    return {"seed": seed, "code": "x", "error": error, "answer": answer}


def num(v):
    return {"type": "number", "answer": v}


def test_three_agreeing_samples_are_easy():
    logs = [_att(0, num(5)), _att(1, num(5)), _att(2, num(5)), _att(3, num(7))]
    assert plangate.should_plan(logs, "doanh thu tháng 3/2026") is False
    assert plangate.reasons(plangate.sample_records(logs, "q"), "q") == []


def test_disagreement_error_and_gate_each_trigger():
    assert "disagree" in plangate.reasons(plangate.sample_records(
        [_att(0, num(5)), _att(1, num(6)), _att(2, num(5))], "q"), "q")
    # a repaired sample: the first attempt failed, the repair succeeded -> only the last attempt counts
    rs = plangate.reasons(plangate.sample_records(
        [_att(0, None, "KeyError"), _att(0, num(5)), _att(1, num(5)), _att(2, num(5))], "q"), "q")
    assert rs == []
    rs = plangate.reasons(plangate.sample_records(
        [_att(0, None, "KeyError"), _att(0, None, "KeyError"), _att(1, num(5)), _att(2, num(5))], "q"), "q")
    assert "error" in rs and "disagree" in rs
    rs = plangate.reasons(plangate.sample_records([_att(0, num(0)), _att(1, num(5)), _att(2, num(5))], "q"), "q")
    assert "gated" in rs and "disagree" in rs


def test_missing_sample_counts_as_failed():
    rs = plangate.reasons(plangate.sample_records([_att(0, num(5)), _att(1, num(5))], "q"), "q")
    assert rs == ["disagree", "error"]


def test_ambiguous_words_and_raw_tables_trigger_without_samples():
    easy = [_att(0, num(5)), _att(1, num(5)), _att(2, num(5))]
    assert plangate.reasons(plangate.sample_records(easy, "q"), "th nay ban dc bao nhiu tien") == ["ambiguous"]
    assert plangate.reasons(plangate.sample_records(easy, "q"), "tháng này có k đơn ship") == ["ambiguous"]
    assert plangate.reasons(plangate.sample_records(easy, "q"), "doanh thu tháng này", raw_tables=True) == ["raw_tables"]
    assert plangate.reasons(plangate.sample_records(easy, "q"), "doanh thu tháng này", ir_violation=True) == ["ir"]


def test_verify_rounds_are_ignored():
    logs = [_att(0, num(5)), {"seed": 0, "verify": "zero answer", "code": "y", "error": "", "answer": num(9)},
            _att(1, num(5)), _att(2, num(5))]
    assert plangate.should_plan(logs, "q") is False
