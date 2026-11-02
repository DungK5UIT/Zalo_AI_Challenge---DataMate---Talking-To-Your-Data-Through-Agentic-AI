"""One question -> one answer: prompt the LLM for code, run it, repair once on error, validate, else abstain."""
import json
import math
import os
import re
import time
from collections import Counter

from openai import OpenAI

from . import entities, executor, fulllog, harness, hints, normalize, plangate, planner, prompt, unrecorded, verify as V
from . import structure as structure_mod
from .helpers import unaccent
from .score import norm_str

TYPES = {"number", "percent", "string", "date", "boolean", "list", "table", "unanswerable"}
_CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
_BARE_ANSWER = re.compile(r"^ANSWER\s*=", re.M)
_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
_MONTH_TEXT = re.compile(r"^(?:thang\s*|th\s*|t\s*)?(\d{1,2})\s*(?:[/\-.]|\s+nam\s+)\s*(\d{4}|\d{2})$", re.I)
_WALK_IN = re.compile(r"^(khách\s*)?(lẻ|vãng\s*lai)$|^kl$")  # walk-in customers are not customers (rulebook)
_DAY_TEXT = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$")
_EN_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december"]
_EN_MONTH_TEXT = re.compile(r"^(" + "|".join(m[:3] + r"\w*" for m in _EN_MONTHS) + r")\.?,?\s+(\d{4})$", re.I)
_PHONE_TAIL = re.compile(r"\s+(?:84|0)(?:\s?\d){8,10}$")  # "an 0327 988 481" after norm_str
_MONTH_ONLY = re.compile(r"^(?:thang|th|t)\s*(\d{1,2})$")


def _as_date(v):
    """'7/2025', 'tháng 07/2025' -> '2025-07'; '15/08/2026' -> '2026-08-15' (rulebook date format); else None."""
    if not isinstance(v, str):
        return None
    v = v.strip()
    if _DATE.match(v):
        return v
    m = _MONTH_TEXT.match(unaccent(v).lower())
    if m and 1 <= int(m[1]) <= 12:
        return f"{m[2] if len(m[2]) == 4 else '20' + m[2]}-{int(m[1]):02d}"
    m = _EN_MONTH_TEXT.match(v)
    if m:
        return f"{m[2]}-{[x[:3] for x in _EN_MONTHS].index(m[1][:3].lower()) + 1:02d}"
    m = _DAY_TEXT.match(v)
    if m and 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31:
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    return None


class LLM:
    """OpenAI-compatible endpoint (Ollama locally, vLLM in Colab/Docker). Greedy decoding for reproducibility."""

    def __init__(self, base_url=None, model=None, timeout=600):
        self.model = model or os.environ.get("DATAMATE_MODEL", "qwen2.5-coder:7b")
        self.client = OpenAI(base_url=base_url or os.environ.get("DATAMATE_LLM_URL", "http://localhost:11434/v1"),
                             api_key=os.environ.get("DATAMATE_LLM_KEY", "none"), timeout=timeout)

    def chat(self, messages, max_tokens=None, temperature=0.0, seed=0):
        return self.chat_meta(messages, max_tokens, temperature, seed)[0]

    def chat_meta(self, messages, max_tokens=None, temperature=0.0, seed=0):
        """(reply, metadata): the metadata (finish_reason, usage, model, the max_tokens sent) goes to the full log."""
        # Qwen3 thinks before answering unless DATAMATE_NO_THINK is set; thinking needs a larger token budget.
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if os.environ.get("DATAMATE_NO_THINK") else None
        budget = int(os.environ.get("DATAMATE_MAX_TOKENS", "1500"))
        max_tokens = (max_tokens or budget) if extra else max(max_tokens or 0, budget)  # reasoning comes first
        r = self.client.chat.completions.create(model=self.model, messages=messages, temperature=temperature,
                                                seed=seed, max_tokens=max_tokens, extra_body=extra)
        return r.choices[0].message.content or "", response_meta(r, max_tokens)

    def describe(self):
        """For the run manifest: endpoint, model name, what the server serves (/v1/models)."""
        return {"endpoint": str(self.client.base_url), "model": self.model,
                "served": [m.id for m in self.client.models.list().data],
                "no_think": bool(os.environ.get("DATAMATE_NO_THINK"))}


