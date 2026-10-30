import json
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import api_eval  # noqa: E402


class _Resp:
    def __init__(self, text, cost):
        self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(content=text))]
        self.usage = types.SimpleNamespace(model_dump=lambda: {"prompt_tokens": 100, "completion_tokens": 20, "cost": cost})


class _Client:
    """Fake OpenAI client: records the request, fails once with 429 when asked."""

    def __init__(self, fail_first=False):
        self.calls, self.fail_first = [], fail_first
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.fail_first and len(self.calls) == 1:
            e = RuntimeError("rate limited")
            e.status_code = 429
            raise e
        return _Resp("```python\nANSWER = 1\n```", 0.0015)


def _llm(tmp_path, max_usd=1.0, fail_first=False, monkeypatch=None):
    budget = api_eval.Budget(max_usd, str(tmp_path / "cost.jsonl"))
    llm = api_eval.ApiLLM("https://openrouter.ai/api/v1", "k", "qwen/qwen3.8-27b", budget)
    llm.client = _Client(fail_first)
    return llm, budget


def test_openrouter_call_turns_thinking_off_and_logs_cost(tmp_path):
    llm, budget = _llm(tmp_path)
    assert llm.chat([{"role": "user", "content": "hi"}]).startswith("```python")
    kw = llm.client.calls[0]
    assert kw["extra_body"]["reasoning"] == {"enabled": False} and kw["extra_body"]["usage"] == {"include": True}
    assert kw["max_tokens"] <= 1500 and "chat_template_kwargs" not in (kw["extra_body"] or {})
    rec = json.loads(open(tmp_path / "cost.jsonl", encoding="utf-8").read().splitlines()[0])
    assert rec["cost"] == 0.0015 and rec["prompt_tokens"] == 100 and budget.spent == 0.0015


def test_cost_cap_stops_further_calls(tmp_path):
    llm, budget = _llm(tmp_path, max_usd=0.002)
    llm.chat([{"role": "user", "content": "1"}])
    llm.chat([{"role": "user", "content": "2"}])  # reaches the cap
    assert budget.stopped
    with pytest.raises(RuntimeError):
        llm.chat([{"role": "user", "content": "3"}])
    assert len(llm.client.calls) == 2


def test_429_is_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(api_eval.time, "sleep", lambda s: None)
    llm, _ = _llm(tmp_path, fail_first=True)
    assert llm.chat([{"role": "user", "content": "hi"}])
    assert len(llm.client.calls) == 2
