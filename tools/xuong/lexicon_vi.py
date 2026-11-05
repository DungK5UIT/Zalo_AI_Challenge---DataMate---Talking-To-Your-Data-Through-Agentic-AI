"""Vietnamese vocabulary for the question renderer (P2). Every phrasing carries its provenance.

Sources (see SOURCES.md, "Nguồn P2"):
  "rulebook §N"  train/train/rulebook.md, section N (the words the rulebook itself uses for a meaning)
  "handbook"     work/bao_cao/2026-11-02_so_tay_nghe_ban_nhap1.html (tables "Nói về thời gian", "Nói về tiền",
                 "Đếm cái gì", "Nhất, top, trung bình", "Tiếng Việt đời thường")
  "dictionary"   general Vietnamese usage (number words, calendar words, regional lexicon)
  "own"          written for this module
No sentence was copied from train or test questions; train questions were only looked at for register.

Slot templates use these placeholders: {np} metric noun phrase, {filt} filter clause (leading space or empty),
{period} period phrase, {cmp} comparison phrase ("so với ..."), {thr} threshold phrase, {k} k, {obj} object noun,
{crit} ranking criterion, {unit} unit name, {ask} "là bao nhiêu"-type request, {pct} "bao nhiêu phần trăm",
{unitword} metric unit word, {order} the shop's order noun (đơn / phiếu).
"""
from dataclasses import dataclass

SOURCES = {"rulebook §1", "rulebook §2", "rulebook §3", "rulebook §4", "rulebook §5", "rulebook §6", "rulebook §9",
           "rulebook §10", "handbook", "dictionary", "own"}


@dataclass(frozen=True)
class Phrase:
    text: str
    source: str

    def __post_init__(self):
        if not self.source or self.source not in SOURCES:
            raise ValueError(f"phrase without a valid source: {self.text!r} / {self.source!r}")


def P(text, source):
    return Phrase(text, source)


def _list(source, *texts):
    return [Phrase(t, source) for t in texts]


