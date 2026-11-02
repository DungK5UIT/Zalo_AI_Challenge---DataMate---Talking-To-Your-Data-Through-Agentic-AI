"""scripts/variant_report.py: per-kind on/off and fragility comparisons over a variant split."""
import json

import scripts.variant_report as vr


def _w(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _run(d, finals):
    (d / "logs").mkdir(parents=True)
    for qid, (biz, ans) in finals.items():
        rec = {"id": qid, "type": "number", "answer": ans} if ans is not None else {"id": qid, "type": "abstain"}
        (d / "logs" / f"q_{qid}.json").write_text(json.dumps({"id": qid, "business_id": biz, "final": rec,
                                                              "elapsed_s": 1.0, "attempts": []}), encoding="utf-8")


def test_report(tmp_path):
    split = tmp_path / "split"
    split.mkdir()
    qs = [{"id": "a__bodau", "original_id": "a", "kind": "bodau", "business_id": "b1"},
          {"id": "b__bodau", "original_id": "b", "kind": "bodau", "business_id": "b2"},
          {"id": "a__chat", "original_id": "a", "kind": "chat", "business_id": "b1"},
          {"id": "b__chat", "original_id": "b", "kind": "chat", "business_id": "b2"}]
    _w(split / "questions.jsonl", qs)
    _w(split / "answers.jsonl", [{"id": q["id"], "type": "number", "answer": 1} for q in qs])
    _run(tmp_path / "orig", {"a": ("b1", 1), "b": ("b2", 1)})
    _run(tmp_path / "off", {"a__bodau": ("b1", 2), "b__bodau": ("b2", 1), "a__chat": ("b1", 1), "b__chat": ("b2", None)})
    _run(tmp_path / "on", {"a__bodau": ("b1", 1), "b__bodau": ("b2", 1), "a__chat": ("b1", 1), "b__chat": ("b2", 1)})
    rows = vr.report(str(split), str(tmp_path / "off"), str(tmp_path / "on"), str(tmp_path / "orig"))
    assert rows["bodau"]["on_vs_off"]["PA_A"] == 0.0 and rows["bodau"]["on_vs_off"]["delta"] == 1.0
    assert rows["chat"]["on_vs_off"]["delta"] == 0.5
    assert rows["all"]["orig_vs_off"]["PA_A"] == 1.0 and rows["all"]["orig_vs_off"]["delta"] == -0.75
    assert rows["all"]["orig_vs_on"]["delta"] == 0.0
    assert "variant gate: Δ all +0.7500" in vr.fmt(rows) and "PASS" in vr.fmt(rows)
