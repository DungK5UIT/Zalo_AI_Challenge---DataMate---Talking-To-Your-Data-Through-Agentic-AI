"""Full per-question trace (--full-log): every LLM call with its complete prompt and reply, every program run with
its complete stdout / error -> <out>/logs/full/<id>.json.gz. The main log logs/q_*.json keeps its format and gets a
prompt_sha256 per attempt that points into this file.

A prompt is stored once per question: message contents are kept in `texts` (sha256 -> text) and each call lists
its messages as (role, sha256). Six samples of one question share the system and user turns, so the file holds
the prompt once and only the replies and repair turns per sample.
"""
import gzip
import hashlib
import json
import os


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_sha256(messages):
    """One hash for a whole message list (what the model was sent)."""
    return sha256_text(json.dumps(messages, ensure_ascii=False, sort_keys=True))


class Trace:
    """What one question did: LLM calls, program runs. `stage` labels the calls and runs that follow it."""

    def __init__(self, qid):
        self.id, self.stage = qid, "generate"
        self.texts, self.calls, self.execs = {}, [], []

    def _ref(self, text):
        h = sha256_text(text)
        self.texts.setdefault(h, text)
        return h

    def call(self, messages, reply, params, meta):
        rec = {"stage": self.stage, "prompt_sha256": prompt_sha256(messages),
               "messages": [{"role": m["role"], "sha256": self._ref(m["content"])} for m in messages],
               "reply": reply, **params, **(meta or {})}
        self.calls.append(rec)
        return rec

    def exec(self, kind, seed, code, stdout, error, answer=None):
        self.execs.append({"stage": self.stage, "kind": kind, "seed": seed, "code": code, "stdout": stdout,
                           "error": error, "answer": answer})

    def dump(self):
        return {"id": self.id, "calls": self.calls, "execs": self.execs, "texts": self.texts}


class Tracing:
    """An LLM whose every chat() is recorded into a Trace. The inner LLM's chat_meta() (reply, metadata) is used
    when it has one, so finish_reason / usage are kept; a plain chat() is recorded without them."""

    def __init__(self, llm, trace):
        self.llm, self.trace = llm, trace
        self.model = getattr(llm, "model", None)

    def chat(self, messages, max_tokens=None, temperature=0.0, seed=0):
        if hasattr(self.llm, "chat_meta"):
            reply, meta = self.llm.chat_meta(messages, max_tokens=max_tokens, temperature=temperature, seed=seed)
        else:
            reply, meta = self.llm.chat(messages, max_tokens=max_tokens, temperature=temperature, seed=seed), {}
        self.trace.call(messages, reply, {"seed": seed, "temperature": temperature, "max_tokens": max_tokens}, meta)
        return reply

    def __getattr__(self, name):  # describe() and anything else of the inner LLM
        return getattr(self.llm, name)


def write(out_dir, trace):
    """<out_dir>/logs/full/<id>.json.gz (next to the main logs; in Docker /result/logs/full/); returns the path."""
    d = os.path.join(out_dir, "logs", "full")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, trace.id + ".json.gz")
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(trace.dump(), f, ensure_ascii=False, default=str)
    return path


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def messages_of(full, call):
    """Rebuild the message list of one recorded call from a loaded full log."""
    return [{"role": m["role"], "content": full["texts"][m["sha256"]]} for m in call["messages"]]
