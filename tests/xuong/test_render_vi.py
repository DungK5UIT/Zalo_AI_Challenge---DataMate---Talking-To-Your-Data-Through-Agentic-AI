import random
import unicodedata

import pytest

from tools.xuong import forbidden
from tools.xuong import lexicon_vi as L
from tools.xuong import surface_vi as S
from tools.xuong.ir import IR, Exclusion, Filter, Period
from tools.xuong.render_vi import FAMILIES, render, render_all, render_ex, surface_template_id
from tests.xuong.render_fixtures import AS_OF, CTX, IRS, M

ALL = [p.text for p in L.all_phrases()]


def std(ir, seed=1):
    return render(ir, AS_OF, CTX, "standard", random.Random(seed))


def test_fixture_coverage():
    assert len(IRS) >= 25
    kinds = {p.kind for ir in IRS for p in (ir.period, ir.comparison) if p}
    assert kinds >= {"range", "day", "month", "quarter", "year", "month_no_year", "quarter_no_year", "last_n_days", "tet",
                     "before_tet", "today", "yesterday", "this_month", "last_month", "prev_month_same_days", "this_week",
                     "last_week", "year_to_date", "up_to"}
    assert {ir.metric for ir in IRS} == set(L.METRIC_NP)
    assert {ir.aggregation for ir in IRS} == {"total", "diff", "pct_change", "share_percent", "mean_per", "count_where", "topk", "argmax"}
    assert {ir.threshold_op for ir in IRS if ir.threshold_op} == {"gt", "ge", "lt", "le", "eq"}
    assert {ir.group_by for ir in IRS if ir.group_by} == {"order", "product", "customer", "staff", "day"}
    assert {f.field for ir in IRS for f in ir.filters} == forbidden.FIELDS - {"status"}


def test_fixtures_are_supported_by_forbidden():
    bad = [(ir.family, forbidden.check(ir)) for ir in IRS if forbidden.check(ir)]
    assert bad == []


@pytest.mark.parametrize("family", FAMILIES)
def test_every_family_renders(family):
    for i, ir in enumerate(IRS):
        q = render(ir, AS_OF, CTX, family, random.Random(i))
        assert isinstance(q, str) and len(q) > 5, (family, ir)


DISCRIMINATORS = [
    (IR("revenue", M, "count_where", group_by="order", threshold_op="ge", threshold=270000), ["trở lên"]),
    (IR("revenue", M, "count_where", group_by="order", threshold_op="gt", threshold=270000), ["trên", "hơn", "quá"]),
    (IR("revenue", M, "count_where", group_by="order", threshold_op="lt", threshold=270000), ["dưới"]),
    (IR("revenue", M, "count_where", group_by="order", threshold_op="le", threshold=270000), ["trở xuống", "không quá", "tối đa"]),
    (IR("revenue", M, "count_where", group_by="order", threshold_op="eq", threshold=270000), ["đúng"]),
    (IR("revenue", Period("last_n_days", ("7",))), ["gần nhất"]),
    (IR("cancel_rate", M, output_shape="percent"), ["huỷ", "hủy"]),
    (IR("debt_at", Period("up_to", ("2026-05-31",))), ["đến hết", "tính đến"]),
    (IR("revenue", Period("this_month")), ["tháng này"]),
    (IR("revenue", Period("this_month"), "pct_change", comparison=Period("prev_month_same_days"), output_shape="percent"), ["so với tháng trước"]),
    (IR("revenue", Period("this_month"), "pct_change", comparison=Period("prev_month_same_days"), output_shape="percent"), ["phần trăm", "%"]),
    (IR("revenue", Period("this_month"), "diff", comparison=Period("prev_month_same_days")), ["hơn hay kém", "chênh lệch", "tăng hay giảm"]),
    (IR("qty_base", M, "argmax", group_by="product", output_shape="string"), ["bán chạy nhất", "bán được nhiều nhất", "hot nhất", "bán nhiều nhất"]),
    (IR("revenue", M, "argmax", group_by="customer", output_shape="string"), ["mua nhiều tiền nhất"]),
    (IR("revenue", M, "argmax", group_by="staff", output_shape="string"), ["bán giỏi nhất"]),
    (IR("revenue", M, "argmax", group_by="day", output_shape="date"), ["ngày nào"]),
    (IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)),), output_shape="percent"), ["chiếm", "tỉ trọng"]),
    (IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)),), output_shape="percent"), ["Đồ uống"]),
    (IR("qty_in_unit", M, unit="chai"), ["bao nhiêu chai", "mấy chai", "số chai"]),
    (IR("revenue", M, exclusions=(Exclusion(Filter("product", ("P3",))),)), ["không tính", "trừ", "bỏ", "loại"]),
    (IR("revenue", Period("tet", ("2026",))), ["Tết"]),
    (IR("revenue", Period("year_to_date")), ["đầu năm"]),
    (IR("gross_profit", M), ["lãi gộp"]),
    (IR("net_profit", Period("last_month")), ["lãi ròng"]),
    (IR("purchase_spend", M), ["nhập"]),
    (IR("debt_added", M), ["nợ thêm"]),
    (IR("debt_repaid", M), ["trả nợ", "thu nợ"]),
    (IR("customer_count", M), ["khách"]),
    (IR("revenue", M, filters=(Filter("shift", ("morning",)),)), ["ca sáng"]),
]


