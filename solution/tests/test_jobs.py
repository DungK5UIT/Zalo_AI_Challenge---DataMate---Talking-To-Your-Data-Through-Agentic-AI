import pandas as pd
import pytest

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


def test_imeis_of_a_table_reads_its_imei_column():
    """v44: generated code often passes the frame (H.imeis(sold)); iterating a frame walks its column NAMES, so
    'sold & warranty' was the set of shared column names. A frame now means its imei column."""
    sold = pd.DataFrame({"ts": ["2025-08-01"] * 3, "product_name": ["A", "B", "C"], "imei": ["1", "2 / 3", None],
                         "amount": [1, 2, 3]})
    W = pd.DataFrame({"ts": ["2025-09-01", "2025-09-02"], "imei": ["2", "9"], "product_name": ["B", "Z"]})
    assert H.imeis(sold) == {"1", "2", "3"} and H.imeis(sold) & H.imeis(W) == {"2"}
    assert H.imeis(sold) == H.imeis(sold.imei)
    with pytest.raises(KeyError):
        H.imeis(pd.DataFrame({"ts": ["2025-08-01"]}))


def test_hours_questions_are_gated_when_the_shop_has_no_time_of_day():
    caps = {"time_of_day": (False, "no timestamps")}
    assert unrecorded.missing_capability("Tiệm mình thường đông khách nhất dào mấy giờ z?", caps)
    assert unrecorded.missing_capability("khách hay tới giờ nào nhất", caps)
    assert not unrecorded.missing_capability("tháng 5 bán được mấy giỏ quà", caps)


def test_th_number_hint_says_month_not_weekday():
    assert "MONTH" in hints.hint_text("Dthu th4, th5, th6 mỗi tháng được nhiêu z?")
    assert "MONTH" not in hints.hint_text("thứ 4 tuần này bán được bao nhiêu")


def test_gear_oil_spellings_and_unknown_spelling_report():
    """v44: 'nhớt hộp số' / 'dầu hộp số' are gear oil (nhớt láp), not engine oil; a word no rule maps that never
    shares a slip with a known job of similar frequency is reported (status only, never merged)."""
    for w in ("nhớt hộp số", "Nhot hop so", "dầu hộp số", "thay nhớt hộp số", "dầu láp", "nhớt láp"):
        assert H.job_items(w) == ["nhớt láp"], w
    assert H.job_items("nhớt máy") == ["nhớt"] and H.job_items("thay nhớt") == ["nhớt"]
    R = pd.DataFrame({"jobs": ["dầu số"] * 6 + ["nhớt láp"] * 5 + ["vá, nhớt"] * 6 + ["bảo dưỡng"] * 2})
    notes = H.job_spelling_suspects(R["jobs"])
    assert any("'dầu số'" in n and "'nhớt láp'" in n for n in notes), notes
    assert not any("'nhớt'" in n.split("never")[0] for n in notes)  # known jobs are never suspects
    assert H.job_spelling_suspects(pd.Series(["vá", "vá, rửa", "rửa"] * 5)) == []
