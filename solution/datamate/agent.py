"""One question -> one answer: prompt the LLM for code, run it, repair once on error, validate, else abstain."""
import os
import re
import time

from openai import OpenAI

from . import executor, prompt

TYPES = {"number", "percent", "string", "date", "boolean", "list", "table", "unanswerable"}
_CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")


class LLM:
    """OpenAI-compatible endpoint (Ollama locally, vLLM in Colab/Docker). Greedy decoding for reproducibility."""

    def __init__(self, base_url=None, model=None, timeout=600):
        self.model = model or os.environ.get("DATAMATE_MODEL", "qwen2.5-coder:7b")
        self.client = OpenAI(base_url=base_url or os.environ.get("DATAMATE_LLM_URL", "http://localhost:11434/v1"),
                             api_key=os.environ.get("DATAMATE_LLM_KEY", "none"), timeout=timeout)

    def chat(self, messages, max_tokens=1500):
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if os.environ.get("DATAMATE_NO_THINK") else None
        r = self.client.chat.completions.create(model=self.model, messages=messages, temperature=0.0, seed=0,
                                                max_tokens=max_tokens, extra_body=extra)
        return r.choices[0].message.content or ""


def extract_code(text):
    blocks = _CODE.findall(text)
    return max(blocks, key=len) if blocks else ""


def _clean_num(v, money_like):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if abs(v - round(v)) < 1e-9:
        return int(round(v))
    return int(round(v)) if money_like else round(float(v), 2)


def normalise(ans):
    """Coerce an ANSWER dict into the submission format, or return None if it is not valid."""
    if not isinstance(ans, dict) or ans.get("type") not in TYPES:
        return None
    t, v = ans["type"], ans.get("answer")
    if t == "unanswerable":
        out = {"type": t}
        if isinstance(ans.get("reason"), str):
            out["reason"] = ans["reason"][:300]
        return out
    if t == "number":
        v = _clean_num(v, money_like=False)
    elif t == "percent":
        v = round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    elif t == "string":
        v = v.strip() if isinstance(v, str) and v.strip() else None
    elif t == "date":
        v = v if isinstance(v, str) and _DATE.match(v) else None
    elif t == "boolean":
        v = v if isinstance(v, bool) else None
    elif t == "list":
        if isinstance(v, list) and all(isinstance(x, (str, int, float)) and not isinstance(x, bool) for x in v):
            v = [x if isinstance(x, str) else _clean_num(x, False) for x in v]
        else:
            v = None
    elif t == "table":
        ok = (isinstance(v, dict) and isinstance(v.get("columns"), list) and isinstance(v.get("rows"), list)
              and all(isinstance(r, list) and len(r) == len(v["columns"]) for r in v["rows"]))
        v = {"columns": [str(c) for c in v["columns"]],
             "rows": [[x if isinstance(x, str) else _clean_num(x, False) for x in r] for r in v["rows"]]} if ok else None
    if v is None:
        return None
    return {"type": t, "answer": v}


def suspicious(rec):
    """Answers that are almost never correct in train (4 of 2462 numeric references are 0): abstain instead."""
    t, v = rec["type"], rec.get("answer")
    if t in ("number", "percent") and v == 0:
        return "zero answer"
    if t == "list" and not v:
        return "empty list"
    if t == "table" and not v["rows"]:
        return "empty table"
    return None


def answer(llm, q, biz, rulebook, calendar_path, max_repairs=1):
    """Return (submission_record, log_dict). `biz` has pickle path, readme and profile text."""
    t0 = time.time()
    msgs = [{"role": "system", "content": prompt.system_prompt(rulebook)},
            {"role": "user", "content": prompt.user_prompt(biz["readme"], biz["profile"], q["question"],
                                                           q["as_of_date"])}]
    log = {"id": q["id"], "business_id": q["business_id"], "question": q["question"], "attempts": []}
    rec = None
    for attempt in range(max_repairs + 1):
        reply = llm.chat(msgs)
        code = extract_code(reply)
        ans, out, err = executor.run(code, biz["pickle"], calendar_path, q["as_of_date"]) if code else (
            None, "", "no ```python block in reply")
        norm = normalise(ans) if not err else None
        if not err and norm is None:
            err = f"ANSWER invalid for its type: {ans!r}"[:500]
        log["attempts"].append({"code": code, "stdout": out[-1000:], "error": err[-1000:], "answer": ans})
        if norm is not None:
            rec = norm
            break
        msgs += [{"role": "assistant", "content": reply},
                 {"role": "user", "content": prompt.repair_prompt(code, out, err)}]
    if rec is not None and suspicious(rec):
        log["gate"] = suspicious(rec)
        rec = None
    rec = {"id": q["id"], **(rec or {"type": "abstain"})}
    log.update(final=rec, elapsed_s=round(time.time() - t0, 2))
    return rec, log