@pytest.mark.parametrize("ir,tokens", DISCRIMINATORS)
def test_standard_contains_discriminator(ir, tokens):
    for seed in range(6):
        q = std(ir, seed)
        assert any(t.lower() in q.lower() for t in tokens), (q, tokens)


def test_diff_has_no_percent_and_pct_change_has():
    diff = IR("revenue", M, "diff", comparison=Period("month", ("2025", "5")))
    pct = IR("revenue", M, "pct_change", comparison=Period("month", ("2025", "5")), output_shape="percent")
    for seed in range(8):
        d, p = std(diff, seed), std(pct, seed)
        assert "%" not in d and "phần trăm" not in d.lower(), d
        assert "%" in p or "phần trăm" in p.lower(), p
        assert d != p


def test_threshold_ops_differ():
    for seed in range(5):
        qs = {op: std(IR("revenue", M, "count_where", group_by="order", threshold_op=op, threshold=270000), seed)
              for op in ("gt", "ge", "lt", "le", "eq")}
        assert len(set(qs.values())) == 5, qs


def test_money_formats_appear():
    seen = set()
    for fam in ("standard", "chat", "south"):
        for seed in range(30):
            q = render(IR("revenue", M, "count_where", group_by="order", threshold_op="ge", threshold=270000), AS_OF, CTX, fam, random.Random(seed))
            for tok in ("270.000", "270k", "270 nghìn", "270 ngàn"):
                if tok in q:
                    seen.add(tok)
    assert seen >= {"270.000", "270k", "270 nghìn", "270 ngàn"}, seen


def test_product_name_uses_shop_spelling():
    ir = IR("revenue", M, filters=(Filter("product_name", ("Sting dâu 330ml",)),))
    for fam in ("standard", "chat", "telex_typo", "north", "central", "south", "reordered", "hedged"):
        q = render(ir, AS_OF, CTX, fam, random.Random(3))
        assert "Sting dâu 330ml" in q, (fam, q)
    ir2 = IR("revenue", M, filters=(Filter("product", ("P1",)),))
    assert "Nước cam" in std(ir2) and "P1" not in std(ir2)


def test_telex_round_trip_against_vilex():
    from solution.datamate import vilex          # read-only
    for p in L.TELEX_CANDIDATES:
        enc = S.telex_encode(p.text)
        assert enc and vilex.telex_decode(enc) == p.text, (p.text, enc, vilex.telex_decode(enc))
    assert S.telex_encode("tiền") == "tieenf" and S.telex_encode("tháng") == "thangs" and S.telex_encode("được") == "dduwowcj"
    # the local copy of the decoder is in sync with vilex
    for w in ("tieenf", "thangs", "dduwowcj", "mootj", "binhf", "hangf", "nhieeu", "laf", "quys"):
        assert S._local_telex_decode(w) == vilex.telex_decode(w), w
    # every word changed in a rendered sentence decodes back
    changed = 0
    for i, ir in enumerate(IRS):
        rng = random.Random(i)
        r = render_ex(ir, AS_OF, CTX, "telex_typo", rng)
        plain = render_ex(ir, AS_OF, CTX, "standard", random.Random(i)).question
        for w in S.WORD_RE.findall(r.question):
            d = vilex.telex_decode(w)
            if d and d != w.lower() and w.lower() not in plain.lower():
                changed += 1
                assert d in plain.lower(), (w, d, plain)
    assert changed > 10


def test_no_accent_has_no_marks():
    for i, ir in enumerate(IRS):
        q = render(ir, AS_OF, CTX, "no_accent", random.Random(i))
        assert all(unicodedata.category(c) != "Mn" for c in unicodedata.normalize("NFD", q)), q
        assert "đ" not in q and "Đ" not in q


