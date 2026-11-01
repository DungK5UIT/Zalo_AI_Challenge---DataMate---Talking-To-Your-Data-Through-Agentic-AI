"""H1-H2 — the tool harness for hard questions: the same 14B model works in turns with four tools instead of
writing one program blind. Each turn the model makes ONE call:

- a ```python block: `chay` — run code in a persistent namespace (every earlier successful cell is re-run
  first, so names survive across turns); its printed output comes back;
- ```tool xem("L", "product_name", loc='group == "Cà phê"', n=20) ``` — sample rows / distinct values /
  value_counts of a table (column optional, pandas query optional);
- ```tool doc_luat("nợ") ``` — the rulebook and README lines about a topic;
- ```tool nop({"type": "number", "answer": 123}) ``` — submit the answer. The harness checks it: OK (accepted),
  CẢNH BÁO (the deterministic gate would reject it: the model must confirm it once more or fix it), LỖI
  (invalid shape: fix it).

At most `max_turns` turns and a character budget. When they run out without an accepted `nop`, the ANSWER of
the last successful cell is submitted implicitly (`implicit_nop`, same checks; the distilled student writes
ANSWER and then tries to call nop inside a python block, which parse_call also accepts). Every turn is logged.
Flags default off; the harness never sees labels.
"""
import ast
import json
import re
import textwrap

from . import executor, rulebook as rb
from .helpers import unaccent

MAX_TURNS = 6
BUDGET_CHARS = 40000  # replies + tool results shown to the model, all turns together
TOOLS = ("xem", "doc_luat", "nop")
INSTRUCTION = """Do NOT answer in one go this time. Work in turns with tools: each reply makes EXACTLY ONE call and
nothing else after it. The namespace (L, O, X, P, N, T, H, AS_OF, CAL and your own variables) persists across turns.

1. ```python
   <code>            — run code; print() what you need to see. Earlier successful cells stay defined.
   ```
2. ```tool
   xem("L", "product_name", loc='group == "Cà phê"', n=20)   — rows of a table; with a column: its distinct
   ```                                                        values and counts; loc = optional pandas query.
3. ```tool
   doc_luat("nợ")    — the rulebook / README lines about a topic (a word or two).
   ```
4. ```tool
   nop({"type": "number", "answer": 123})   — submit the final answer (same formats as above). The harness checks
   ```                                        it and replies OK / CẢNH BÁO (confirm or fix) / LỖI (fix).

You have at most {turns} turns; the last one must be a nop. Look at the data before computing (names are spelled
in many ways), apply the RULEBOOK literally, keep the hints above."""


def harness_messages(msgs, max_turns=MAX_TURNS):
    """The harness prompt: the generation prompt with the tool instruction instead of 'Write the Python code'."""
    out = [dict(m) for m in msgs]
    user = out[-1]["content"]
    ins = INSTRUCTION.replace("{turns}", str(max_turns))
    marker = "Write the Python code that sets ANSWER."
    out[-1]["content"] = user.replace(marker, ins) if marker in user else user + "\n\n" + ins
    return out


_PY = re.compile(r"```python\s*\n(.*?)```", re.S)
_TOOL = re.compile(r"```tool\s*\n(.*?)```", re.S)
_BARE = re.compile(r"^\s*(xem|doc_luat|nop)\(", re.M)


def parse_call(reply):
    """(tool name, args list, kwargs dict) or (None, error text, None). A ```python block is a chay call."""
    text = reply.rpartition("</think>")[2] if "</think>" in reply else reply
    m = _TOOL.search(text)
    src = m.group(1).strip() if m else None
    if src is None:
        p = _PY.search(text)
        if p:
            body = p.group(1).strip()
            if _BARE.match(body) and body.endswith(")") and "\n" not in body:
                src = body  # the model wrote the tool call inside a python block (what the student does)
            else:
                return "chay", [p.group(1)], {}
        b = _BARE.search(text)
        if b:
            src = text[b.start():].strip()
            src = src[:src.rfind(")") + 1]
    if not src:
        return None, "no tool call found (one ```python block or one ```tool block per reply)", None
    try:
        node = ast.parse(src, mode="eval").body
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id not in TOOLS:
            return None, f"unknown tool in {src[:80]!r}; the tools are xem / doc_luat / nop or a ```python block", None
        args = [ast.literal_eval(a) for a in node.args]
        kwargs = {k.arg: ast.literal_eval(k.value) for k in node.keywords}
    except (SyntaxError, ValueError) as e:
        return None, f"could not read the call: {type(e).__name__}: {e}", None
    return node.func.id, args, kwargs


