"""scripts/tv_suite.py: each rewriting rule of the Vietnamese robustness suite keeps the meaning (dates, months, amounts,
names untouched), applies only where it is sure, and the build is deterministic."""
import random
import unicodedata

import pytest

import scripts.tv_suite as tv


def rng():
    return random.Random(0)


# ---------------------------------------------------------------------------------------------- số bằng chữ
@pytest.mark.parametrize("n, want", [
    (0, "không"), (5, "năm"), (10, "mười"), (15, "mười lăm"), (21, "hai mươi mốt"), (25, "hai mươi lăm"),
    (100, "một trăm"), (105, "một trăm lẻ năm"), (110, "một trăm mười"), (999, "chín trăm chín mươi chín"),
    (1000, "một nghìn"), (55000, "năm mươi lăm nghìn"), (1500000, "một triệu năm trăm nghìn"),
    (2005000, "hai triệu không trăm lẻ năm nghìn"), (53000000, "năm mươi ba triệu"), (1000000000, "một tỉ"),
])
def test_num_words(n, want):
    assert tv.num_words(n) == want


def test_number_spans_skip_dates_months_years_sizes_and_names():
    q = "Tháng 7/2025 ngày 05/03/2026 lúc 14h bán Thép phi 6 Hòa Phát cỡ 20kg, size 3, top 5, năm 2025, 330ml: 7 đơn và 55.000 đồng"
    spans = tv.number_spans(q)
    assert [(v, u) for _, _, v, u in spans] == [(7, False), (55000, True)]


def test_so_bang_chu_and_tien_long():
    q = "Tháng 8/2025 có bao nhiêu đơn có doanh thu từ 3.300.000 đồng trở lên?"
    assert tv.t_so_bang_chu(q, rng()) == "Tháng 8/2025 có bao nhiêu đơn có doanh thu từ ba triệu ba trăm nghìn đồng trở lên?"
    out = tv.t_tien_long(q, rng())
    assert out.startswith("Tháng 8/2025 có bao nhiêu đơn có doanh thu từ 3tr3 trở lên")
    assert tv.t_tien_long("tăng giá từ 45.000đ lên 47.000đ.", rng()) == "tăng giá từ 45k lên 47k."
    assert tv.t_tien_long("tháng 1/2026 có mấy ngày đạt 53.000.000 đồng", random.Random(1)) in (
        "tháng 1/2026 có mấy ngày đạt 53 củ", "tháng 1/2026 có mấy ngày đạt 53tr", "tháng 1/2026 có mấy ngày đạt 53 triệu")
    assert tv.t_tien_long("Tháng 7/2025 có mấy đơn?", rng()) is None


# ---------------------------------------------------------------------------------------------- tầng 1
def test_telex_and_vni():
    assert tv.telex("tiền") == "tieenf" and tv.telex("được") == "dduwowcj" and tv.telex("hàng") == "hangf"
    assert tv.vni("tiền") == "tie6n2" and tv.vni("tháng") == "thang1" and tv.vni("đơn") == "d9o7n"
    q = "Tháng 7/2025 bán được bao nhiêu tiền?"
    out = tv.t_vni(q, rng())
    assert out != q and "7/2025" in out and unicodedata.normalize("NFC", out) == out


def test_dau_cu_moi_swaps_only_oa_oe_uy_and_keeps_names_and_qu():
    assert tv.t_dau_cu_moi("đơn bị huỷ của hoà bình", rng()) == "đơn bị hủy của hòa bình"
    assert tv.t_dau_cu_moi("đơn bị hủy", rng()) == "đơn bị huỷ"
    assert tv.t_dau_cu_moi("Quý 1 của khách quý mua thuỷ sản", rng()) == "Quý 1 của khách quý mua thủy sản"
    assert tv.t_dau_cu_moi("Thép Hòa Phát bán được bao nhiêu", rng()) is None
    assert tv.t_dau_cu_moi("mua hoàng toán của", rng()) is None


def test_i_y():
    assert tv.t_i_y("tỉ lệ đơn huỷ", rng()) == "tỷ lệ đơn huỷ"
    assert tv.t_i_y("Quý 4/2025 có mấy kỳ", rng()) == "Quí 4/2025 có mấy kì"
    assert tv.t_i_y("mua 3 ly nước và Ly size M", rng()) == "mua 3 li nước và Ly size M"
    assert tv.t_i_y("tiền kim loại", rng()) is None


