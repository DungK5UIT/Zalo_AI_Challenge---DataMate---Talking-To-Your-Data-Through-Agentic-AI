"""Verify a sample by what it computed, then one repair round (E1.1).

A sample whose answer the gate rejects (0, empty, NaN, a share outside 0-100, an "unanswerable" verdict ...) or
whose code still fails after the error repair is usually wrong for a data-reading reason the model cannot see:
a name spelled differently from the question, a period outside the data, hours missing from the timestamps, a
unit the lines do not use. `diagnose()` computes a short deterministic table about exactly those things (names
in the question vs. the data, the resolved periods vs. the data's range, hour distribution for shift questions,
units of the matched goods, the columns of the tables the code used, and the row count after every statement of
the code). `repair()` shows the model its code, its result, the reason and the diagnosis, and asks for corrected
code at temperature 0. The repaired result replaces the sample; it never adds a vote.
"""
import json
import re

from . import entities, hints
from . import ir as IR
from .helpers import unaccent

_SHIFT = re.compile(r"\bca (sang|chieu|toi|dem|ngay)\b|\bbuoi (sang|chieu|toi)\b|\bgio\b|\bkhung gio\b|cao diem")
_UNIT = re.compile(r"\b(kg|ly|phan|lon|chai|thung|hop|vien|goi|tui|bao|kien|m3|m2|met|tan|ta|yen|lit|l|g|gam|"
                   r"cai|chiec|bo|set|cay|cuon|to|dia|suat|combo)\b")
MAX_LINES = 40

