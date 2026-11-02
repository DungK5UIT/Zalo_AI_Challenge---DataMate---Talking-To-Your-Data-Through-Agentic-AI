import io
import json
from contextlib import redirect_stdout

import pandas as pd

from datamate import agent, harness

RULEBOOK = """## 4. Công nợ
| Luật | Nội dung |
|---|---|
| Nợ | Nợ của khách = tổng order_total trừ đã trả |
## 7. Không trả lời được
Không có cột giới tính khách."""


def test_parse_call_reads_python_tool_and_bare_calls():
    assert harness.parse_call("<think>x</think>\n```python\nprint(1)\n```")[0:2] == ("chay", ["print(1)\n"])
    assert harness.parse_call('```tool\nxem("L", "product_name", n=5)\n```') == ("xem", ["L", "product_name"], {"n": 5})
    assert harness.parse_call('nop({"type": "number", "answer": 3})') == ("nop", [{"type": "number", "answer": 3}], {})
    name, err, _ = harness.parse_call("I think the answer is 3.")
    assert name is None and "no tool call" in err
    name, err, _ = harness.parse_call("```tool\nrm(\"x\")\n```")
    assert name is None and "unknown tool" in err
    name, err, _ = harness.parse_call("```tool\nnop(L.sum())\n```")
    assert name is None and "could not read" in err


def test_doc_luat_finds_rulebook_and_readme_lines():
    out = harness.doc_luat("nợ", RULEBOOK, "README: sổ nợ ghi theo khách")
    assert "[§4] | Nợ | Nợ của khách" in out and "[README] README: sổ nợ" in out and "§7" not in out
    assert "no rulebook" in harness.doc_luat("xyz", RULEBOOK, "")


def _fake_run(ns_factory):
    """An executor that really runs the code (stdout captured) over a tiny namespace: cells must persist."""
    def run(code, *a, **k):
        ns, buf = ns_factory(), io.StringIO()
        try:
            with redirect_stdout(buf):
                exec(code, ns)
        except Exception as e:  # noqa: BLE001
            return None, buf.getvalue(), f"{type(e).__name__}: {e}"
        return ns.get("ANSWER"), buf.getvalue(), ""
    return run


class ScriptedLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        self.calls.append(list(messages))
        return self.replies.pop(0) if self.replies else "I give up."


def _harness(monkeypatch, replies, seed=0, **kw):
    monkeypatch.setattr(harness.executor, "run", _fake_run(lambda: {
        "L": pd.DataFrame({"product_name": ["cà phê", "cà phê", "trà"], "amount": [10, 20, 5], "counts": [True] * 3})}))
    msgs = [{"role": "system", "content": "SYS"},
            {"role": "user", "content": "Q\n\nWrite the Python code that sets ANSWER."}]
    biz = {"pickle": "", "readme": "readme", "semantic": "s.pkl"}
    return harness.Harness(ScriptedLLM(replies), msgs, biz, "", "2026-01-01", "doanh thu cà phê", RULEBOOK,
                           seed=seed, **kw)


def test_cells_persist_and_an_ok_nop_ends_the_run(monkeypatch):
    h = _harness(monkeypatch, [
        '```tool\nxem("L", "product_name")\n```',
        "```python\ncf = L[L.product_name == 'cà phê']\nprint(len(cf))\n```",
        "```python\ntotal = int(cf.amount.sum())\nprint(total)\n```",
        '```tool\nnop({"type": "number", "answer": 30})\n```'])
    rec, logs = h.run()
    assert rec == {"type": "number", "answer": 30} and logs[0]["n_turns"] == 4 and logs[0]["error"] == ""
    t = logs[0]["turns"]
    assert t[0]["tool"] == "xem" and "distinct: 2" in t[0]["result"] and "cà phê" in t[0]["result"]
    assert t[1]["tool"] == "chay" and t[1]["result"].strip() == "2"
    assert t[2]["result"].strip() == "30"  # `cf` from the earlier cell is still defined
    assert t[3]["nop"] == "ok" and logs[0]["code"].count("cf") >= 2
    assert "Write the Python code" not in h.msgs[-1]["content"] and "nop(" in h.msgs[-1]["content"]
    # the model saw each tool result as a user turn
    assert "## Kết quả xem" in h.llm.calls[1][-1]["content"] and "5 turns left" in h.llm.calls[1][-1]["content"]


