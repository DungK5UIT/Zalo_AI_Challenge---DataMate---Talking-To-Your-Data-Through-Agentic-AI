from datamate import agent


class FakeLLM:
    """Returns one canned reply per seed; the code text is the answer the fake executor will produce."""

    def __init__(self, by_seed):
        self.by_seed = by_seed

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        return f"```python\n{self.by_seed[seed]}\n```"


def _run(by_seed, monkeypatch, **kw):
    monkeypatch.setattr(agent.executor, "run", lambda code, *a, **k: (eval(code), "", ""))
    q = {"id": "q1", "business_id": "b", "question": "?", "as_of_date": "2026-01-01"}
    biz = {"pickle": "", "readme": "", "profile": ""}
    return agent.answer(FakeLLM(by_seed), q, biz, "", "", samples=len(by_seed), **kw)


def num(v):
    return repr({"type": "number", "answer": v})


def test_majority_answer_wins(monkeypatch):
    rec, log = _run({0: num(5), 1: num(7), 2: num(7)}, monkeypatch)
    assert rec == {"id": "q1", "type": "number", "answer": 7}
    assert log["votes"] == [2, 3]


def test_abstain_when_too_few_agree(monkeypatch):
    rec, _ = _run({0: num(5), 1: num(7), 2: num(9)}, monkeypatch, min_votes=2)
    assert rec == {"id": "q1", "type": "abstain"}


def test_zero_answers_do_not_vote(monkeypatch):
    rec, log = _run({0: num(0), 1: num(0), 2: num(4)}, monkeypatch)
    assert rec["answer"] == 4 and log["gated"] == ["zero answer", "zero answer"]


def test_vote_key_follows_scorer_equality():
    a = {"type": "string", "answer": "Cty Hoàng-Bình"}
    b = {"type": "string", "answer": "cty hoàng bình"}
    assert agent.vote_key(a) == agent.vote_key(b)
    t1 = {"type": "table", "answer": {"columns": ["A", "B"], "rows": [["x", 1], ["y", 2]]}}
    t2 = {"type": "table", "answer": {"columns": ["A", "B"], "rows": [["y", 2], ["x", 1]]}}
    assert agent.vote_key(t1) == agent.vote_key(t2)


def test_vote_key_table_ignores_column_names():
    """The reference column names are unknown, so the scorer compares by position: the same rows under different
    column names are one answer; permuted cells are another."""
    t1 = {"type": "table", "answer": {"columns": ["customer_name", "owed"], "rows": [["x", 1], ["y", 2]]}}
    t2 = {"type": "table", "answer": {"columns": ["khach_hang", "so_tien_no"], "rows": [["y", 2], ["x", 1]]}}
    t3 = {"type": "table", "answer": {"columns": ["owed", "customer_name"], "rows": [[1, "x"], [2, "y"]]}}
    assert agent.vote_key(t1) == agent.vote_key(t2)
    assert agent.vote_key(t1) != agent.vote_key(t3)  # the entity column must come first (rulebook): not the same answer


def test_extract_code_ignores_drafts_inside_thinking():
    reply = "<think>try ```python\nx = 1 + 1 + 1 + 1 + 1 + 1\n```</think>\nFinal:\n```python\nx = 2\n```"
    assert agent.extract_code(reply).strip() == "x = 2"


def test_unanswerable_verdicts_do_not_vote_with_answers(monkeypatch):
    una = repr({"type": "unanswerable", "reason": "no data"})
    rec, log = _run({0: una, 1: num(4), 2: num(5)}, monkeypatch, min_votes=2)
    assert rec == {"id": "q1", "type": "abstain"} and log["gated"] == ["unanswerable verdict"]


def test_min_votes_unanswerable_verdicts_with_no_answer_ahead_give_unanswerable(monkeypatch):
    una = repr({"type": "unanswerable", "reason": "no data"})
    rec, _ = _run({0: una, 1: una, 2: num(4)}, monkeypatch, min_votes=2)
    assert rec["type"] == "unanswerable"
    rec, _ = _run({0: una, 1: una, 2: num(4), 3: num(4), 4: num(4)}, monkeypatch, min_votes=2)
    assert rec == {"id": "q1", "type": "number", "answer": 4}


def test_month_or_day_written_as_text_becomes_a_date():
    assert agent.normalise({"type": "string", "answer": "7/2025"}) == {"type": "date", "answer": "2025-07"}
    assert agent.normalise({"type": "string", "answer": "tháng 07/2025"}) == {"type": "date", "answer": "2025-07"}
    assert agent.normalise({"type": "date", "answer": "15/08/2026"}) == {"type": "date", "answer": "2026-08-15"}
    assert agent.normalise({"type": "string", "answer": "Cty 7/2025 Bình"}) == {"type": "string",
                                                                                 "answer": "Cty 7/2025 Bình"}