def response_meta(r, max_tokens_sent):
    """finish_reason, usage and model of a chat completion, for the full log."""
    choice = r.choices[0] if getattr(r, "choices", None) else None
    usage = r.usage.model_dump() if getattr(r, "usage", None) else None
    return {"max_tokens_sent": max_tokens_sent, "finish_reason": getattr(choice, "finish_reason", None),
            "usage": usage, "model": getattr(r, "model", None)}


def extract_code(text):
    text = text.rpartition("</think>")[2] if "</think>" in text else text  # drafts inside the reasoning are not the answer
    blocks = _CODE.findall(text)
    if blocks:
        return max(blocks, key=len)
    if _BARE_ANSWER.search(text):  # code written without a ``` fence (or one never closed): run it as it is
        return re.sub(r"^\s*```(?:python|py)?\s*\n", "", text.strip())
    return ""


def _clean_num(v, money_like):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    if abs(v - round(v)) < 1e-9:
        return int(round(v))
    return int(round(v)) if money_like else round(float(v), 2)


def normalise(ans):
    """Coerce an ANSWER dict into the submission format, or return None if it is not valid."""
    if not isinstance(ans, dict) or ans.get("type") not in TYPES:
        return None
    t, v = ans["type"], ans.get("answer")
    if t in ("string", "date") and _as_date(v):  # a month or day written as text is a date answer
        t, v = "date", _as_date(v)
    if t == "unanswerable":
        out = {"type": t}
        if isinstance(ans.get("reason"), str):
            out["reason"] = ans["reason"][:300]
        return out
    if t == "number":
        v = _clean_num(v, money_like=False)
    elif t == "percent":
        v = _clean_num(v, money_like=False)
        v = None if v is None else round(float(v), 2)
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


def month_answer(rec, question):
    """'Tháng 3' answering 'tháng nào' over named months -> date '2026-03' (rulebook format), the year taken from
    the month named in the question; unchanged when the year is not certain."""
    if not rec or rec["type"] != "string" or not question:
        return rec
    m = _MONTH_ONLY.match(unaccent(rec["answer"]).lower().strip())
    if not m:
        return rec
    named = {(int(y), int(mo)) for _, e in hints.time_hints(question)
             for y, mo in re.findall(r"H\.month\((\d{4}), (\d{1,2})\)", e)}
    years = {y for y, mo in named if mo == int(m[1])}
    return {"type": "date", "answer": f"{years.pop()}-{int(m[1]):02d}"} if len(years) == 1 else rec


_SHARE = re.compile(r"\b(chiem|dong gop|ti trong|ty trong|ti le|ty le)\b")
_SEVERAL = re.compile(r"\b(lan luot|moi ben|tung ben|moi kenh|tung kenh|tung thang)\b")
_CHANGE = re.compile(r"\b(tang|giam|so voi|so vs|so cung|so thang|hon|kem|chenh|thay doi|tang truong|len hay|xuong)\b")


def suspicious(rec, question=None):
    """Answers that are almost never correct in train (4 of 2462 numeric references are 0): abstain instead."""
    t, v = rec["type"], rec.get("answer")
    if t in ("number", "percent", "string", "date") and question and _SEVERAL.search(unaccent(question).lower()):
        return "one value for several"  # 28 of 28 such train references are lists
    if t == "percent" and question and not 0 <= v <= 100:
        u = unaccent(question).lower()
        if _SHARE.search(u) and not _CHANGE.search(u):  # a share of a whole, not a change
            return "share outside 0-100"
    if t == "unanswerable":  # 0 of 15 model "unanswerable" verdicts were right on train (e4+e5); base rate 2.3%
        return "unanswerable verdict"
    if t in ("number", "percent") and v == 0:
        return "zero answer"
    if t == "list" and not v:
        return "empty list"
    if t == "list" and all(x == 0 for x in v):  # no train reference list contains a 0
        return "zero list"
    if t in ("string", "list") and any(isinstance(x, str) and _WALK_IN.match(norm_str(x))
                                       for x in (v if t == "list" else [v])):
        return "walk-in customer"
    if t == "table" and not v["rows"]:
        return "empty table"
    return None


