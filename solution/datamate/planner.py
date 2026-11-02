"""P2 — the planner: one greedy call of the SAME model that rewrites a hard question in plain Vietnamese and
fills a fixed frame (period, filters, metric, ...). The frame is appended to the ordinary prompt as a
"Diễn giải câu hỏi" section for samples 3-5; hints and the rulebook win when they disagree with it.

The planner never writes code and never sees the samples' answers; a reply whose JSON cannot be parsed makes
the question take the ordinary path (plan = None).
"""
import json
import re

FRAME_KEYS = ("answerable", "period", "filters", "metric", "agg", "group_by", "unit", "answer_type", "order",
              "top_k", "ambiguities")
INSTRUCTION = """Do NOT write code this time. First read the question as a careful shop assistant would, then answer with:

1. `Câu hỏi rõ nghĩa:` one sentence in plain Vietnamese that says exactly what is asked (expand chat spellings,
   resolve the period to calendar dates, name the table / column each word refers to).
2. A ```json block with EXACTLY these keys (use null when a key does not apply):
   {"answerable": true/false, "why": "...if false: which rulebook §7 reason...",
    "period": "the H.* call for the period, e.g. H.month(2026, 3) / H.this_month(AS_OF) / H.last_n_days(30, AS_OF)",
    "filters": [{"table": "L", "column": "product_name", "op": "==", "value": "..."}],
    "metric": "what is measured (revenue = L.amount of counted lines / orders = O.counts / qty_base / ...)",
    "agg": "sum | count | nunique | mean | max | min | share | pct_change | top",
    "group_by": null or "column", "unit": null or "the unit asked (ly, lon, hộp, %, đồng)",
    "answer_type": "number | percent | string | date | boolean | list | table | unanswerable",
    "order": null or "desc by <column>", "top_k": null or N,
    "ambiguities": ["each word with two readings and the reading you take, with the rulebook line that decides"]}

Rules: the time phrases listed under "Time phrases found in the question" are authoritative; the rulebook decides
every ambiguity; the planner frame must stay consistent with the hints above. Nothing else after the JSON."""

SECTION = """# Diễn giải câu hỏi (planner; the hints above and the RULEBOOK win when they disagree with this)
{rewritten}
```json
{frame}
```"""

_JSON = re.compile(r"```json\s*\n(.*?)```", re.S)
_REWRITE = re.compile(r"Câu hỏi rõ nghĩa\s*:\s*(.+)")


def planner_messages(msgs):
    """The planner prompt: the generation prompt (same cacheable prefix) with the planner instruction instead of
    'Write the Python code'."""
    out = [dict(m) for m in msgs]
    user = out[-1]["content"]
    user = user.replace("Write the Python code that sets ANSWER.", INSTRUCTION) if "Write the Python code" in user \
        else user + "\n\n" + INSTRUCTION
    out[-1]["content"] = user
    return out


def parse(reply):
    """(rewritten question, frame dict) or None when the reply has no usable JSON frame."""
    text = reply.rpartition("</think>")[2] if "</think>" in reply else reply
    m = _JSON.search(text)
    raw = m.group(1) if m else None
    if raw is None:
        i, j = text.find("{"), text.rfind("}")
        raw = text[i:j + 1] if 0 <= i < j else None
    if not raw:
        return None
    try:
        got = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(got, dict) or "answer_type" not in got:
        return None
    frame = {k: got.get(k) for k in FRAME_KEYS if k in got or k in ("answerable", "period", "answer_type")}
    if got.get("why"):
        frame["why"] = got["why"]
    rw = _REWRITE.search(text)
    rewritten = rw.group(1).strip() if rw else ""
    return rewritten, frame


def augment(msgs, rewritten, frame):
    """The generation prompt with the planner section inserted before 'Write the Python code'."""
    section = SECTION.format(rewritten=f"Câu hỏi rõ nghĩa: {rewritten}" if rewritten else "",
                             frame=json.dumps(frame, ensure_ascii=False, indent=1))
    out = [dict(m) for m in msgs]
    user = out[-1]["content"]
    marker = "Write the Python code that sets ANSWER."
    out[-1]["content"] = (user.replace(marker, section + "\n\n" + marker) if marker in user
                          else user + "\n\n" + section)
    return out


def plan(llm, msgs, seed=0, max_tokens=900):
    """Call the planner once (greedy). Returns (augmented messages or None, log dict)."""
    pm = planner_messages(msgs)
    reply = llm.chat(pm, max_tokens=max_tokens, temperature=0.0, seed=seed)
    parsed = parse(reply)
    log = {"reply": reply[:3000], "parsed": parsed is not None}
    if parsed is None:
        return None, log
    rewritten, frame = parsed
    log.update(rewritten=rewritten, frame=frame)
    return augment(msgs, rewritten, frame), log
