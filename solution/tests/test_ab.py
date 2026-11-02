import json
import os

from scripts import ab


def _run(tmp, name, finals, biz="biz_1", elapsed=10.0, errors=()):
    d = os.path.join(tmp, name, "logs")
    os.makedirs(d)
    for qid, fin in finals.items():
        att = [{"seed": 0, "code": "x", "error": "boom" if qid in errors else "", "answer": None}]
        with open(os.path.join(d, qid + ".json"), "w", encoding="utf-8") as f:
            json.dump({"id": qid, "business_id": biz, "final": fin, "attempts": att, "elapsed_s": elapsed}, f)
    return os.path.join(tmp, name)


def test_paired_delta_control_and_gate(tmp_path):
    refs = {f"q_{i}": {"id": f"q_{i}", "type": "number", "answer": i} for i in range(6)}
    refs["q_5"] = {"id": "q_5", "type": "unanswerable"}
    num = lambda v: {"type": "number", "answer": v}  # noqa: E731
    a = _run(tmp_path, "A", {"q_0": num(0), "q_1": num(9), "q_2": {"type": "abstain"}, "q_3": num(3), "q_4": num(4),
                             "q_5": {"type": "unanswerable"}})
    b = _run(tmp_path, "B", {"q_0": num(0), "q_1": num(1), "q_2": num(2), "q_3": num(3), "q_4": num(9),
                             "q_5": num(1)}, elapsed=12.0, errors=("q_1",))
    r = ab.compare(ab.load_run(a), ab.load_run(b), refs, control={"q_4"})
    assert r["n"] == 6 and r["wins"] == 2 and r["losses"] == 2
    assert abs(r["PA_A"] - (4 - 1) / 6) < 1e-9 and abs(r["PA_B"] - (4 - 2) / 6) < 1e-9
    assert r["control_lost"] == ["q_4"] and r["gate"]["control_ok"] is False
    assert r["unans_precision_A"] == 1.0 and r["unans_n_B"] == 0
    assert r["ran_A"] == 1.0 and abs(r["ran_B"] - 5 / 6) < 1e-9
    assert r["gate"]["time_ok"] and not r["gate"]["pass"]
    txt = ab.fmt(r, "A", "B")
    assert "GATE FAIL" in txt and "right->wrong: 1" in txt


def test_gate_passes_on_a_clear_gain(tmp_path):
    refs = {f"q_{i}": {"id": f"q_{i}", "type": "number", "answer": i} for i in range(20)}
    num = lambda v: {"type": "number", "answer": v}  # noqa: E731
    a = _run(tmp_path, "A", {q: ({"type": "abstain"} if i < 5 else num(i)) for i, q in enumerate(refs)})
    b = _run(tmp_path, "B", {q: num(i) for i, q in enumerate(refs)}, biz="biz_2")
    r = ab.compare(ab.load_run(a), ab.load_run(b), refs)
    assert r["delta"] == 0.25 and r["gate"]["pass"]


def test_ids_spec_reads_a_key_or_every_list(tmp_path):
    p = tmp_path / "ids.json"
    p.write_text(json.dumps({"hard_ids": ["a", "b"], "control_ids": ["c"], "note": "x"}), encoding="utf-8")
    assert ab.read_ids(str(p)) == {"a", "b", "c"}
    assert ab.read_ids(str(p) + ":control_ids") == {"c"}
    assert ab.read_ids("") is None
