"""--vilex2 (datamate/vilex2.py): VNI, tone placement / i-y, NFC, English words, number words and slang money, extra
dialect — each applied only where sure; with --vilex alone, vilex.py's output is byte-identical to before."""
import hashlib
import json
import os
import unicodedata

import pytest

from datamate import vilex, vilex2

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIN = os.path.join(HERE, "..", "..", "train", "train")


@pytest.fixture(scope="module")
def lex2():
    with open(vilex.VOCAB_PATH, encoding="utf-8") as f:
        entries = json.load(f)["entries"]
    base = vilex.Lexicon(["huỷ huỷ tỉ lệ tỉ lệ quý quý đơn đơn tiền tiền tháng tháng khách khách bán bán"], entries)
    return vilex2.Lexicon2(base)


@pytest.mark.parametrize("w, want", [
    ("tie6n2", "tiền"), ("thang1", "tháng"), ("tha1ng", "tháng"), ("d9o7n", "đơn"), ("ba1n", "bán"), ("kha1ch", "khách"),
    ("D12", None), ("PCB40", None), ("40kg", None), ("m3", None), ("8x8x18", None), ("2025", None), ("huy3", "hủy"),
])
def test_vni_decode(w, want):
    assert vilex2.vni_decode(w) == want


def test_tone_and_iy_variants():
    assert vilex2.tone_variant("hủy") == "huỷ" and vilex2.tone_variant("huỷ") == "hủy"
    assert vilex2.tone_variant("hòa") == "hoà" and vilex2.tone_variant("của") is None and vilex2.tone_variant("quý") is None
    assert vilex2.tone_variant("toán") is None
    assert vilex2.iy_variant("tỷ") == "tỉ" and vilex2.iy_variant("quí") == "quý" and vilex2.iy_variant("kim") is None


@pytest.mark.parametrize("ws, want", [
    ("ba triệu ba trăm nghìn", 3300000), ("năm mươi lăm nghìn", 55000), ("hai mươi mốt", 21), ("mười lăm", 15),
    ("mười bốn", 14), ("một trăm lẻ năm", 105), ("một trăm mười", 110), ("trăm rưỡi", 150), ("hai triệu rưỡi", 2500000),
    ("ba chục", 30), ("một tá", 12), ("hai nghìn không trăm lẻ năm", 2005), ("bốn mươi hai", 42), ("một trăm hai mươi", 120),
    ("hai ba", None), ("một trăm năm", None), ("mười mươi", None), ("lăm", None), ("nghìn rưỡi", 1500),
])
def test_words_to_int(ws, want):
    assert vilex2.words_to_int(ws.split()) == want


def test_rewrite_numbers_keeps_months_years_and_single_words():
    t, ch = vilex2.rewrite_numbers("Tháng năm 2025 có hai mươi đơn trên ba triệu ba trăm nghìn đồng, năm nay ba đơn")
    assert t == "Tháng năm 2025 có 20 đơn trên 3.300.000 đồng, năm nay 3 đơn"
    assert [c[2] for c in ch] == ["số bằng chữ"] * 3
    t, ch = vilex2.rewrite_numbers("đơn từ 5 lít trở lên, 2 tỏi, 1,5 triệu, 3 chục cái, 53 củ, 55k, 3 tỉ đồng")
    assert t == "đơn từ 5 lít trở lên, 2.000.000.000, 1,5 triệu, 30 cái, 53 củ, 55k, 3.000.000.000 đồng"
    # 1,5 triệu / 53 củ / 55k: hints read them; 5 lít: litres in a shop; tỉ lệ, a year, a drug's "2 tỷ/5ml": untouched
    assert vilex2.rewrite_numbers("tháng 11/2025 tỉ lệ đơn huỷ, Enterogermina 2 tỷ/5ml, năm 2025 tỉ")[1] == []
    # one number word right before a classifier / unit noun; một / năm / tư stay (article, year, other readings)
    t, ch = vilex2.rewrite_numbers("Enervon hộp mười vỉ x mười viên, tồn ba tháng, năm khách nào, một hộp, Tháng Ba vỉ, mười hai cái")
    assert t == "Enervon hộp 10 vỉ x 10 viên, tồn 3 tháng, năm khách nào, một hộp, Tháng Ba vỉ, 12 cái"
    assert [c[2] for c in ch] == ["số bằng chữ"] * 4
    assert vilex2.rewrite_numbers("Hai Bà Trưng có mấy khách")[1] == []


