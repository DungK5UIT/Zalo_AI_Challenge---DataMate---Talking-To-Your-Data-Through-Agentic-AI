"""Run LLM-generated code in a separate Python process with a timeout.

The child loads the cached tables, executes the code with T / AS_OF / CAL / H / pd / np in scope and
prints the ANSWER variable as JSON after a marker line. Anything the code prints is returned too,
so a failed attempt can be shown back to the LLM.
"""
import json
import os
import re
import subprocess
import sys

MARK = "@@ANSWER@@"
_CHILD = r'''
import json, pickle, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from datamate import helpers as H
H.install_period_comparisons()
import re

if not hasattr(pd.DataFrame, "append"):  # removed in pandas 2; models still write it
    pd.DataFrame.append = lambda self, other, ignore_index=False, **kw: pd.concat(
        [self, pd.DataFrame([other]) if isinstance(other, dict) else other], ignore_index=ignore_index)

_contains = pd.core.strings.accessor.StringMethods.contains
def _contains_na_false(self, pat, case=True, flags=0, na=False, regex=True):  # blank cells must not break a mask
    return _contains(self, pat, case=case, flags=flags, na=na, regex=regex)
pd.core.strings.accessor.StringMethods.contains = _contains_na_false

from datamate.tables import Tables

job = json.loads(sys.stdin.read())
with open(job["pickle"], "rb") as f:
    T = Tables(pickle.load(f))
CAL = pd.read_csv(job["calendar"], parse_dates=["date"])

import os
def _from_T(read):  # code that opens a shop file by name gets the already cleaned table instead
    def wrapped(path, *a, sheet_name=0, **kw):
        if isinstance(path, str) and not os.path.exists(path):
            name = os.path.basename(path)
            if isinstance(sheet_name, str):
                name = name + "::" + sheet_name
            if "calendar" in name.lower():
                return CAL.copy()
            return T[name].copy()
        return read(path, *a, **kw) if read is pd.read_csv else read(path, *a, sheet_name=sheet_name, **kw)
    return wrapped
pd.read_csv, pd.read_excel = _from_T(pd.read_csv), _from_T(pd.read_excel)
AS_OF = pd.Timestamp(job["as_of"])
S = {}
if job.get("semantic"):
    with open(job["semantic"], "rb") as f:
        S = pickle.load(f) or {}
L, O, X, P, N = S.get("lines"), S.get("orders"), S.get("extras"), S.get("payments"), S.get("purchases")
def _up_to_today(df):  # deliveries / warranty visits / expenses after today have not happened (the model joins
    if df is None or "ts" not in df:  # these side books without a date filter: "đã giao từ 2 đợt" counted future rounds)
        return df
    return df[df["ts"].isna() | (df["ts"] < AS_OF.normalize() + pd.Timedelta(days=1))].reset_index(drop=True)
S = {**S, "warranty": _up_to_today(S.get("warranty")), "expenses": _up_to_today(S.get("expenses")),
     "deliveries": _up_to_today(S.get("deliveries"))}
g = {"T": T, "CAL": CAL, "AS_OF": AS_OF, "H": H, "pd": pd, "np": np, "L": L, "O": O, "X": X, "P": P, "N": N,
     "PR": S.get("prices"), "D": S.get("deliveries"), "R": S.get("repairs"),
     "G": S.get("installments"), "K": S.get("stock"), "U": S.get("conversions"), "LOT": S.get("lots"),
     "W": S.get("warranty"), "E": S.get("expenses")}
def _mixed_ops(code):
    """(line no, line) of the first line that mixes & and | outside parentheses: `a & (b) | (c)` is `(a & b) | c`."""
    for ln, line in enumerate(code.splitlines(), 1):
        s = re.sub(r"(['\"]).*?\1", "", line).split("#")[0]
        depth, ops = 0, set()
        for ch in s:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch in "&|" and depth == 0:
                ops.add(ch)
        if ops == {"&", "|"}:
            return ln, line.strip()
    return None
if not job.get("no_precedence_check"):
    hit = _mixed_ops(job["code"])
    if hit:
        sys.stderr.write(f"PrecedenceError: line {hit[0]} mixes & and | at the same level: {hit[1]!r}. Python reads "
                         "`a & b | c` as `(a & b) | c`, so every row of c is added to the mask. Put the | alternative in "
                         "parentheses, or use .isin([...]) for one column.\n")
        sys.exit(1)
_code_nc = "\n".join(re.sub(r"(['\"]).*?\1", "", l).split("#")[0] for l in job["code"].splitlines())  # no strings / comments
if not job.get("no_month_check") and re.search(r"\.dt\.month\s*(==|\.isin)", _code_nc) and ".dt.year" not in _code_nc:
    sys.stderr.write("MonthOnly: filtering by .dt.month without .dt.year takes that month of EVERY year. Filter the "
                     "date column with H.in_period(<col>, H.month(<year>, <month>)) (or H.quarter / H.year).\n")
    sys.exit(1)
_QUAL_COLS = ("size_label", "model", "product_type", "group", "channel", "payment_method", "supplier", "brand")
def _missing_qualifier(code, question):
    """(frame, col, value) when the question names a value of a categorical column the program never looks at
    ("sữa bột số 4" without size_label, "xe Air Blade" without R.model): the student drops such qualifiers."""
    qk = " " + (H.name_key(question) or "") + " "
    if not qk.strip():
        return None
    lits = [H.name_key(m.group(2)) or "" for m in re.finditer(r"(['\"])(.+?)\1", code)]
    for frame in ("L", "O", "X", "N", "R", "W"):
        df = g.get(frame)
        if not isinstance(df, pd.DataFrame):
            continue
        for col in _QUAL_COLS:
            if col not in df or col in code or col.split("_")[-1] in code:
                continue
            for v in pd.unique(df[col].dropna().astype(str)):
                k = H.name_key(v) or ""
                # one short word unaccents into everyday words ('trà' -> 'tra' = 'trả nợ'): two words or >= 4 letters
                if (len(k) < 4 and " " not in k) or k.isdigit() or len(k.split()) > 4 or " " + k + " " not in qk:
                    continue
                if any(k in l for l in lits):
                    continue
                return frame, col, v
    return None
if not job.get("no_qualifier_check"):
    hit = _missing_qualifier(job["code"], job.get("question") or "")
    if hit:
        sys.stderr.write(f"QualifierMissing: the question names {hit[2]!r}, a value of {hit[0]}.{hit[1]}, but the program "
                         f"never filters on {hit[0]}.{hit[1]}. Add `& ({hit[0]}.{hit[1]} == {hit[2]!r})` to the mask (keep "
                         f"the other filters), unless the question clearly means all values of that column.\n")
        sys.exit(1)
if not job.get("no_fee_check") and isinstance(g.get("L"), pd.DataFrame) and "fee" in g["L"] and bool(g["L"]["fee"].any()) \
        and "fee" not in _code_nc and re.search(r"groupby\(\s*\[?\s*['\"]product_(?:key|name)|product_(?:key|name)\.nunique\(", job["code"]):
    sys.stderr.write(f"FeeLines: L holds {int(g['L']['fee'].sum())} fee lines (service / shipping fees): they are part of "
                     "revenue but NOT products. Rank or count products on L[~L.fee] (keep L.counts and the period).\n")
    sys.exit(1)
try:
    exec(compile(job["code"], "<agent>", "exec"), g)
except KeyError:
    # after the traceback (the error text is cut from the front), show the real names so the repair can fix a guess
    import traceback
    traceback.print_exc()
    for n, df in T.items():
        sys.stderr.write(f"T[{n!r}] columns: {[c for c in df.columns if not str(c).endswith('__raw')]}\n")
    sys.exit(1)
def _zero(a):  # the answers the gate would reject anyway (0, [], no rows)
    v = a.get("answer") if isinstance(a, dict) else None
    if isinstance(v, (list, tuple, np.ndarray)):  # never `v == []`: a numpy number compares to an empty array
        return len(v) == 0
    if isinstance(v, (bool, np.bool_)):
        return False
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v) == 0
    return isinstance(v, dict) and not v.get("rows")
_NAME_COLS = {"product_name", "customer_name", "supplier", "staff_name", "staff", "model", "channel", "payment_method",
              "group", "mechanic", "plate", "product_code", "brand", "size_label", "product_type", "customer_group",
              "jobs", "unit", "base_unit", "active_ingredient", "status", "method"}
if not job.get("no_literal_check") and _zero(g.get("ANSWER")):
    for m in re.finditer(r"\b([A-Za-z_]\w*)\s*(?:\[\s*['\"](\w+)['\"]\s*\]|\.(\w+))\s*(?:==|!=)\s*(['\"])(.+?)\4", job["code"]):
        frame, col, lit = m.group(1), m.group(2) or m.group(3), m.group(5)
        df = g.get(frame)
        if col not in _NAME_COLS or not isinstance(df, pd.DataFrame) or col not in df:
            continue
        vals = df[col].dropna().astype(str)
        if (vals == lit).any():
            continue
        key = H.name_key(lit) or ""
        close = H.find_names(vals.unique(), lit) or [v for v in vals.unique() if key and key in (H.name_key(v) or "")]
        sys.stderr.write(f"LiteralMismatch: {lit!r} is not a value of {frame}.{col} (the comparison matched no row, so "
                         f"the answer came out 0 / empty)." + (f" Values that match it: {list(close)[:5]}." if len(close) else
                         f" Values of {frame}.{col} look like: {list(vals.unique()[:8])}.") +
                         f" Match names with H.find_names({frame}.{col}.unique(), '<the words of the question>') "
                         f"or H.name_key, never with a typed literal.\n")
        sys.exit(1)
def _key_answer(a):
    """(value, frame, key col, name col) when a string answer is a customer / product KEY and not a name."""
    v = a.get("answer") if isinstance(a, dict) else None
    vals = [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
    for frame in ("O", "L"):
        df = g.get(frame)
        if not isinstance(df, pd.DataFrame) or not vals:
            continue
        for key_col, name_col in (("customer_key", "customer_name"), ("product_key", "product_name")):
            if key_col in df and name_col in df:
                keys = set(df[key_col].dropna().astype(str)); names = set(df[name_col].dropna().astype(str))
                for x in vals:
                    if x in keys and x not in names:
                        return x, frame, key_col, name_col
    return None
if not job.get("no_key_check"):
    hit = _key_answer(g.get("ANSWER"))
    if hit:
        sys.stderr.write(f"KeyAnswer: {hit[0]!r} is a value of {hit[1]}.{hit[2]} (the matching key), not a name. "
                         f"Answer with {hit[1]}.{hit[3]} of the same rows (group by the key, report the name).\n")
        sys.exit(1)
def conv(o):
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return float(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, (pd.Timestamp,)): return o.strftime("%Y-%m-%d")
    if isinstance(o, np.ndarray): return o.tolist()
    raise TypeError(f"cannot serialise {type(o).__name__}")
print("''' + MARK + r'''" + json.dumps(g.get("ANSWER"), default=conv, ensure_ascii=False))
'''


