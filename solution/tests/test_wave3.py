import pickle

import pandas as pd

from datamate import executor, helpers as H, hints, unrecorded


def test_group_rules_match_unaccented_and_double_spaced_names():
    assert H.group_from_name("Bac xiu (M)", "café") == "cà phê" and H.group_from_name("Sinh  tố xoài (M)") == "sinh tố"
    assert H.group_from_name("Tra dao cam sa (M)", "café") == "trà" and H.group_from_name("Cold  brew (L)") == "cà phê"
    assert H.group_from_name("Tra dao cam sa (M)") is None  # trade unknown: no loose match ('ổ cắm' would bite)
    names = ["Cà phê đen (M)", "Ca phe sua (M)", "Bac xiu (M)", "Trà sữa trân châu (M)", "Banh tiramisu",
             "Nước  ép cam (M)", "Da xay cookie (M)", "Topping Pudding trứng", "Soda chanh (M)", "Sinh  tố xoài (M)"]
    assert H.group_domain(names)[0] == "café"


def test_executor_drops_warranty_visits_and_expenses_after_today(tmp_path):
    tables = {"a.csv": pd.DataFrame({"x": [1]})}
    sem = {"warranty": pd.DataFrame({"ts": pd.to_datetime(["2025-05-01", "2025-06-01", "2025-06-02"]), "imei": ["1", "2", "3"]}),
           "expenses": pd.DataFrame({"ts": pd.to_datetime(["2025-05-30", "2025-07-01"]), "amount": [10, 20]}),
           "deliveries": pd.DataFrame({"ts": pd.to_datetime(["2025-05-30", "2025-06-01", "2025-06-03"]), "order_id": ["a"] * 3, "round": [1, 2, 3]})}
    pkl, cal, sp = tmp_path / "t.pkl", tmp_path / "cal.csv", tmp_path / "s.pkl"
    pkl.write_bytes(pickle.dumps(tables)); sp.write_bytes(pickle.dumps(sem))
    pd.DataFrame({"date": ["2025-01-01"]}).to_csv(cal, index=False)
    code = 'ANSWER = {"type": "list", "answer": [len(W), int(E["amount"].sum()), int(D["round"].max())]}'
    ans, _, err = executor.run(code, str(pkl), str(cal), "2025-06-01", semantic_path=str(sp))
    assert err == "" and ans == {"type": "list", "answer": [2, 10, 2]}


def test_revenue_superlative_and_month_over_month_hints():
    t = hints.hint_text("Trong T5/2026, ngày mô dthu lên cao nhất?")
    assert "Highest-revenue day" in t
    assert "Highest-revenue day" in hints.hint_text("Ngay dthu cao nhat T7/2026, ngay nao nhi?")
    assert "Highest-revenue day" not in hints.hint_text("Tháng 5 ngày nào đắt khách nhất?")
    assert "Month-over-month" in hints.hint_text("Doanh thu tu 12/25 den 2/26 co thang sau luon cao hon thang truoc khong?")


def test_return_reason_questions_need_a_reason_column():
    caps = {"reasons": (False, "no reason column")}
    assert unrecorded.missing_capability("6-2025 khách trả món vì món bị lỗi nhiều hơn hay vì gọi nhầm nhiều hơn hả?", caps)
    assert unrecorded.missing_capability("tháng 3 bao nhiêu đơn huỷ vì khách đổi ý?", caps)
    assert unrecorded.missing_capability("Th5/2026 khách huỷ đơn chủ yếu vì sao z?", caps)
    assert unrecorded.missing_capability("T9/2025 có mấy đơn khách trả lại vì gọi nhầm món?", caps)
    assert not unrecorded.missing_capability("tháng 3 bao nhiêu đơn bị huỷ?", caps)
    assert not unrecorded.missing_capability("vì sao tháng 3 doanh thu giảm?", caps)
    assert not unrecorded.missing_capability("6-2025 khách trả bao nhiêu món?", caps)


def test_average_per_unit_and_year_after_month_list_hints():
    assert "Average per unit sold" in hints.hint_text("Th này ko tính phụ kiện, trung bình 1 máy đt bán đc bnhiu tiền?")
    assert "Average per unit sold" not in hints.hint_text("9/2025 binh quan 1 don dc bao nhieu doanh thu?")
    assert "belongs to every month listed" in hints.hint_text("Dthu th7, th8, th9/2025 lan luot moi thang bao nhieu?")


def test_unaccented_lai_gop_is_gross_profit():
    t = hints.hint_text("11/25 tiem lai gop bao nhieu z?")
    assert "gross profit" in t and "not instalments" in t


def test_due_date_voucher_and_respectively_hints():
    t = hints.hint_text("Tới hôm nay, có mấy đơn bán chịu ghi ngày phải trả muộn hơn hôm nay (hạn đúng hôm nay không tính)?")
    assert "Credit due dates" in t and "H.up_to(AS_OF)" in t
    assert "Credit due dates" in hints.hint_text("Tới hnay, mấy đơn bán chịu ghi ngày phải trả còn sau hôm nay vậy?")
    assert "Credit due dates" not in hints.hint_text("Hàng nào hết hạn trong 30 ngày tới?")
    v = hints.hint_text("Tháng 12/2025 vâu chơ giảm cho khách tổng bao nhiêu?")
    assert "Vouchers" in v and "X.counts" in v and "'voucher' alone" in v
    r = hints.hint_text("Th7/2025 dthu đơn trả bằng ví điện tử với đơn trả bằng tiền mặt lần nượt bnhiu?")
    assert "Several values asked: answer type list" in r


def test_payment_method_chat_spellings_hint():
    t = hints.hint_text("Th3/2026, dthu các đơn trả xi ô đi và các đơn trả ví điện tử lần lượt là bnhiu?")
    assert "Payment method" in t and "'xi ô đi'" in t and "Several values asked" in t
    assert "Payment method" in hints.hint_text("Tháng này đơn COD được bao nhiêu tiền?")


def test_month_short_year_is_never_a_day():
    from datamate import selector
    t = hints.hint_text("5/26 tiem thu phi ship duoc bao nhieu tien?")
    assert "H.month(2026, 5)" in t and "never a day" in t and "26/5" in t
    assert "never a day" not in hints.hint_text("Tháng 5/2026 thu phí ship bao nhiêu?")
    assert "authoritative" in selector.prompt([({"type": "number", "answer": 1}, 3, "ANSWER = 1", "")], 6)
