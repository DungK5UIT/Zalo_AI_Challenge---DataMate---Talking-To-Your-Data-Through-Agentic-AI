"""Run manifest: what produced a run (code, model, arguments, environment, data, timing) -> <out>/manifest.json.

Written when predict.py starts and updated when it ends. A resumed run (manifest.json already there) appends one
entry to `resumes` instead of overwriting the first start. Environment variables whose name contains KEY, TOKEN
or SECRET are recorded as "set", never by value.
"""
import datetime as dt
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys

SOLUTION_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_INFO = os.path.join(SOLUTION_DIR, "BUILD_INFO.json")  # written by the Dockerfile (no git inside the image)
_SECRET = ("KEY", "TOKEN", "SECRET", "PASSWORD")
_VN = dt.timezone(dt.timedelta(hours=7))


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _run(cmd, cwd=None, timeout=20):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.rstrip() if r.returncode == 0 else None  # rstrip: ' M file' of git status keeps its lead


def git_info(cwd=SOLUTION_DIR):
    """{commit, branch, dirty, dirty_files} from git, else from BUILD_INFO.json, else {"source": "unknown"}."""
    commit = _run(["git", "rev-parse", "HEAD"], cwd)
    if commit:
        status = _run(["git", "status", "--porcelain", "--untracked-files=no"], cwd) or ""
        files = [line[3:] for line in status.splitlines() if line.strip()]
        return {"source": "git", "commit": commit, "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd),
                "dirty": bool(files), "dirty_files": files}
    if os.path.exists(BUILD_INFO):
        with open(BUILD_INFO, encoding="utf-8") as f:
            info = json.load(f)
        info["source"] = "BUILD_INFO.json"
        return info
    return {"source": "unknown"}


def env_info(prefix="DATAMATE_"):
    """DATAMATE_* variables; a secret-looking name is recorded as "set" without its value."""
    out = {}
    for k in sorted(os.environ):
        if k.startswith(prefix):
            out[k] = "set" if any(s in k.upper() for s in _SECRET) else os.environ[k]
    return out


def versions():
    out = {"python": platform.python_version()}
    for mod in ("pandas", "numpy", "openai", "vllm", "transformers", "peft", "torch"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception:  # noqa: BLE001 - optional packages
            out[mod] = None
    return out


def machine():
    gpus = _run(["nvidia-smi", "-L"])
    return {"hostname": socket.gethostname(), "platform": platform.platform(),
            "gpus": gpus.splitlines() if gpus else []}


def model_info(llm):
    """What the LLM object says about itself (LLM.describe()), plus the adapter's sha256 when DATAMATE_ADAPTER
    names a LoRA directory or file."""
    try:
        info = llm.describe() if hasattr(llm, "describe") else {"model": getattr(llm, "model", None)}
    except Exception as e:  # noqa: BLE001 - a server that does not answer /v1/models is not a reason to stop
        info = {"model": getattr(llm, "model", None), "error": f"{type(e).__name__}: {e}"}
    adapter = os.environ.get("DATAMATE_ADAPTER")
    if adapter:
        path = os.path.join(adapter, "adapter_model.safetensors") if os.path.isdir(adapter) else adapter
        info["adapter"] = {"path": adapter,
                           "sha256": sha256_file(path) if os.path.exists(path) else None}
    return info


def _now():
    utc = dt.datetime.now(dt.timezone.utc)
    return {"utc": utc.strftime("%Y-%m-%d %H:%M:%S"), "vn": utc.astimezone(_VN).strftime("%Y-%m-%d %H:%M:%S")}


def split_info(split, n_questions, ids_spec=""):
    out = {"split": os.path.abspath(split), "n_questions": n_questions, "ids": ids_spec or None}
    for name in ("rulebook.md", "questions.jsonl"):
        p = os.path.join(split, name)
        out["sha256_" + name.split(".")[0]] = sha256_file(p) if os.path.exists(p) else None
    return out


def start(out_dir, argv, split, n_questions, ids_spec, llm, extra=None):
    """Write (or, when resuming, extend) <out_dir>/manifest.json; returns the manifest dict."""
    path = os.path.join(out_dir, "manifest.json")
    entry = {"started": _now(), "argv": list(argv), "env": env_info(), "git": git_info(), "model": model_info(llm),
             "versions": versions(), "machine": machine(), "data": split_info(split, n_questions, ids_spec)}
    if extra:
        entry.update(extra)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        m.setdefault("resumes", []).append(entry)
    else:
        m = dict(entry, schema=1)
    write(path, m)
    return m


def finish(out_dir, n_done, n_total):
    """Record the end of the run (the latest resume when there is one)."""
    path = os.path.join(out_dir, "manifest.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    entry = m["resumes"][-1] if m.get("resumes") else m
    t1 = _now()
    t0 = dt.datetime.strptime(entry["started"]["utc"], "%Y-%m-%d %H:%M:%S")
    entry.update(finished=t1, n_done=n_done, n_total=n_total,
                 minutes=round((dt.datetime.strptime(t1["utc"], "%Y-%m-%d %H:%M:%S") - t0).total_seconds() / 60, 1))
    write(path, m)
    return m


def write(path, m):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":  # python -m datamate.manifest: print what a run started here would record
    print(json.dumps({"git": git_info(), "env": env_info(), "versions": versions(), "machine": machine()},
                     ensure_ascii=False, indent=1))
    sys.exit(0)