def test_walk_in_and_zero_lists_are_gated_but_real_names_are_not():
    assert agent.suspicious(agent.normalise({"type": "string", "answer": "Khách lẻ"})) == "walk-in customer"
    assert agent.suspicious(agent.normalise({"type": "list", "answer": ["Anh Tú", "lẻ"]})) == "walk-in customer"
    assert agent.suspicious(agent.normalise({"type": "list", "answer": [0, 0]})) == "zero list"


def test_two_digit_year_and_th_prefix_months_become_dates():
    assert agent.normalise({"type": "string", "answer": "5/25"}) == {"type": "date", "answer": "2025-05"}
    assert agent.normalise({"type": "string", "answer": "th3/2026"}) == {"type": "date", "answer": "2026-03"}


def test_name_with_phone_votes_with_the_bare_name_and_english_months_are_dates():
    from datamate.agent import normalise, vote_key
    assert vote_key({"type": "string", "answer": "Hoàng Hương Đức 0912292896"}) == vote_key(
        {"type": "string", "answer": "Hoàng Hương Đức"})
    assert vote_key({"type": "string", "answer": "Triệu Linh An - 0327 988 481"}) == vote_key(
        {"type": "string", "answer": "Triệu Linh An"})
    assert normalise({"type": "string", "answer": "March 2025"}) == {"type": "date", "answer": "2025-03"}


def test_month_text_answer_becomes_the_named_month():
    q = "T1/2026 tới T3/2026, tháng nào quán bán đc nhiều tiền nhất?"
    assert agent.month_answer({"type": "string", "answer": "Tháng 3"}, q) == {"type": "date", "answer": "2026-03"}
    assert agent.month_answer({"type": "string", "answer": "tháng 5"}, q) == {"type": "string", "answer": "tháng 5"}
    assert agent.month_answer({"type": "string", "answer": "Tháng 3"}, "tháng nào bán nhiều nhất?")["type"] == "string"


def test_share_outside_0_100_is_gated_but_a_change_is_not():
    neg = {"type": "percent", "answer": -82.33}
    assert agent.suspicious(neg, "Thang nay don ban tren san dong gop may phan tram tong doanh thu?")
    assert not agent.suspicious(neg, "Doanh thu tháng 7 so với tháng 6 tăng hay giảm mấy %?")
    assert not agent.suspicious(neg)


def test_one_value_for_a_several_value_question_is_gated():
    q = "th5/2026 đơn bán trên sàn với đơn bán wa Zalo OA, tung ben dthu bnhiu"
    assert agent.suspicious({"type": "number", "answer": 187952000}, q) == "one value for several"
    assert not agent.suspicious({"type": "list", "answer": [1, 2]}, q)
    assert not agent.suspicious({"type": "number", "answer": 5}, "trung bình mỗi tháng bán bao nhiêu?")


def test_early_stop_only_when_the_vote_is_decided():
    a, b = {"type": "number", "answer": 1}, {"type": "number", "answer": 2}
    assert agent.decided([a, a, a], 3, 3)  # 3 more samples can at most tie, and a tie keeps the earlier answer
    assert not agent.decided([a, a], 4, 3)
    assert agent.decided([a, a, a, a], 2, 3)
    assert agent.decided([a, b], 0, 3)  # nothing left: abstain is certain
    assert agent.decided([a], 1, 3)  # 1 + 1 < 3: no answer can reach 3 votes
    assert not agent.decided([a, b, b], 2, 3)


def test_early_stop_gives_the_same_vote_as_all_samples():
    import itertools
    from collections import Counter

    def final(cands, k):
        if not cands:
            return None
        best, n = Counter(agent.vote_key(c) for c in cands).most_common(1)[0]
        return best if n >= k else None

    recs = [{"type": "number", "answer": i} for i in range(3)] + [None]  # None: a failed or gated sample
    for seq in itertools.product(recs, repeat=6):
        for k in (2, 3, 4):
            cands, stopped = [], None
            for i, r in enumerate(seq):
                if r is not None:
                    cands.append(r)
                if agent.decided(cands, 6 - i - 1, k):
                    stopped = list(cands)
                    break
            full = [r for r in seq if r is not None]
            assert final(stopped if stopped is not None else full, k) == final(full, k), (seq, k)


class SelectorLLM(FakeLLM):
    """Code replies per seed, and `choice` for the selector turn (or raises it when it is an exception)."""

    def __init__(self, by_seed, choice):
        super().__init__(by_seed)
        self.choice, self.selector_calls = choice, 0

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        if "CHOICE:" not in messages[-1]["content"]:
            return super().chat(messages, max_tokens, temperature, seed)
        self.selector_calls += 1
        if isinstance(self.choice, Exception):
            raise self.choice
        return self.choice


def _run_select(by_seed, choice, monkeypatch, **kw):
    monkeypatch.setattr(agent.executor, "run", lambda code, *a, **k: (eval(code), "", ""))
    q = {"id": "q1", "business_id": "b", "question": "?", "as_of_date": "2026-01-01"}
    llm = SelectorLLM(by_seed, choice)
    rec, log = agent.answer(llm, q, {"pickle": "", "readme": "", "profile": ""}, "", "", samples=len(by_seed),
                            min_votes=3, **kw)
    return rec, log, llm