def test_determinism_by_seed():
    for ir in IRS[:10]:
        a, b = render_all(ir, AS_OF, CTX, 42), render_all(ir, AS_OF, CTX, 42)
        assert a == b and set(a) == set(FAMILIES)
    assert render_all(IRS[0], AS_OF, CTX, 1) != render_all(IRS[0], AS_OF, CTX, 2)


def test_families_differ_in_surface():
    diffs = 0
    for i, ir in enumerate(IRS):
        qs = render_all(ir, AS_OF, CTX, i)
        diffs += len(set(qs.values()))
    assert diffs > 6 * len(IRS)        # on average well over 6 distinct surfaces per IR


def test_provenance_every_phrase_has_source():
    ps = L.all_phrases()
    assert len(ps) > 300
    for p in ps:
        assert p.source in L.SOURCES and p.text is not None
    # month_no_year keeps only "tháng {m}": "T7" / "th 7" without a year read as a weekday (thứ 7)
    narrow = {("PERIOD", "month_no_year")}
    for name in ("METRIC_NP", "METRIC_VQ", "PERIOD", "FILTER", "THRESHOLD"):
        for k, v in getattr(L, name).items():
            assert len(v) >= (1 if (name, k) in narrow else 3), (name, k)
    for k, v in L.RANK_CRIT.items():
        assert len(v) >= 3, k
    for k, v in L.DIALECT.items():
        assert len(v) >= 3, k


def test_phrase_requires_source():
    with pytest.raises(ValueError):
        L.Phrase("x", "")
    with pytest.raises(ValueError):
        L.Phrase("x", "guess")


def test_dialect_words_appear():
    hits = {"central": 0, "south": 0, "north": 0}
    markers = {"central": ("ni", "rứa", "mô", "chi", "hè", "bựa", "nớ", "răng"),
               "south": ("bữa nay", "hen", "ta", "hông", "nhiêu", "lời", "ngàn", "nè", "vô", "mắc"),
               "north": ("nhỉ", "thế", "lãi", "ạ")}
    for i, ir in enumerate(IRS):
        for fam in hits:
            q = render(ir, AS_OF, CTX, fam, random.Random(i)).lower()
            if any(f" {m}" in q or q.startswith(m) for m in markers[fam]):
                hits[fam] += 1
    assert all(v > len(IRS) // 2 for v in hits.values()), hits


def test_chat_abbreviations_appear():
    n = sum(any(a in render(ir, AS_OF, CTX, "chat", random.Random(i)).lower().split()
                for a in ("bnhiu", "bn", "dthu", "ko", "k", "đc", "dc", "hnay", "hqua", "th", "thg", "sp", "sl", "nv", "tm", "ck", "kh", "z", "v", "nhiu", "bnh", "dt", "trc"))
            for i, ir in enumerate(IRS))
    assert n > len(IRS) // 2, n


def test_reordered_keeps_period_and_meaning_words():
    for i, ir in enumerate(IRS):
        r = render_ex(ir, AS_OF, CTX, "reordered", random.Random(i))
        s = render_ex(ir, AS_OF, CTX, "standard", random.Random(i))
        assert r.period_text.lower() in r.question.lower(), (r.question, r.period_text)
        assert sorted(S.WORD_RE.findall(r.question.lower())) == sorted(S.WORD_RE.findall(s.question.lower())), (r.question, s.question)


def test_surface_template_id_stable_across_values():
    a = IR("revenue", Period("month", ("2025", "6")), filters=(Filter("group", ("G1",)),))
    b = IR("revenue", Period("month", ("2024", "11")), filters=(Filter("group", ("G2",)),))
    qa, qb = std(a, 5), std(b, 5)
    assert qa != qb
    assert surface_template_id(a, "standard", qa) == surface_template_id(b, "standard", qb)
    assert surface_template_id(a, "standard", qa) != surface_template_id(a, "chat", qa)


def test_multi_part_is_an_explicit_hook():
    with pytest.raises(NotImplementedError):
        render(IR("revenue", M, output_shape="list_respectively"), AS_OF, CTX, "standard", random.Random(0))


def test_occupation_order_word():
    from tools.xuong.render_vi import ShopCtx
    ctx = ShopCtx(occupation="sua_xe")
    qs = {render(IR("order_count", M), AS_OF, ctx, "standard", random.Random(i)) for i in range(20)}
    assert any("phiếu" in q or "lượt" in q for q in qs), qs