# ----------------------------------------------------------------------------------------------- metrics
# np: noun phrases (used as "{np}{filt} {period} {ask}"); vq: verb-question forms ("{period}{filt} {vq}")
METRIC_NP = {
    "revenue": _list("rulebook §1", "doanh thu", "tiền bán", "tiền hàng") + _list("handbook", "tiền bán ra"),
    "order_count": _list("rulebook §1", "số đơn", "số đơn hàng") + _list("handbook", "số hoá đơn", "số bill"),
    "qty_base": _list("rulebook §3", "số lượng bán ra quy về đơn vị cơ bản", "tổng số lượng bán (đơn vị cơ bản)")
                + _list("own", "tổng số lượng bán ra tính theo đơn vị cơ bản"),
    "qty_in_unit": _list("rulebook §3", "số {unit} bán ra") + _list("own", "tổng số {unit} bán ra", "lượng {unit} bán ra"),
    "customer_count": _list("rulebook §1", "số khách đã mua") + _list("handbook", "số khách mua hàng", "số người mua"),
    "avg_order_value": _list("rulebook §3", "giá trị trung bình một đơn") + _list("handbook", "trung bình mỗi đơn")
                       + _list("own", "doanh thu bình quân mỗi đơn"),
    "gross_profit": _list("rulebook §5", "lãi gộp") + _list("handbook", "lời gộp", "tiền lời"),
    "net_profit": _list("rulebook §5", "lãi ròng") + _list("handbook", "lời ròng", "lời thật"),
    "purchase_spend": _list("rulebook §5", "tiền nhập hàng", "tổng tiền các phiếu nhập") + _list("handbook", "tiền nhập"),
    "debt_at": _list("rulebook §4", "tổng còn nợ", "công nợ còn lại") + _list("handbook", "tiền khách còn thiếu"),
    "debt_added": _list("rulebook §4", "nợ thêm", "tiền nợ thêm") + _list("own", "tiền khách ghi nợ thêm", "số nợ phát sinh thêm"),
    "debt_repaid": _list("rulebook §4", "tiền trả nợ", "tiền thu nợ") + _list("handbook", "tiền khách trả bớt"),
    "cancel_rate": _list("rulebook §1", "tỉ lệ đơn huỷ") + _list("own", "tỉ lệ huỷ đơn", "phần trăm đơn bị huỷ"),
    "cancelled_count": _list("rulebook §1", "số đơn bị huỷ", "số đơn huỷ") + _list("own", "số đơn khách huỷ"),
}
METRIC_VQ = {
    "revenue": _list("rulebook §1", "bán được bao nhiêu tiền", "thu về bao nhiêu tiền") + _list("handbook", "bán được bao nhiêu"),
    "order_count": _list("rulebook §1", "có bao nhiêu {order}") + _list("handbook", "bán được mấy {order}", "có bao nhiêu bill"),
    "qty_base": _list("rulebook §3", "bán được tổng cộng bao nhiêu (quy về đơn vị cơ bản)")
                + _list("own", "bán ra tổng cộng bao nhiêu đơn vị cơ bản", "bán ra bao nhiêu món tính theo đơn vị cơ bản"),
    "qty_in_unit": _list("rulebook §3", "bán được bao nhiêu {unit}") + _list("handbook", "bán được mấy {unit}")
                   + _list("own", "bán ra được bao nhiêu {unit}"),
    "customer_count": _list("rulebook §1", "có bao nhiêu khách đã mua") + _list("handbook", "có mấy khách mua", "có bao nhiêu người mua hàng"),
    "gross_profit": _list("handbook", "lời được bao nhiêu", "lãi gộp được bao nhiêu") + _list("own", "lời gộp bao nhiêu tiền"),
    "net_profit": _list("handbook", "trừ hết chi phí rồi còn lời bao nhiêu", "lời thật được bao nhiêu")
                  + _list("own", "lãi ròng còn bao nhiêu"),
    "purchase_spend": _list("handbook", "nhập hàng hết bao nhiêu", "nhập hàng tốn bao nhiêu tiền") + _list("own", "chi bao nhiêu tiền nhập hàng"),
    "debt_at": _list("rulebook §4", "khách còn nợ bao nhiêu") + _list("handbook", "khách còn thiếu bao nhiêu") + _list("own", "còn nợ tổng cộng bao nhiêu"),
    "debt_added": _list("rulebook §4", "khách nợ thêm bao nhiêu") + _list("own", "phát sinh nợ mới bao nhiêu", "ghi nợ thêm bao nhiêu tiền"),
    "debt_repaid": _list("rulebook §4", "thu nợ được bao nhiêu", "khách trả nợ bao nhiêu") + _list("handbook", "khách trả bớt bao nhiêu"),
    "cancel_rate": _list("rulebook §1", "tỉ lệ đơn huỷ là bao nhiêu phần trăm") + _list("own", "bao nhiêu % đơn bị huỷ", "tỉ lệ huỷ đơn là mấy phần trăm"),
    "cancelled_count": _list("rulebook §1", "có bao nhiêu đơn bị huỷ") + _list("own", "bao nhiêu đơn huỷ", "mấy đơn bị khách huỷ"),
}
# unit word of a metric, for diff ("hơn bao nhiêu đồng")
METRIC_UNITWORD = {
    "revenue": _list("rulebook §9", "đồng") + _list("own", "tiền"), "order_count": _list("rulebook §1", "đơn"),
    "qty_base": _list("rulebook §10", "đơn vị cơ bản"), "qty_in_unit": _list("own", "{unit}"),
    "customer_count": _list("rulebook §1", "khách"), "avg_order_value": _list("rulebook §9", "đồng"),
    "gross_profit": _list("rulebook §9", "đồng"), "net_profit": _list("rulebook §9", "đồng"),
    "purchase_spend": _list("rulebook §9", "đồng"), "debt_at": _list("rulebook §9", "đồng"),
    "debt_added": _list("rulebook §9", "đồng"), "debt_repaid": _list("rulebook §9", "đồng"),
    "cancel_rate": _list("own", "điểm phần trăm"),
    "cancelled_count": _list("rulebook §1", "đơn"),
}