_PAIR = {"(": ")", "[": "]", "{": "}"}
_MISMATCH = re.compile(r"closing parenthesis '([\)\]\}])' does not match opening parenthesis '([\(\[\{])'")


def fix_brackets(code, tries=3):
    """The code with a missing closing bracket put back: `[[a, 1], [b, 2]}}` (one `]` short, a frequent slip on the ANSWER
    line) becomes `[[a, 1], [b, 2]]}}`. Only the mismatch Python reports is repaired, at the reported spot; anything else
    is returned unchanged (and fails as before)."""
    for _ in range(tries):
        try:
            compile(code, "<agent>", "exec")
            return code
        except SyntaxError as e:
            m = _MISMATCH.search(str(e.msg or ""))
            if not m or not e.lineno or not e.offset:
                return code
            lines = code.split("\n")
            ln = lines[e.lineno - 1]
            col = e.offset - 1
            if col < 0 or col >= len(ln) or ln[col] != m.group(1):
                return code
            lines[e.lineno - 1] = ln[:col] + _PAIR[m.group(2)] + ln[col:]
            code = "\n".join(lines)
    return code


def run(code, pickle_path, calendar_path, as_of, timeout=120, semantic_path=None, question=None):
    """Return (answer_or_None, stdout_text, error_text). `semantic_path`: pickle of semantic.build() (L / O / X);
    `question`: its text, for the checks that compare the program with the words of the question."""
    code = fix_brackets(code)
    job = json.dumps({"pickle": pickle_path, "calendar": calendar_path, "as_of": as_of, "code": code,
                      "semantic": semantic_path, "question": question or ""})
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        p = subprocess.run([sys.executable, "-c", _CHILD], input=job, capture_output=True, text=True,
                           encoding="utf-8", timeout=timeout, cwd=root, env=env)
    except subprocess.TimeoutExpired:
        return None, "", f"TimeoutError: code ran longer than {timeout}s"
    out, err = p.stdout, p.stderr
    if MARK in out:
        head, _, tail = out.rpartition(MARK)
        try:
            return json.loads(tail.strip()), head[-3000:], ""
        except json.JSONDecodeError as e:
            return None, head[-3000:], f"ANSWER not JSON: {e}"
    return None, out[-3000:], (err or "no ANSWER produced")[-6000:]