# runs inside the executor child (T, L, O, N, P, PR, D, R, G, H, pd, np, AS_OF in scope); prints the diagnosis
_DIAG = r'''
import ast as _ast, io as _io, contextlib as _cl, re as _re
_out = []
def _say(*a):
    if len(_out) < %(max_lines)d:
        _out.append(" ".join(str(x) for x in a)[:220])
def _rows(df):
    return "none" if df is None else len(df)
_tables = {"L": L, "O": O, "N": N, "P": P, "PR": PR, "D": D, "R": R, "G": G}
_names = %(names)r
_periods = %(periods)r
_question = %(question)r
_code = %(code)r
_shift = %(shift)r
# 1. names the question mentions vs. the data
try:
    for t, col, val in _names:
        df = _tables.get(t)
        if df is None or col not in df:
            _say(f"name: {t}.{col} == {val!r}: table or column absent"); continue
        n = int((df[col] == val).sum())
        line = f"name: {t}.{col} == {val!r}: {n} rows"
        if "counts" in df and n:
            line += f", {int(((df[col] == val) & df['counts']).sum())} in counting orders"
        _say(line)
    if not _names and L is not None and "product_name" in L:
        hits = H.find_names(L.product_name.dropna().unique(), _question)
        if hits:
            for h in hits[:3]:
                _say(f"name: L.product_name == {h!r}: {int((L.product_name == h).sum())} rows")
        else:
            words = [w for w in H.unaccent(_question).lower().split() if len(w) >= 3]
            cands = L.product_name.dropna().astype(str).unique().tolist()
            near = [c for c in cands if sum(w in H.unaccent(c).lower() for w in words) >= 2][:5]
            _say(f"name: no product of the question found in L.product_name; nearest: {near}")
except Exception as e:
    _say("name check failed:", type(e).__name__, e)
# 2. periods vs. the data
try:
    if L is not None and "ts" in L and L.ts.notna().any():
        _say(f"data: L.ts from {L.ts.min().date()} to {L.ts.max().date()} ({len(L)} lines, {int(L.counts.sum()) if 'counts' in L else '?'} counting); AS_OF {AS_OF.date()}")
    if N is not None and "ts" in N and N.ts.notna().any():
        _say(f"data: N.ts (purchases) from {N.ts.min().date()} to {N.ts.max().date()} ({len(N)} rows)")
    for phrase, expr in _periods:
        try:
            p = eval(expr)
            s, e = p.start, p.end
            nl = int((L.counts & H.in_period(L.ts, p)).sum()) if L is not None and "ts" in L else "?"
            no = int((O.counts & H.in_period(O.ts, p)).sum()) if O is not None and "ts" in O else "?"
            _say(f"period: '{phrase}' = {expr} -> {s.date()}..{(e - pd.Timedelta(days=1)).date()}: {nl} counting lines, {no} counting orders")
        except Exception as e:
            _say(f"period: '{phrase}' = {expr}: cannot evaluate ({type(e).__name__})")
except Exception as e:
    _say("period check failed:", type(e).__name__, e)
# 3. hours, for shift questions
try:
    if _shift and O is not None and "ts" in O:
        h = O.ts.dt.hour
        _say(f"hours: O.ts has a time of day on {(h != 0).mean():.0%% } of orders; most common hours {h.value_counts().head(6).to_dict()}")
except Exception as e:
    _say("hour check failed:", type(e).__name__, e)
# 4. units of the matched goods
try:
    if L is not None and "unit" in L:
        prods = [v for t, c, v in _names if t == "L" and c == "product_name"]
        for v in prods[:2]:
            u = L.loc[L.product_name == v, [c for c in ("unit", "base_unit", "qty", "qty_base") if c in L]].drop_duplicates(["unit"]).head(3)
            _say(f"units of {v!r}: " + "; ".join(", ".join(f"{k}={r[k]}" for k in u.columns) for _, r in u.iterrows()))
        if %(unit_q)r and not prods:
            _say(f"units in L: unit {L.unit.dropna().unique()[:8].tolist()}" + (f", base_unit {L.base_unit.dropna().unique()[:8].tolist()}" if "base_unit" in L else ""))
except Exception as e:
    _say("unit check failed:", type(e).__name__, e)
# 5. columns of the tables the code used
try:
    for t in [t for t in _tables if _re.search(r"\b%%s\b" %% t, _code)]:
        df = _tables[t]
        _say(f"{t}: " + ("None (the shop has no such table)" if df is None else f"{len(df)} rows, columns {list(df.columns)[:30]}"))
    for name in dict.fromkeys(_re.findall(r"T\[\s*['\"]([^'\"]+)['\"]\s*\]", _code)):
        try:
            _say(f"T[{name!r}]: {len(T[name])} rows, columns {[c for c in T[name].columns if not str(c).endswith('__raw')][:30]}")
        except Exception as e:
            _say(f"T[{name!r}]: {type(e).__name__}: {str(e)[:100]}")
except Exception as e:
    _say("column check failed:", type(e).__name__, e)
# 6. rows after every statement of the code
try:
    tree = _ast.parse(_code)
    g = dict(globals())
    for node in tree.body:
        src = _ast.get_source_segment(_code, node) or ""
        try:
            with _cl.redirect_stdout(_io.StringIO()):
                exec(compile(_ast.Module([node], type_ignores=[]), "<diag>", "exec"), g)
        except Exception as e:
            _say(f"line {node.lineno}: {src.splitlines()[0][:80]} -> {type(e).__name__}: {str(e)[:120]}")
            break
        if isinstance(node, (_ast.Assign, _ast.AugAssign, _ast.AnnAssign)):
            targets = node.targets if isinstance(node, _ast.Assign) else [node.target]
            for tg in targets:
                if isinstance(tg, _ast.Name) and tg.id in g:
                    v = g[tg.id]
                    if isinstance(v, pd.DataFrame):
                        _say(f"line {node.lineno}: {tg.id} = DataFrame {len(v)} rows")
                    elif isinstance(v, pd.Series) and v.dtype == bool:
                        _say(f"line {node.lineno}: {tg.id} = mask, {int(v.sum())} of {len(v)} True")
                    elif isinstance(v, pd.Series):
                        _say(f"line {node.lineno}: {tg.id} = Series {len(v)} values" + (f", sum {v.sum()}" if pd.api.types.is_numeric_dtype(v) else ""))
                    elif isinstance(v, (int, float)) and not isinstance(v, bool):
                        _say(f"line {node.lineno}: {tg.id} = {v}")
except Exception as e:
    _say("trace failed:", type(e).__name__, e)
print("\n".join(_out))
ANSWER = {"type": "string", "answer": "diagnosis"}
'''


def flagged(rec, why, err):
    """Why this sample should be verified: the gate's reason, or the error its code still raised."""
    if rec is None:
        return ("code error: " + err[-300:]) if err else "no valid answer"
    return why


