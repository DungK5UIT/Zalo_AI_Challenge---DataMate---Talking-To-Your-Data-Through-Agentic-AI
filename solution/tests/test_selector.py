from datamate import selector


def _att(ans, error="", code="ANSWER = x"):
    return {"code": code, "stdout": "", "error": error, "answer": ans}


N1 = {"type": "number", "answer": 100}
N2 = {"type": "number", "answer": 200}


def test_groups_count_valid_answers_most_frequent_first():
    atts = [_att(N2), _att(N1), _att(N1), _att(None, error="boom"), _att({"type": "number", "answer": 0})]
    g = selector.groups(atts, "doanh thu thang 3")
    assert [(x[0]["answer"], x[1]) for x in g] == [(100, 2), (200, 1)]  # error and zero answer are not candidates


def test_groups_tie_keeps_first_seen_order():
    g = selector.groups([_att(N2), _att(N1)], "doanh thu")
    assert [x[0]["answer"] for x in g] == [200, 100]


def test_route():
    assert selector.route([], 3) is None
    assert selector.route([(N1, 6, "", "")], 3) is None
    assert selector.route([(N1, 5, "", ""), (N2, 1, "", "")], 3) is None  # decisive
    assert selector.route([(N1, 4, "", ""), (N2, 2, "", "")], 3) == "split vote"
    assert selector.route([(N1, 2, "", ""), (N2, 2, "", "")], 3) == "vote abstains"
    assert selector.route([(N1, 1, "", "")], 3) == "vote abstains"


def test_parse_choice_only_from_the_last_line():
    assert selector.parse("A looks right.\nCHOICE: B", 2) == 1
    assert selector.parse("**CHOICE: A**", 2) == 0
    assert selector.parse("CHOICE: abstain", 2) == "ABSTAIN"
    assert selector.parse("CHOICE: C", 2) is None  # no such candidate
    assert selector.parse("CHOICE: B\nmore text", 2) is None
    assert selector.parse("", 2) is None
    assert selector.parse("<think>CHOICE: A</think>\nCHOICE: [B]", 2) == 1


class _LLM:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def chat(self, messages, **kw):
        self.calls.append((messages, kw))
        return self.reply


def test_select_not_routed_keeps_vote_without_llm():
    llm = _LLM("CHOICE: B")
    rec, log = selector.select(llm, [], [_att(N1)] * 6, "doanh thu", 6, 3)
    assert rec == N1 and not llm.calls and log["routed"] is None


def test_select_picks_an_existing_candidate_or_abstains():
    atts = [_att(N1)] * 3 + [_att(N2)] * 3
    rec, log = selector.select(_LLM("B is right\nCHOICE: B"), [], atts, "doanh thu", 6, 3)
    assert rec == N2 and log["routed"] == "split vote"
    rec, _ = selector.select(_LLM("CHOICE: ABSTAIN"), [], atts, "doanh thu", 6, 3)
    assert rec is None


def test_select_invalid_reply_falls_back_to_vote_and_decodes_greedily():
    atts = [_att(N1)] * 4 + [_att(N2)] * 2
    llm = _LLM("I think the first one")
    rec, log = selector.select(llm, [], atts, "doanh thu", 6, 3)
    assert rec == N1 and log["fallback"]
    assert llm.calls[0][1]["temperature"] == 0.0


def test_prompt_states_the_rules_the_selector_broke_before():
    t = selector.prompt([(N1, 3, "x = 1", ""), (N2, 3, "x = 2", "")], 6)
    assert "(3 of 6 attempts)" in t and "x = 1" in t and "x = 2" in t
    assert "hints" in t and "authoritative" in t and "never a misparse" in t  # the period comes from the time hints
    assert "never from a product's name" in t  # data facts come from program output or the profile
    assert t.rstrip().endswith("CHOICE: <letter or ABSTAIN>")
