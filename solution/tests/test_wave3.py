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


def test_month_list_shares_the_trailing_year_and_year_to_date_spellings():
    t = hints.time_hints("Dthu th7, th8, th9/2025 lan luot moi thang bao nhieu?")
    assert t[0][1].startswith("every month listed, all of year 2025") and "H.month(2025, 7)" in t[0][1]
    assert not any("month_no_year" in e for _, e in t)
    t = hints.time_hints("Dthu tháng 3, tháng 4 và tháng 5 năm 2025 lần lượt bnhiu?")
    assert "H.month(2025, 3), H.month(2025, 4), H.month(2025, 5)" in t[0][1]
    assert hints.time_hints("Dau nam den hnay tong so dh bnhiu?")[0][1] == "H.year_to_date(AS_OF)"
    assert hints.time_hints("tháng 11 2025 bán gì")[0][1] == "H.month(2025, 11)"


def test_topic_hints_for_supplier_goods_money_profit_name_and_stock_value():
    assert "Which supplier" in hints.hint_text("check jum th6/2025 wan mik nhap hang cuar ncc nao nhiu tien nhut do ha")
    assert "Which supplier" in hints.hint_text("th1/2026 shop mik nhap tien hang kủa ncc nào lớn nhứt z hen")
    assert "Orders by their goods money" in hints.hint_text("Dem giup minh so don T9/2025 co tien hang tu 55.000d tro len nhe")
    assert "Orders by their goods money" not in hints.hint_text("tháng 9 nhập tiền hàng bao nhiêu?")
    assert "Which product earns the most gross profit" in hints.hint_text("T5/2026 sp nao lai gop nhieu nhat?")
    assert "H.stock_all" in hints.hint_text("Hết ngày 08/08/2026, hàng tồn trong kho tính giá vốn là bao nhiêu tiền?")
    assert "H.stock_all" in hints.hint_text("Hết ngày 22/07/2026, hàng còn dư trong kho của quán tính theo giá vốn là bao nhiêu tiền?")
    h = hints.hint_text("Cuối ngày 01/06/2025 tiệm có mấy mặt hàng hết hàng?")
    assert "Stock value: H.stock_all" not in h and "Out-of-stock at the end of a day" in h
    assert "Several values asked" in hints.hint_text("nợ còn lại chia theo tuổi nợ 0–7, 8–15 và trên 15 ngày, mỗi nhóm bao nhiêu?")


def test_stock_all_lists_every_product():
    L = pd.DataFrame({"ts": pd.to_datetime(["2025-05-01", "2025-05-02"]), "product_key": ["a", "b"], "product_code": ["A1", "B1"],
                      "product_name": ["A", "B"], "qty_base": [2.0, 5.0], "counts": [True, True]})
    N = pd.DataFrame({"ts": pd.to_datetime(["2025-04-01", "2025-04-01", "2025-04-02"]), "product_key": ["a", "b", "c"],
                      "product_code": ["A1", "B1", "C1"], "product_name": ["A", "B", "C"], "qty_base": [10.0, 3.0, 4.0],
                      "cancelled": [False, False, False]})
    s = H.stock_all(L, N, "2025-05-31").set_index("product_key")["stock"]
    assert s.to_dict() == {"a": 8.0, "b": -2.0, "c": 4.0}


def test_executor_turns_an_unmatched_literal_zero_into_a_repair(tmp_path):
    tables = {"a.csv": pd.DataFrame({"x": [1]})}
    sem = {"lines": pd.DataFrame({"ts": pd.to_datetime(["2025-05-01"]), "product_name": ["Đậu phụ rán giòn (phần)"],
                                  "amount": [15000.0], "counts": [True]})}
    pkl, cal, sp = tmp_path / "t.pkl", tmp_path / "cal.csv", tmp_path / "s.pkl"
    pkl.write_bytes(pickle.dumps(tables)); sp.write_bytes(pickle.dumps(sem))
    pd.DataFrame({"date": ["2025-01-01"]}).to_csv(cal, index=False)
    code = 'm = L.counts & (L.product_name == "Đậu phụ rán giòn")\nANSWER = {"type": "number", "answer": int(L.loc[m, "amount"].sum())}'
    ans, _, err = executor.run(code, str(pkl), str(cal), "2025-06-01", semantic_path=str(sp))
    assert ans is None and "LiteralMismatch" in err and "Đậu phụ rán giòn (phần)" in err
    code2 = 'm = L.counts & (L.product_name == "Đậu phụ rán giòn (phần)")\nANSWER = {"type": "number", "answer": int(L.loc[m, "amount"].sum())}'
    ans, _, err = executor.run(code2, str(pkl), str(cal), "2025-06-01", semantic_path=str(sp))
    assert err == "" and ans == {"type": "number", "answer": 15000}
    code3 = 'm = L.counts & (L.product_name == "Bún bò")\nANSWER = {"type": "number", "answer": 3}'  # not a zero answer: untouched
    ans, _, err = executor.run(code3, str(pkl), str(cal), "2025-06-01", semantic_path=str(sp))
    assert err == "" and ans == {"type": "number", "answer": 3}