_XEM = """_t = {table}
_t = _t.query({loc!r}, engine="python") if {loc!r} else _t
print("rows:", len(_t))
if {col!r}:
    _s = _t[{col!r}]
    print("distinct:", _s.nunique(dropna=False))
    print(_s.value_counts(dropna=False).head({n}).to_string())
else:
    print(_t.head({n}).to_string())
ANSWER = {{"type": "string", "answer": "xem"}}
"""


def doc_luat(topic, rulebook_text, readme, max_lines=40):
    """Rulebook / README lines that contain the topic's words (unaccented, case-free), with their section."""
    words = [w for w in unaccent(topic or "").lower().split() if len(w) > 1]
    if not words:
        return "doc_luat needs a topic word"
    out = []
    for key, lines in rb.sections(rulebook_text).items():
        for line in lines:
            u = unaccent(line).lower()
            if any(w in u for w in words):
                out.append(f"[§{key}] {line}")
    for line in (readme or "").splitlines():
        u = unaccent(line).lower()
        if line.strip() and any(w in u for w in words):
            out.append(f"[README] {line.strip()}")
    if not out:
        return f"no rulebook / README line mentions {topic!r}"
    more = f"\n... {len(out) - max_lines} more lines (narrow the topic)" if len(out) > max_lines else ""
    return "\n".join(out[:max_lines]) + more


