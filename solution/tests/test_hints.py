from datamate import hints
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


def _topics(q):
    from datamate.hints import topic_hints
    return [t.split(":")[0] for t in topic_hints(q)]


def test_topic_recipes():
    assert _topics("khach Phung Dat Trang thang 2/2025 no them bao nhieu, tra duoc bao nhieu") == ["Debt (rulebook §4)"]
    assert _topics("Giá nhập bình quân một hộp Efferalgan tháng 2 năm 2026") == ["Purchases"]
    assert _topics("nhang đổi giá từ 26.000đ lên 27.500đ vào ngày 24/01/2026, 7 ngày kể từ ngày đó") == [
        "Price-increase effect"]
    assert _topics("ngày 25/09/2025 cửa hàng bán Kẹo Alpenliebe giá bao nhiêu một gói") == ["Price on day D"]
    assert _topics("Cà phê muối (L) bán được bao nhiêu ly tháng 3/2026") == [
        "Counting in a unit word ('mấy ly', 'bao nhiêu lon')"]  # the size in the name is not a size question


def test_new_definition_recipes():
    assert _topics("Th3/2026 trung bình mỗi thứ Tư tiệm sửa mấy lượt xe?") == ["Average per weekday X"]
    assert _topics("Tuần trước bình quân một đơn có doanh thu bao nhiêu?") == ["Average per order"]
    assert _topics("Khách sộp nhất tháng 5/2026 là ai?") == ["Biggest spender ('khách sộp')"]
    assert "Biggest spender ('khách sộp')" not in _topics("Th này sốp bán ra bnhiu lon sữa bột số 4")


def test_shift_and_unit_count_recipes():
    assert _topics("ca chieu tuan roi dthu duoc bao nhieu") == ["Shift"]
    assert _topics("Tuần trước cửa hàng bán ra tổng cộng mấy ly?") == ["Counting in a unit word ('mấy ly', 'bao nhiêu lon')"]


def test_no_control_characters_in_source():
    import pathlib
    for p in pathlib.Path(__file__).resolve().parents[1].joinpath("datamate").glob("*.py"):
        assert "\x08" not in p.read_text(encoding="utf-8"), p.name


def test_chat_spellings_of_time_words():
    assert _exprs("Hom ni quan duoc may don roi?") == ["H.today(AS_OF)"]
    assert _exprs("6-2025 trung binh 1 don dem ve bao nhieu doanh thu?") == ["H.month(2025, 6)"]
    assert _exprs("Q1/2026 tiem co tat ca bao nhieu don?") == ["H.quarter(2026, 1)"]
    assert _exprs("tuần trc ca chiều được mấy đơn") == ["H.last_week(AS_OF)"]
    assert _exprs("Đầu năm tới chừ quán được mấy đơn") == ["H.year_to_date(AS_OF)"]
    assert _exprs("Dthu th này so với cùng số ngày đầu th trước") == [
        "H.this_month(AS_OF)", "H.prev_month_same_days(AS_OF)"]
    assert _exprs("Tháng ba quán có bao nhiêu đơn bị huỷ") == ["H.month_no_year(3, AS_OF)"]
    assert _exprs("tháng mười một 2025 bán bao nhiêu") == ["H.month(2025, 11)"]


def test_next_month_is_not_june_and_ranges_keep_previous_month_generic():
    e = _exprs("Từ th5/2025 đến th7/2025 dthu tháng sau có luôn hơn tháng trước hông?")
    assert e[:3] == ["H.month(2025, 5)", "every month of the range, both ends included: H.month(2025, 5), "
                 "H.month(2025, 6), H.month(2025, 7)", "H.month(2025, 7)"]
    assert _exprs("Tháng sáu 2025 bán bao nhiêu") == ["H.month(2025, 6)"]
    assert _exprs("Bán 6-12 tháng") == []