def test_several_values_each_not_all():
    from datamate import hints
    assert any(t.startswith("Several values") for t in hints.topic_hints("Tháng này mỗi loại đồ uống bán được mấy ly?"))
    assert not any(t.startswith("Several values") for t in hints.topic_hints("Tháng này bán được mấy ly size M, tính mọi loại đồ uống?"))
    assert any(t.startswith("Several values") for t in hints.topic_hints("so ly size m ban dc, moi loai do uong lan luot bnhiu"))


def test_shipping_fee_hint_is_absolute():
    from datamate import hints
    t = hints.hint_text("5/26 tiem thu phi ship duoc bao nhieu tien?")
    assert ".abs().sum()" in t and "shipping fees positive" in t and "-X.loc" not in t


def test_find_names_over_codes_raises():
    import pytest
    from datamate import helpers as H
    assert H.find_names(["Povidine 10% chai 90ml", "Efticol 0,9%"], "ton kho povidine 10% chai 90ml hom nay") == ["Povidine 10% chai 90ml"]
    with pytest.raises(ValueError, match="product codes"):
        H.find_names(["SP0001", "SP0002", "SP0010"], "ton kho povidine 10% chai 90ml hom nay")
    assert H.find_names(["SP0001", "SP0002"], "ma SP0002 ban duoc may cai") == ["SP0002"]  # a code the question spells
    assert H.find_names(["Bia Tiger", "Bia 333"], "ton kho heineken") == []  # names that do not match: no error


def test_month_list_with_bare_numbers_shares_the_year():
    from datamate import hints
    t = dict(hints.time_hints("Dthu tháng 5, 6, 7/2025 lần lượt bnhiu?"))
    assert any("H.month(2025, 5), H.month(2025, 6), H.month(2025, 7)" in v for v in t.values()), t
    assert not any("month_no_year" in v for v in t.values())
    t = dict(hints.time_hints("Dthu th5, 6 va 7/2025?"))
    assert any("H.month(2025, 5), H.month(2025, 6), H.month(2025, 7)" in v for v in t.values()), t
    t = dict(hints.time_hints("Dthu tháng 5, tháng 6 và tháng 7 năm 2025?"))  # the old spelling still works
    assert any("H.month(2025, 5), H.month(2025, 6), H.month(2025, 7)" in v for v in t.values()), t
    t = dict(hints.time_hints("ngày 15/07/2025 bán được bao nhiêu?"))
    assert not any("every month" in v for v in t.values())


def test_counter_sales_and_order_money_hints():
    from datamate import hints
    assert "Counter / in-store" in hints.hint_text("Đơn bán tại quầy tháng ni, doanh thu mấy đồng?")
    assert "Counter / in-store" in hints.hint_text("Thang 1 nam 2026 don ban tai quay chiem may % tong dthu?")
    assert "Counter / in-store" not in hints.hint_text("Tháng 1/2026 doanh thu bao nhiêu?")
    assert "Order-level money" in hints.hint_text("Tổng tiền thu mua máy cũ của khách 6-2025 là bao nhiêu?")
    assert "Order-level money" in hints.hint_text("Th này khách phải trả tiệm tổng cộng bnhiu, xau khi trừ tiền bớt và tiền thu máy cũ?")
    assert "Order-level money" not in hints.hint_text("Tháng 3/2026 bán được mấy máy?")
    assert "Order-level money" not in hints.hint_text("Máy cũ 8/25 bán đc mấy chiếc vậy?")  # used phones sold: a product type
    assert "Order-level money" not in hints.hint_text("Tới hnay, mấy đơn bán chịu ghi ngày phải trả còn sau hôm nay vậy?")  # due dates
    assert "Order-level money" in hints.hint_text("9/2025 cộng các khoản tiền thu máy cũ trừ vào đơn, hết nhiêu tiền z?")
    assert "Order-level money" in hints.hint_text("Cho tôi hỏi 6-2026 trung bình mỗi đơn khách phải trả bao nhiêu?")
    assert "Delivered quantity" in hints.hint_text("Tới hôm nay, xe đã giao tổng cộng mấy cuộn Dây điện cho khách đặt tháng 4/2025?")
    assert "Delivered quantity" in hints.hint_text("Các đơn đặt tháng 3/2026, tới hôm nay đã chở đi bao nhiêu thùng Sơn Dulux?")
    t = hints.hint_text("check gium thang 8/2025 xe da giao tong cong may dot hang")  # delivery runs of a month, no order period
    assert "Delivered quantity" not in t and "Deliveries: use D" in t