# ----------------------------------------------------------------------------------------------- aggregation frames
TOTAL_NP_FRAMES = _list("own", "{np}{filt} {period} {ask}", "{period} {np}{filt} {ask}", "{np} {period}{filt} {ask}")
TOTAL_VQ_FRAMES = _list("own", "{period} {vq}", "{period} {shop} {vq}", "{shop} {vq} {period}")
TOTAL_VQ_FRAMES_FILTERED = _list("own", "{period}{filt} {vq}", "{filt} {vq} {period}", "{period}, {filt} {vq}")
TOTAL_VQ_FRAMES_NOSHOP = _list("own", "{period} {vq}", "{vq} {period}")
ASK = _list("own", "là bao nhiêu", "bao nhiêu", "được bao nhiêu")
ASK_PCT = _list("rulebook §1", "là bao nhiêu phần trăm") + _list("handbook", "là bao nhiêu %") + _list("own", "chiếm mấy phần trăm")
SHOP_WORD = _list("handbook", "cửa hàng", "shop", "quán", "tiệm") + _list("own", "bên mình")

DIFF_FRAMES = (_list("rulebook §1", "{np}{filt} {period} {cmp} hơn hay kém bao nhiêu {unitword}",
                     "chênh lệch {np}{filt} giữa {period} và {cmpperiod} là bao nhiêu {unitword}",
                     "{period} {cmp} {np}{filt} tăng hay giảm bao nhiêu {unitword}")
               + _list("handbook", "{np}{filt} {period} hơn hay kém {cmpperiod} bao nhiêu {unitword}"))
PCT_FRAMES = (_list("rulebook §1", "{np}{filt} {period} {cmp} tăng hay giảm bao nhiêu phần trăm",
                    "phần trăm thay đổi của {np}{filt} {period} {cmp} là bao nhiêu",
                    "tăng trưởng {np}{filt} {period} {cmp} là bao nhiêu phần trăm")
              + _list("handbook", "{period} {cmp} {np}{filt} tăng hay giảm bao nhiêu %"))
COMPARE_WITH = _list("rulebook §1", "so với {cmpperiod}") + _list("own", "so {cmpperiod}", "đem so với {cmpperiod}")

SHARE_FRAMES = (_list("rulebook §1", "{np}{numfilt}{numexcl} chiếm bao nhiêu phần trăm tổng {np}{denfilt} {period}",
                      "tỉ trọng của {np}{numfilt}{numexcl} trong tổng {np}{denfilt} {period} là bao nhiêu phần trăm")
                + _list("handbook", "{period} {np}{numfilt}{numexcl} chiếm bao nhiêu % tổng {np}{denfilt}",
                        "{np}{numfilt}{numexcl} {period} chiếm bao nhiêu % trong {np}{denfilt} cả {shop}"))

MEAN_FRAMES = {
    "order": _list("rulebook §3", "giá trị trung bình một {order}{filt} {period} là bao nhiêu")
             + _list("handbook", "trung bình mỗi {order}{filt} {period} được bao nhiêu tiền")
             + _list("own", "{np} bình quân mỗi {order}{filt} {period} là bao nhiêu"),
    "day": _list("handbook", "trung bình mỗi ngày {period}{filt} bán được bao nhiêu tiền")
           + _list("own", "{np} trung bình một ngày{filt} {period} là bao nhiêu", "{period}{filt} bình quân mỗi ngày {np} được bao nhiêu"),
    "customer": _list("own", "trung bình mỗi khách{filt} {period} mua hết bao nhiêu tiền",
                      "{np} bình quân trên một khách{filt} {period} là bao nhiêu",
                      "{period}{filt} mỗi khách mua trung bình bao nhiêu tiền"),
}

COUNT_WHERE_FRAMES = _list("own", "{period}{filt} có bao nhiêu {order} có {thrnp} {thr}",
                           "số {order}{filt} {period} có {thrnp} {thr} là bao nhiêu",
                           "đếm số {order} {period}{filt} mà {thrnp} {thr}")
