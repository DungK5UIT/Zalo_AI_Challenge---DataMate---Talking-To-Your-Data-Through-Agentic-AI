"""Chat-style questions spelled out (datamate/normalize.py, N1) and the prompt line behind --normalize."""
import pytest

from datamate import normalize as N
from datamate import prompt

V = N.vocabulary("Doanh thu tháng này của cửa hàng. Tổng tiền nhập, số đơn được huỷ.")


@pytest.mark.parametrize("q, text", [
    ("dthu thangs 3 cuwar hangf bnhiu", "doanh thu tháng 3 cửa hàng bao nhiêu"),
    ("hqua ban dc bao nhiu don z", "hôm qua ban được bao nhiêu don vậy"),
    ("toongr tieenf nhaapj laf bn", "tổng tiền nhập là bao nhiêu"),
    ("dduwowcj bao nhieu", "được bao nhiêu"),
    ("so vs th trc", "so với th trước"),
])
def test_rewrites(q, text):
    assert N.normalize(q, V)["text"] == text


def test_names_and_money_stay():
    r = N.normalize("Bia Tiger max bán 50k mấy lon", V)
    assert r["text"] == "Bia Tiger max bán 50k mấy lon" and not r["changes"]  # 'max' is no telex for 'mã'
    assert N.normalize("Topping Kem cheese 2 tr", V)["changes"] == []
    assert N.normalize("Siro cuwar", V, protect=["cuwar"])["changes"] == []


def test_ambiguous_words_are_marked_not_rewritten():
    r = N.normalize("th nay ban dc k", V)
    assert r["text"] == "th nay ban được k"
    assert [w for w, _ in r["ambiguous"]] == ["th", "k"]


def test_no_nearest_word_guess():
    # unknown accented words are kept as written (a one-letter guess turned chiếm into chiết, muối into cuối)
    assert N.normalize("cà phê muối chiếm mấy %", V)["changes"] == []


def test_prompt_unchanged_without_the_flag():
    base = prompt.user_prompt("README", "profile", "dthu bn", "2026-01-01")
    assert prompt.user_prompt("README", "profile", "dthu bn", "2026-01-01", normalized=None) == base
    assert "Question: dthu bn\n\n" in base
    on = prompt.user_prompt("README", "profile", "dthu bn", "2026-01-01", normalized=N.normalize("dthu bn", V))
    assert "Question: dthu bn\nQuestion with chat words spelled out: doanh thu bao nhiêu\n\n" in on