def test_stock_in_big_unit_is_one_number():
    from datamate import hints
    t = hints.hint_text("Cho hỏi cuối ngày hôm nay Plusssz Max Multivitamin viên sủi tuýp 20 viên còn bao nhiêu tuýp?")
    assert "ONE number" in t and "split_units" in t


def test_executor_precedence_and_key_answer(tmp_path):
    from datamate import executor
    from tests.test_verify import _shop
    biz, cal = _shop(tmp_path)
    def run(code):
        return executor.run(code, biz["pickle"], cal, "2025-07-01", semantic_path=biz["semantic"])
    bad = ('m = L.counts & (L.product_name == "Nếp cái hoa vàng") | (L.product_name == "Bia Tiger")\n'
           'ANSWER = {"type": "number", "answer": int(L.loc[m, "qty_base"].sum())}')
    ans, _, err = run(bad)
    assert ans is None and "PrecedenceError: line 1" in err and ".isin" in err
    ok = ('m = (L.counts & (L.product_name == "Nếp cái hoa vàng")) | (L.product_name == "Bia Tiger")\n'
          's = "a & b | c"  # operators inside a string or a comment: & | fine\n'
          'ANSWER = {"type": "number", "answer": int(L.loc[m, "qty_base"].sum())}')
    ans, _, err = run(ok)
    assert err == "" and ans["answer"] == 29  # 2 + 3 kg of rice and one crate of 24 cans; HD3 is cancelled
    key = ('top = L[L.counts].groupby("customer_key")["amount"].sum().sort_values(ascending=False)\n'
           'ANSWER = {"type": "string", "answer": top.index[0]}')
    ans, _, err = run(key)
    assert ans is None and "KeyAnswer: 'lan' is a value of O.customer_key" in err and "customer_name" in err
    name = ('top = L[L.counts].groupby("customer_key").agg(a=("amount", "sum"), n=("customer_name", "first")).sort_values("a", ascending=False)\n'
            'ANSWER = {"type": "string", "answer": top.iloc[0]["n"]}')
    ans, _, err = run(name)
    assert err == "" and ans["answer"] == "Lan"


def test_pct_with_one_argument_is_a_ratio_in_percent():
    from datamate import helpers as H
    assert H.pct(0.3636) == 36.36 and H.pct(4, 11) == 36.36


def test_same_month_last_year_hint():
    from datamate import hints
    t = str(hints.time_hints("Thang 2/26 so voi cung thang nam truoc, doanh thu thay doi bao nhieu %?"))
    assert "H.month(2025, 2)" in t and "H.month(2026, 2)" in t
    t = str(hints.time_hints("Tháng 3/2026 so với cùng kỳ năm ngoái tăng mấy %?"))
    assert "H.month(2025, 3)" in t


def test_voucher_hint_gives_the_row_filters():
    from datamate import hints
    t = hints.hint_text("Tháng 12/2025 vâu chơ giảm cho khách tổng bao nhiêu?")
    assert "X.product_name == 'Voucher'] alone" in t and "str.contains('điểm')" in t and "'<n>'" in t


def test_repairs_table_has_counts(tmp_path):
    import pandas as pd
    from datamate import semantic
    T = {"SoSuaXe.xlsx": pd.DataFrame({"Ngày": pd.to_datetime(["2026-03-02", "2026-03-03"]),
                                       "Xe": ["Air Blade 59X1-12345", "Vision 59X2-23456"],
                                       "Làm gì": ["vá ruột", "thay nhớt"], "Thợ": ["Đạt", "Phúc"],
                                       "Tiền": [50000, 120000], "Ghi chú": ["", ""]})}
    readme = ("# Tiệm sửa xe\n\n## Cột trong `SoSuaXe.xlsx`\n- **Ngày**: ngày sửa\n- **Xe**: dòng xe và biển số\n"
              "- **Làm gì**: các việc đã làm trên xe\n- **Thợ**: thợ sửa\n- **Tiền**: số tiền của phiếu\n- **Ghi chú**: ghi chú\n")
    R = semantic.build(T, readme).get("repairs")
    assert R is not None and R["counts"].tolist() == [True, True] and R["model"].tolist() == ["Air Blade", "Vision"]