def diagnose(code, question, biz, calendar_path, as_of, executor_run):
    """The diagnosis text (<= MAX_LINES lines) for `code` written for `question` on shop `biz`."""
    names = [(t, c, v) for t, c, v in entities.find(question, biz.get("vocab"))]
    periods = [(phrase, expr.split("  (")[0].strip()) for phrase, expr in hints.time_hints(question)]
    u = unaccent(question).lower()
    snippet = _DIAG % {"max_lines": MAX_LINES, "names": names, "periods": periods, "question": question,
                       "code": code, "shift": bool(_SHIFT.search(u)), "unit_q": bool(_UNIT.search(u))}
    ans, out, err = executor_run(snippet, biz["pickle"], calendar_path, as_of, semantic_path=biz.get("semantic"))
    if ans is None:
        return f"(diagnosis failed: {err[-300:]})"
    return out.strip()[-4000:]


def repair_prompt(code, result, reason, diag):
    return (f"Your code ran and set ANSWER = {json.dumps(result, ensure_ascii=False)[:300]}, which is rejected: "
            f"{reason}.\nIn this data such a result almost always means the code read the wrong thing: a name "
            f"spelled differently from the question, the wrong period or table, a filter that matches nothing, "
            f"hours missing from a timestamp. A deterministic check of what your code touched:\n```\n{diag}\n```\n"
            f"Your code:\n```python\n{code}\n```\n"
            "Fix the code where the check shows the mismatch (use the names, columns and periods it reports). "
            "If the check shows the data really has no such records, keep the honest answer. "
            "Output only the corrected ```python code block that sets ANSWER.")


def repair(llm, msgs, code, result, reason, diag, seed):
    """One repair round at temperature 0; returns the model's reply."""
    convo = list(msgs) + [{"role": "assistant", "content": f"```python\n{code}\n```"},
                          {"role": "user", "content": repair_prompt(code, result, reason, diag)}]
    return llm.chat(convo, temperature=0.0, seed=seed)


# --- V2: checks of a program's IR against what the question asks (flag --ir-check) ---------------------------------
# One table, one row per error family: (name, question pattern on the normalised question, check on the IR that
# returns True when the program does what the pattern requires). A sample whose program fails a check is a
# violation: its vote is weighed down (never removed) and the reason logged. Rules were kept or dropped by their
# precision against the train labels (scripts/ir_check_eval.py; a rule that flags right samples > 20 % is dropped).
_COUNT_AGGS = {"len", "nunique", "count", "size", "value_counts", "count_true"}
_RANK_AGGS = {"idxmax", "idxmin", "nlargest", "nsmallest", "max", "min"}
_UNITS = (r"kg|ly|phan|lon|chai|thung|hop|vien|goi|tui|bao|kien|lit|cai|chiec|bo|cay|cuon|suat|combo|vi|tuyp|"
          r"ket|loc|bich|cuon|mieng|cap|doi|tam|bao|can|binh|lo|ong")
_PACKS = r"thung|hop|ket|loc|kien|bao|vi|bich|loc"
_ASK = r"(?:bao nhieu|bao nheiu|bnhieu|bnhiu|bn|may|tong cong|tong so|so)"
_NOT_ASK = r"(?! (?:nhieu|nhiu|nheiu|tram))"  # "tổng cộng bao nhiêu", "bao nhiêu phần trăm" name no unit
_ENDPOINTS = {"today", "day", "up_to"}  # "đến hết hôm nay" closes a period another hint opens


_COUNT_Q = re.compile(r"\b(?:bao nhieu|bao nheiu|bnhieu|bnhiu|bn|may|so|tong so) (?:don|dh|hoa don|khach|luot|lan"
                      r"|phieu|xe(?! \d)|mat hang|san pham|ngay|nguoi)\b")  # "mấy xe 4m3" is a unit


def _number(r):
    """The program answers with a number (a count or an amount; not a share, a name or a list)."""
    return r["answer_type"] == ["number"]


def _has_count(r):
    return any(a[0] in _COUNT_AGGS for a in r["aggs"]) or "unsold" in r["helpers"]


