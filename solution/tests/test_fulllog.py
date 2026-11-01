import gzip
import os
import json
import types

from datamate import agent, fulllog


class _LLM:
    """Replies with code per seed; chat_meta reports finish_reason / usage like the real client."""
    model = "fake"

    def __init__(self, by_seed):
        self.by_seed = by_seed

    def chat(self, messages, max_tokens=None, temperature=0.0, seed=0):
        return self.chat_meta(messages, max_tokens, temperature, seed)[0]

    def chat_meta(self, messages, max_tokens=None, temperature=0.0, seed=0):
        return f"```python\n{self.by_seed[seed]}\n```", {"finish_reason": "stop", "usage": {"prompt_tokens": 10}}


def _run(by_seed, monkeypatch, trace, **kw):
    monkeypatch.setattr(agent.executor, "run", lambda code, *a, **k: (eval(code), "stdout " * 400, ""))
    q = {"id": "q1", "business_id": "b", "question": "?", "as_of_date": "2026-01-01"}
    biz = {"pickle": "", "readme": "", "profile": ""}
    return agent.answer(_LLM(by_seed), q, biz, "", "", samples=len(by_seed), trace=trace, **kw)


def num(v):
    return repr({"type": "number", "answer": v})


def test_trace_keeps_full_prompts_once_and_links_the_main_log(monkeypatch, tmp_path):
    trace = fulllog.Trace("q1")
    rec, log = _run({0: num(5), 1: num(5), 2: num(7)}, monkeypatch, trace, min_votes=2)
    assert rec["answer"] == 5
    assert len(trace.calls) == 3 and [c["seed"] for c in trace.calls] == [0, 1, 2]
    assert trace.calls[1]["finish_reason"] == "stop" and trace.calls[1]["usage"] == {"prompt_tokens": 10}
    assert trace.calls[0]["stage"] == "sample 0" and trace.calls[2]["temperature"] == 0.7
    assert len(trace.texts) == 2  # system + user turn, shared by the three samples
    # the main log keeps its format (stdout cut) and points at the full record
    assert len(log["attempts"][0]["stdout"]) == 1000 and len(trace.execs[0]["stdout"]) == 2800
    assert log["attempts"][2]["prompt_sha256"] == trace.calls[2]["prompt_sha256"]
    assert "prompt_sha256" in log["attempts"][0] and "messages" not in log["attempts"][0]
    path = fulllog.write(str(tmp_path), trace)
    full = fulllog.read(path)
    assert path.endswith("q1.json.gz") and os.path.basename(os.path.dirname(path)) == "full" and full["id"] == "q1"
    msgs = fulllog.messages_of(full, full["calls"][0])
    assert [m["role"] for m in msgs] == ["system", "user"] and full["execs"][2]["answer"] == {"type": "number", "answer": 7}
    assert json.load(gzip.open(path, "rt", encoding="utf-8"))["calls"][0]["reply"].startswith("```python")


def test_without_a_trace_nothing_changes(monkeypatch):
    rec, log = _run({0: num(5)}, monkeypatch, None)
    assert rec["answer"] == 5 and log["attempts"][0]["prompt_sha256"]


def test_tracing_wraps_a_plain_chat_llm():
    class Plain:
        model = "p"

        def chat(self, messages, max_tokens=None, temperature=0.0, seed=0):
            return "hi"

        def describe(self):
            return {"model": "p"}

    trace = fulllog.Trace("x")
    t = fulllog.Tracing(Plain(), trace)
    assert t.chat([{"role": "user", "content": "a"}], seed=3) == "hi"
    assert trace.calls[0]["seed"] == 3 and "finish_reason" not in trace.calls[0]
    assert t.describe() == {"model": "p"} and t.model == "p"


def test_response_meta_from_a_completion():
    r = types.SimpleNamespace(choices=[types.SimpleNamespace(finish_reason="length")], model="m",
                              usage=types.SimpleNamespace(model_dump=lambda: {"completion_tokens": 3}))
    assert agent.response_meta(r, 1500) == {"max_tokens_sent": 1500, "finish_reason": "length",
                                            "usage": {"completion_tokens": 3}, "model": "m"}