def test_nfd_and_bo_dau():
    q = "Tháng này bán được bao nhiêu?"
    assert tv.t_nfd(q, rng()) == unicodedata.normalize("NFD", q)
    assert tv.t_bo_dau(q, rng()) == "Thang nay ban duoc bao nhieu?"
    assert tv.t_bo_dau("top 3 ok", rng()) is None


def test_english_mixes_at_most_two_entries():
    out = tv.t_chen_tieng_anh("Tổng doanh thu của đơn hàng bị huỷ và sản phẩm bán chạy nhất", rng())
    assert out is not None and sum(w in out for w in ("total revenue", "order", "cancel", "product", "best seller")) <= 2


# ---------------------------------------------------------------------------------------------- tầng 2
def test_dialect_tables_keep_names_and_question_particles():
    assert tv.t_trung("Hôm nay món nào bán chạy nhất?", rng()) == "Bữa ni món mô bán chạy nhất?"
    assert tv.t_trung("tháng này có cao hơn tháng trước không?", rng()) == "tháng ni có cao hơn tháng trước không?"
    assert tv.t_trung("có mấy mặt hàng không bán được", rng()) == "có mấy mặt hàng nỏ bán được"
    assert tv.t_nam("Hôm nay ngày nào bán đắt nhất, giá đắt nhất là bao nhiêu?", rng()) == \
        "Bữa nay ngày nào bán đắt nhất, giá mắc nhất là bao nhiêu?"
    assert tv.t_nam("Cà phê Không Đường bán mấy ly", rng()) is None
    assert tv.t_bac("doanh thu là bao nhiêu vậy, khách mắc nợ bao nhiêu", rng()) == "doanh thu là bao nhiêu thế, khách mắc nợ bao nhiêu"
    assert tv.t_han_viet("Doanh thu của khách hàng", rng()) == "Tiền bán của khách"


# ---------------------------------------------------------------------------------------------- tầng 3
def test_dao_trat_tu_moves_a_time_phrase_and_keeps_the_hints():
    assert tv.t_dao_trat_tu("Tháng 7/2026 bán Cánh gà được bao nhiêu tiền?", rng()) == "Bán Cánh gà được bao nhiêu tiền tháng 7/2026?"
    assert tv.t_dao_trat_tu("Trong tháng 7/2025, cửa hàng có mấy đơn ở trạng thái huỷ nhỉ?", rng()) == \
        "Cửa hàng có mấy đơn ở trạng thái huỷ tháng 7/2025 nhỉ?"
    assert tv.t_dao_trat_tu("Tính đến hết ngày 08/10/2025, tổng nợ là bao nhiêu?", rng()) == \
        "Tổng nợ là bao nhiêu tính đến hết ngày 08/10/2025?"
    assert tv.t_dao_trat_tu("Giá trị trung bình một đơn tuần rồi", rng()) == "Tuần rồi giá trị trung bình một đơn"
    assert tv.t_dao_trat_tu("Mặt hàng bán chạy nhất tuần rồi là mặt hàng nào?", rng()) is None
    assert tv.variant("daotrattu", "Tháng 7/2026 bán Cánh gà được bao nhiêu tiền?", rng()) is not None


def test_bo_chu_ngu():
    assert tv.t_bo_chu_ngu("Trong tháng 7/2025, cửa hàng có mấy đơn?", rng()) == "Trong tháng 7/2025, có mấy đơn?"
    assert tv.t_bo_chu_ngu("cửa hàng của mình bán được bao nhiêu", rng()) == "bán được bao nhiêu"
    assert tv.t_bo_chu_ngu("có bao nhiêu khách còn nợ cửa hàng?", rng()) is None