def test_nop_inside_a_python_block_and_implicit_nop_at_the_end(monkeypatch):
    h = _harness(monkeypatch, ['```python\nnop({"type": "number", "answer": 30})\n```'])
    rec, logs = h.run()
    assert rec == {"type": "number", "answer": 30} and logs[0]["turns"][0]["tool"] == "nop"
    h = _harness(monkeypatch, ["```python\nANSWER = {'type': 'number', 'answer': 30}\n```",
                               "```python\nprint(1)\n```", "prose"], max_turns=3)
    rec, logs = h.run()
    assert rec == {"type": "number", "answer": 30} and logs[0]["turns"][-1]["implicit"] is True
    assert logs[0]["turns"][-1]["nop"] == "ok" and logs[0]["n_turns"] == 4 and logs[0]["error"] == ""
    h = _harness(monkeypatch, ["```python\nANSWER = {'type': 'number', 'answer': 0}\n```"], max_turns=1)
    rec, logs = h.run()
    assert rec is None and logs[0]["turns"][-1]["nop"] == "warned"  # a gated implicit answer is not confirmed
    h = _harness(monkeypatch, ["```python\nANSWER = {'type': 'number', 'answer': 30}\n```"], max_turns=1,
                 implicit_nop=False)
    assert h.run()[0] is None


def test_failed_cell_is_not_kept_and_no_nop_means_no_answer(monkeypatch):
    h = _harness(monkeypatch, [
        "```python\nbad = L.nope\n```",
        "```python\nprint('bad' in dir())\n```",
        "prose without a call",
        '```tool\nnop("3")\n```'], max_turns=4)
    rec, logs = h.run()
    assert rec is None and logs[0]["answer"] is None and logs[0]["error"] == "no accepted nop"
    t = logs[0]["turns"]
    assert "Error" in t[0]["result"] and t[1]["result"].strip() == "False"
    assert t[2]["tool"] is None and t[3]["nop"] == "invalid" and "LỖI" in t[3]["result"]


def test_warned_nop_needs_a_confirmation(monkeypatch):
    h = _harness(monkeypatch, ['```tool\nnop({"type": "number", "answer": 0})\n```',
                               '```tool\nnop({"type": "number", "answer": 0})\n```'])
    rec, logs = h.run()
    assert rec == {"type": "number", "answer": 0}
    assert [t["nop"] for t in logs[0]["turns"]] == ["warned", "confirmed"] and "CẢNH BÁO" in logs[0]["turns"][0]["result"]
    h = _harness(monkeypatch, ['```tool\nnop({"type": "number", "answer": 0})\n```'], max_turns=1)
    assert h.run()[0] is None  # warned but never confirmed


def test_budget_stops_the_loop(monkeypatch):
    h = _harness(monkeypatch, ["```python\nprint('x' * 500)\n```"] * 3, budget_chars=400)
    rec, logs = h.run()
    assert rec is None and logs[0]["n_turns"] == 1 and logs[0]["turns"][0]["stopped"] == "budget"


# ---- H3: the harness as the hard branch of agent.answer ----

class BranchLLM:
    """Plain code replies per seed for the ordinary prompt; a scripted nop for harness turns."""

    def __init__(self, plain, harness_answer, plan_reply="no json"):
        self.plain, self.harness_answer, self.plan_reply, self.calls = plain, harness_answer, plan_reply, []

    def chat(self, messages, max_tokens=1500, temperature=0.0, seed=0):
        user = messages[-1]["content"]
        if "Do NOT write code" in user:
            self.calls.append(("plan", seed))
            return self.plan_reply
        if "Do NOT answer in one go" in user or "## Kết quả" in user:
            self.calls.append(("harness", seed))
            return f"```tool\nnop({json.dumps(self.harness_answer)})\n```"
        self.calls.append(("plain", seed))
        return f"```python\n{self.plain[seed]}\n```"


def test_hard_branch_harness_forms_the_second_group(monkeypatch):
    monkeypatch.setattr(agent.executor, "run", lambda code, *a, **k: (eval(code), "", ""))
    q = {"id": "q1", "business_id": "b", "question": "?", "as_of_date": "2026-01-01"}
    biz = {"pickle": "", "readme": "", "profile": "", "semantic": "x.pkl"}
    num = lambda v: repr({"type": "number", "answer": v})  # noqa: E731
    llm = BranchLLM({0: num(5), 1: num(7), 2: num(5)}, {"type": "number", "answer": 9})
    rec, log = agent.answer(llm, q, biz, "", "", samples=6, min_votes=3, plan_gate=True, hard_branch="harness")
    assert ("plan", 0) not in llm.calls and llm.calls[3:] == [("harness", 3), ("harness", 4), ("harness", 5)]
    assert log["plan"]["branch"] == "harness" and log["plan_vote"] == "b" and rec["answer"] == 9
    assert [a.get("harness") for a in log["attempts"]] == [None, None, None, True, True, True]
    assert log["attempts"][3]["turns"][0]["nop"] == "ok"
    # "both" without a parsable plan still runs the harness on the ordinary prompt
    llm = BranchLLM({0: num(5), 1: num(7), 2: num(5)}, {"type": "number", "answer": 9})
    rec, log = agent.answer(llm, q, biz, "", "", samples=6, min_votes=3, plan_gate=True, hard_branch="both")
    assert llm.calls[3] == ("plan", 0) and log["plan"]["parsed"] is False and log["plan"]["branch"] == "both"
    assert rec["answer"] == 9