COUNT_WHERE_NP = {   # what the threshold measures on each order
    "revenue": _list("rulebook §1", "tiền hàng", "doanh thu") + _list("own", "giá trị"),
    "qty_base": _list("rulebook §3", "số lượng (đơn vị cơ bản)") + _list("own", "tổng số lượng"),
    "gross_profit": _list("rulebook §5", "lãi gộp"),
}
# count_where grouped by customer / product (rulebook §1 "số đơn của một khách", §3 base units): how many objects whose
# own total passes the bound. The bound is on the number of orders (order_count) or on base-unit quantity (qty_base).
COUNT_WHERE_GROUP_FRAMES = {
    ("customer", "order_count"): _list("rulebook §1", "{period}{filt} có bao nhiêu khách mua {thr} {order}")
        + _list("own", "bao nhiêu khách hàng {period}{filt} có {thr} {order}", "số khách mua {thr} {order} {period}{filt} là bao nhiêu"),
    ("product", "order_count"): _list("rulebook §1", "{period}{filt} có bao nhiêu mặt hàng xuất hiện trong {thr} {order}")
        + _list("own", "bao nhiêu sản phẩm {period}{filt} được mua trong {thr} {order}", "số mặt hàng có {thr} {order} {period}{filt} là bao nhiêu"),
    ("product", "qty_base"): _list("rulebook §3", "{period}{filt} có bao nhiêu mặt hàng bán được {thr} đơn vị cơ bản")
        + _list("own", "bao nhiêu sản phẩm {period}{filt} bán ra {thr} đơn vị", "số mặt hàng bán được {thr} đơn vị {period}{filt}"),
    ("customer", "revenue"): _list("rulebook §1", "{period}{filt} có bao nhiêu khách mua {thr}")
        + _list("own", "bao nhiêu khách hàng {period}{filt} mua tổng cộng {thr}", "số khách mua {thr} {period}{filt} là bao nhiêu"),
    ("product", "revenue"): _list("rulebook §1", "{period}{filt} có bao nhiêu mặt hàng bán được {thr}")
        + _list("own", "bao nhiêu sản phẩm {period}{filt} có doanh thu {thr}", "số mặt hàng có doanh thu {thr} {period}{filt}"),
}
THRESHOLD = {
    "gt": _list("rulebook §2", "trên {n}", "hơn {n}", "quá {n}"),
    "ge": _list("rulebook §2", "từ {n} trở lên") + _list("own", "{n} trở lên", "ít nhất {n}"),
    "lt": _list("rulebook §2", "dưới {n}") + _list("own", "ít hơn {n}", "chưa tới {n}"),
    "le": _list("own", "từ {n} trở xuống", "không quá {n}", "tối đa {n}"),
    "eq": _list("own", "đúng {n}", "bằng đúng {n}", "vừa đúng {n}"),
}

RANK_FRAMES_TOPK = _list("handbook", "top {k} {obj}{filt} {crit} {period}", "{k} {obj}{filt} {crit} {period} là {who}")\
                   + _list("rulebook §9", "liệt kê {k} {obj}{filt} {crit} {period}")\
                   + _list("own", "{period} {k} {obj}{filt} {crit} là những {obj} nào")
RANK_FRAMES_ARGMAX = _list("rulebook §3", "{obj} nào {crit} {period}{filt}") + _list("own", "{period}{filt} {obj} nào {crit}",
                           "{obj}{filt} {crit} {period} là {obj} nào")
