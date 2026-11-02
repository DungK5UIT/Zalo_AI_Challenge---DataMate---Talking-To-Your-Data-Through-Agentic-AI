"""scripts/tv_report.py on a fabricated suite + stab split and run logs: robustness per kind / industry, stability
groups, same-answer rule, A/B tables."""
import json
import os

import scripts.tv_report as tr


def _jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def _run(d, finals):
    os.makedirs(os.path.join(d, "logs"))
    for i, fin in finals.items():
        with open(os.path.join(d, "logs", f"{i}.json"), "w", encoding="utf-8") as f:
            json.dump({"id": i, "business_id": "b1", "final": fin, "elapsed_s": 10, "attempts": []}, f)


def _setup(tmp_path):
    suite = tmp_path / "tv" / "suite"
    stab = tmp_path / "tv" / "stab"
    suite.mkdir(parents=True)
    stab.mkdir(parents=True)
    ref = {"type": "number", "answer": 5}
    _jsonl(suite / "questions.jsonl", [
        {"id": "q_1__bodau", "original_id": "q_1", "kind": "bodau", "tier": 1, "industry": "A", "question": "x", "original": "X"},
        {"id": "q_2__bodau", "original_id": "q_2", "kind": "bodau", "tier": 1, "industry": "B", "question": "y", "original": "Y"},
        {"id": "q_1__moc", "original_id": "q_1", "kind": "moc", "tier": 3, "industry": "A", "question": "z", "original": "X"},
    ])
    _jsonl(suite / "answers.jsonl", [{"id": i, **ref} for i in ("q_1__bodau", "q_2__bodau", "q_1__moc")])
    _jsonl(stab / "questions.jsonl", [
        {"id": "q_1__s0", "original_id": "q_1", "industry": "A", "kinds": [], "question": "X", "original": "X"},
        {"id": "q_1__s1", "original_id": "q_1", "industry": "A", "kinds": ["bodau"], "question": "x", "original": "X"},
        {"id": "q_1__s2", "original_id": "q_1", "industry": "A", "kinds": ["moc", "nfd"], "question": "z", "original": "X"},
        {"id": "q_2__s0", "original_id": "q_2", "industry": "B", "kinds": [], "question": "Y", "original": "Y"},
        {"id": "q_2__s1", "original_id": "q_2", "industry": "B", "kinds": ["telex"], "question": "y", "original": "Y"},
    ])
    _jsonl(stab / "answers.jsonl", [{"id": f"q_{a}__s{b}", **ref} for a, b in ((1, 0), (1, 1), (1, 2), (2, 0), (2, 1))])
    ok, wrong, ab_ = {"type": "number", "answer": 5}, {"type": "number", "answer": 6}, {"type": "abstain"}
    _run(tmp_path / "orig", {"q_1": ok, "q_2": ok})
    _run(tmp_path / "run", {"q_1__bodau": wrong, "q_2__bodau": ok, "q_1__moc": ok,
                            "q_1__s0": ok, "q_1__s1": ok, "q_1__s2": ok, "q_2__s0": ok, "q_2__s1": ab_})
    return tmp_path


def test_same_answer():
    assert tr.same_answer({"type": "abstain"}, {"type": "abstain"})
    assert not tr.same_answer({"type": "abstain"}, {"type": "number", "answer": 1})
    assert tr.same_answer({"type": "number", "answer": 1.0}, {"type": "number", "answer": 1})
    assert tr.same_answer({"type": "unanswerable", "reason": "a"}, {"type": "unanswerable"})
    assert not tr.same_answer({"type": "string", "answer": "a"}, {"type": "string", "answer": "b"})


def test_run_report(tmp_path, capsys):
    root = _setup(tmp_path)
    tr.main(["run", str(root / "tv"), str(root / "run"), "--orig", str(root / "orig"), "--examples", "2",
             "--json", str(root / "out.json")])
    res = json.load(open(root / "out.json", encoding="utf-8"))
    rob = res["robustness"]
    assert rob["kind"]["bodau"]["n"] == 2 and rob["kind"]["bodau"]["delta"] == -1.0 and rob["kind"]["bodau"]["losses"] == 1
    assert rob["kind"]["moc"]["delta"] == 0.0 and rob["industry"]["A"]["n"] == 2 and rob["all"]["n"] == 3
    st = res["stability"]
    assert st["n_groups"] == 2 and st["stable"] == 0.5 and st["industry"]["A"]["stable"] == 1.0
    assert st["kind"]["telex"]["agree"] == 0.0 and st["kind"]["moc"]["agree"] == 1.0
    assert st["s0_vs_orig"]["n"] == 2 and st["s0_vs_orig"]["delta"] == 0.0
    assert res["examples"]["bodau"][0]["id"] == "q_1__bodau"      # the original-right, variant-wrong one first
    out = capsys.readouterr().out
    assert "bodau" in out and "ổn định 0.500" in out


def test_ab_report(tmp_path, capsys):
    root = _setup(tmp_path)
    ok = {"type": "number", "answer": 5}
    _run(root / "run_b", {"q_1__bodau": ok, "q_2__bodau": ok, "q_1__moc": ok, "q_1__s0": ok, "q_1__s1": ok, "q_1__s2": ok,
                          "q_2__s0": ok, "q_2__s1": ok})
    tr.main(["ab", str(root / "tv"), str(root / "run"), str(root / "run_b"), "--json", str(root / "ab.json")])
    res = json.load(open(root / "ab.json", encoding="utf-8"))
    assert res["ab"]["kind"]["bodau"]["delta"] == 1.0 and res["ab"]["all"]["wins"] == 1
    assert res["stability_A"]["stable"] == 0.5 and res["stability_B"]["stable"] == 1.0
    assert "ngành kém nhất" in capsys.readouterr().out
