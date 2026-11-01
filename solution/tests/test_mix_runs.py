import json
import os

from scripts import mix_runs


def _run(tmp, name, logs, order=None):
    d = os.path.join(tmp, name, "logs")
    os.makedirs(d)
    for lg in logs:
        with open(os.path.join(d, lg["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(lg, f)
    with open(os.path.join(tmp, name, "submission.jsonl"), "w", encoding="utf-8") as f:
        for qid in order or [lg["id"] for lg in logs]:
            fin = next(lg["final"] for lg in logs if lg["id"] == qid)
            f.write(json.dumps({"id": qid, **fin}) + "\n")
    return os.path.join(tmp, name)


def num(v):
    return {"type": "number", "answer": v}


def test_mix_replaces_only_the_new_questions_and_keeps_order(tmp_path):
    base = _run(tmp_path, "base", [{"id": "q_1", "final": num(1)}, {"id": "q_2", "final": num(2)},
                                   {"id": "q_3", "final": {"type": "abstain"}}], order=["q_3", "q_1", "q_2"])
    new = _run(tmp_path, "new", [{"id": "q_2", "final": num(2), "plan_vote": "agree"},
                                 {"id": "q_3", "final": num(9), "plan_vote": "b"}])
    out = str(tmp_path / "mix")
    man = mix_runs.mix(base, new, out)
    assert man["replaced"] == ["q_2", "q_3"] and man["changed_final"] == ["q_3"] and man["extra"] == []
    sub = mix_runs.read_jsonl(os.path.join(out, "submission.jsonl"))
    assert [r["id"] for r in sub] == ["q_3", "q_1", "q_2"] and sub[0]["answer"] == 9
    assert mix_runs.load_logs(out)["q_3"]["mixed_from"] == new and "mixed_from" not in mix_runs.load_logs(out)["q_1"]


def test_pool_variant_answers_a_conflict_with_the_first_group(tmp_path):
    base = _run(tmp_path, "base", [{"id": "q_1", "final": num(5)}])
    new = _run(tmp_path, "new", [{"id": "q_1", "final": {"type": "abstain"}, "plan_vote": "conflict",
                                  "candidates": [num(5), num(5), num(5), num(9), num(9), num(9)]}])
    assert mix_runs.mix(base, new, str(tmp_path / "t"))["changed_final"] == ["q_1"]
    man = mix_runs.mix(base, new, str(tmp_path / "p"), vote="pool")
    assert man["changed_final"] == []
    assert mix_runs.read_jsonl(str(tmp_path / "p" / "submission.jsonl"))[0]["answer"] == 5
