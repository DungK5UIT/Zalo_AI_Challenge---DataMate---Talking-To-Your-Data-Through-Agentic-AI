"""Offline scorer that follows the competition matching rules (Evaluation section + rulebook §9).

Usage: python -m datamate.score <answers.jsonl> <submission.jsonl> [--by-type] [--by-biz <questions.jsonl>]
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict

_EPS = 1e-6


def norm_str(s):
    """NFC, lowercase, non letter/digit/space -> space, collapse whitespace. Diacritics are kept."""
    s = unicodedata.normalize("NFC", str(s)).lower()
    s = "".join(ch if (ch.isalnum() or ch.isspace()) else " " for ch in s)
    return " ".join(s.split())


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _num_eq(pred, ref):
    return _is_num(pred) and abs(pred - ref) <= _EPS


def _str_eq(pred, ref, aliases=()):
    if not isinstance(pred, str):
        return False
    p = norm_str(pred)
    return any(p == norm_str(r) for r in [ref, *aliases])


def _cell_eq(pred, ref, aliases=()):
    return _num_eq(pred, ref) if _is_num(ref) else _str_eq(pred, ref, aliases)


def _table_eq(pred, ref, aliases):
    if not (isinstance(pred, dict) and isinstance(pred.get("columns"), list) and isinstance(pred.get("rows"), list)):
        return False
    rc, pc = ref["columns"], pred["columns"]
    if len(rc) != len(pc) or len(ref["rows"]) != len(pred["rows"]):
        return False
    by_name = sorted(map(norm_str, rc)) == sorted(map(norm_str, pc))
    order = [list(map(norm_str, pc)).index(norm_str(c)) for c in rc] if by_name else list(range(len(rc)))
    unused = list(range(len(pred["rows"])))
    for i, rrow in enumerate(ref["rows"]):  # rows compared as a set
        al = aliases[i] if aliases and i < len(aliases) else []
        hit = None
        for j in unused:
            prow = pred["rows"][j]
            if isinstance(prow, list) and len(prow) == len(rrow) and all(
                    _cell_eq(prow[order[k]], rrow[k], al if k == 0 else ()) for k in range(len(rrow))):
                hit = j
                break
        if hit is None:
            return False
        unused.remove(hit)
    return True


def is_correct(pred, ref):
    t = ref["type"]
    if pred.get("type") != t:
        return False
    if t == "unanswerable":
        return True
    p, r, al = pred.get("answer"), ref["answer"], ref.get("alias") or []
    if t == "number":
        return _num_eq(p, r)
    if t == "percent":
        return _is_num(p) and round(p, 2) == round(r, 2)
    if t == "string":
        return _str_eq(p, r, al)
    if t == "date":
        return isinstance(p, str) and p == r
    if t == "boolean":
        return isinstance(p, bool) and p == r
    if t == "list":
        return isinstance(p, list) and len(p) == len(r) and all(
            _cell_eq(p[i], r[i], al[i] if i < len(al) else ()) for i in range(len(r)))
    if t == "table":
        return _table_eq(p, r, al)
    return False


def score(pred, ref):
    """+1 correct, 0 abstain or missing, -1 wrong."""
    if pred is None or pred.get("type") in (None, "abstain"):
        return 0
    return 1 if is_correct(pred, ref) else -1


def _load(path):
    with open(path, encoding="utf-8") as f:
        return {x["id"]: x for x in map(json.loads, filter(str.strip, f))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("answers")
    ap.add_argument("submission")
    ap.add_argument("--only-submitted", action="store_true", help="score only ids present in the submission")
    ap.add_argument("--questions", help="questions.jsonl, to break down by business")
    args = ap.parse_args()
    ref, sub = _load(args.answers), _load(args.submission)
    ids = [i for i in ref if i in sub] if args.only_submitted else list(ref)
    qs = _load(args.questions) if args.questions else {}
    agg = defaultdict(lambda: [0, 0, 0])  # correct, abstain, wrong
    for i in ids:
        s = score(sub.get(i), ref[i])
        for key in ("ALL", "type:" + ref[i]["type"], "biz:" + qs.get(i, {}).get("business_id", "?") if qs else None):
            if key:
                agg[key][{1: 0, 0: 1, -1: 2}[s]] += 1
    print(f"{'group':<22}{'n':>6}{'PA':>9}{'correct':>9}{'abstain':>9}{'wrong':>7}")
    for key in sorted(agg, key=lambda k: (k != "ALL", k)):
        c, a, w = agg[key]
        n = c + a + w
        print(f"{key:<22}{n:>6}{(c - w) / n:>9.4f}{c:>9}{a:>9}{w:>7}")


if __name__ == "__main__":
    main()
