import pandas as pd

from datamate import helpers as H, hints, unrecorded


def test_job_items_and_mask_follow_the_repair_rulebook():
    assert H.job_items("bh vá, bảo dưỡng") == ["vá", "bảo dưỡng"]
    assert H.job_items("vá ruột") == ["vá"] and H.job_items("ruột") == ["ruột"] and H.job_items("thay ruột") == ["ruột"]
    assert H.job_items("nhớt") == ["nhớt"] and H.job_items("dầu láp") == ["nhớt láp"] and H.job_items("vs nồi + rửa") == ["vệ sinh nồi", "rửa"]
    R = pd.DataFrame({"jobs": ["vá xe", "vá ruột", "ruột", "bh vá", "bảo dưỡng, vá", "sửa điện"],
                      "warranty": [False, False, False, True, False, False]})
    assert H.job_mask(R, "vá").tolist() == [True, True, False, False, True, False]
    assert H.job_mask(R, "va", warranty=True).tolist() == [True, True, False, True, True, False]
    assert H.job_mask(R, "ruột").tolist() == [False, False, True, False, False, False]


def test_imeis_flatten_two_device_lines():
    assert H.imeis(pd.Series(["351", "352 / 353", None, " 354 "])) == {"351", "352", "353", "354"}


def test_hours_questions_are_gated_when_the_shop_has_no_time_of_day():
    caps = {"time_of_day": (False, "no timestamps")}
    assert unrecorded.missing_capability("Tiệm mình thường đông khách nhất dào mấy giờ z?", caps)
    assert unrecorded.missing_capability("khách hay tới giờ nào nhất", caps)
    assert not unrecorded.missing_capability("tháng 5 bán được mấy giỏ quà", caps)


def test_th_number_hint_says_month_not_weekday():
    assert "MONTH" in hints.hint_text("Dthu th4, th5, th6 mỗi tháng được nhiêu z?")
    assert "MONTH" not in hints.hint_text("thứ 4 tuần này bán được bao nhiêu")
