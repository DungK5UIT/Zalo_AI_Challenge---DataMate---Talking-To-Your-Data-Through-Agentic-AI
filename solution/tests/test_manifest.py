import json
import os

from datamate import manifest


class _LLM:
    model = "datamate"

    def describe(self):
        return {"endpoint": "http://localhost:8000/v1", "model": "datamate", "served": ["datamate"]}


def _split(tmp_path):
    split = tmp_path / "split"
    split.mkdir()
    (split / "rulebook.md").write_text("# rules\n", encoding="utf-8")
    (split / "questions.jsonl").write_text('{"id": "q1"}\n', encoding="utf-8")
    return str(split)


def test_manifest_never_holds_a_key_value_and_records_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("DATAMATE_API_KEY", "sk-very-secret-value")
    monkeypatch.setenv("DATAMATE_HF_TOKEN", "hf-secret")
    monkeypatch.setenv("DATAMATE_MODEL", "datamate")
    out = tmp_path / "run"
    out.mkdir()
    m = manifest.start(str(out), ["predict.py", "--samples", "6"], _split(tmp_path), 1, "", _LLM())
    text = (out / "manifest.json").read_text(encoding="utf-8")
    assert "sk-very-secret-value" not in text and "hf-secret" not in text
    assert m["env"]["DATAMATE_API_KEY"] == "set" and m["env"]["DATAMATE_HF_TOKEN"] == "set"
    assert m["env"]["DATAMATE_MODEL"] == "datamate"
    assert m["argv"] == ["predict.py", "--samples", "6"] and m["model"]["served"] == ["datamate"]
    assert m["data"]["n_questions"] == 1 and len(m["data"]["sha256_rulebook"]) == 64
    assert m["git"]["source"] in ("git", "BUILD_INFO.json", "unknown") and "python" in m["versions"]
    assert m["started"]["utc"] and m["started"]["vn"]
    done = manifest.finish(str(out), 1, 1)
    assert done["n_done"] == 1 and done["finished"]["utc"] and done["minutes"] >= 0


def test_resume_appends_instead_of_overwriting(tmp_path):
    out = tmp_path / "run"
    out.mkdir()
    split = _split(tmp_path)
    manifest.start(str(out), ["predict.py"], split, 3, "", _LLM())
    manifest.finish(str(out), 2, 3)
    m = manifest.start(str(out), ["predict.py", "--workers", "2"], split, 3, "", _LLM())
    assert m["argv"] == ["predict.py"] and m["n_done"] == 2  # the first start is kept
    assert len(m["resumes"]) == 1 and m["resumes"][0]["argv"] == ["predict.py", "--workers", "2"]
    done = manifest.finish(str(out), 1, 1)
    assert done["resumes"][0]["n_done"] == 1 and done["n_done"] == 2
    assert json.load(open(out / "manifest.json", encoding="utf-8"))["schema"] == 1


def test_build_info_is_the_fallback_without_git(tmp_path, monkeypatch):
    info = tmp_path / "BUILD_INFO.json"
    info.write_text('{"commit": "abc123", "branch": "main", "dirty": false}', encoding="utf-8")
    monkeypatch.setattr(manifest, "_run", lambda *a, **k: None)
    monkeypatch.setattr(manifest, "BUILD_INFO", str(info))
    g = manifest.git_info()
    assert g == {"commit": "abc123", "branch": "main", "dirty": False, "source": "BUILD_INFO.json"}
    monkeypatch.setattr(manifest, "BUILD_INFO", str(tmp_path / "missing.json"))
    assert manifest.git_info() == {"source": "unknown"}


def test_adapter_sha256_is_recorded_when_named(tmp_path, monkeypatch):
    ad = tmp_path / "adapter"
    ad.mkdir()
    (ad / "adapter_model.safetensors").write_bytes(b"weights")
    monkeypatch.setenv("DATAMATE_ADAPTER", str(ad))
    info = manifest.model_info(_LLM())
    assert info["adapter"]["sha256"] == manifest.sha256_file(str(ad / "adapter_model.safetensors"))
    assert info["model"] == "datamate"