def test_profit_and_lot_recipes():
    assert "Profit" in _topics("Lợi nhuận gộp 2/2026 được bnhiu?")
    assert "Lots / expiry" in _topics("Lô Oresol 245 DHG hộp 20 gói gần hết hạn nhất, hsd là ngày mấy z?")
    assert "Lots / expiry" not in _topics("có mấy đơn bán chịu ghi ngày phải trả muộn hơn hôm nay (hạn đúng hôm nay không tính)")
    # a list of products by expiry is ordered by the earliest expiry (rulebook §9), not by product key
    from datamate import hints
    t = hints.hint_text("hàng nào hết hạn trong 120 ngày tới mà hiện vẫn còn tồn kho")
    assert "EARLIEST qualifying expiry" in t and "sort_values(['exp', 'code'])" in t
    assert "Profit" not in _topics("khách trả lại hàng bao nhiêu đơn")


def test_month_to_date_ranges_and_chat_amounts():
    assert _exprs("dthu tu mung 1 toi het hom nay so vs cung ky thang trc") == [
        "H.this_month(AS_OF)  (day 1 of this month to the end of today)", "H.prev_month_same_days(AS_OF)"]
    assert _exprs("Từ đầu tháng này đến hết hôm nay so cùng kỳ tháng rồi") == [
        "H.this_month(AS_OF)  (day 1 of this month to the end of today)", "H.prev_month_same_days(AS_OF)"]
    assert "H.month(2026, 1)" in _exprs("tháng nào cao nhất trong 3 tháng từ th12/2025 đến th2/2026")[1]
    assert "H.month_no_year(4, AS_OF)" not in _exprs("3 tháng từ th12/2025 đến th2/2026")
    assert hints.money_amounts("mấy bữa bán được từ 10 củ trở lên") == [("10 cu", 10000000)]
    assert hints.money_amounts("đơn từ 1tr5, 190k, 9.500.000d, iPhone 128GB") == [
        ("1tr5", 1500000), ("190k", 190000), ("9.500.000d", 9500000)]


def test_chat_question_kinds():
    assert _topics("9/2025 binh quan 1 don dc bao nhieu doanh thu?") == ["Average per order"]
    assert _topics("Bìn quân 1 đơn th3/2026 bao nhiêu tiền?") == ["Average per order"]
    assert _topics("T11/2025 bao nhieu ngay doanh thu tu 9.500.000d tro len?") == ["Counting days"]
    assert _topics("Hôm nay bán đc bn hôm nay") == []
    assert _topics("Thang 6 nam 2025 quan co may don bi huy?") == ["Cancelled orders", "'đh' / 'dh' / 'o đờ' = đơn hàng"]
    assert _topics("Tháng này doanh thu các đơn trả bằng chuyển khoản được bao nhiêu?") == ["Payment method"]
    assert _topics("Quý 3/2025 quán bán được bnhiu đh?") == ["'đh' / 'dh' / 'o đờ' = đơn hàng"]
    assert _topics("Tháng 8/2026 quán cất hàng hết bao nhiêu tiền?") == ["Purchases"]
    assert _topics("Ca th8/2025 quan ban duoc tong cong bao nhieu tien vay?") == ["'ca tháng / cả tuần' = cả (the whole period), not a shift."]
    assert _topics("dthu th9/2025 wa th10/2025 rui th11/2025 co tang lien tuc khoong??") == ["Yes / no question", "Month-over-month inside 'từ A đến B'"]
    assert _topics("Dthu th1/2026, th2/2026, th3/2026 có tăng liên tục ko ha?") == ["Yes / no question", "Month-over-month inside 'từ A đến B'"]
    assert _topics("T4/2026 có mấy đơn bị huỷ ha?")[0] == "Cancelled orders"
    assert _topics("Doanh thu 3 thang tu th3/2025 den th5/2025, thang nao cao nhat?") == ["Which month"]


def test_this_month_versus_last_month_takes_the_same_days():
    """Rulebook §2: 'tháng này' compared with 'tháng trước' = the same number of days of last month."""
    e = _exprs("Tháng này tới giờ dthu so với tháng trước tăng hay giảm mấy % z?")
    assert e[0] == "H.this_month(AS_OF)" and e[1].startswith("H.prev_month_same_days(AS_OF)")
    assert _exprs("dthu tháng trước là bao nhiêu") == ["H.last_month(AS_OF)"]  # alone: the whole month
    assert _exprs("Tháng 9/2025 so với tháng trước tăng bao nhiêu %")[1].startswith("H.month(2025, 8)")


