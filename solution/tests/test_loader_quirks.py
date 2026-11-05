"""Xưởng v2 stress findings: shop books the loader must read the same as their clean version."""
import os
import tempfile

from datamate import loader

HEAD = "Mã bill,Ngày,Status,Khách,Tiền hàng\n"
BODY = "".join(f"HD{i:03d},0{i % 9 + 1}/03/2026,completed,Khách lẻ,{100000 * i}\n" for i in range(1, 8))


def _load(text, name="ban_hang.csv"):
    d = tempfile.mkdtemp()
    with open(os.path.join(d, name), "w", encoding="utf-8-sig") as f:
        f.write(text)
    return next(iter(loader.load_business(d).values()))


def test_title_lines_above_the_csv_header():
    clean = _load(HEAD + BODY)
    titled = _load("BÁO CÁO BÁN HÀNG\nNgười lập: chủ tiệm\n\n" + HEAD + BODY)
    assert list(titled.columns) == list(clean.columns)
    assert len(titled) == len(clean) == 7


def test_unnamed_index_column_does_not_hide_the_header():
    rows = ["," + HEAD.strip()] + [f"{i},{r}" for i, r in enumerate(BODY.strip().splitlines(), 1)]
    df = _load("\n".join(rows) + "\n")
    assert "Mã bill" in df.columns and "Tiền hàng" in df.columns
    assert len(df) == 7 and df["Mã bill"].iloc[0] == "HD001"


def test_header_row_prefers_words_over_numbers():
    rows = [["", "Mã", "Tên", "SL"], ["1", "SP1", "Bia", "2"]]
    assert loader._header_row(rows) == 0


def test_lone_note_rows_are_not_records():
    import pandas as pd
    rows = [[f"HD{i}", f"Hàng {i}", i * 1000, "xong"] for i in range(10)]
    rows.insert(3, ["*** hết trang ***", None, None, None])
    rows.insert(7, [None, None, None, "(chuyển sang sổ mới)"])
    rows.insert(8, ["HD99", None, None, None])          # a lone code is kept: it may be a record with blanks
    df = loader._drop_footer_rows(pd.DataFrame(rows, columns=["Mã", "Tên", "Tiền", "TT"]))
    assert len(df) == 11 and "HD99" in set(df["Mã"])


def test_unaccented_day_subtotal_filling_half_the_row_is_dropped():
    import pandas as pd
    rows = [[f"HD{i}", "01/03/2026", "completed", "An", "Tiền mặt", 1000 * i, 0, 1000 * i] for i in range(1, 9)]
    rows.insert(4, ["Cong ngay 01/03/2026", None, None, None, None, 10000, 0, 10000])
    df = loader._drop_footer_rows(pd.DataFrame(rows, columns=["Mã bill", "Ngày", "Status", "Khách", "HTTT", "Tien hang", "Phí giao", "TongTien"]))
    assert len(df) == 8 and not df["Mã bill"].str.startswith("Cong").any()


def test_iso_datetime_with_t_keeps_its_time():
    from datamate.parse import to_date
    assert str(to_date("2025-11-01T08:33:12")) == "2025-11-01 08:33:12"
    assert str(to_date("2025-11-01T08:33")) == "2025-11-01 08:33:00"


def test_undescribed_common_names_get_roles():
    import pandas as pd
    from datamate import roles
    T = {"so_tay.csv": pd.DataFrame({"Số đơn": ["D1"], "Giờ": ["08:00"], "Hàng": ["Bia"], "SL": [2], "Tiền": [20000],
                                      "Thanh toán": ["Tiền mặt"], "Status": ["done"], "Tên khách hàng": ["An"]})}
    r = roles.assign(T, "# Sổ\n")["so_tay.csv"]
    assert r["Số đơn"] == "order_id" and r["Tiền"] == "amount" and r["Status"] == "status"
    assert r["Thanh toán"] == "payment_method" and r["Tên khách hàng"] == "customer_name" and r["Giờ"] == "time"


def test_undescribed_ban_qua_is_the_channel():
    # thin README, orders file "Bán qua" = Trực tiếp / Qua Zalo (Xưởng v2 corpus: channel filters lost)
    from datamate import roles
    assert roles._by_name("Bán qua") == "channel" and roles._by_name("Ban qua") == "channel"


def test_thanh_toan_holding_money_is_the_amount_paid():
    import pandas as pd
    from datamate import roles
    T = {"don.csv": pd.DataFrame({"Mã đơn": ["D1", "D2"], "Thanh toán": [120000, 50000]})}
    assert roles.assign(T, "")["don.csv"]["Thanh toán"] == "paid"


def test_creation_time_column_keeps_no_role():
    # semantic._time_of_day reads the order's moment from it as it is (biz_106 / biz_109 shifts)
    from datamate import roles
    assert roles._by_name("Thời gian tạo") is None and roles._by_name("Ngày tạo") is None


def test_rows_holding_only_sums_are_not_records():
    import pandas as pd
    rows = [[f"HD{i}", "01/03", f"Hàng {i}", 2, 1000 * i, "xong"] for i in range(1, 9)]
    rows.insert(2, [None, None, None, None, 3000, None])        # unlabelled day sum
    rows.insert(5, [None, None, None, 4, 7000, None])           # sum of quantity and money
    rows.insert(7, [None, None, "Hàng x", 1, 500, None])        # an export's continuation line: kept
    df = loader._drop_footer_rows(pd.DataFrame(rows, columns=["Mã", "Ngày", "Tên hàng", "SL", "Thành tiền", "TT"]))
    assert len(df) == 9 and "Hàng x" in set(df["Tên hàng"])


def test_plain_day_total_in_a_three_column_book():
    import pandas as pd
    rows = [["01/11/2025", "Tiền thuê mặt bằng", 8439000], ["Cong ngay 01/11/2025", None, 8439000],
            ["10/11/2025", "Tiền điện", 1456000], ["10/11/2025", "Tiền nước", 357000], ["Cong ngay 10/11/2025", None, 1813000]]
    df = loader._drop_footer_rows(pd.DataFrame(rows, columns=["Ngày chi", "Hạng mục", "Số tiền chi"]))
    assert len(df) == 3
    keep = pd.DataFrame([["Tong Nam Huong", "HD1", "01/03", 5000], ["An", "HD2", "01/03", 7000],
                         ["Bình", "HD3", "02/03", 1000], ["Chi", "HD4", "02/03", 2000]], columns=["Khách", "Mã đơn", "Ngày", "Tiền"])
    assert len(loader._drop_footer_rows(keep)) == 4