RANK_FRAMES_DAY = _list("own", "ngày nào {period}{filt} {crit}", "{period}{filt} ngày nào {crit}", "{period} {crit} vào ngày nào{filt}")
RANK_FRAMES_DAY_TOPK = _list("own", "{k} ngày {crit} {period}{filt} là những ngày nào", "top {k} ngày {crit} {period}{filt}")
RANK_OBJ = {
    "product": _list("rulebook §3", "mặt hàng", "món", "sản phẩm"),
    "customer": _list("rulebook §3", "khách") + _list("handbook", "khách hàng") + _list("own", "vị khách"),
    "staff": _list("rulebook §3", "nhân viên") + _list("handbook", "thợ") + _list("own", "nhân viên bán hàng"),
}
RANK_CRIT = {   # (group_by, metric) -> "nhất" criterion
    ("product", "qty_base"): _list("rulebook §3", "bán chạy nhất", "bán được nhiều nhất", "hot nhất", "bán nhiều nhất"),
    ("product", "revenue"): _list("handbook", "bán được tiền nhất", "doanh thu cao nhất") + _list("own", "mang về nhiều tiền nhất"),
    ("product", "gross_profit"): _list("rulebook §3", "lời nhất") + _list("handbook", "ăn nhất") + _list("own", "lãi gộp cao nhất"),
    ("product", "order_count"): _list("own", "có mặt trong nhiều đơn nhất", "được mua ở nhiều đơn nhất", "xuất hiện ở nhiều đơn nhất"),
    ("customer", "revenue"): _list("rulebook §3", "mua nhiều tiền nhất") + _list("own", "chi nhiều tiền nhất", "mua hàng nhiều tiền nhất"),
    ("customer", "order_count"): _list("own", "mua nhiều đơn nhất", "có nhiều đơn nhất", "đặt nhiều đơn nhất"),
    ("customer", "qty_base"): _list("own", "mua nhiều hàng nhất (theo số lượng)", "lấy nhiều hàng nhất", "mua số lượng nhiều nhất"),
    ("customer", "gross_profit"): _list("own", "đem lại lãi gộp cao nhất", "mang về lời nhiều nhất", "cho lãi gộp nhiều nhất"),
    ("staff", "revenue"): _list("rulebook §3", "bán giỏi nhất") + _list("own", "có doanh thu cao nhất", "bán được nhiều tiền nhất"),
    ("staff", "order_count"): _list("own", "bán nhiều đơn nhất", "có nhiều đơn nhất", "chốt nhiều đơn nhất"),
    ("staff", "qty_base"): _list("own", "bán nhiều hàng nhất (theo số lượng)", "bán được số lượng nhiều nhất", "bán ra nhiều món nhất"),
    ("staff", "gross_profit"): _list("own", "mang về lãi gộp cao nhất", "bán lời nhất", "có lãi gộp nhiều nhất"),
    ("day", "revenue"): _list("own", "doanh thu cao nhất", "bán được nhiều tiền nhất", "thu về nhiều tiền nhất"),
    ("day", "order_count"): _list("own", "nhiều đơn nhất", "có số đơn cao nhất", "đông đơn nhất"),
    ("day", "qty_base"): _list("own", "bán ra nhiều hàng nhất (theo số lượng)", "bán được số lượng nhiều nhất", "bán nhiều hàng nhất"),
}
TOPK_WORD = _list("handbook", "top {k}", "{k}") + _list("own", "{k} cái tên")

# ----------------------------------------------------------------------------------------------- periods
PERIOD = {
    "range": _list("rulebook §2", "từ {d1} đến {d2}", "từ {d1} đến hết {d2}") + _list("own", "từ {d1} tới {d2}", "trong khoảng {d1} - {d2}"),
    "day": _list("rulebook §2", "ngày {d}") + _list("own", "hôm {d}", "trong ngày {d}", "{d}"),
    "month": _list("rulebook §2", "tháng {m}/{y}") + _list("handbook", "T{m}/{y}", "{m}/{y}") + _list("own", "tháng {m} năm {y}"),
    "quarter": _list("rulebook §2", "quý {q}/{y}") + _list("handbook", "Q{q} {y}", "Q{q}/{y}") + _list("own", "quý {q} năm {y}"),
    "year": _list("dictionary", "năm {y}", "cả năm {y}", "trong năm {y}"),
    # not "T7" / "th 7": without a year they read as a weekday (thứ 7) — 21 sealed v1 questions were ambiguous to a person
    "month_no_year": _list("rulebook §2", "tháng {m}"),
    "quarter_no_year": _list("rulebook §2", "quý {q}") + _list("handbook", "Q{q}") + _list("own", "quý {q} vừa rồi"),
    "last_n_days": _list("rulebook §2", "{n} ngày gần nhất") + _list("handbook", "{n} ngày gần đây") + _list("own", "{n} ngày vừa qua"),
    "tet": _list("rulebook §2", "Tết {y}", "dịp Tết năm {y}", "mùa Tết {y}") + _list("own", "Tết năm {y}"),
    "before_tet": _list("rulebook §2", "trước Tết {y}") + _list("own", "đợt trước Tết {y}", "khoảng trước Tết năm {y}"),
    "today": _list("rulebook §2", "hôm nay") + _list("own", "ngày hôm nay", "trong hôm nay"),
    "yesterday": _list("rulebook §2", "hôm qua") + _list("own", "ngày hôm qua", "trong hôm qua"),
    "this_month": _list("rulebook §2", "tháng này") + _list("own", "trong tháng này", "tháng này tính đến hôm nay"),
    "last_month": _list("rulebook §2", "tháng trước") + _list("handbook", "tháng rồi") + _list("own", "tháng vừa rồi"),
    "prev_month_same_days": _list("rulebook §2", "tháng trước") + _list("own", "cùng số ngày của tháng trước", "tháng trước (cùng số ngày)"),
    "this_week": _list("rulebook §2", "tuần này") + _list("own", "trong tuần này", "tuần này tính đến hôm nay"),
    "last_week": _list("rulebook §2", "tuần trước", "tuần rồi") + _list("own", "tuần vừa rồi"),
    "year_to_date": _list("rulebook §2", "từ đầu năm tới nay", "từ đầu năm") + _list("handbook", "đầu năm tới giờ"),
    "up_to": _list("rulebook §2", "tính đến hết ngày {d}", "đến hết ngày {d}") + _list("own", "tới hết ngày {d}"),
    "up_to_today": _list("rulebook §2", "tính đến hôm nay") + _list("own", "tính tới hết hôm nay", "đến hết hôm nay"),
}
DATE_FORMATS = _list("own", "{dd}/{mm}/{yyyy}", "{d}/{m}/{yyyy}", "ngày {d}/{m}/{yyyy}", "{d}-{m}-{yyyy}") \
               + _list("dictionary", "mùng {d} tháng {m} năm {yyyy}", "ngày {d} tháng {m} năm {yyyy}")