def test_executor_month_only_qualifier_and_fee_checks(tmp_path):
    import pandas as pd, pickle
    from datamate import executor, semantic
    from tests.test_semantic import README, _T
    T = _T([["A", "2025-05-01", "Xong", "An", "Sữa X số 4", 1, "lon", 10],
            ["B", "2026-05-02", "Xong", "An", "Sữa X số 2", 2, "lon", 20],
            ["C", "2026-05-03", "Xong", "An", "Phí ship", 1, "lần", 15],
            ["D", "2026-05-03", "Xong", "An", "Trà đào", 1, "ly", 15]])
    T["hang_hoa.csv"] = pd.DataFrame({"Tên hàng hóa": ["Sữa X số 4", "Sữa X số 2", "Trà đào"],
                                      "Nhóm hàng": ["sữa bột", "sữa bột", "trà"], "Size": ["Số 4", "Số 2", None]})
    S = semantic.build(T, README)
    pkl, spk, cal = tmp_path / "t.pkl", tmp_path / "s.pkl", tmp_path / "cal.csv"
    pkl.write_bytes(pickle.dumps(T)); spk.write_bytes(pickle.dumps(S))
    pd.DataFrame({"date": ["2025-01-01"]}).to_csv(cal, index=False)
    def run(code, question=""):
        return executor.run(code, str(pkl), str(cal), "2026-07-01", semantic_path=str(spk), question=question)
    q = "Tháng 5/2026 bán được mấy lon sữa bột số 4?"
    ans, _, err = run('m = L.counts & (L.ts.dt.month == 5) & (L.group == "sữa bột") & (L.size_label == "Số 4")\n'
                      'ANSWER = {"type": "number", "answer": int(L.loc[m, "qty_base"].sum())}', q)
    assert ans is None and "MonthOnly" in err
    ans, _, err = run('m = L.counts & H.in_period(L.ts, H.month(2026, 5)) & (L.group == "sữa bột")\n'
                      'ANSWER = {"type": "number", "answer": int(L.loc[m, "qty_base"].sum())}', q)
    assert ans is None and "QualifierMissing" in err and "'Số 4'" in err and "L.size_label" in err
    ok = ('m = L.counts & H.in_period(L.ts, H.month(2026, 5)) & (L.group == "sữa bột") & (L.size_label == "Số 4")\n'
          'ANSWER = {"type": "number", "answer": int(L.loc[m, "qty_base"].sum())}')
    ans, _, err = run(ok, q)
    assert err == "" and ans["answer"] == 0  # the Số 4 line is in 2025: the program is right, the data says 0
    ans, _, err = run(ok.replace('(L.size_label == "Số 4")', 'L.product_name.str.contains("số 4")'), q)
    assert err == ""  # the literal carries the qualifier: no complaint
    ans, _, err = run('ANSWER = {"type": "number", "answer": int(L.loc[L.counts, "qty_base"].sum())}',
                      "Tháng này khách trả nợ cho quán được bao nhiêu tiền?")  # 'trà' (group) unaccents to 'tra' = trả: no complaint
    assert err == "" and ans["answer"] == 5
    if bool(S["lines"]["fee"].any()):
        ans, _, err = run('n = L[L.counts].groupby("product_key")["order_id"].nunique()\n'
                          'ANSWER = {"type": "number", "answer": int((n >= 1).sum())}', "Có mấy mặt hàng có mặt trong ít nhất 1 đơn?")
        assert ans is None and "FeeLines" in err
        ans, _, err = run('n = L[L.counts & ~L.fee].groupby("product_key")["order_id"].nunique()\n'
                          'ANSWER = {"type": "number", "answer": int((n >= 1).sum())}', "Có mấy mặt hàng có mặt trong ít nhất 1 đơn?")
        assert err == "" and ans["answer"] == 3


def test_executor_accepts_numpy_float_answers(tmp_path):
    from datamate import executor
    from tests.test_verify import _shop
    biz, cal = _shop(tmp_path)
    code = ('a = L.loc[L.counts, "amount"].sum(); b = L["amount"].sum()\n'
            'ANSWER = {"type": "percent", "answer": H.pct_change(a, b)}')  # numpy float64: numpy >= 2.2 raises on `v == []`
    ans, _, err = executor.run(code, biz["pickle"], cal, "2025-07-01", semantic_path=biz["semantic"])
    assert err == "" and ans["type"] == "percent" and ans["answer"] < 0
