import os

import pandas as pd
import pytest

from datamate import helpers as H

TS = pd.Timestamp
CAL_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "train", "train", "calendar.csv")


def test_last_week_is_whole_previous_monday_to_sunday():
    # 2026-03-04 is a Wednesday
    assert H.last_week("2026-03-04") == (TS("2026-02-23"), TS("2026-03-02"))
    assert H.this_week("2026-03-04") == (TS("2026-03-02"), TS("2026-03-05"))


def test_this_month_vs_previous_month_same_days():
    assert H.this_month("2026-03-31") == (TS("2026-03-01"), TS("2026-04-01"))
    # February has no 31st: compare to the whole of February
    assert H.prev_month_same_days("2026-03-31") == (TS("2026-02-01"), TS("2026-03-01"))
    assert H.prev_month_same_days("2025-11-06") == (TS("2025-10-01"), TS("2025-10-07"))


def test_month_without_year_is_last_year_when_in_future():
    assert H.month_no_year(9, "2026-05-16") == (TS("2025-09-01"), TS("2025-10-01"))
    assert H.month_no_year(5, "2026-05-16") == (TS("2026-05-01"), TS("2026-06-01"))


def test_last_n_days_includes_today():
    assert H.last_n_days(7, "2025-10-25") == (TS("2025-10-19"), TS("2025-10-26"))


def test_next_n_days_starts_on_the_day_and_before_is_the_window_right_before():
    p = H.next_n_days(7, "2026-01-24")
    assert p == (TS("2026-01-24"), TS("2026-01-31"))
    assert H.before(p) == (TS("2026-01-17"), TS("2026-01-24"))


def test_in_period_handles_times_of_day():
    s = pd.Series([TS("2025-05-31 23:59"), TS("2025-06-01 00:00")])
    assert H.in_period(s, H.month(2025, 5)).tolist() == [True, False]


def test_pct_change_sign():
    assert H.pct_change(90, 100) == -10.0


@pytest.mark.skipif(not os.path.exists(CAL_PATH), reason="competition calendar not available")
def test_tet_window_from_lunar_calendar():
    cal = pd.read_csv(CAL_PATH, parse_dates=["date"])
    s, e = H.tet(2026, cal)
    # Tết Bính Ngọ: mùng 1 = 2026-02-17, so 23 tháng Chạp = 2026-02-10 and mùng 10 = 2026-02-26
    assert (s, e) == (TS("2026-02-10"), TS("2026-02-27"))
    assert H.before((s, e)) == (s - (e - s), s)


def test_one_day_period_can_be_used_as_that_day():
    y = H.yesterday("2026-08-10")
    assert y == (TS("2026-08-09"), TS("2026-08-10"))
    assert y + pd.Timedelta(days=1) == TS("2026-08-10")
    assert y.date() == TS("2026-08-09").date()
    assert H.up_to(H.today("2026-08-10")) == (TS("1900-01-01"), TS("2026-08-11"))
    assert H.next_n_days(7, H.today("2026-08-10")) == (TS("2026-08-10"), TS("2026-08-17"))
    s, e = H.last_week("2026-03-04")
    assert H.last_week("2026-03-04").start == s


def test_norm_and_unaccent_work_on_series():
    s = pd.Series(["Đã  HỦY", None])
    assert H.norm(s).tolist() == ["đã hủy", ""]
    assert H.unaccent(s).str.contains("da huy").tolist() == [True, False]


def test_order_status_reads_every_way_shops_write_it():
    cases = {"Đã hoàn thành": "ok", "Đang vận chuyển": "ok", "Chờ giao": "ok", "completed": "ok", None: "ok",
             "Đã huỷ": "cancelled", "hủy đơn": "cancelled", "Không giao được": "cancelled", "cancel": "cancelled",
             "Hoàn trả": "returned", "hàng trả về": "returned", "Đã hoàn hàng": "returned", "returned": "returned"}
    for value, want in cases.items():
        assert H.order_status(value) == want, value
    assert H.is_sale(pd.Series(["Đã hoàn thành", "Không giao được", "Đổi trả"])).tolist() == [True, False, False]


def test_northern_and_southern_food_words_name_one_dish():
    menu = ["Mực chiên nước mắm", "Cháo nghêu", "Má heo nướng", "Phô mai Con Bò Cười", "Bia lon", "Đậu hũ chiên"]
    assert H.find_names(menu, "Mực rán nước mắm tháng 9") == ["Mực chiên nước mắm"]
    assert H.find_names(menu, "chao ngao thang 9") == ["Cháo nghêu"]
    assert H.find_names(menu, "Má lợn nướng") == ["Má heo nướng"]
    assert H.find_names(menu, "Pho mát Con Bò Cười") == ["Phô mai Con Bò Cười"]
    assert H.find_names(menu, "dau phu ran") == ["Đậu hũ chiên"]
    assert H.find_names(menu, "bia lon") == ["Bia lon"]  # "lon" (a can) is not "lợn"


def test_more_regional_words_for_goods():
    goods = ["Củ sạc nhanh 25W Samsung", "Trái cây nghiền HiPPiS 100g", "Canh chua cá lóc", "Bao tay bao chân sơ sinh"]
    assert H.find_names(goods, "Cốc sạc nhanh 25W Samsung") == ["Củ sạc nhanh 25W Samsung"]
    assert H.find_names(goods, "Hoa quả nghiền HiPPiS 100g") == ["Trái cây nghiền HiPPiS 100g"]
    assert H.find_names(goods, "canh chua ca trau") == ["Canh chua cá lóc"]
    assert H.find_names(goods, "Găng tay tất chân sơ sinh") == ["Bao tay bao chân sơ sinh"]


def test_food_delivery_apps_are_not_customer_debt():
    """v44: GrabFood / ShopeeFood / Baemin / BeFood / GoFood / Now collect the money like a marketplace (§4)."""
    import pandas as pd
    from datamate import helpers as H
    chans = ["Tại quầy", "GrabFood", "ShopeeFood", "Baemin", "BeFood", "Gofood", "Now", "Grab Food", "Zalo"]
    O = pd.DataFrame({"order_id": [f"D{i}" for i in range(len(chans))], "ts": pd.Timestamp("2026-01-05"),
                      "status": "done", "order_total": 100000.0, "channel": chans})
    P = pd.DataFrame({"order_id": [], "ts": pd.to_datetime([]), "amount": []})
    owed = H.debt_at(O, P, "2026-01-10")
    assert owed["order_id"].tolist() == ["D0", "D8"]
    assert len(H.debt_at(O.assign(channel="Nowhere shop"), P, "2026-01-10")) == len(chans)  # "now" only as a word
