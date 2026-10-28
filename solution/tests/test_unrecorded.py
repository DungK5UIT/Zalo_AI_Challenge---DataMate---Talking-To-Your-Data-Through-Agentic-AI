from datamate.unrecorded import missing


def test_unrecorded_kinds():
    cols = {"makhach", "tenkhach", "ngay"}
    assert missing("Tháng 11/2025 khách nam mua tổng cộng bao nhiêu tiền?", cols) == "customer gender"
    assert missing("Có bao nhiêu khách hàng ở đường Trần Não?", cols) == "customer address"
    assert missing("Khách trung thực nhất tháng 10/2025 là ai?", cols) == "a personal quality"
    assert missing("Khách ở đường Trần Não mua bao nhiêu?", cols | {"diachi"}) is None  # the shop records it


def test_lookalike_words_are_not_unrecorded():
    cols = {"makhach"}
    assert missing("Tháng 2/2025 Keo dán ống PVC Bình Minh 200g bán được bao nhiêu?", cols) is None
    assert missing("Hết ngày 08/08/2026, hàng tồn trong kho tính giá vốn là bao nhiêu tiền?", cols) is None
    assert missing("dthu Sữa tươi trân châu đường đen (L) tháng 6", cols) is None
    assert missing("Trong tháng 9/2025, ai là thợ chăm chỉ nhất?", cols) is None  # defined by the rulebook


def test_profit_needs_a_cost_column():
    assert missing("Cho hỏi tháng 3/2025 cửa hàng lãi gộp bao nhiêu tiền?", {"ngay", "thanhtien"}) == (
        "the cost of goods sold")
    assert missing("Cho hỏi tháng 3/2025 cửa hàng lãi gộp bao nhiêu tiền?", {"giavonlucban"}) is None