# ----------------------------------------------------------------------------------------------- filters
FILTER = {   # {v} = value(s) in the shop's spelling
    "product": _list("rulebook §3", "của mặt hàng {v}", "món {v}", "sản phẩm {v}") + _list("handbook", "hàng {v}"),
    "product_name": _list("rulebook §3", "của mặt hàng {v}", "món {v}", "sản phẩm {v}") + _list("handbook", "hàng {v}"),
    "group": _list("rulebook §1", "nhóm hàng {v}", "nhóm {v}") + _list("own", "của nhóm {v}"),
    "channel": _list("own", "kênh {v}", "qua kênh {v}", "bán qua {v}") + _list("handbook", "trên {v}"),
    "payment": _list("rulebook §1", "thanh toán bằng {v}", "hình thức thanh toán {v}") + _list("own", "trả bằng {v}", "theo hình thức {v}"),
    "staff": _list("rulebook §3", "của nhân viên {v}", "do nhân viên {v} bán") + _list("own", "nhân viên {v}"),
    "customer": _list("rulebook §3", "của khách {v}") + _list("own", "khách {v}", "khách hàng {v}"),
    "customer_group": _list("rulebook §1", "khách nhóm {v}", "nhóm khách {v}") + _list("own", "của khách thuộc nhóm {v}"),
    "shift": _list("rulebook §2", "{v}") + _list("own", "trong {v}", "vào {v}"),
    "base_unit": _list("rulebook §3", "các mặt hàng có đơn vị cơ bản là {v}") + _list("own", "hàng tính theo {v}", "những món đếm bằng {v}"),
    "active_ingredient": _list("rulebook §6", "thuốc có hoạt chất {v}") + _list("own", "các thuốc hoạt chất {v}", "hoạt chất {v}"),
}
SHIFT_NAME = {"morning": P("ca sáng", "rulebook §2"), "afternoon": P("ca chiều", "rulebook §2")}
VALUE_JOIN = _list("own", ", ", " và ", " hoặc ")
NEGATE = _list("own", "không tính {x}", "trừ {x}", "bỏ {x}", "loại {x}")       # exclusions
NEGATE_FILTER = _list("own", "không tính {x}", "trừ {x}", "không kể {x}")        # filter op not_in
ONLY = _list("own", "chỉ tính {x}", "chỉ lấy {x}")                               # exclusion predicate op not_in
EXCL_BOTH = _list("own", ", cả hai bên đều {neg}", ", tử số và mẫu số đều {neg}", " ({neg} ở cả phần và tổng)")
EXCL_WHOLE = _list("own", ", {neg}", " ({neg})")

