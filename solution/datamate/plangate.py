"""P1 — which questions are "hard" enough for the planner, decided after samples 0-2 of the ordinary prompt.

No labels, no ids: only what the first three samples did and what the question looks like. A question is routed
to the planner when any of these holds:
- disagree: the three samples do not all give the same valid answer (a failed or gated sample counts as disagreeing);
- error: a sample's last attempt still failed (code error / invalid ANSWER);
- gated: a sample's answer was rejected by the deterministic gate (zero, empty, unanswerable verdict, ...);
- ambiguous: the question contains a word with two readings (placeholder list until N1 normalize.py lands);
- raw_tables: the shop has no standard tables (the model works on the raw files);
- ir: the majority answer's IR violates a V2 check (only when ir.py / verify --ir-check exist; passed in by the caller).
"""
import re

from .helpers import unaccent

# words with two readings in chat Vietnamese: "k" (không / nghìn), "th nay" (tháng này / thứ này), "lai gop" (lãi gộp
# / lãi góp), "tien lai" (tiền lãi / tiền lời), "ca" (ca sáng / cả) before a shift word is fine - kept minimal
AMBIGUOUS = re.compile(r"\bk\b|\bth nay\b|\blai gop\b|\btien lai\b|\bgop\b")
SEEDS = (0, 1, 2)


def sample_records(attempt_logs, question, seeds=SEEDS):
    """{seed: (valid ungated record or None, failed, gate reason)} from a run log's attempts (verify rounds skipped)."""
    from .agent import month_answer, normalise, suspicious  # agent imports this module

    by = {}
    for a in attempt_logs or []:
        if "verify" in a:
            continue
        by.setdefault(a.get("seed"), []).append(a)
    out = {}
    for s in seeds:
        logs = by.get(s)
        if not logs:
            out[s] = (None, True, None)
            continue
        last = logs[-1]
        failed = bool(last.get("error")) or last.get("answer") is None
        rec = None if failed else month_answer(normalise(last.get("answer")), question)
        failed = failed or rec is None
        why = suspicious(rec, question) if rec is not None else None
        out[s] = (None if why else rec, failed, why)
    return out


def reasons(samples, question, raw_tables=False, ir_violation=False):
    """The gate reasons that fire for a question; empty list = easy question, planner not used."""
    from .agent import vote_key  # agent imports this module

    rs = []
    keys = [vote_key(r) for r, _, _ in samples.values() if r is not None]
    if len(keys) < len(samples) or len(set(keys)) != 1:
        rs.append("disagree")
    if any(failed for _, failed, _ in samples.values()):
        rs.append("error")
    if any(why for _, _, why in samples.values()):
        rs.append("gated")
    if AMBIGUOUS.search(unaccent(question or "").lower()):
        rs.append("ambiguous")
    if raw_tables:
        rs.append("raw_tables")
    if ir_violation:
        rs.append("ir")
    return rs


def should_plan(attempt_logs, question, raw_tables=False, ir_violation=False):
    """True when the planner should write the prompt of samples 3-5."""
    return bool(reasons(sample_records(attempt_logs, question), question, raw_tables, ir_violation))
