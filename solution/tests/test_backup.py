import hashlib
import json
import os
import sys
import tarfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import backup  # noqa: E402


def _tree(root):
    for p, text in {"runs/a/submission.jsonl": "a", "runs/a/logs/q_1.json": "{}", "runs/a/__pycache__/x.pyc": "x",
                    "runs/b/submission.jsonl": "b", "submissions/v1.jsonl": "s", "work/hard_ids.json": "[]",
                    "work/cache/biz.pkl": "p", "models/adapters/s/adapter_config.json": "{}"}.items():
        os.makedirs(os.path.dirname(os.path.join(root, p)), exist_ok=True)
        with open(os.path.join(root, p), "w", encoding="utf-8") as f:
            f.write(text)


def _names(path):
    with tarfile.open(path) as tar:
        return sorted(tar.getnames())


def test_full_then_incremental_backup(tmp_path):
    root = str(tmp_path / "proj")
    _tree(root)
    out = str(tmp_path / "bk")
    assert backup.main(["--root", root, "--out", out, "--date", "d1"]) == 0
    d1 = os.path.join(out, "d1")
    assert sorted(os.listdir(d1)) == ["SHA256SUMS", "contents.json", "models_adapters.tar.gz", "runs.tar.gz",
                                      "submissions.tar.gz", "work.tar.gz"]
    runs = _names(os.path.join(d1, "runs.tar.gz"))
    assert "runs/a/logs/q_1.json" in runs and "runs/b/submission.jsonl" in runs
    assert not any("__pycache__" in n for n in runs)
    assert _names(os.path.join(d1, "work.tar.gz")) == ["work/hard_ids.json"]  # work/cache* left out
    for line in open(os.path.join(d1, "SHA256SUMS"), encoding="utf-8"):
        h, name = line.split()
        assert hashlib.sha256(open(os.path.join(d1, name), "rb").read()).hexdigest() == h
    # nothing changed: incremental does nothing
    assert backup.main(["--root", root, "--out", out, "--incremental", "--date", "d2"]) == 0
    assert not os.path.exists(os.path.join(out, "d2"))
    # one run changes (newer mtime, new file): only it is archived
    with open(os.path.join(root, "runs/b/logs_more.json"), "w", encoding="utf-8") as f:
        f.write("more")
    assert backup.main(["--root", root, "--out", out, "--incremental", "--date", "d3"]) == 0
    assert os.listdir(os.path.join(out, "d3")) and _names(os.path.join(out, "d3", "runs_incr.tar.gz")) == [
        "runs/b/logs_more.json", "runs/b/submission.jsonl"]
    assert not os.path.exists(os.path.join(out, "d3", "submissions.tar.gz"))
    last = json.load(open(os.path.join(out, "last.json"), encoding="utf-8"))
    assert last["date"] == "d3" and last["signatures"]["runs/b"][0] == 2


def test_dest_copy(tmp_path):
    root = str(tmp_path / "proj")
    _tree(root)
    dest = str(tmp_path / "drive")
    backup.main(["--root", root, "--out", str(tmp_path / "bk"), "--date", "d", "--dest", dest])
    assert "SHA256SUMS" in os.listdir(os.path.join(dest, "d")) and "runs.tar.gz" in os.listdir(os.path.join(dest, "d"))
