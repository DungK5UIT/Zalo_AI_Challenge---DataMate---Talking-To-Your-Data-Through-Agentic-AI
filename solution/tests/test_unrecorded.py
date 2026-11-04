from datamate.unrecorded import missing, side_absent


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


def test_product_quality_and_customer_area():
    cols = {"tenhang", "sl", "thanhtien", "khach"}
    assert missing("Mặt hàng có chất lượng tốt nhất tháng 10/2025 là gì?", cols) == "product quality"
    assert missing("Trong tháng 11/2025, sản phẩm nào ngon nhất?", cols) == "product quality"
    assert missing("Tháng 8/2025 khách ở Trường Chinh mua nhiều tiền hơn hay khách ở Lạc Long Quân?", cols) == \
        "customer address"
    assert missing("Tháng 1/2026 đơn bán tại quầy chiếm mấy % doanh thu?", cols) is None


def test_advice_and_periods_outside_the_data():
    import pandas as pd
    from datamate.unrecorded import out_of_range
    cols = {"tenhang"}
    assert missing("thuốc nhôm phosphat người lớn nên uống mỗi lần mấy viên", cols) == "advice that is not shop data"
    assert missing("Bà bầu dùng Acemuc Kids 200mg hộp 30 gói được không?", cols) == "advice that is not shop data"
    assert missing("Th7/2025 ban ra bao nhieu chiec dien thoai, ca may moi lan may cu?", cols) is None
    r = {"lines": (pd.Timestamp("2025-04-01"), pd.Timestamp("2026-08-10"))}
    assert out_of_range("dthu thang 2/2025 bnhiu", "2026-09-14", r)
    assert out_of_range("Tháng này doanh thu bao nhiêu?", "2026-09-14", r)  # data ended in August
    assert out_of_range("Tháng 4/2025 doanh thu bao nhiêu?", "2026-09-14", r) is None  # partly inside: computed
    assert out_of_range("Tháng 4/2025 so với tháng trước tăng mấy %?", "2026-09-14", r)  # March has no data


def test_side_absent_only_when_the_builder_found_nothing():
    assert side_absent({"status": {"payments": "absent"}}, "payments")
    assert not side_absent({"status": {"payments": "error: KeyError: 'x'"}}, "payments")
    assert not side_absent({"status": {"payments": "ok"}}, "payments")
    assert not side_absent({"status": {}}, "payments")  # never tried
    assert not side_absent({}, "payments") and not side_absent(None, "payments")


def test_trust_is_an_unrecorded_quality_but_main_supplier_is_not():
    """v44: 'uy tín / đáng tin (cậy) / tin cậy / có tâm' is a quality nobody records (rulebook §7); only 'chính'
    (most purchase slips) is defined, so only it keeps the main-supplier hint."""
    from datamate import hints
    cols = {"ncc", "maphieu", "ngaynhap"}
    for q in ("Quý 3/2025 bên cung cấp nào uy tín nhất?", "ncc nao dang tin nhat thang 4",
              "Tháng 5/2025 nhà cung cấp tin cậy nhất là ai?", "thợ nào làm việc có tâm nhất tháng 2?",
              "Ai là nhân viên có tâm nhất?"):
        assert missing(q, cols) == "a personal quality", q
    assert missing("Tháng 6/2025 nhà cung cấp chính là ai?", cols) is None
    assert missing("cỡ tầm bao nhiêu đơn mỗi ngày tháng 3?", cols) is None  # "co tam" = about, not a quality
    assert "Main supplier: the most" in hints.hint_text("Tháng 6/2025 nhà cung cấp chính là ai?")
    assert "Main supplier" not in hints.hint_text("Tháng 5/2025 nhà cung cấp tin cậy nhất là ai?")
