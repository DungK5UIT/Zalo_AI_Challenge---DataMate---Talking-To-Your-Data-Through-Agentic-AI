import pandas as pd

from datamate import entities


def _voc():
    L = pd.DataFrame({"product_name": ["Vú heo nướng sa tế", "Cà phê sữa (M)", "Bia"], "group": ["Món nướng", "Cà phê",
                                                                                                  "Bia"]})
    O = pd.DataFrame({"channel": ["Tại quầy", "Zalo OA"], "customer_group": ["Sỉ", "Thân thiết"]})
    return entities.vocab({"lines": L, "orders": O})


def test_names_in_a_chat_question_are_found():
    v = _voc()
    assert entities.find("cho hoi dthu cua vu heo nuong sa te thang 12", v) == [("L", "product_name",
                                                                                 "Vú heo nướng sa tế")]
    assert entities.find("doanh thu các đơn bán tại quầy tháng 3", v) == [("O", "channel", "Tại quầy")]
    assert entities.find("khách nhóm sỉ mua bao nhiêu", v) == [("O", "customer_group", "Sỉ")]


def test_the_longest_name_wins_and_short_products_are_ignored():
    v = _voc()
    assert entities.find("Cà phê sữa (M) bán mấy ly", v) == [("L", "product_name", "Cà phê sữa (M)")]
    assert entities.find("bia bán mấy lon", v) == []  # 3 letters: too short to be sure
    assert entities.hint_text("doanh thu tháng 9", v) == ""


def test_a_product_called_by_another_word_is_suggested_from_the_shared_words():
    L = pd.DataFrame({"product_name": ["Giá đỡ điện thoại để bàn", "Dây đeo điện thoại", "Ốp lưng silicon iPhone"]})
    v = entities.vocab({"lines": L})
    q = "Tháng 1/2026 tiệm bán Kệ điện thoại để bàn được bao nhiêu tiền?"
    assert entities.find(q, v) == []
    assert entities.near(q, v) == [("Giá đỡ điện thoại để bàn", "dien thoai de ban")]  # 2 shared words are not enough
    t = entities.hint_text(q, v)
    assert "L.product_name == 'Giá đỡ điện thoại để bàn'" in t and "Dây đeo" not in t
    # an exact product name in the question: no guessing
    assert "share a run" not in entities.hint_text("Dây đeo điện thoại bán được bao nhiêu cái?", v)
    assert entities.hint_text("ốp lưng iphone bán mấy cái", v) == ""  # only 2 words shared


def test_a_customer_written_with_a_phone_is_found_by_name():
    O = pd.DataFrame({"customer_name": ["Ông Hiếu Anh - 0907 123 456", "Lê Na"]})
    v = entities.vocab({"orders": O})
    assert entities.find("khách Ông Hiếu Anh còn thiếu bao nhiêu tiền góp", v) == [
        ("O", "customer_name", "Ông Hiếu Anh - 0907 123 456")]