def test_telex_typos_in_time_phrases():
    assert _exprs("so don quys 3/2025 la nhieu") == ["H.quarter(2025, 3)"]
    assert _exprs("qui 2 nam 2025") == ["H.quarter(2025, 2)"]
    assert _exprs("loi gop thang 9 nawm 2025") == ["H.month(2025, 9)"]


def test_unaccented_tinh_moi_loai_means_all_of_them():
    from datamate import hints
    assert not any(t.startswith("Several values") for t in hints.topic_hints(
        "check gium trong thang 1/2025, so ly size M ban dc la bao nhieu, tinh moi loai do uong"))
    assert any(t.startswith("Several values") for t in hints.topic_hints(
        "thang 10/2025, dthu cac don tra bang chuyen khoan va cac don tra bang tm moi loai bnhiu"))
    assert not any(t.startswith("Several values") for t in hints.topic_hints("tính mọi loại đồ uống, tháng này bán mấy ly size M?"))


def test_telex_keys_left_as_letters_are_explained():
    from datamate import hints
    t = hints.hint_text("doanh thu từ đầu năm tới heets hnay là bao nhiêu nhỉ")
    assert "'heets' = 'hết'" in t and "H.year_to_date(AS_OF)" in t
    assert "Chat typing" not in hints.hint_text("doanh thu từ đầu năm tới hết hôm nay là bao nhiêu")


def test_portions_unsold_and_more_telex():
    from datamate import hints
    t = hints.hint_text("check gium trong thang 8 nam 2025 cua hang ban duoc may phan topping tran chau den")
    assert "how many PORTIONS" in t
    assert "PORTIONS" not in hints.hint_text("Tiền bán 6/2026 so tháng liền trước thay đổi mấy phần trawm?")
    t = hints.hint_text("giai đoạn từ 25/06/2026 đến heets 01/07/2026 có tổng cộng mấy mặt hàng ees, bán ko dc món nào hả")
    assert "Unsold items" in t and "'ees' = 'ế (unsold)'" in t and "'heets' = 'hết'" in t
    assert "Unsold items" in hints.hint_text("tuần rồi món nào bán không được cái nào?")


def test_order_count_comparison_stays_a_count():
    t = hints.hint_text("Th1/2026 so don ca chieu cao hay thap hon ca sang bao nhieu %?")
    assert "NUMBER of counted orders" in t
    t = hints.hint_text("số đơn tháng 3 nhiều hơn tháng 2 bao nhiêu?")
    assert "NUMBER of counted orders" in t
    assert "NUMBER of counted orders" not in hints.hint_text("so don bi huy trong thang 5 nam 2025 la bao nhieu")


def test_share_of_orders_hint_uses_counted_orders_except_for_the_cancellation_rate():
    assert "COUNTED" in hints.hint_text("Đơn có thu lại máy cũ 4-2026 chiếm mấy % tổng đơn?")
    assert "COUNTED" in hints.hint_text("Tỉ lệ đơn ship trên tổng số đơn tháng 3/2026 là bao nhiêu %?")
    assert "COUNTED" not in hints.hint_text("xem giups tỉ lệ huyr đơn tháng này là nhiêu %")
    assert "COUNTED" not in hints.hint_text("tỉ lệ huỷ đơn trên tổng đơn tháng 5/2025 là bao nhiêu %")
    assert "COUNTED" not in hints.hint_text("Khách có mua hồi th6/2025, bao nhiêu % mua ít nhất 4 đơn z?")




def test_commission_hint_multiplies_the_slip_amount_by_the_staff_rate():
    t = hints.hint_text("Tháng 8/2025 thợ Đoàn Bảo Phúc lãnh bao nhiêu tiền huê hồng?")
    assert "commission %" in t and "never the amount alone" in t
    assert "commission %" in hints.hint_text("Th2/2026 thợ mô hoa hồng cao nhất?")
    assert "commission %" not in hints.hint_text("Th3/2026 thợ mô làm nhiều lựơt xe nhất?")