def vote_key(rec):
    """Answers that the scorer would treat as equal get the same key (strings normalised, table rows as a set;
    a customer name with or without the phone written after it, both accepted by the rulebook)."""
    t, v = rec["type"], rec.get("answer")
    if t == "string":
        v = _PHONE_TAIL.sub("", norm_str(v))
    elif t == "list":
        v = [_PHONE_TAIL.sub("", norm_str(x)) if isinstance(x, str) else x for x in v]
    elif t == "table":  # the reference column names are unknown, so the scorer ends up matching cells by position:
        # rows as a set, column names ignored (six samples naming the columns customer_name/owed and
        # khach_hang/so_tien_no are one answer, not a 4-2 split that abstains)
        rows = sorted(json.dumps([norm_str(c) if isinstance(c, str) else c for c in r], ensure_ascii=False)
                      for r in v["rows"])
        v = [len(v["columns"]), rows]
    return json.dumps([t, v], ensure_ascii=False, sort_keys=True)


def _attempt(llm, msgs, biz, calendar_path, as_of, temperature, seed, max_repairs, question="", trace=None):
    """One sample: generate code, run it, repair on error. Returns (normalised record or None, attempt logs)."""
    msgs, logs = list(msgs), []
    for _ in range(max_repairs + 1):
        reply = llm.chat(msgs, temperature=temperature, seed=seed)
        code = extract_code(reply)
        ans, out, err = executor.run(code, biz["pickle"], calendar_path, as_of,
                                     semantic_path=biz.get("semantic"), question=question) if code else (
            None, "", "no ```python block in reply")
        norm = normalise(ans) if not err else None
        if not err and norm is None:
            err = f"ANSWER invalid for its type: {ans!r}"[:500]
        logs.append({"seed": seed, "code": code, "stdout": out[-1000:], "error": err[-3000:], "answer": ans,
                     "prompt_sha256": fulllog.prompt_sha256(msgs)})
        if trace is not None:
            trace.exec("sample" if len(logs) == 1 else "repair", seed, code, out, err, ans)
        if not code:  # what the model wrote instead (cut off at max_tokens? prose only?)
            logs[-1]["reply"] = reply[:600] + (" …(cut)… " + reply[-600:] if len(reply) > 1200 else "")
        if norm is not None:
            return norm, logs
        msgs += [{"role": "assistant", "content": reply},
                 {"role": "user", "content": prompt.repair_prompt(code, out, err)}]
    return None, logs


# gate reasons worth a verify round: a computation that found nothing. An "unanswerable verdict" is not one:
# on the 27B hard set, repairing those turned right abstentions into wrong answers (U-missed -0.30, 30/10)
VERIFY_REASONS = {"zero answer", "empty list", "zero list", "empty table", "share outside 0-100"}
ZERO_REASONS = {"zero answer", "empty list", "zero list", "empty table"}


