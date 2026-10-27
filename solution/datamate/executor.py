"""Run LLM-generated code in a separate Python process with a timeout.

The child loads the cached tables, executes the code with T / AS_OF / CAL / H / pd / np in scope and
prints the ANSWER variable as JSON after a marker line. Anything the code prints is returned too,
so a failed attempt can be shown back to the LLM.
"""
import json
import os
import subprocess
import sys

MARK = "@@ANSWER@@"
_CHILD = r'''
import json, pickle, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from datamate import helpers as H
import re

if not hasattr(pd.DataFrame, "append"):  # removed in pandas 2; models still write it
    pd.DataFrame.append = lambda self, other, ignore_index=False, **kw: pd.concat(
        [self, pd.DataFrame([other]) if isinstance(other, dict) else other], ignore_index=ignore_index)

def _tkey(name):
    name = H.unaccent(str(name).split("::")[0]).lower()
    return re.sub(r"[^a-z0-9*]", "", re.sub(r"\.(xlsx|xlsm|xls|csv|sqlite3?|db)$", "", name))

class Tables(dict):
    """Table lookup that forgives case, accents, extension and the `::sheet` suffix (the README names files)."""
    def __missing__(self, key):
        k = _tkey(key)
        hits = [n for n in self if _tkey(n) == k] or [n for n in self if k and (k in _tkey(n) or _tkey(n) in k)]
        if len(hits) == 1:
            return dict.__getitem__(self, hits[0])
        raise KeyError(f"table {key!r} not found; tables are: {list(self)}")
    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

job = json.loads(sys.stdin.read())
with open(job["pickle"], "rb") as f:
    T = Tables(pickle.load(f))
CAL = pd.read_csv(job["calendar"], parse_dates=["date"])
AS_OF = pd.Timestamp(job["as_of"])
g = {"T": T, "CAL": CAL, "AS_OF": AS_OF, "H": H, "pd": pd, "np": np}
try:
    exec(compile(job["code"], "<agent>", "exec"), g)
except KeyError:
    # after the traceback (the error text is cut from the front), show the real names so the repair can fix a guess
    import traceback
    traceback.print_exc()
    for n, df in T.items():
        sys.stderr.write(f"T[{n!r}] columns: {[c for c in df.columns if not str(c).endswith('__raw')]}\n")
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


def run(code, pickle_path, calendar_path, as_of, timeout=120):
    """Return (answer_or_None, stdout_text, error_text)."""
    job = json.dumps({"pickle": pickle_path, "calendar": calendar_path, "as_of": as_of, "code": code})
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