def test_purchases_minus_sales_hint():
    for q in ("nhờ xíu nha, trog th3/2026 shop mik banh croissant nhập zìa tru so ban ra thi dc bnhiu cai luôn đi e",
              "Chênh lệch nhập trừ bán của Smecta hộp 30 gói trong tháng 4 năm 2026 là bao nhiêu gói?",
              "Biosubtyl-II hộp 25 gói T11/2025: tổng gói nhập trừ tổng gói bán?"):
        assert "MINUS counted sales" in hints.hint_text(q), q
    assert "MINUS counted sales" not in hints.hint_text("Tháng 3/2026 nhập hàng hết bao nhiêu tiền?")


def test_unit_count_hint_accepts_the_nheiu_misspelling():
    assert "Counting in a unit word" in hints.hint_text("30 ngay gan nhat quan ban duoc tat ca bao nheiu ly?")
    assert "Counting in a unit word" in hints.hint_text("thang nay ban dc bnhieu chai?")


def test_more_or_less_by_percent_is_a_relative_change():
    t = hints.hint_text("Tuan truoc so don ca chieu hon hay kem ca sang bnhiu %?")
    assert "H.pct_change(A, B)" in t
    assert "H.pct_change(A, B)" in hints.hint_text("Trong tháng 5/2025, doanh thu ca chiều hơn hay kém ca sáng bao nhiêu phần trăm v")
    assert "H.pct_change(A, B)" not in hints.hint_text("Th4/2026 máy mới chiếm mấy % tiền bán máy?")


def test_supplier_spend_sums_line_amounts_not_the_slip_total():
    assert "never sum it over lines" in hints.hint_text("Thang nay nhap cua ncc nao nhieu tien nhat z?")
    assert "never sum it over lines" in hints.hint_text("thang 9/2025 tien nhap hang tu nha cung cap nao cao nhat")
    assert "never sum it over lines" not in hints.hint_text("Tháng 3/2026 nhập hàng hết bao nhiêu tiền?")


def test_repeat_vehicles_count_paid_slips_over_one_period():
    t = hints.hint_text("Th9/2025 đến hết th11/2025 tiệm có bnhiu xe khách quen, tức xe vô sửa từ 2 lần trở lên z?")
    assert "PAID slips" in t and "do not pd.concat" in t
    assert "PAID slips" in hints.hint_text("Tháng 10 năm 2025 có mấy chiếc xe vô sửa từ 2 lần trở lênn?")
    assert "PAID slips" not in hints.hint_text("Tháng 10/2025 có bao nhiêu lượt xe vô sửa?")


def test_tien_misspelt_with_the_wrong_accent_is_named():
    assert "'tền' = 'tiền (money)'" in hints.hint_text("Tuần trước bán được bao nhiêu tền ha?")
    assert "tền" not in hints.hint_text("Tuần trước bán được bao nhiêu tiền ha?")


def test_expiry_list_code_map_and_days_before_tet():
    t = hints.hint_text("Kể giúp các sp còn lô tồn hết hạn trong 90 ngày tới.")
    assert "L.drop_duplicates('product_key').set_index('product_key').product_code" in t
    t = hints.hint_text("Dịp Tết âm lịch 2026 so với 17 ngày trước Tết, dthu cao hay thấp hơn mấy %?")
    assert "tet[0] - pd.Timedelta(days=N)" in t and "H.tet(lunar_year, CAL)" in t
    assert "tet[0] - pd.Timedelta" not in hints.hint_text("Dịp Tết 2026 bán được bao nhiêu tiền?")


def test_weekday_mapping_and_out_of_stock_hints():
    h = hints.hint_text("các ngày thứ 3 tháng này trung bình 1 ngày có bao nhiêu lượt xe vào shop")
    assert "thứ 3 = Tuesday (1)" in h
    h = hints.hint_text("Hết ngày hôm nay tiệm đang đứt hàng mấy mặt hàng?")
    assert "Out-of-stock at the end of a day" in h                       # 'đứt hàng' triggers the rulebook §5 stock hint
    assert "Out-of-stock at the end of a day" not in hints.hint_text("tháng này mặt hàng nào bán ế nhất")
    assert "Out-of-stock at the end of a day" not in hints.hint_text("tháng này món nào cháy hàng nhất")   # cháy hàng = sells out
