import pandas as pd

from datamate import helpers as H, hints


def test_unsold_uses_the_catalog_and_ignores_cancelled_sales():
    L = pd.DataFrame({"ts": pd.to_datetime(["2026-02-10", "2026-02-16", "2026-02-18", "2026-02-20"]),
                      "product_key": ["a", "b", "c", "a"], "product_name": ["A", "B", "C", "A"],
                      "counts": [True, True, False, True]})
    U = pd.DataFrame({"product_key": ["a", "b", "c", "d"], "product_name": ["A", "B", "C", "D"], "unit": ["x"] * 4, "factor": [1.0] * 4})
    p = H.days("2026-02-15", "2026-02-21")
    assert H.unsold(L, p, U)["product_name"].tolist() == ["C", "D"]  # c's only sale is cancelled, d never sold
    assert H.unsold(L, p)["product_name"].tolist() == []  # no catalog: products ever sold (a, b) both sold in the period
    assert len(H.unsold(L, H.last_n_days(7, "2026-02-17"), U)) == 3  # 11..17/02: only b sold -> a, c, d


def test_unsold_hint_fires_on_the_chat_spellings():
    for q in ["7 ngày gần nhất có mấy mặt hàng ế, không bán được cái nào?",
              "Trong 7 ngày gần nhất có bao nhiêu mặt hàng không bán được cái nào?",
              "giai đoạn từ 20/02/2026 đến hết 26/02/2026 có total mấy mawtj hàng ế, bán hông dc cái nào",
              "Có bao nhiêu mặt hàng vẫn đang bán mà trong 7 ngày gần nhất không bán ra được cái nào?",
              "Giai đoạn từ 05/07/2025 đến hết 11/07/2025, cửa hàng có mấy mặt hàng ế hẳn, không ai mua cái nào ạ?"]:
        assert "Unsold items" in hints.hint_text(q), q
    assert "Unsold items" not in hints.hint_text("e ơi cko a xin cái bảng hoa hồng th11/2025")
    assert "Unsold items" not in hints.hint_text("tháng 5 bán được mấy giỏ quà")