def _verify_round(llm, msgs, q, biz, calendar_path, rec, why, last, seed, trace=None):
    """E1.1: diagnose what the rejected sample's code touched, ask once for corrected code at temperature 0, run
    it. Returns (record, gate reason, attempt log); the record is the repaired one when it is valid and passes
    the gate, else the original (the old sample stays, nothing is added)."""
    reason = V.flagged(rec, why, last.get("error", ""))
    diag = V.diagnose(last["code"], q["question"], biz, calendar_path, q["as_of_date"], executor.run)
    reply = V.repair(llm, msgs, last["code"], last.get("answer"), reason, diag, seed)
    code = extract_code(reply)
    ans, out, err = executor.run(code, biz["pickle"], calendar_path, q["as_of_date"],
                                 semantic_path=biz.get("semantic"), question=q["question"]) if code else (None, "", "no code in reply")
    norm = month_answer(normalise(ans), q["question"]) if not err else None
    vlog = {"seed": seed, "verify": reason, "diagnosis": diag[-3000:], "code": code, "stdout": out[-1000:],
            "error": (err or "")[-3000:], "answer": ans}
    if trace is not None:
        trace.exec("diagnosis", seed, last["code"], diag, "", None)
        trace.exec("verify", seed, code, out, err or "", ans)
    if norm is None:
        vlog["kept"] = "original"
        return rec, why, vlog
    why2 = suspicious(norm, q["question"])
    if why2:
        vlog["kept"] = f"original (repair gated: {why2})"
        return rec, why, vlog
    vlog["kept"] = "repair"
    return norm, None, vlog


def decided(cands, remaining, min_votes):
    """True when `remaining` more samples cannot change the vote: no answer can reach min_votes any more, or the
    leader cannot be caught (on a tie the answer seen first wins, as in Counter.most_common)."""
    counts = Counter(vote_key(c) for c in cands)  # insertion order = first-seen order
    if not counts:
        return remaining < min_votes
    order = list(counts)
    lead = max(order, key=lambda key: (counts[key], -order.index(key)))
    n1 = counts[lead]
    if max(counts.values()) + remaining < min_votes:
        return True  # abstain whatever comes
    if n1 < min_votes:
        return False
    for key in order:
        if key != lead:
            seen_first = order.index(key) < order.index(lead)
            if counts[key] + remaining > n1 or (seen_first and counts[key] + remaining == n1):
                return False
    return remaining <= n1  # an answer not seen yet comes later: it must pass n1 to win


def _from_prior(logs, question):
    """A sample rebuilt from a finished run's attempt logs of one seed (P4): the last attempt (a verify round
    included) is the effective result. Returns (record or None, gate reason, the logs marked as reused)."""
    last = logs[-1]
    rec = None
    if not last.get("error") and last.get("answer") is not None:
        rec = month_answer(normalise(last["answer"]), question)
    why = suspicious(rec, question) if rec is not None else None
    return rec, why, [{**a, "reused": True} for a in logs]


def two_group_vote(cands_a, cands_b, n_a, n_b):
    """P3: the decision over two groups of samples (ordinary prompt / planner prompt).
    Returns (verdict, record): "agree" (both unanimous and equal), "a" / "b" (only that group unanimous),
    "conflict" (both unanimous but different: abstain), "split" (neither unanimous: the pooled vote decides)."""
    def unanimous(cands, n):
        return len(cands) == n and len({vote_key(c) for c in cands}) == 1
    ua, ub = unanimous(cands_a, n_a), unanimous(cands_b, n_b)
    if ua and ub:
        return ("agree", cands_a[0]) if vote_key(cands_a[0]) == vote_key(cands_b[0]) else ("conflict", None)
    if ua:
        return "a", cands_a[0]
    if ub:
        return "b", cands_b[0]
    return "split", None


def messages(q, biz, rulebook, new_rules="", use_card=False, plan=False, vx=None, structure=""):
    """The generation prompt for question q of shop biz (system + user turns). biz["norm_vocab"] (predict.py
    --normalize) adds the question with its chat words spelled out (normalize.py, N1); vx: vilex_view() or None
    (--vilex); structure: the "Question structure" lines (--structure) or ""."""
    norm = normalize.normalize(q["question"], biz["norm_vocab"]) if biz.get("norm_vocab") else None
    return [{"role": "system", "content": prompt.system_prompt(rulebook, new_rules, plan)},
            {"role": "user", "content": prompt.user_prompt(biz["readme"], biz["profile"], q["question"],
                                                           q["as_of_date"], biz.get("sem_profile", ""),
                                                           entities.hint_text(q["question"], biz.get("vocab")),
                                                           card=biz.get("card", "") if use_card else "",
                                                           normalized=norm, vilex=vx, structure=structure)}]


