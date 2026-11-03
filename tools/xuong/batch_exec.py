"""Run many programs of ONE shop in a single child process, with exactly the executor's child code.

`datamate.executor.run` starts a Python process per program (pandas import + pickle load each time, ~5-10 s). The
pilot validates thousands of programs per projection, so this module reuses the executor's `_CHILD` source verbatim:
the head (imports, patched pandas, raw tables, calendar, semantic tables) runs once, the tail (precedence/month/
qualifier/fee/literal/key checks, exec, serialisation) runs once per job with its own stdout/stderr capture. Results are
parsed exactly like `executor.run`. Behaviour differences are limited to process isolation (a crash or timeout of the
batch falls back to `executor.run` per job).
"""
import json
import os
import subprocess
import sys

from .validator import ROOT, run as run_one

sys.path.insert(0, str(ROOT / "solution"))
from datamate import executor  # noqa: E402

SPLIT = 'AS_OF = pd.Timestamp(job["as_of"])'
SEMANTIC_BLOCK = '''S = {}
if job.get("semantic"):
    with open(job["semantic"], "rb") as f:
        S = pickle.load(f) or {}
'''


def _child_parts():
    head, tail = executor._CHILD.split(SPLIT, 1)
    tail = SPLIT + tail
    if SEMANTIC_BLOCK not in tail:
        raise RuntimeError("executor child layout changed; refusing to guess")
    tail = tail.replace(SEMANTIC_BLOCK, "S = dict(_S0)\n")
    loop = '''
import io as _io
_S0 = {}
if job.get("semantic"):
    with open(job["semantic"], "rb") as _f:
        _S0 = pickle.load(_f) or {}
_tail, _results = job["tail"], []
for job in job["jobs"]:
    _out, _err = _io.StringIO(), _io.StringIO()
    _so, _se = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _out, _err
    try:
        exec(compile(_tail, "<tail>", "exec"), dict(globals(), job=job))
    except SystemExit:
        pass
    except BaseException:
        import traceback as _tb
        _tb.print_exc()
    finally:
        sys.stdout, sys.stderr = _so, _se
    _results.append([_out.getvalue(), _err.getvalue()])
print("@@BATCH@@" + json.dumps(_results, ensure_ascii=False))
'''
    return head + loop, tail


def run_batch(jobs, pickle_path, calendar_path, semantic_path=None, timeout_per_job=20):
    """jobs: list of dicts(code, as_of, question). Returns a list of (answer_or_None, stdout, error) like executor.run."""
    if not jobs:
        return []
    child, tail = _child_parts()
    payload = json.dumps({"pickle": pickle_path, "calendar": calendar_path, "semantic": semantic_path, "tail": tail,
                          "jobs": [{"code": executor.fix_brackets(j["code"]), "as_of": j["as_of"], "question": j.get("question") or ""} for j in jobs]})
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run([sys.executable, "-c", child], input=payload, capture_output=True, text=True, encoding="utf-8",
                           timeout=60 + timeout_per_job * len(jobs), cwd=str(ROOT / "solution"), env=env)
        out = p.stdout
        if "@@BATCH@@" not in out:
            raise RuntimeError(p.stderr[-2000:])
        results = json.loads(out.rpartition("@@BATCH@@")[2].strip())
    except (subprocess.TimeoutExpired, RuntimeError, json.JSONDecodeError):
        return [run_one(j["code"], pickle_path, calendar_path, j["as_of"], semantic_path=semantic_path, question=j.get("question"))
                for j in jobs]
    parsed = []
    for out, err in results:
        if executor.MARK in out:
            head, _, tail_txt = out.rpartition(executor.MARK)
            try:
                parsed.append((json.loads(tail_txt.strip()), head[-3000:], ""))
                continue
            except json.JSONDecodeError as e:
                parsed.append((None, head[-3000:], f"ANSWER not JSON: {e}"))
                continue
        parsed.append((None, out[-3000:], (err or "no ANSWER produced")[-6000:]))
    return parsed