class Harness:
    """One harness run of a question (one `seed`): `run()` returns (normalised record or None, attempt log)."""

    def __init__(self, llm, msgs, biz, calendar_path, as_of, question, rulebook_text, seed=0, temperature=0.7,
                 max_turns=MAX_TURNS, budget_chars=BUDGET_CHARS, max_tokens=1500, trace=None, implicit_nop=True):
        from .agent import month_answer, normalise, suspicious  # agent imports this module

        self._norm, self._month, self._susp = normalise, month_answer, suspicious
        self.llm, self.msgs = llm, harness_messages(msgs, max_turns)
        self.biz, self.calendar_path, self.as_of, self.question = biz, calendar_path, as_of, question
        self.rulebook_text, self.seed, self.temperature = rulebook_text, seed, temperature
        self.max_turns, self.budget, self.max_tokens, self.trace = max_turns, budget_chars, max_tokens, trace
        self.implicit_nop = implicit_nop
        self.cells = []  # successful code cells, re-run before every later cell
        self.turns = []
        self.tentative = None  # a warned nop waiting for a confirmation

    def _exec(self, code, kind):
        # earlier cells run again with their output hidden: the model sees only what the new cell prints
        full = ("import contextlib as _ctx, io as _io\nwith _ctx.redirect_stdout(_io.StringIO()):\n"
                + textwrap.indent("\n\n".join(self.cells), "    ") + "\n" if self.cells else "") + code
        if kind == "chay":
            full += '\ntry:\n    ANSWER\nexcept NameError:\n    ANSWER = {"type": "string", "answer": "(no ANSWER)"}\n'
        ans, out, err = executor.run(full, self.biz["pickle"], self.calendar_path, self.as_of,
                                     semantic_path=self.biz.get("semantic"), question=self.question)
        if self.trace is not None:
            self.trace.exec(f"harness {kind}", self.seed, code, out, err or "", ans)
        return ans, out, err

    def chay(self, code):
        ans, out, err = self._exec(code, "chay")
        if err:
            return f"Error:\n{err[-2500:]}\nOutput:\n{out[-1500:]}", {"error": err[-1000:]}
        self.cells.append(code)
        shown = out[-3000:] if out else "(no output)"
        meta = {}
        if ans and ans != {"type": "string", "answer": "(no ANSWER)"}:
            shown += f"\nANSWER = {json.dumps(ans, ensure_ascii=False)[:500]}  (not submitted: use nop)"
            meta["answer"] = ans
        return shown, meta

    def xem(self, table, col=None, loc=None, n=10, **_):
        if table not in ("L", "O", "X", "P", "N") and not re.fullmatch(r'T\[.{1,80}\]|T\.[\w]+|[A-Za-z_]\w*', str(table)):
            return f"xem: unknown table {table!r} (L / O / X / P / N / T[...])", {}
        n = max(1, min(int(n or 10), 50))
        ans, out, err = self._exec(_XEM.format(table=table, loc=loc or "", col=col or "", n=n), "xem")
        return (f"Error:\n{err[-1500:]}" if err else out[-3000:] or "(empty)"), {}

    def nop(self, answer, **_):
        rec = self._norm(answer) if isinstance(answer, dict) else None
        if rec is None:
            return ("LỖI: the answer is not a valid record: {\"type\": number|percent|string|date|boolean|list|"
                    "table|unanswerable, \"answer\": ...}. Fix it and nop again."), {"nop": "invalid"}
        rec = self._month(rec, self.question)
        why = self._susp(rec, self.question)
        if why:
            key = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            if self.tentative == key:
                return "OK (confirmed)", {"nop": "confirmed", "final": rec, "warning": why}
            self.tentative = key
            return (f"CẢNH BÁO: {why} — such answers are almost always wrong. Check once more; nop the same answer "
                    f"again to confirm it, or nop a corrected one."), {"nop": "warned", "warning": why}
        return "OK", {"nop": "ok", "final": rec}

    def run(self):
        msgs, used, final, last_code, last_err = list(self.msgs), 0, None, "", ""
        last_ans = None  # the ANSWER of the last successful cell: submitted implicitly when the turns run out
        for t in range(self.max_turns):
            reply = self.llm.chat(msgs, max_tokens=self.max_tokens,
                                  temperature=0.0 if self.seed == 0 else self.temperature, seed=self.seed)
            name, args, kwargs = parse_call(reply)
            turn = {"turn": t, "tool": name, "reply": reply[-1500:]}
            if name is None:
                result, meta = f"Không đọc được lệnh: {args}. Reply with exactly one call.", {}
            else:
                try:
                    result, meta = getattr(self, name)(*args, **kwargs)
                except (TypeError, ValueError) as e:
                    result, meta = f"{name}: {type(e).__name__}: {e}", {}
                if name == "chay":
                    last_code, last_err = args[0], meta.get("error", "")
                    if not last_err and meta.get("answer") is not None:
                        last_ans = meta["answer"]
            turn.update(meta, result=result[-800:])
            self.turns.append(turn)
            used += len(reply) + len(result)
            if meta.get("final") is not None:
                final = meta["final"]
                break
            if used > self.budget:
                turn["stopped"] = "budget"
                break
            msgs += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"## Kết quả {name or 'lệnh'}\n{result}\n\n"
                                                 f"({self.max_turns - t - 1} turns left; the last must be a nop)"}]
        if final is None and self.implicit_nop and last_ans is not None:
            # the turns ran out with no nop: the last cell's ANSWER goes through the same checks as a nop would
            result, meta = self.nop(last_ans)
            if meta.get("nop") == "ok":
                final = meta["final"]
            self.turns.append({"turn": len(self.turns), "tool": "nop", "implicit": True, "result": result[-800:],
                               **{k: v for k, v in meta.items() if k != "final"}})
        log = {"seed": self.seed, "harness": True, "turns": self.turns, "n_turns": len(self.turns),
               "code": "\n\n".join(self.cells) or last_code, "error": "" if final is not None else
               (last_err or "no accepted nop"), "answer": final}
        return final, [log]
