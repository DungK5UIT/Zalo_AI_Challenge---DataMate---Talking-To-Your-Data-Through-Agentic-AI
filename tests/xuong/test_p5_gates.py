"""P5 gate logic on two tiny fake runs (scoring itself is ab.py's)."""
import json

from tools.xuong import p5_gates as g


def _run(tmp, name, answers, elapsed=10.0):
    d = tmp / name / "logs"
    d.mkdir(parents=True)
    for i, (biz, final) in answers.items():
        (d / f"q_{i}.json").write_text(json.dumps({"id": i, "business_id": biz, "final": final, "elapsed_s": elapsed,
                                                   "attempts": [{"code": "x"}]}), encoding="utf-8")
    return tmp / name


def _cfg(tmp, refs, **kw):
    p = tmp / "answers.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in refs), encoding="utf-8")
    return {"answers": str(p), "ids": None, "min_delta": kw.get("min_delta", 0.0)}


def test_delta_time_and_unanswerable_gates(tmp_path):
    refs = [{"id": f"a{i}", "type": "number", "answer": i} for i in range(4)] + [{"id": "u", "type": "unanswerable", "reason": "r"}]
    right = {r["id"]: ("s1" if n % 2 else "s2", {k: v for k, v in r.items()}) for n, r in enumerate(refs)}
    a = _run(tmp_path, "A", right)
    worse = dict(right, a0=("s2", {"type": "number", "answer": 99}))
    b = _run(tmp_path, "B", worse, elapsed=14.0)
    res = g.evaluate("x", _cfg(tmp_path, refs, min_delta=-0.003), a, b)
    assert res["delta"] == -0.4 and res["gate"]["delta"] is False
    assert res["gate"]["time"] is False            # 14 s > 1.3 x 10 s
    assert res["gate"]["unanswerable_precision"] is True
    assert res["pass"] is False


def test_equal_runs_pass(tmp_path):
    refs = [{"id": f"a{i}", "type": "number", "answer": i} for i in range(3)]
    ans = {r["id"]: ("s1", dict(r)) for r in refs}
    res = g.evaluate("x", _cfg(tmp_path, refs), _run(tmp_path, "A", ans), _run(tmp_path, "B", ans, elapsed=12.0))
    assert res["delta"] == 0 and res["pass"] is True
