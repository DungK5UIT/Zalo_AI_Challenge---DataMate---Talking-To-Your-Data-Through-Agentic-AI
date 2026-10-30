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
