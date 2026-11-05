import pandas as pd

from datamate import card, prompt, semantic, unrecorded
from datamate.unrecorded import missing_capability
from tests.test_semantic import README, _T


def _caps(rows=None, extra_tables=None):
    rows = rows or [["HD1", "2025-01-02", "Hoàn thành", "Khách lẻ", "Bia Tiger", 2, "thùng", 100],
                    ["HD2", "2025-01-03", "Đã huỷ", "Khách lẻ", "Bia 333", 1, "lon", 10]]
    T = _T(rows)
    T.update(extra_tables or {})
    S = semantic.build(T, README)
    return card.build(S, T, README)


def test_capabilities_of_a_plain_sales_book():
    caps, text = _caps()
    has = {k for k, (h, _) in caps.items() if h}
    assert {"orders", "lines", "returns_cancellations"} <= has
    for k in ("time_of_day", "customer_identity", "payment_method", "channel", "staff", "purchases", "debt",
              "expiry", "lot", "stock_table", "installments", "reasons"):
        assert not caps[k][0], k
    assert "does NOT record" in text and len(text) <= card.MAX_CHARS
    assert "Data card" in prompt.user_prompt("", "", "q", "2025-01-01", "L: ...", card=text)
    assert "Data card" not in prompt.user_prompt("", "", "q", "2025-01-01", "L: ...")


def test_missing_capability_follows_the_card():
    caps, _ = _caps()
    assert missing_capability("Đếm số đơn bán trong ca sáng tháng 1/2025.", caps) == "the time of day of orders (shifts, hours)"
    assert missing_capability("tháng 1/2025 ai là khách mua nhiều đơn nhất", caps).startswith("who the customer")
    assert missing_capability("Cho hỏi tổng tiền nhập hàng tháng này là bao nhiêu?", caps) == "purchases (nhập hàng)"
    assert missing_capability("hết hôm nay, bia tiger còn lại mấy lon trong kho", caps).startswith("stock")
    assert missing_capability("liệt kê 3 khách nợ nhiều nhất kèm số tiền còn nợ", caps) == "customer debt / payments"
    assert missing_capability("thang 3/2026 co bnhiu don bi huy vi giao tre", caps) == "the reason of cancellations / returns"
    # answerable questions of the same shop are left alone
    for q in ("Trung bình mỗi đơn tuần trước mang về bao nhiêu dthu?",
              "Doanh thu tháng 1/2025 là bao nhiêu?", "có mấy đơn bán chịu ghi ngày phải trả, hạn đúng hôm nay",
              "Tháng 1/2025 có bao nhiêu đơn bị huỷ?", "món nào góp mặt trong ít nhất 2 đơn"):
        assert missing_capability(q, caps) is None, q
    assert missing_capability("ca sáng bán bao nhiêu", None) is None


def test_capability_present_or_unreadable_never_flags():
    caps, _ = _caps()
    caps["time_of_day"] = (True, "90% of orders have a time of day")
    assert missing_capability("Đếm số đơn bán trong ca sáng tháng 1/2025.", caps) is None
    caps["purchases"] = (True, "purchase table present but could not be read")
    assert missing_capability("tổng tiền nhập hàng tháng này", caps) is None
    assert missing_capability("hết hôm nay bia tiger còn lại mấy lon trong kho", caps) is None  # from purchases


def test_stock_table_makes_stock_answerable():
    stock = pd.DataFrame({"Tên hàng": ["Bia Tiger"], "Tồn kho": [12]})
    caps, _ = _caps(extra_tables={"ton_kho.csv": stock})
    assert caps["stock_table"][0]
    assert missing_capability("hết hôm nay bia tiger còn lại mấy lon trong kho", caps) is None


