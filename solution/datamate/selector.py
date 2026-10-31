"""Execution-grounded answer selection (experiment E2): when the sampled programs disagree, the same LLM reads the
distinct executed answers with one program each and picks one of them or abstains.

It never writes or runs code and never produces an answer that no program produced: its reply is only a letter.
An unreadable reply keeps the vote's decision.
"""
import json
import re

from .agent import month_answer, normalise, suspicious, vote_key

_CHOICE = re.compile(r"CHOICE:\s*\[?([A-Z]|ABSTAIN)\]?\s*\.?\s*$", re.I)
_MAX_GROUPS = 4
_MAX_CODE = 2500
_MAX_ANSWER = 600
_MAX_STDOUT = 400


def groups(attempts, question):
    """Distinct valid executed answers: [(record, count, code, stdout)], most frequent first, then first seen.

    A valid answer is one the vote would count: it ran without error, normalises to its type and passes the gates.
    """
    seen = {}
    for a in attempts or []:
        if a.get("error") or a.get("answer") is None:
            continue
        rec = normalise(a["answer"])
        rec = month_answer(rec, question) if rec is not None else None
        if rec is None or suspicious(rec, question):
            continue
        key = vote_key(rec)
        if key in seen:
            seen[key][1] += 1
        else:
            seen[key] = [rec, 1, a.get("code") or "", a.get("stdout") or ""]
    order = list(seen)
    return [tuple(seen[k]) for k in sorted(order, key=lambda k: (-seen[k][1], order.index(k)))]


def route(grps, min_votes):
    """Why the selector should look at this question, or None when the vote is decisive.

    Decisive: the leader reaches min_votes and at most one sample disagrees with it.
    """
    if not grps:
        return None  # nothing to choose from
    lead = grps[0][1]
    others = sum(g[1] for g in grps[1:])
    if lead < min_votes:
        return "vote abstains"
    if others >= 2:
        return "split vote"
    return None


def _show(rec):
    s = json.dumps({"type": rec["type"], "answer": rec.get("answer")}, ensure_ascii=False, default=str)
    return s if len(s) <= _MAX_ANSWER else s[:_MAX_ANSWER] + " …(cut)"


def prompt(grps, n_samples):
    """The selector's turn, sent after the generation prompt (same system + user messages: shared prefix cache)."""
    parts = [f"Independent attempts wrote programs for this question. They ran without error and passed the format "
             f"checks, but their answers differ. Below are the distinct answers, each with one program that produced "
             f"it, what it printed, and how many of the {n_samples} attempts produced it.\n"]
    for label, (rec, n, code, out) in zip("ABCD", grps[:_MAX_GROUPS]):
        code = code if len(code) <= _MAX_CODE else code[:_MAX_CODE] + "\n# …(cut)"
        parts.append(f"## [{label}] answer: {_show(rec)}   ({n} of {n_samples} attempts)\n```python\n{code}\n```\n"
                     f"printed: {out.strip()[-_MAX_STDOUT:] or '(nothing)'}\n")
    parts.append(
        "Decide which answer is correct for the question under the rulebook. How many attempts agree is NOT "
        "evidence: attempts often repeat the same mistake. Check each program against the question word by word: "
        "the period, every filter the question names (product, group, channel, customer, staff), valid orders only, "
        "the measure asked (revenue, quantity, number of orders, share), the unit, and the answer type and format. "
        "The time hints of the question prompt (the H call given for each time phrase) are authoritative: a program "
        "whose period differs from them is wrong, even when you read the phrase differently (a hint is never a misparse "
        "to be corrected here: chat abbreviations are resolved by the hints, not by you). "
        "Facts about the data (a product's base unit, a conversion factor, which values a column holds) come only "
        "from what a program printed or from the shop profile, never from a product's name or your assumption: a "
        "conversion no program verified is a reason to prefer the program without it. "
        "If no answer is clearly right, or the data cannot answer the question, choose ABSTAIN: a wrong answer "
        "costs a point, abstaining costs nothing.\n\n"
        "Compare them in at most 150 words, then end with one line exactly like:\nCHOICE: <letter or ABSTAIN>")
    return "\n".join(parts)


def parse(reply, n_groups):
    """'A'..'D' (an index) or 'ABSTAIN', or None when the reply does not end with a valid choice."""
    text = reply.rpartition("</think>")[2] if "</think>" in reply else reply
    lines = [x.strip().strip("*`") for x in text.strip().splitlines() if x.strip()]
    m = _CHOICE.search(lines[-1]) if lines else None
    if not m:
        return None
    c = m[1].upper()
    if c == "ABSTAIN":
        return c
    i = ord(c) - ord("A")
    return i if i < min(n_groups, _MAX_GROUPS) else None


ROUTES = ("vote abstains", "split vote")


def select(llm, messages, attempts, question, n_samples, min_votes, max_tokens=700, routes=ROUTES):
    """(record or None for abstain, log). Not routed (or routed for a reason outside `routes`) or an invalid reply:
    the vote decides, as without E2."""
    grps = groups(attempts, question)
    vote = None
    if grps and grps[0][1] >= min_votes:
        vote = grps[0][0]
    why = route(grps, min_votes)
    why = why if why in routes else None
    log = {"routed": why, "groups": [[_show(g[0]), g[1]] for g in grps]}
    if not why:
        return vote, log
    msgs = list(messages) + [{"role": "assistant", "content": "(programs written)"},
                             {"role": "user", "content": prompt(grps, n_samples)}]
    reply = llm.chat(msgs, max_tokens=max_tokens, temperature=0.0, seed=0)
    choice = parse(reply, len(grps))
    log.update(reply=reply, choice=choice)
    if choice is None:
        log["fallback"] = "invalid reply: vote decides"
        return vote, log
    return (None if choice == "ABSTAIN" else grps[choice][0]), log


def baseline(attempts, question, min_votes):
    """The vote's decision from the same groups (equals rebuild_submission.decide on unpooled logs)."""
    grps = groups(attempts, question)
    return grps[0][0] if grps and grps[0][1] >= min_votes else None