def vilex_view(lex, question):
    """--vilex: the question with chat / dialect / typo words spelled out (datamate/vilex.py) and the hints of both
    forms, as prompt.user_prompt takes them, plus what the log records."""
    r = lex.rewrite(question)
    text, added, dropped = hints.hint_union(question, r["text"])
    return {"text": r["text"], "changes": r["changes"], "ambiguous": r["ambiguous"], "hints": text,
            "added_hints": added, "dropped_candidates": dropped}


def answer(llm, q, biz, rulebook, calendar_path, max_repairs=1, samples=1, min_votes=1, temperature=0.7,
           early_stop=False, select_routes=(), lone=False, new_rules="", verify=False, use_caps=False,
           use_card=False, plan=False, zero_unanimous=False, trace=None, plan_gate=False, plan_vote="table",
           prior=None, hard_branch="planner", branch_samples=0, vilex=None, structure=False):
    """Return (submission_record, log_dict). `biz` has pickle path, readme and profile text.

    Sample 0 is greedy, the others are seeded samples at `temperature`. The most common answer wins; it is
    kept only if at least `min_votes` samples agree (else abstain: a wrong answer costs a point).
    early_stop: stop sampling once the remaining samples cannot change that decision (same answer, less time).
    select_routes: questions routed for one of these reasons (selector.ROUTES) are re-decided by the answer
    selector, which picks one of the executed answers or abstains. It needs every sample, so it turns early_stop off.
    lone: below min_votes, still answer when every valid sample agrees (the others failed or were gated, none
    disagrees) and at least one in three samples gave it (a single sample out of six is not enough: on public the
    only such 27B decision picked the wrong product by a fuzzy match, and 3 of the student's 4 differed from the
    27B; 2-vote lone answers were right). It needs every sample, so it turns early_stop off.
    new_rules: rulebook lines unknown in development, shown to the model under their own heading (rulebook.py).
    verify: a sample the gate rejects (or whose code still fails) gets a deterministic diagnosis of what its code
    touched and one repair round at temperature 0; the repaired result replaces the sample (verify.py).
    use_caps: unanswerable when the question needs something the shop's data card says it does not record.
    use_card: the data card (what the shop records, compact table profile) is shown in the prompt.
    plan: the code must start with comment lines fixing level / period / filters / unit / answer type (E1.4).
    zero_unanimous: a gated zero / empty answer is kept when at least min_votes samples gave that same zero and
    no sample gave anything else (instead of abstaining).
    trace: a fulllog.Trace that records every LLM call (full prompt and reply) and program run (full output).
    plan_gate (P1/P2): after the first half of the samples, a question the gate calls hard (plangate.py: the
    samples disagree / failed / were gated, ambiguous wording, raw tables) gets one planner call (planner.py)
    and the remaining samples are written from the planner's prompt. Turns early_stop off.
    plan_vote (P3): "table" = two-group decision (both groups unanimous and equal -> answer; one unanimous, the
    other not -> the unanimous one; both unanimous but different -> abstain; else the pooled vote);
    "pool" = the ordinary vote over all samples.
    prior (P4): attempt logs of a finished run of the same question; its samples with seed < samples/2 are
    reused instead of being generated again (only the planner samples cost GPU time).
    hard_branch (H3): what the second half of a gated question runs: "planner" (samples from the planner's
    prompt), "harness" (harness.py tool runs, one per sample), "both" (harness runs that also get the planner's
    frame). The two-group vote compares that half with the first half.
    branch_samples (H5): > 0 = a gated question is re-sampled this many times on the hard branch (first one greedy)
    and decided by the ordinary rules over those samples ALONE; the first half only serves the gate.
    vilex: a vilex.Lexicon (--vilex) or None: the prompt also shows the question with chat / dialect / typo words
    spelled out, the words with two readings, and the hints of the rewritten question (vilex_view).
    """
    early_stop = early_stop and not select_routes and not lone and not plan_gate
    if trace is not None:
        llm = fulllog.Tracing(llm, trace)
    t0 = time.time()
    why = unrecorded.missing(q["question"], biz["recorded"]) if "recorded" in biz else None
    why = why or (unrecorded.out_of_range(q["question"], q["as_of_date"], biz["ranges"]) if "ranges" in biz else None)
    why = why or (unrecorded.missing_capability(q["question"], biz.get("caps")) if use_caps else None)
    if why:  # rulebook §7: the shop does not record what the question needs
        rec = {"id": q["id"], "type": "unanswerable", "reason": f"the shop's files do not record {why}"}
        return rec, {"id": q["id"], "business_id": q["business_id"], "question": q["question"], "unrecorded": why,
                     "final": rec, "elapsed_s": round(time.time() - t0, 2)}
    vx = vilex_view(vilex, q["question"]) if vilex is not None else None
    st = structure_mod.lines(q["question"]) if structure else ""
    msgs = messages(q, biz, rulebook, new_rules, use_card, plan, vx, st)
    log = {"id": q["id"], "business_id": q["business_id"], "question": q["question"], "attempts": []}
    if vx is not None:
        log["vilex"] = {k: vx[k] for k in ("text", "changes", "ambiguous", "added_hints", "dropped_candidates")}
    if st:
        log["structure"] = st
    cands, zeros, group = [], [], []
    n_first = samples // 2 if plan_gate else samples  # samples before the gate (0-2 of 6)
    pmsgs = None  # the planner's prompt, once the gate fired and the planner answered
    hard = False  # the second half runs the hard branch (its samples form the second vote group)
    use_harness = hard_branch in ("harness", "both")
    branch_only = plan_gate and branch_samples > 0
    n_total = n_first + branch_samples if branch_only else samples
    gated_g = []  # for each gated reason: did it come from the branch half
    prior_by = {}
    for a in prior or []:
        prior_by.setdefault(a.get("seed"), []).append(a)
    for k in range(n_total):
        if plan_gate and k == n_first:
            reasons = plangate.reasons(plangate.sample_records(log["attempts"], q["question"], range(n_first)),
                                       q["question"], raw_tables=not biz.get("semantic"))
            if reasons:
                plog = {}
                if hard_branch in ("planner", "both"):
                    if trace is not None:
                        trace.stage = "plan"
                    try:
                        pmsgs, plog = planner.plan(llm, msgs)
                    except Exception as e:  # server error: the remaining samples use the ordinary prompt
                        pmsgs, plog = None, {"error": f"{type(e).__name__}: {e}"}
                hard = use_harness or pmsgs is not None or branch_only  # H5: an unparsed plan still re-samples
                log["plan"] = {"reasons": reasons, "branch": hard_branch if hard else "none", **plog}
            else:
                log["plan"] = {"reasons": []}
                if branch_only:
                    break  # an easy question keeps the ordinary 6 samples (prior or generated)
        if trace is not None:
            trace.stage = f"sample {k}"
        temp = 0.0 if k == 0 or (branch_only and hard and k == n_first) else temperature
        if k < n_first and prior_by.get(k):
            rec, why, logs = _from_prior(prior_by[k], q["question"])
        elif hard and use_harness:
            h = harness.Harness(llm, pmsgs or msgs, biz, calendar_path, q["as_of_date"], q["question"], rulebook,
                                seed=k, temperature=temp, trace=trace)
            rec, logs = h.run()
            rec = month_answer(rec, q["question"])
            why = suspicious(rec, q["question"]) if rec is not None else None
        else:
            rec, logs = _attempt(llm, pmsgs or msgs, biz, calendar_path, q["as_of_date"],
                                 temp, k, max_repairs, q["question"], trace)
            rec = month_answer(rec, q["question"])
            why = suspicious(rec, q["question"]) if rec is not None else None
            if verify and (rec is None or why in VERIFY_REASONS) and logs[-1]["code"]:
                if trace is not None:
                    trace.stage = f"verify {k}"
                rec, why, vlog = _verify_round(llm, pmsgs or msgs, q, biz, calendar_path, rec, why, logs[-1], k,
                                               trace)
                logs.append(vlog)
            if pmsgs is not None:
                for lg in logs:
                    lg["planner"] = True
        log["attempts"] += logs
        if rec is not None and not why:
            cands.append(rec)
            group.append(k >= n_first)
        elif rec is not None:
            log.setdefault("gated", []).append(why)
            gated_g.append(k >= n_first)
            if why in ZERO_REASONS:
                zeros.append((k >= n_first, rec))
        if early_stop and decided(cands, samples - k - 1, min_votes):
            log["stopped_after"] = k + 1
            break
    log["candidates"] = cands
    rec = None
    conflict = False
    n_vote, vote_attempts = samples, log["attempts"]
    if branch_only and hard:  # H5: the branch samples alone decide, with the ordinary rules
        cands = [c for c, g in zip(cands, group) if g]
        zeros = [z for g, z in zeros if g]
        if log.get("gated"):
            log["gated"] = [w for g, w in zip(gated_g, log["gated"]) if g]
        n_vote = branch_samples
        vote_attempts = [a for a in log["attempts"] if a.get("planner") or a.get("harness")]
        log["branch_only"] = branch_samples
        log["candidates"] = cands
        hard = False  # no two-group table
    else:
        zeros = [z for _, z in zeros]
    if hard and plan_vote == "table":
        verdict, rec = two_group_vote([c for c, g in zip(cands, group) if not g],
                                      [c for c, g in zip(cands, group) if g], n_first, samples - n_first)
        log["plan_vote"] = verdict
        conflict = verdict == "conflict"
    if cands and rec is None and not conflict:
        counts = Counter(vote_key(c) for c in cands)
        best, n = counts.most_common(1)[0]
        log["votes"] = [n, n_vote]
        if n >= min_votes or (lone and len(counts) == 1 and 3 * n >= n_vote):
            rec = next(c for c in cands if vote_key(c) == best)  # earliest sample, greedy first
    if select_routes and not conflict and log.get("plan_vote") not in ("agree", "a", "b"):
        from . import selector  # selector imports this module
        if trace is not None:
            trace.stage = "select"
        try:
            sel, slog = selector.select(llm, msgs, vote_attempts, q["question"], n_vote, min_votes,
                                        routes=select_routes)
            log["select"] = slog
            if slog["routed"] and not slog.get("fallback"):
                rec = sel
        except Exception as e:  # server error: the vote decides, as without the selector
            log["select"] = {"error": f"{type(e).__name__}: {e}"}
    # one gated "unanswerable" is rarely right, but min_votes samples agreeing on it, with no answer ahead, are
    # (Qwen3.8-27B on train: +20 points over the 28 such questions;
    # distilled Qwen3-14B on held-out shops +11 over 8))
    n_un = log.get("gated", []).count("unanswerable verdict")
    if n_un >= min_votes and n_un >= (log.get("votes") or [0])[0] and not conflict:
        rec = {"type": "unanswerable", "reason": f"{n_un} of {n_vote} samples found the data does not answer it"}
    # a zero / empty result is gated because it is almost always a computation that found nothing; but when every
    # valid sample found the same nothing and none found anything, it is the answer (27B on the labelled hard set:
    # 4 of 4 such questions right, "mấy mặt hàng ế" = 0, price change 0.0 %; one such abstain on public)
    if zero_unanimous and rec is None and not cands and n_un < min_votes and len(zeros) >= min_votes \
            and len({vote_key(z) for z in zeros}) == 1:
        rec = zeros[0]
        log["zero_unanimous"] = len(zeros)
    rec = {"id": q["id"], **(rec or {"type": "abstain"})}
    log.update(final=rec, elapsed_s=round(time.time() - t0, 2))
    return rec, log
