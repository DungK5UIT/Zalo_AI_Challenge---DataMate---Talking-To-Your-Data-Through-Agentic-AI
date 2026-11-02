"""--structure (datamate/structure.py): a reader of the question's grammar, off by default."""
from datamate import prompt, structure


def kind(q):
    return structure._answer_kind(q, structure.unaccent(q.lower()))[0]


def test_answer_kinds():
    assert kind("Khách Lan có trả nợ chưa?") == "boolean"
    assert kind("Dạ cho em hỏi tháng 10 cửa hàng có đơn nào trên 500k không ạ?") == "boolean"   # hedge after "không"
    assert kind("Tháng 10 có bao nhiêu đơn không ghi khách?") == "number"                      # "bao nhiêu" wins
    assert kind("Hôm nay bán được bao nhiêu ly cà phê?") == "number"
    assert kind("Những món nào bán từ 50 phần trở lên trong quý 3?") == "list"
    assert kind("Top 3 thuốc bán chạy nhất tháng 10 là gì?") == "list"
    assert kind("Doanh thu tháng 9 và tháng 10 lần lượt là bao nhiêu?") == "list"
    assert kind("Khách nào hay mua Thép D12 nhất?").startswith("string")
    assert kind("Ngày nào doanh thu cao nhất năm 2025?").startswith("date (YYYY-MM-DD)")
    assert kind("Tháng nào bán ít nhất?").startswith("date (YYYY-MM)")
    assert kind("Paracetamol chiếm bao nhiêu % doanh thu?").startswith("percent")
    assert kind("Tổng tiền") is None


def test_thresholds_follow_rulebook_section_2():
    th = structure._thresholds("Những món nào bán từ 50 phần trở lên, đơn trên 500k và dưới 2 triệu, ít nhất 3 lần?")
    assert th == ['"từ 50 phần trở lên" -> >= 50 phần (includes 50 phần)',
                  '"trên 500k" -> > 500k (strictly more, 500k itself excluded)',
                  '"dưới 2 triệu" -> < 2 triệu (strictly less, 2 triệu itself excluded)',
                  '"ít nhất 3 lần" -> >= 3 lần (includes 3 lần)']
    assert structure._thresholds("đơn từ 1/10 trở lên, hơn 2025 chai") == []     # a date and a year are not thresholds


def test_comparison_negation_hay_hedges():
    s = structure.lines("Doanh thu tháng 9 chênh lệch bao nhiêu so với tháng 8?")
    assert "asked period minus the compared period" in s and "after 'so với'" in s and "NEGATIVE" in s
    s = structure.lines("Doanh thu tháng 9 tăng trưởng bao nhiêu phần trăm so với tháng 8?")
    assert "percent change relative" in s
    s = structure.lines("Khách nào hay mua mà chưa trả tiền?")
    assert '"hay": often' in s and '"chưa trả"' in s and "= NOT" in s
    s = structure.lines("Bán Coca hay Pepsi nhiều hơn?")
    assert '"hay": or' in s
    assert structure.hedges("Dạ cho em hỏi tháng 10 bán được mấy đơn ạ?") == ("Dạ cho em hỏi", "ạ")
    assert structure.hedges("Tháng 10 bán được mấy đơn?") == ("", "")


def test_prompt_unchanged_when_off():
    base = prompt.user_prompt("R", "P", "Khách Lan có trả nợ chưa?", "2025-10-01")
    assert prompt.user_prompt("R", "P", "Khách Lan có trả nợ chưa?", "2025-10-01", structure="") == base
    on = prompt.user_prompt("R", "P", "Khách Lan có trả nợ chưa?", "2025-10-01",
                            structure=structure.lines("Khách Lan có trả nợ chưa?"))
    assert on != base and "Question structure" in on and "- answer kind: boolean" in on
    assert on.index("Question: Khách Lan") < on.index("Question structure") < on.index("Write the Python code")
