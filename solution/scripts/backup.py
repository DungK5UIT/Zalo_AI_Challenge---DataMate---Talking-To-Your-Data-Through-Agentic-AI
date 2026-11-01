"""Back up what git does not keep: runs/, submissions/, work/, models/adapters/ -> backup/<date>/*.tar.gz + SHA256SUMS.

    python scripts/backup.py                      # full: four archives (runs, submissions, work, models_adapters)
    python scripts/backup.py --incremental        # only the runs that are new or changed since backup/last.json,
                                                  # and the other folders only when they changed
    python scripts/backup.py --dest "D:/OneDrive/datamate-backup"   # also copy the archives to a synced folder

Skipped: __pycache__ anywhere, work/cache*/ (derived pickles of the competition data, rebuilt by predict.py).
Archives are tar.gz (Python's tarfile; no zstd dependency). A run's signature is (file count, total bytes, newest
mtime): a run with the same signature as in last.json is not archived again by --incremental.
Never push these archives anywhere public: runs/ and work/ contain questions of the competition splits. A private
Hugging Face repo takes them with
    hf upload --repo-type dataset --private <user>/datamate-backup backup/<date> backup/<date>
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKIP_DIRS = ("__pycache__",)
FOLDERS = {"runs": "runs", "submissions": "submissions", "work": "work", "models_adapters": "models/adapters"}


def _skip(rel):
    parts = rel.replace("\\", "/").split("/")
    return any(p in SKIP_DIRS for p in parts) or (parts[0] == "work" and len(parts) > 1 and parts[1].startswith("cache"))


def walk(root, rel):
    """Files under root/rel (relative paths), skipping what the backup leaves out."""
    base = os.path.join(root, rel)
    out = []
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if not _skip(os.path.relpath(os.path.join(d, x), root)))
        for f in sorted(files):
            p = os.path.relpath(os.path.join(d, f), root)
            if not _skip(p):
                out.append(p)
    return out


def signature(root, rel):
    files = walk(root, rel)
    if not files:
        return None
    size = newest = 0
    for p in files:
        st = os.stat(os.path.join(root, p))
        size += st.st_size
        newest = max(newest, int(st.st_mtime))
    return [len(files), size, newest]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def archive(root, rels, path):
    """tar.gz of the given relative paths (files or folders) of root; returns bytes written."""
    with tarfile.open(path, "w:gz", compresslevel=6) as tar:
        for rel in rels:
            for p in walk(root, rel) if os.path.isdir(os.path.join(root, rel)) else [rel]:
                tar.add(os.path.join(root, p), arcname=p.replace("\\", "/"))
    return os.path.getsize(path)


def plan(root, last):
    """{archive name: [relative paths]} for this backup; `last` is the previous signatures (None = full)."""
    sigs, jobs = {}, {}
    runs_dir = os.path.join(root, "runs")
    runs = sorted(d for d in os.listdir(runs_dir) if os.path.isdir(os.path.join(runs_dir, d))) if os.path.isdir(runs_dir) else []
    changed = []
    for r in runs:
        rel = "runs/" + r
        sigs[rel] = signature(root, rel)
        if sigs[rel] and (last is None or last.get(rel) != sigs[rel]):
            changed.append(rel)
    if changed:
        jobs["runs" if last is None else "runs_incr"] = changed
    for name, rel in FOLDERS.items():
        if name == "runs":
            continue
        sigs[rel] = signature(root, rel)
        if sigs[rel] and (last is None or last.get(rel) != sigs[rel]):
            jobs[name] = [rel]
    return jobs, sigs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=ROOT, help="project folder (default: this repository)")
    ap.add_argument("--out", default=None, help="backup folder (default: <root>/backup)")
    ap.add_argument("--incremental", action="store_true", help="only what changed since backup/last.json")
    ap.add_argument("--dest", default="", help="copy the archives and SHA256SUMS to this (synced) folder too")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="subfolder name (default: today)")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    out_root = os.path.abspath(args.out or os.path.join(root, "backup"))
    last_path = os.path.join(out_root, "last.json")
    last = None
    if args.incremental and os.path.exists(last_path):
        with open(last_path, encoding="utf-8") as f:
            last = json.load(f)["signatures"]
    elif args.incremental:
        print("[backup] no last.json yet: full backup", flush=True)
    jobs, sigs = plan(root, last)
    if not jobs:
        print("[backup] nothing changed since the last backup", flush=True)
        return 0
    out = os.path.join(out_root, args.date)
    os.makedirs(out, exist_ok=True)
    total, sums = 0, []
    for name, rels in jobs.items():
        path = os.path.join(out, f"{name}.tar.gz")
        n = archive(root, rels, path)
        total += n
        sums.append((sha256_file(path), os.path.basename(path)))
        print(f"[backup] {name}.tar.gz  {n / 1e6:8.1f} MB  ({len(rels)} item{'s' if len(rels) != 1 else ''})", flush=True)
    with open(os.path.join(out, "SHA256SUMS"), "a", encoding="utf-8") as f:
        f.writelines(f"{h}  {n}\n" for h, n in sums)
    with open(os.path.join(out, "contents.json"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": args.date, "incremental": last is not None, "archives": jobs}, ensure_ascii=False) + "\n")
    with open(last_path, "w", encoding="utf-8") as f:
        json.dump({"date": args.date, "signatures": sigs}, f, indent=1)
    print(f"[backup] {total / 1e6:.1f} MB in {out}", flush=True)
    if args.dest:
        dest = os.path.join(args.dest, args.date)
        os.makedirs(dest, exist_ok=True)
        for _, n in sums:
            shutil.copy2(os.path.join(out, n), dest)
        shutil.copy2(os.path.join(out, "SHA256SUMS"), dest)
        print(f"[backup] copied to {dest}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