SPLIT = {0: num(5), 1: num(5), 2: num(5), 3: num(5), 4: num(7), 5: num(7)}


def test_selector_redecides_a_split_vote_and_keeps_every_sample(monkeypatch):
    rec, log, llm = _run_select(SPLIT, "CHOICE: B", monkeypatch, early_stop=True, select_routes=("split vote",))
    assert rec == {"id": "q1", "type": "number", "answer": 7}
    assert len(log["attempts"]) == 6 and "stopped_after" not in log  # early stop would have ended at 4 samples
    assert log["select"]["routed"] == "split vote" and llm.selector_calls == 1


def test_selector_off_or_route_not_selected_keeps_the_vote(monkeypatch):
    rec, _, llm = _run_select(SPLIT, "CHOICE: B", monkeypatch)
    assert rec["answer"] == 5 and llm.selector_calls == 0
    abstains = {0: num(5), 1: num(5), 2: num(7), 3: num(7), 4: num(9), 5: num(9)}
    rec, log, llm = _run_select(abstains, "CHOICE: A", monkeypatch, select_routes=("split vote",))
    assert rec == {"id": "q1", "type": "abstain"} and llm.selector_calls == 0 and log["select"]["routed"] is None


def test_selector_error_or_invalid_reply_keeps_the_vote(monkeypatch):
    rec, log, _ = _run_select(SPLIT, RuntimeError("server down"), monkeypatch, select_routes=("split vote",))
    assert rec["answer"] == 5 and "server down" in log["select"]["error"]
    rec, log, _ = _run_select(SPLIT, "not sure", monkeypatch, select_routes=("split vote",))
    assert rec["answer"] == 5 and log["select"]["fallback"]


def test_lone_answer_below_min_votes_when_no_sample_disagrees(monkeypatch):
    failed = num(0)  # gated (zero answer): an attempt that is not a candidate
    one = {0: num(5), 1: num(5), 2: failed, 3: failed, 4: failed, 5: failed}
    rec, log, _ = _run_select(one, "", monkeypatch, early_stop=True, lone=True)
    assert rec == {"id": "q1", "type": "number", "answer": 5} and "stopped_after" not in log
    rec, _, _ = _run_select(one, "", monkeypatch)  # off: the vote abstains
    assert rec == {"id": "q1", "type": "abstain"}
    single = {0: num(5), 1: failed, 2: failed, 3: failed, 4: failed, 5: failed}  # 1 of 6 is below one in three
    rec, _, _ = _run_select(single, "", monkeypatch, lone=True)
    assert rec == {"id": "q1", "type": "abstain"}
    two = {0: num(5), 1: num(7), 2: failed, 3: failed, 4: failed, 5: failed}  # samples disagree: still abstain
    rec, _, _ = _run_select(two, "", monkeypatch, lone=True)
    assert rec == {"id": "q1", "type": "abstain"}
    twelve = {k: failed for k in range(12)} | {0: num(5), 1: num(5)}  # 2 of 12 is below one in three
    rec, _, _ = _run_select(twelve, "", monkeypatch, lone=True)
    assert rec == {"id": "q1", "type": "abstain"}


def test_extract_code_without_a_fence_when_it_sets_answer():
    bare = 'p = H.this_week(AS_OF)\nANSWER = {"type": "number", "answer": 3}'
    assert agent.extract_code(bare) == bare
    assert agent.extract_code("```python\n" + bare) == bare  # fence never closed
    assert agent.extract_code("The data does not record this.") == ""


def test_zero_unanimous_keeps_a_zero_every_valid_sample_agrees_on(monkeypatch):
    zeros = {0: num(0), 1: num(0), 2: num(0)}
    rec, log = _run(zeros, monkeypatch, min_votes=3)
    assert rec == {"id": "q1", "type": "abstain"}  # default: the gate abstains
    rec, log = _run(zeros, monkeypatch, min_votes=3, zero_unanimous=True)
    assert rec == {"id": "q1", "type": "number", "answer": 0} and log["zero_unanimous"] == 3
    # one sample that found something, or too few zeros, keeps the old behaviour
    rec, _ = _run({0: num(0), 1: num(0), 2: num(7)}, monkeypatch, min_votes=3, zero_unanimous=True)
    assert rec == {"id": "q1", "type": "abstain"}
    rec, _ = _run({0: num(0), 1: num(0), 2: "None"}, monkeypatch, min_votes=3, zero_unanimous=True)  # third sample failed
    assert rec == {"id": "q1", "type": "abstain"}
    # zeros of two shapes (0 and an empty list) do not agree
    rec, _ = _run({0: num(0), 1: repr({"type": "list", "answer": []}), 2: num(0)}, monkeypatch, min_votes=2, zero_unanimous=True)
    assert rec == {"id": "q1", "type": "abstain"}