def _has_sum(r):
    return any(a[0] in ("sum", "mean", "median") for a in r["aggs"]) or bool(set(r["helpers"]) & IR.MONEY_HELPERS)


def _has_qty(r):
    return bool(r["unit"]["qty"] or r["unit"]["convert"] or r["unit"]["unit_filters"]) or \
        bool({"stock_at", "stock_all", "split_units", "unit_factor"} & set(r["helpers"])) or \
        any(a[2] in ("stock", "remaining") for a in r["aggs"])


def _has_neg(r):
    return any(f[4] for f in r["filters"]) or any(f[2] == "isna" for f in r["filters"]) or "unsold" in r["helpers"]


def _has_rank(r):
    return bool(r["sort"]) or any(a[0] in _RANK_AGGS for a in r["aggs"])


def _hinted_helpers(question):
    """H period helpers the time hints of the question name ({'this_month'} for 'tháng này')."""
    hs = {h for _, e in hints.time_hints(question) for h in re.findall(r"\bH\.(\w+)\(", e.split("  (")[0])}
    return hs - _ENDPOINTS if hs - _ENDPOINTS else hs


IR_RULES = [
    ("negation", re.compile(r"\b(?:khong (?:tinh|ke|mua|ban|co don|phat sinh|quay lai)|ngoai tru|tru (?:di )?(?:cac|nhung"
                            r"|don|hang|mon)|chua (?:tung )?(?:mua|ban|quay|thanh toan|tra))\b"),
     _has_neg, "the question excludes something but no filter of the program is negated"),
    ("unit count", re.compile(rf"\b{_ASK} (?:{_UNITS})\b{_NOT_ASK}"), _has_qty,
     "the question counts goods in a unit but the program reads no quantity, conversion or unit"),
    ("pack unit", re.compile(rf"\b{_ASK} (?:{_PACKS})\b{_NOT_ASK}"),
     lambda r: not _number(r) or r["unit"]["convert"] or bool(r["unit"]["unit_filters"])
     or "qty_base" not in r["unit"]["qty"],
     "the question counts packs but the program sums base units without a conversion or a unit filter"),
    ("count", _COUNT_Q, lambda r: not _number(r) or _has_count(r),
     "the question counts orders / customers / items but the program counts nothing"),
    ("money", re.compile(r"\b(?:bao nhieu tien|bnhieu tien|bn tien|doanh thu|dthu|doanh so|tien hang|chi tieu|loi nhuan"
                         r"|tien von|tien no|con no)\b"),
     _has_sum, "the question asks an amount of money but the program sums nothing"),
    ("period", None, None, "the program does not use the H period helper the time hint names"),
    # "ít nhất 3 đơn" is a threshold, not a rank
    ("rank", re.compile(r"\b(?:xep hang|top \d+|nhieu nhat|nhiu nhat|cao nhat|it nhat(?! (?:\d|mot|hai|ba|bon|nam))"
                        r"|thap nhat|lon nhat|nho nhat|chay nhat|dan dau)\b"), _has_rank,
     "the question asks for the top / most but the program neither sorts nor picks a maximum"),
]
# the money words name the measure only when the question does not count something else ("mấy đơn có doanh thu ≥ X")
# and the answer is an amount (not "khách chi tiêu nhiều nhất" = a name)
_MONEY_ONLY_IF = (lambda u, r: _number(r) and not _COUNT_Q.search(u))


def ir_check(question, ir_rec, rules=None):
    """[(rule name, reason)] of the checks the program's IR (datamate.ir.extract) fails for `question`.

    rules: names of the rules to apply (default all). A program without an IR is never flagged here."""
    if not ir_rec.get("ok"):
        return []
    u = hints._normalise(question)
    out = []
    for name, pat, ok, why in IR_RULES:
        if rules is not None and name not in rules:
            continue
        if name == "period":
            missing = _hinted_helpers(question) - IR.period_helpers(ir_rec)
            if missing:
                out.append((name, f"{why}: H.{', H.'.join(sorted(missing))}"))
        elif name == "money" and not _MONEY_ONLY_IF(u, ir_rec):
            continue
        elif pat.search(u) and not ok(ir_rec):
            out.append((name, why))
    return out