# ----------------------------------------------------------------------------------------------- numbers
MONEY_STANDARD = _list("dictionary", "{dots} đồng", "{dots}đ", "{dots} đ")
MONEY_THOUSANDS = _list("dictionary", "{kk} nghìn", "{kk} nghìn đồng") + _list("handbook", "{kk}k")
MONEY_THOUSANDS_SOUTH = _list("handbook", "{kk} ngàn")
MONEY_MILLIONS = _list("dictionary", "{mm} triệu", "{mm} triệu đồng") + _list("handbook", "{mm}tr")
MONEY_MILLIONS_CHAT = _list("handbook", "{mm}tr", "{mm} củ")
MONEY_MIXED_CHAT = _list("handbook", "{mm}tr{frac}")            # 1tr2 = 1,2 triệu
MONEY_MIXED = _list("dictionary", "{mm} triệu {frac}", "{mm},{frac} triệu")

# ----------------------------------------------------------------------------------------------- politeness
HEDGE = _list("own", "Cho hỏi {q}", "Xem giúp {q}", "E hỏi {q}", "Chủ shop muốn biết {q}", "Cho mình biết {q}", "Cho tôi biết {q}",
              "Giúp mình xem {q}", "Anh/chị cho em hỏi {q}", "Kiểm tra giúp {q}", "Tính giúp {q}", "Mình muốn hỏi {q}")
HEDGE_IMPERATIVE = _list("own", "Giúp mình {q}", "Nhờ bạn {q}", "Làm ơn {q}", "Bạn {q} giúp mình")
HEDGE_CHAT = _list("own", "ê {q}", "cho hỏi {q}", "xem giúp {q}", "check giúp {q}", "e hỏi {q}", "hỏi nhanh {q}")
TAIL = {
    "standard": _list("own", "", "", "", " ạ", " với", " vậy"),
    "north": _list("dictionary", " nhỉ", " ạ", " thế", " thế nhỉ"),
    "central": _list("handbook", " rứa") + _list("dictionary", " hè", " rứa hè"),
    "south": _list("handbook", " hen") + _list("dictionary", " ta", " nè", " vậy ta"),
    "chat": _list("handbook", " z", " v") + _list("own", " ta", " nhỉ", " hen", ""),
    "hedged": _list("own", " ạ", " nhé", " với", " nha", ""),
}

