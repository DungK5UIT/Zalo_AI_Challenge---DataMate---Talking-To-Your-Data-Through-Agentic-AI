from datamate.hints import hint_text, time_hints


def _exprs(q):
    return [e for _, e in time_hints(q)]


def test_month_written_many_ways():
    assert _exprs("dthu thang 3/2026") == ["H.month(2026, 3)"]
    assert _exprs("Th7/2025 có mấy món") == ["H.month(2025, 7)"]
    assert _exprs("tháng 2 năm 2026") == ["H.month(2026, 2)"]


def test_quarter_is_not_read_as_month():
    assert _exprs("quy 2/2026 co bn don") == ["H.quarter(2026, 2)"]
    assert _exprs("Quý 1 năm 2025 dthu") == ["H.quarter(2025, 1)"]


def test_yesterday_slang():
    for q in ("dthu bua qua", "hqua ban may don", "Doanh thu hôm qua"):
        assert _exprs(q) == ["H.yesterday(AS_OF)"]


def test_range_and_end_of_day():
    assert _exprs("từ 01/07/2025 đến hết 07/07/2025") == ['H.days("2025-07-01", "2025-07-07")  (both days included)']
    assert _exprs("Đến hết ngày 17/12/2025, còn nợ bao nhiêu")[0].startswith('H.up_to("2025-12-17")')


def test_no_time_phrase_no_hint():
    assert hint_text("mặt hàng nào bán chạy nhất") == ""
