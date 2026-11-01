from datamate import agent, planner

GOOD = """<think>look at it</think>
Câu hỏi rõ nghĩa: Tổng doanh thu (L.amount) của các dòng bán ra trong tháng 3/2026.
```json
{"answerable": true, "period": "H.month(2026, 3)", "filters": [], "metric": "revenue", "agg": "sum",
 "group_by": null, "unit": "đồng", "answer_type": "number", "order": null, "top_k": null, "ambiguities": []}
```"""


def test_parse_good_reply_and_bad_ones():
    rewritten, frame = planner.parse(GOOD)
    assert rewritten.startswith("Tổng doanh thu")
    assert frame["period"] == "H.month(2026, 3)" and frame["answer_type"] == "number" and "why" not in frame
    assert planner.parse("Câu hỏi rõ nghĩa: x\n```json\n{\"answer_type\": \n```") is None  # broken JSON
    assert planner.parse("```json\n{\"period\": \"H.month(2026, 3)\"}\n```") is None  # no answer_type
    assert planner.parse("no frame at all") is None
    # bare JSON without a fence still parses; "why" is kept when given
    rw, fr = planner.parse('{"answerable": false, "why": "no cost", "answer_type": "unanswerable"}')
    assert rw == "" and fr["why"] == "no cost" and fr["answerable"] is False


def test_planner_prompt_and_augment_keep_the_prefix():
    msgs = [{"role": "system", "content": "SYS"},
            {"role": "user", "content": "README\n\nQ\n\nWrite the Python code that sets ANSWER."}]
    pm = planner.planner_messages(msgs)
    assert pm[0] == msgs[0] and pm[1]["content"].startswith("README\n\nQ") and "Do NOT write code" in pm[1]["content"]
    assert "Write the Python code" not in pm[1]["content"]
    am = planner.augment(msgs, "Rõ nghĩa", {"answer_type": "number"})
    body = am[1]["content"]
    assert body.index("Diễn giải câu hỏi") < body.index("Write the Python code that sets ANSWER.")
    assert "Câu hỏi rõ nghĩa: Rõ nghĩa" in body and '"answer_type": "number"' in body
    assert msgs[1]["content"].count("Diễn giải") == 0  # the original is untouched


class FakeLLM:
    """Code replies per seed for the ordinary prompt (`plain`) and the planner prompt (`planned`); the planner
    call itself gets `plan_reply`."""

    def __init__(self, plain, planned=None, plan_reply=GOOD):
        self.plain, self.planned, self.plan_reply = plain, planned or {}, plan_reply
        self.calls = []

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        user = messages[-1]["content"]
        if "Do NOT write code" in user:
            self.calls.append(("plan", seed))
            return self.plan_reply
        planned = "Diễn giải câu hỏi" in user
        self.calls.append(("planned" if planned else "plain", seed))
        return f"```python\n{(self.planned if planned else self.plain)[seed]}\n```"


def num(v):
    return repr({"type": "number", "answer": v})


def _run(llm, monkeypatch, question="?", prior=None, **kw):
    monkeypatch.setattr(agent.executor, "run", lambda code, *a, **k: (eval(code), "", ""))
    q = {"id": "q1", "business_id": "b", "question": question, "as_of_date": "2026-01-01"}
    biz = {"pickle": "", "readme": "", "profile": "", "semantic": "x.pkl"}
    kw.setdefault("samples", 6)
    kw.setdefault("min_votes", 3)
    return agent.answer(llm, q, biz, "", "", plan_gate=True, prior=prior, **kw)


def test_easy_question_never_calls_the_planner(monkeypatch):
    llm = FakeLLM({k: num(5) for k in range(6)})
    rec, log = _run(llm, monkeypatch)
    assert rec["answer"] == 5 and log["plan"] == {"reasons": []} and ("plan", 0) not in llm.calls
    assert all(c[0] == "plain" for c in llm.calls) and "plan_vote" not in log


def test_split_first_half_then_unanimous_planner_half_wins(monkeypatch):
    llm = FakeLLM({0: num(5), 1: num(7), 2: num(5)}, {3: num(9), 4: num(9), 5: num(9)})
    rec, log = _run(llm, monkeypatch)
    assert llm.calls[3] == ("plan", 0) and llm.calls[4:] == [("planned", 3), ("planned", 4), ("planned", 5)]
    assert log["plan"]["reasons"] == ["disagree"] and log["plan"]["parsed"] and log["plan"]["frame"]["agg"] == "sum"
    assert rec["answer"] == 9 and log["plan_vote"] == "b"
    assert [a.get("planner") for a in log["attempts"]] == [None, None, None, True, True, True]