def test_product_group_needs_a_group_column():
    """v44: groups are never guessed from product names; a shop without a group column cannot answer "nhóm <tên>"
    (rulebook §3 "theo cột nhóm hàng", §7), while customer groups, debt-age buckets and "nhôm" are other things."""
    caps, text = _caps()
    assert not caps["product_group"][0] and "product_group" in text
    for q in ("nhóm bia đóng góp bao nhiêu % doanh thu", "Doanh thu nhóm hàng nước ngọt tháng 1/2025?",
              "thang 1 nhom do uong ban dc bao nhieu", "nhóm sản phẩm nào bán chạy nhất?"):
        assert missing_capability(q, caps).startswith("product groups"), q
    for q in ("nhóm khách thân thiết mua bao nhiêu?", "bao nhiêu khách nợ nhóm 0-7 ngày", "nhóm nào mua nhiều nhất",
              "thuốc nhôm phosphat bán được mấy gói", "thuoc nhom phosphat ban duoc may goi", "Doanh thu tháng 1/2025?",
              "tiền nợ chia theo tuổi nợ 0–7, 8–15 và trên 15 ngày, mỗi nhóm bnhiu?"):
        assert not (missing_capability(q, caps) or "").startswith("product groups"), q
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Khách lẻ", "Bia Tiger", 2, "thùng", 100]]
    grp = pd.DataFrame({"Tên hàng": ["Bia Tiger"], "Nhóm hàng": ["bia"]})
    caps, _ = _caps(rows, extra_tables={"danh_muc.csv": grp})
    assert caps["product_group"][0] and missing_capability("nhóm bia đóng góp bao nhiêu % doanh thu", caps) is None


def test_groups_are_not_guessed_from_product_names():
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Xi măng Hà Tiên PCB40 bao 50kg", 5, "bao", 20],
            ["HD2", "2025-01-03", "Hoàn thành", "Lan", "Gạch ống 8x8x18 Tuynel", 100, "viên", 20]]
    S = semantic.build(_T(rows), README)
    assert "group" not in S["lines"] and "group" not in S["status"]


def test_a_kind_column_records_groups():
    """A phone shop's "Loại" (máy mới / máy cũ / phụ kiện, L.product_type) is the grouping "nhóm máy cũ" asks for."""
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "iPhone 13 128GB", 1, "cái", 100]]
    kind = pd.DataFrame({"Tên hàng": ["iPhone 13 128GB"], "Loại": ["máy cũ"]})
    caps, _ = _caps(rows, extra_tables={"danh_muc.csv": kind})
    assert caps["product_group"][0] and missing_capability("06/2025 nhóm máy cũ bán được bnhiu tiền?", caps) is None


def test_ghi_no_as_a_payment_method_is_not_debt():
    caps, _ = _caps()
    assert caps.get("debt") and not caps["debt"][0]  # the toy shop records no debt
    caps["payment_method"] = (True, "payment column")
    for q in ("Tỉ lệ đơn huỷ thanh toán bằng Ghi nợ tháng 2 là bao nhiêu phần trăm?",
              "Tháng 6, số đơn bị huỷ hình thức thanh toán Ghi nợ được bao nhiêu?",
              "Tiền hàng theo hình thức Ghi nợ bữa qua nhiêu vậy ta?",
              "tien ban tra bang ghi no thang nay bnhiu"):
        assert missing_capability(q, caps) is None, q
    # a debt question that also names the payment method still needs the debt records
    assert missing_capability("đơn thanh toán bằng Ghi nợ tháng này khách còn nợ bao nhiêu", caps) == "customer debt / payments"
    assert missing_capability("liệt kê 3 khách nợ nhiều nhất kèm số tiền còn nợ", caps) == "customer debt / payments"


def test_payment_values_of_the_shop_are_not_debt():
    caps, _ = _caps()
    caps["payment_method"] = (True, "payment method: 97% of orders filled, values ['Tiền mặt', 'Chuyển khoản', 'Ghi nợ']")
    for q in ("Cho hỏi 14 ngày gần nhất tiền bán hình thức thanh toán Ghi nợ, Tiền mặt là bao nhiêu ạ?",
              "tieenf bans thanh toán bằng Chuyển khoản và Ghi nợ tháng nayf dduwowcj bao nhiêu?",
              "Hôm nay món nào bán nhiều tiền nhất, Ghi nợ hoặc Tiền mặt?"):
        assert missing_capability(q, caps) is None, q
    assert missing_capability("liệt kê 3 khách nợ nhiều nhất kèm số tiền còn nợ", caps) == "customer debt / payments"
    assert missing_capability("tháng này khách trả nợ bao nhiêu", caps) == "customer debt / payments"
    # a shop whose payment values never mention debt keeps the old rule
    caps["payment_method"] = (True, "payment method: 97% of orders filled, values ['Tiền mặt', 'Chuyển khoản']")
    assert missing_capability("tháng này khách ghi nợ thêm bao nhiêu", caps) == "customer debt / payments"


def test_bare_no_payment_value_keeps_debt_questions_gated():
    caps, _ = _caps()
    caps["payment_method"] = (True, "payment method: 90% of orders filled, values ['Tiền mặt', 'Nợ']")
    assert missing_capability("tháng này khách nợ bao nhiêu", caps) == "customer debt / payments"