def test_tu_hoi_moc_so_sanh():
    assert tv.t_tu_hoi("doanh thu là bao nhiêu?", random.Random(3)) in ("doanh thu là mấy?", "doanh thu là nhiêu?")
    assert tv.t_tu_hoi("Có mấy đơn bị huỷ?", rng()) == "Có bao nhiêu đơn bị huỷ?"
    assert tv.t_tu_hoi("mấy ngày gần đây", rng()) is None
    assert tv.t_moc("khách mua từ 4 đơn trở lên", random.Random(1)) in ("khách mua ít nhất 4 đơn", "khách mua tối thiểu 4 đơn")
    assert tv.t_moc("số khách mua ít nhất 4 đơn là bao nhiêu", rng()) == "số khách mua từ 4 đơn trở lên là bao nhiêu"
    assert tv.t_moc("đơn trên 500.000 đồng", random.Random(2)) in ("đơn hơn 500.000 đồng", "đơn quá 500.000 đồng")
    assert tv.t_moc("nhiều hơn tháng trước", rng()) is None
    assert tv.t_so_sanh("doanh thu hơn hay kém tháng trước bao nhiêu %", random.Random(1)) in (
        "doanh thu tăng hay giảm so với tháng trước bao nhiêu %", "doanh thu tăng hoặc giảm so với tháng trước bao nhiêu %")
    assert tv.t_so_sanh("So với tháng trước, doanh thu tháng 3 tăng hay giảm mấy phần trăm?", rng()) == \
        "So với tháng trước, doanh thu tháng 3 hơn hay kém mấy phần trăm?"


# ---------------------------------------------------------------------------------------------- tầng 4, 5
def test_them_rao_and_bo_rao():
    q = "Tháng 7/2025 có mấy đơn?"
    out = tv.t_them_rao(q, rng())
    assert out.endswith("?") and "tháng 7/2025 có mấy đơn" in out and out != q
    assert tv.t_them_rao("Cho mình hỏi tháng 7/2025 có mấy đơn?", rng()) is None
    assert tv.t_them_rao("Cho tôi biết doanh thu 7 ngày gần nhất.", rng()) is None
    assert tv.t_bo_rao("Xem giúp tháng 5/2026 ngày nào bán được nhiều tiền nhất ạ?", rng()) == \
        "Tháng 5/2026 ngày nào bán được nhiều tiền nhất?"
    assert tv.t_bo_rao("tháng này giao bao nhiêu đợt nhỉ", rng()) == "Tháng này giao bao nhiêu đợt?"
    assert tv.t_bo_rao("Tháng này có bán được không?", rng()) is None
    assert tv.t_bo_rao(q, rng()) is None


def test_dong_nghia_uses_rulebook_pairs_only():
    assert tv.t_dong_nghia("mặt hàng nào bán chạy nhất", random.Random(5)) in (
        "mặt hàng nào bán được nhiều nhất", "mặt hàng nào bán nhiều nhất", "mặt hàng nào hot nhất",
        "món nào bán chạy nhất", "sản phẩm nào bán chạy nhất")
    assert tv.t_dong_nghia("tuần rồi thu nợ bao nhiêu", random.Random(0)) in ("tuần trước thu nợ bao nhiêu", "tuần rồi trả nợ bao nhiêu")
    assert tv.t_dong_nghia("Tháng 7 có mấy đơn?", rng()) is None


# ---------------------------------------------------------------------------------------------- bộ
def test_variant_rejects_a_form_change_that_alters_the_hints(monkeypatch):
    monkeypatch.setitem(tv.KIND, "x", ("x", 3, "x", lambda q, r: q.replace("7/2025", "8/2025"), True))
    assert tv.variant("x", "Tháng 7/2025 có mấy đơn?", rng()) is None


def test_build_is_deterministic_and_balanced():
    ind = {"b1": "A", "b2": "B", "b3": "C"}
    src = [{"id": f"q{i:02d}", "business_id": f"b{i % 3 + 1}", "as_of_date": "2026-01-01",
            "question": f"Tháng {i % 12 + 1}/2025 cửa hàng bán được bao nhiêu tiền nhỉ?"} for i in range(30)]
    a = tv.build_suite(src, ind, 9, 0)
    b = tv.build_suite(src, ind, 9, 0)
    assert a == b
    for slug in ("bodau", "telex", "daotrattu", "bochungu", "borao", "themrao", "tuhoi"):
        rows = [q for q in a if q["kind"] == slug]
        assert len(rows) == 9 and {q["industry"] for q in rows} == {"A", "B", "C"}
        assert all(q["question"] != q["original"] and q["id"].endswith("__" + slug) for q in rows)
    st = tv.build_stab(src, ind, 6, 3, 0)
    assert len({q["original_id"] for q in st}) == 6 and all(q["id"].endswith(f"__s{j}") for q in st for j in [int(q["id"][-1])])
    assert all(q["question"] == q["original"] for q in st if q["id"].endswith("__s0"))
    assert st == tv.build_stab(src, ind, 6, 3, 0)
