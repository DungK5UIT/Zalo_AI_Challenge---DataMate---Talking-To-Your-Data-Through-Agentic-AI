from datamate import prompt, rulebook

TRAIN = rulebook.known()["train"]
PUBLIC = rulebook.known()["public"]


def test_known_rulebooks_have_no_diff_against_themselves():
    for text in (TRAIN, PUBLIC):
        d = rulebook.diff(text, rulebook.known())
        assert d["added"] == {} and d["removed"] == {} and d["new_sections"] == [], d


def test_one_changed_line_in_section_1_is_found():
    old = "| Đơn thuộc kỳ nào | theo **ngày đặt**, không theo ngày giao hay ngày thu tiền |"
    new = "| Đơn thuộc kỳ nào | theo **ngày giao**, không theo ngày đặt hay ngày thu tiền |"
    assert old in TRAIN
    d = rulebook.diff(TRAIN.replace(old, new), rulebook.known())
    assert d["closest"] == "train"
    assert d["added"] == {"1": [new]}
    assert d["removed"] == {"1": [old]}
    assert d["new_sections"] == []
    block = rulebook.render(d["added"])
    assert "Section 1" in block and new in block
    assert "NOT SEEN BEFORE" in prompt.system_prompt(TRAIN, block)
    assert "NOT SEEN BEFORE" not in prompt.system_prompt(TRAIN, "")


def test_new_industry_section_is_reported():
    extra = "\n### Tiệm bánh\n| Luật | Mặc định |\n|---|---|\n| Bánh đặt trước | tính vào ngày giao bánh |\n"
    text = PUBLIC.replace("## 7. Không trả lời được", extra + "\n## 7. Không trả lời được")
    d = rulebook.diff(text, rulebook.known())
    assert d["new_sections"] == ["6/Tiệm bánh"]
    assert list(d["added"]) == ["6/Tiệm bánh"] and len(d["added"]["6/Tiệm bánh"]) == 1


def test_removed_share_separates_a_rewritten_rulebook():
    assert rulebook.diff(PUBLIC, rulebook.known())["removed_share"] == 0
    # public against train alone: the 2026 development drift, well under the 0.5 gate of predict.sh
    assert rulebook.diff(PUBLIC, {"train": TRAIN})["removed_share"] < 0.1
    lines = [ln for ln in TRAIN.splitlines() if ln.startswith("| ") and not ln.startswith("| Luật |")]
    rewritten = TRAIN
    for ln in lines[: len(lines) * 3 // 4]:  # three quarters of the rules reworded
        rewritten = rewritten.replace(ln, ln.replace("|", "| (mới)", 1))
    assert rulebook.diff(rewritten, rulebook.known())["removed_share"] >= 0.5
    assert rulebook.diff(TRAIN, {})["removed_share"] == 1.0


def test_touches_matches_the_rule_name_not_its_body():
    added = {"5": ["| Giá nhập bình quân một mặt hàng trong tháng | bình quân theo số lượng, tính cả đơn huỷ |"]}
    assert rulebook.touches("Tháng 3/2025 Mì Omachi nhập vào giá bình quân một thùng là bao nhiêu?", added)
    assert rulebook.touches("trong thang 10/2025, ti le don huy la bnhiu %", added) is None  # body words only
    assert rulebook.touches("Doanh thu tháng 3/2025 là bao nhiêu?", added) is None