def test_two_unanimous_groups_that_differ_abstain(monkeypatch):
    llm = FakeLLM({0: num(5), 1: num(5), 2: num(0)}, {3: num(9), 4: num(9), 5: num(9)})  # 0 is gated
    rec, log = _run(llm, monkeypatch, lone=True)
    assert log["plan"]["reasons"] == ["disagree", "gated"] and log["plan_vote"] == "b" and rec["answer"] == 9
    llm = FakeLLM({0: num(5), 1: num(5), 2: num(5)}, {3: num(9), 4: num(9), 5: num(9)})
    rec, log = _run(llm, monkeypatch, question="th nay ban dc bao nhiu", select_routes=("split vote",))
    assert log["plan"]["reasons"] == ["ambiguous"] and log["plan_vote"] == "conflict"
    assert rec == {"id": "q1", "type": "abstain"} and "select" not in log
    rec, log = _run(llm, monkeypatch, question="th nay ban dc bao nhiu", plan_vote="pool")
    assert "plan_vote" not in log and rec["answer"] == 5 and log["votes"] == [3, 6]  # pooled: earliest wins the tie


def test_both_groups_split_fall_back_to_the_pooled_vote(monkeypatch):
    llm = FakeLLM({0: num(5), 1: num(7), 2: num(5)}, {3: num(5), 4: num(9), 5: num(7)})
    rec, log = _run(llm, monkeypatch)
    assert log["plan_vote"] == "split" and rec["answer"] == 5 and log["votes"] == [3, 6]


def test_bad_planner_json_takes_the_ordinary_path(monkeypatch):
    llm = FakeLLM({0: num(5), 1: num(7), 2: num(5), 3: num(5), 4: num(7), 5: num(7)}, plan_reply="no json here")
    rec, log = _run(llm, monkeypatch, select_routes=())
    assert log["plan"]["parsed"] is False and "plan_vote" not in log
    assert llm.calls[4:] == [("plain", 3), ("plain", 4), ("plain", 5)] and rec["answer"] == 5


def test_prior_attempts_replace_the_first_half(monkeypatch):
    prior = [{"seed": 0, "code": "x", "error": "KeyError", "answer": None},
             {"seed": 0, "code": "y", "error": "", "answer": {"type": "number", "answer": 5}},  # repaired
             {"seed": 1, "code": "x", "error": "", "answer": {"type": "number", "answer": 7}},
             {"seed": 2, "code": "x", "error": "", "answer": {"type": "number", "answer": 5}}]
    llm = FakeLLM({}, {3: num(5), 4: num(5), 5: num(5)})
    rec, log = _run(llm, monkeypatch, prior=prior)
    assert llm.calls == [("plan", 0), ("planned", 3), ("planned", 4), ("planned", 5)]
    assert [a.get("reused") for a in log["attempts"][:4]] == [True] * 4 and len(log["attempts"]) == 7
    assert log["plan"]["reasons"] == ["disagree"] and log["plan_vote"] == "b" and rec["answer"] == 5


def test_branch_samples_decide_alone(monkeypatch):
    """H5: a gated question is re-sampled 4 times on the planner branch and those samples alone vote."""
    llm = FakeLLM({0: num(5), 1: num(7), 2: num(5)}, {3: num(9), 4: num(9), 5: num(9), 6: num(1)})
    rec, log = _run(llm, monkeypatch, branch_samples=4)
    assert llm.calls[3] == ("plan", 0) and llm.calls[4:] == [("planned", k) for k in (3, 4, 5, 6)]
    assert rec["answer"] == 9 and log["votes"] == [3, 4] and log["branch_only"] == 4 and "plan_vote" not in log
    assert len(log["attempts"]) == 7 and log["candidates"] == [{"type": "number", "answer": v} for v in (9, 9, 9, 1)]
    # an easy question keeps its ordinary samples and never reaches the branch
    llm = FakeLLM({k: num(5) for k in range(6)})
    rec, log = _run(llm, monkeypatch, branch_samples=4)
    assert rec["answer"] == 5 and log["votes"] == [3, 6] and len(log["attempts"]) == 3 and "branch_only" not in log


def test_branch_samples_with_an_unparsed_plan_still_resample(monkeypatch):
    llm = FakeLLM({0: num(5), 1: num(7), 2: num(5), 3: num(9), 4: num(9), 5: num(9), 6: num(9)}, plan_reply="no json")
    rec, log = _run(llm, monkeypatch, branch_samples=4)
    assert log["plan"]["parsed"] is False and log["branch_only"] == 4 and log["votes"] == [4, 4]
    assert rec["answer"] == 9 and [a.get("planner") for a in log["attempts"]] == [None] * 7
