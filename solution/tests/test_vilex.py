"""--vilex (datamate/vilex.py): off, the prompt is byte-identical to before; on, chat / dialect / typo words are spelled
out, the hints of both forms are merged without losing any, and the agent logs what changed."""
import json
import os

import pytest

from datamate import agent, hints, prompt, vilex

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIN_Q = os.path.join(HERE, "..", "..", "train", "train", "questions.jsonl")


@pytest.fixture(scope="module")
def lex():
    """The vocabulary file alone (no split texts), so the test does not need competition data."""
    with open(vilex.VOCAB_PATH, encoding="utf-8") as f:
        return vilex.Lexicon([], json.load(f)["entries"])


@pytest.mark.skipif(not os.path.exists(TRAIN_Q), reason="train questions not available")
def test_flag_off_prompt_is_byte_identical_on_50_train_questions():
    """tests/data/prompt_sha_50.json was written by scripts/prompt_fingerprint.py with the code before --vilex."""
    import scripts.prompt_fingerprint as fp
    with open(os.path.join(HERE, "data", "prompt_sha_50.json"), encoding="utf-8") as f:
        want = json.load(f)
    got = {q["id"]: fp.fingerprint(q) for q in fp.sample(TRAIN_Q)}
    assert got == want
    got_none = {q["id"]: fp.fingerprint(q, vilex=None) for q in fp.sample(TRAIN_Q)}
    assert got_none == want


SAMPLES = [  # written for this test (not competition questions) -> the rewrite the lexicon must give
    ("dthu hnay bnhiu", "doanh thu hôm nay bao nhiêu"),
    ("thang nay ban duoc bao nhieu tien", "tháng này bán được bao nhiêu tiền"),
    ("sp nao ban chay nhat tuan trc", "sản phẩm nào bán chạy nhất tuần trước"),
    ("bựa ni quán thu được bao nhiêu", "hôm nay quán thu được bao nhiêu"),
    ("tháng ni bán được mấy đơn", "tháng này bán được mấy đơn"),
    ("doanh thu tháng nayf là bao nhiêu", "doanh thu tháng này là bao nhiêu"),
    ("hôm qua có bao nhiu ddown", "hôm qua có bao nhiêu đơn"),
    ("bữa nay khách nợ bao nhiêu", "hôm nay khách nợ bao nhiêu"),
    ("món nào mắc nhất", "món nào đắt nhất"),
    ("tiền vốn tháng trc là bao nhiêu", "tiền vốn tháng trước là bao nhiêu"),
    ("lai gop thang 5/2025 la bao nhieu", "lãi gộp tháng 5/2025 là bao nhiêu"),
    ("hnay có bn khách", "hôm nay có bao nhiêu khách"),
    ("tháng 3 bán được mấy thùng bia", "tháng 3 bán được mấy thùng bia"),
    ("cái chi bán chạy nhất tháng ni", "cái gì bán chạy nhất tháng này"),
    ("dthu tuần này so vs tuần trc tăng hay giảm", "doanh thu tuần này so với tuần trước tăng hay giảm"),
    ("mấy đơn bị huỷ trong tháng này", "mấy đơn bị huỷ trong tháng này"),
    ("khach no bao nhieu tien", "khách nợ bao nhiêu tiền"),
    ("tồn kho còn bao nhiêu hộp sữa", "tồn kho còn bao nhiêu hộp sữa"),
    ("hum qua bán đc nhìu ko", "hôm qua bán được nhiều không"),
    ("chi phí nhập hàng tháng này hết bao nhiêu", "chi phí nhập hàng tháng này hết bao nhiêu"),
]


@pytest.mark.parametrize("q,want", SAMPLES)
def test_rewrite_on_20_samples(lex, q, want):
    r = lex.rewrite(q)
    assert r["text"] == want
    assert (r["text"] == q) == (not r["changes"])


def test_an_accented_word_is_never_changed_outside_the_tables(lex):
    for q in ("tồn kho còn bao nhiêu hộp sữa", "chi phí nhập hàng tháng này hết bao nhiêu"):
        assert lex.rewrite(q)["text"] == q


def test_hint_union_keeps_every_original_hint_and_adds_the_new_ones():
    q, r = "dthu hnay bnhiu", "doanh thu hôm nay bao nhiêu"
    text, added, dropped = hints.hint_union(q, r)
    for block in hints.hint_text(q).split("\n\n"):
        for line in block.split("\n"):
            assert line in text
    assert hints.hint_union(q, q) == (hints.hint_text(q), [], [])
    # a typo hid the period from the original: the rewrite brings it
    _, added2, _ = hints.hint_union("doanh thu tháng nayf", "doanh thu tháng này")
    assert added2 == [("time", ("thang nay", "H.this_month(AS_OF)"))]
    # a time phrase whose H call the original already has is not repeated ("bựa ni" and "hôm nay" are both today)
    text3, added3, dropped3 = hints.hint_union("dthu bựa ni", "doanh thu hôm nay")
    assert added3 == [] and dropped3 == [] and text3.count("H.today(AS_OF)") == 1


def test_hint_union_lists_hints_only_the_original_triggers():
    q = "ban hang thang nay"  # any question: the hints of the original are a superset when the rewrite adds nothing
    text, added, dropped = hints.hint_union(q, "xyz")
    assert text == hints.hint_text(q) and added == []
    assert len(dropped) == sum(len(v) for v in hints._hint_parts(q).values())


def _prompt(q, vx=None):
    return prompt.user_prompt("README", "PROFILE", q, "2026-06-30", "SEM", "NAMES", vilex=vx)


def test_prompt_lines_on(lex):
    q = "dthu hnay bnhiu"
    vx = agent.vilex_view(lex, q)
    p = _prompt(q, vx)
    assert f"Question: {q}\nQuestion with chat / dialect / typo words spelled out: doanh thu hôm nay bao nhiêu\n\n" in p
    assert "Words with two readings" not in p
    assert vx["hints"] in p


def test_prompt_shows_ambiguous_words_once():
    vx = {"text": "q", "ambiguous": [("thu", ["thu", "thứ"]), ("thu", ["thu", "thứ"]), ("dt", ["doanh thu", "điện thoại"])],
          "hints": ""}
    p = _prompt("q", vx)
    assert "Question: q\nWords with two readings (decide from context): 'thu' = thu / thứ; 'dt' = doanh thu / điện thoại\n\n" in p


def test_unchanged_question_on_gives_the_old_prompt(lex):
    q = "tồn kho còn bao nhiêu hộp sữa"
    vx = agent.vilex_view(lex, q)
    assert not vx["changes"] and not vx["ambiguous"]
    assert _prompt(q, vx) == _prompt(q)


def test_messages_off_unchanged():
    q = {"id": "x", "business_id": "b", "question": "dthu hnay bnhiu", "as_of_date": "2026-06-30"}
    biz = {"readme": "R", "profile": "P", "sem_profile": "S"}
    assert agent.messages(q, biz, "RULES") == agent.messages(q, biz, "RULES", vx=None)


def test_load_reads_the_split_texts(tmp_path):
    (tmp_path / "data" / "biz_1").mkdir(parents=True)
    (tmp_path / "rulebook.md").write_text("# Luật\nlãi gộp = doanh thu - giá vốn", encoding="utf-8")
    (tmp_path / "data" / "biz_1" / "README.md").write_text("Quán phở Hạnh", encoding="utf-8")
    assert len(vilex.split_texts(str(tmp_path))) == 2
    lex = vilex.load(str(tmp_path))
    assert lex.words["phở"] >= 1 and lex.rewrite("pho bo")["text"]