def test_pre_steps(lex2):
    q = unicodedata.normalize("NFD", "Tháng 7/2025 đơn bị hủy là bao nhiêu")
    r = lex2.rewrite(q)
    assert r["text"] == "Tháng 7/2025 đơn bị huỷ là bao nhiêu" and [c[2] for c in r["changes"]][:2] == ["unicode", "kiểu đặt dấu"]
    r = lex2.rewrite("quí 1 đơn cancel tháng 7/2025 và total revenue, best seller là gì")
    assert r["text"] == "quý 1 đơn huỷ tháng 7/2025 và tổng doanh thu, bán chạy nhất là gì"
    r = lex2.rewrite("kha1ch mua tie6n2 ba triệu ba trăm nghìn đồng, coi giúp Thép D12")
    assert r["text"] == "khách mua tiền 3.300.000 đồng, xem giúp Thép D12"
    r = lex2.rewrite("check gium hnay cua hang co bao nhiu don")                 # the old pass first: no re-accenting
    assert r["text"] == "check giùm hôm nay cửa hàng có bao nhiêu đơn"           # the opening hedge is left as typed
    r = lex2.rewrite("coi giùm số đơn bị cancel tháng 3, check giúp em")
    assert r["text"] == "coi giùm số đơn bị huỷ tháng 3, kiểm tra giúp em"      # only the opening hedge keeps its word
    assert lex2.rewrite("nhờ shop check xem bao nhiêu đơn bị cancel")["text"] == "nhờ shop check xem bao nhiêu đơn bị huỷ"
    assert lex2.rewrite("e ơi check jùm, tháng 3 đơn bị cancel bao nhiêu")["text"] == "e ơi check jùm, tháng 3 đơn bị huỷ bao nhiêu"
    r = lex2.rewrite("th5/2026 đơn bán trên sàn với đơn bán qua Zalo OA, tung ben dthu bnhiu")   # a plain tail in an accented question
    assert "từng bên doanh thu bao nhiêu" in r["text"]
    r = lex2.rewrite("soos bill hqua là bn")
    assert r["text"] == "số đơn hàng hôm qua là bao nhiêu"                           # bill = a sales slip = one order
    r = lex2.rewrite("so ly size m ban dc la bao nhieu, tinh moi loai do uong")      # moi: the old guess stays (hints explain it)
    assert r["text"] == "số ly size m bán được là bao nhiêu, tính mỗi loại đồ uống" and not r["ambiguous"]
    assert lex2.rewrite("tính mỗi loại")["text"] == "tính mỗi loại"                   # written with its accent: kept
    r = lex2.rewrite("tháng 7 có bao nhiêu % d9o7n bị huy3")                      # huy3 -> hủy -> the vocabulary's huỷ
    assert r["text"] == "tháng 7 có bao nhiêu % đơn bị huỷ"
    r = lex2.rewrite("hàng sale tháng này")
    assert r["text"] == "hàng sale tháng này" and r["ambiguous"] == [("sale", ["giảm giá", "bán"])]
    assert lex2.rewrite("Tháng 7/2025 bán được bao nhiêu tiền?")["changes"] == []


@pytest.mark.skipif(not os.path.exists(os.path.join(TRAIN, "questions.jsonl")), reason="train questions not available")
def test_vilex_v1_output_unchanged_on_train():
    """tests/data/vilex_norm_sha.json: sha256 of vilex.Lexicon.normalize over the 3000 train questions before vilex2 existed."""
    with open(os.path.join(HERE, "data", "vilex_norm_sha.json"), encoding="utf-8") as f:
        want = json.load(f)
    lex = vilex.load(TRAIN)
    with open(os.path.join(TRAIN, "questions.jsonl"), encoding="utf-8") as f:
        qs = [json.loads(l) for l in f if l.strip()]
    out = {q["id"]: lex.normalize(q["question"]) for q in qs}
    got = hashlib.sha256(json.dumps(out, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    assert got == want["sha256"] and len(out) == want["n"]