# ----------------------------------------------------------------------------------------------- dialect / chat tables
# (standard form, variant); applied by surface_vi within the named family, never to shop names
CHAT_ABBR = [
    (P("không", "handbook"), _list("handbook", "ko", "k", "hok")),
    (P("được", "handbook"), _list("handbook", "đc", "dc")),
    (P("bao nhiêu", "handbook"), _list("handbook", "bnhiu", "bn", "bnh", "nhiu")),
    (P("hôm nay", "handbook"), _list("handbook", "hnay")),
    (P("hôm qua", "handbook"), _list("handbook", "hqua")),
    (P("tháng", "handbook"), _list("handbook", "th", "thg")),           # only before a number / này / trước / rồi
    (P("trước", "handbook"), _list("handbook", "trc")),
    (P("doanh thu", "handbook"), _list("handbook", "dthu", "dt")),
    (P("sản phẩm", "handbook"), _list("handbook", "sp")),
    (P("số lượng", "handbook"), _list("handbook", "sl")),
    (P("nhân viên", "handbook"), _list("handbook", "nv")),
    (P("nhà cung cấp", "handbook"), _list("handbook", "ncc")),
    (P("chuyển khoản", "handbook"), _list("handbook", "ck")),
    (P("tiền mặt", "handbook"), _list("handbook", "tm")),
    (P("khách hàng", "handbook"), _list("handbook", "kh")),
    (P("đơn hàng", "handbook"), _list("handbook", "đh")),
    (P("hoá đơn", "handbook"), _list("handbook", "hđ")),
    (P("mình", "handbook"), _list("handbook", "mik", "mk")),
    (P("vậy", "handbook"), _list("handbook", "z", "v", "zậy")),
    (P("gì", "handbook"), _list("handbook", "j")),
    (P("với", "handbook"), _list("handbook", "vs")),
    (P("rồi", "handbook"), _list("handbook", "r")),
    (P("mới", "handbook"), _list("handbook", "ms")),
    (P("của", "handbook"), _list("handbook", "kua")),
    (P("cho", "handbook"), _list("handbook", "cko")),
    (P("có", "handbook"), _list("handbook", "kó")),
    (P("các", "handbook"), _list("handbook", "kac")),
    (P("qua", "handbook"), _list("handbook", "wa")),
    (P("nhiều", "handbook"), _list("handbook", "nhìu")),
    (P("tiền", "handbook"), _list("handbook", "tèn", "xiền")),
]
DIALECT = {
    "north": [
        (P("vậy", "dictionary"), _list("dictionary", "thế")),
        (P("lời", "dictionary"), _list("dictionary", "lãi")),
        (P("lời gộp", "dictionary"), _list("dictionary", "lãi gộp")),
        (P("bữa", "dictionary"), _list("dictionary", "hôm")),
        (P("mắc", "dictionary"), _list("dictionary", "đắt")),
        (P("nhiều", "dictionary"), _list("dictionary", "nhiều")),
    ],
    "central": [
        (P("ngày hôm nay", "handbook"), _list("handbook", "bựa ni", "bữa ni")),
        (P("ngày hôm qua", "handbook"), _list("handbook", "bữa qua")),
        (P("này", "handbook"), _list("handbook", "ni", "nầy")),
        (P("đó", "handbook"), _list("handbook", "nớ")),
        (P("nào", "handbook"), _list("handbook", "mô")),
        (P("sao", "handbook"), _list("handbook", "răng")),
        (P("gì", "handbook"), _list("handbook", "chi")),
        (P("vậy", "handbook"), _list("handbook", "rứa")),
        (P("làm", "handbook"), _list("handbook", "mần")),
        (P("hôm nay", "handbook"), _list("handbook", "bựa ni", "bữa ni")),
        (P("hôm qua", "handbook"), _list("handbook", "bữa qua")),
        (P("tháng này", "handbook"), _list("handbook", "tháng ni")),
        (P("tuần này", "handbook"), _list("handbook", "tuần ni")),
    ],
    "south": [
        (P("ngày hôm nay", "handbook"), _list("handbook", "bữa nay")),
        (P("ngày hôm qua", "handbook"), _list("handbook", "bữa qua")),
        (P("hôm nay", "handbook"), _list("handbook", "bữa nay")),
        (P("hôm qua", "handbook"), _list("handbook", "bữa qua")),
        (P("không", "handbook"), _list("handbook", "hông")),
        (P("bao nhiêu", "handbook"), _list("handbook", "nhiêu")),
        (P("vào", "handbook"), _list("handbook", "vô")),
        (P("lãi", "dictionary"), _list("dictionary", "lời")),
        (P("lãi gộp", "handbook"), _list("handbook", "lời gộp")),
        (P("lãi ròng", "handbook"), _list("handbook", "lời ròng", "lời thật")),
        (P("đắt", "handbook"), _list("handbook", "mắc")),
        (P("nghìn", "handbook"), _list("handbook", "ngàn")),
        (P("tôi", "handbook"), _list("handbook", "tui")),
    ],
}
# words the telex_typo family may encode (common question words; shop names are never touched)
TELEX_CANDIDATES = _list("handbook", "tiền", "tháng", "được") + _list("own", "nhiêu", "nhất", "đơn", "bán", "hàng",
                                                                       "khách", "nhóm", "trước", "tuần", "này", "đến",
                                                                       "hết", "ngày", "lãi", "nợ", "còn", "số", "là", "mấy")
# ("huỷ" and "quý" are left out: vilex.telex_decode places their tone on the other vowel, so they would not round-trip)

ORDER_WORD = {   # occupation -> the shop's noun for one order (rulebook §1 "đơn"; handbook: phiếu/lượt)
    "default": _list("rulebook §1", "đơn", "đơn hàng"),
    "sua_xe": _list("handbook", "phiếu sửa", "phiếu", "lượt xe"),
    "spa": _list("handbook", "lượt", "phiếu"),
    "phong_kham": _list("handbook", "lượt khám", "phiếu khám"),
    "cafe": _list("rulebook §1", "đơn") + _list("handbook", "bill"),
    "quan_an": _list("rulebook §1", "đơn") + _list("handbook", "bill", "hoá đơn"),
}


def all_phrases():
    """Every Phrase in this module (provenance test)."""
    out = []

    def walk(x):
        if isinstance(x, Phrase):
            out.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
    for name, val in list(globals().items()):
        if name.isupper():
            walk(val)
    return out
