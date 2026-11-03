import random

from tools.xuong.splits import plan, assign, dedupe, leakage, diversity, normalised, SPLITS


def fake_records(n=600, seed=0):
    rng = random.Random(seed)
    occupations = [f"occ{i}" for i in range(8)]
    kinds = [f"kind{i}" for i in range(6)]
    skeletons = [f"sk{i:02d}" for i in range(30)]
    families = ["standard", "chat", "no_accent", "south"]
    out = []
    for i in range(n):
        sk = rng.choice(skeletons)
        occupation = rng.choice(occupations)
        out.append({"sample_id": f"s{i:05d}", "shop_id": f"shop_{occupation}_{rng.randrange(3)}", "occupation": occupation,
                    "projection_kind": rng.choice(kinds), "skeleton_hash": sk, "ir_hash": f"{sk}-{rng.randrange(80)}",
                    "surface_family": rng.choice(families), "surface_template": f"t{rng.randrange(50)}",
                    "question": f"câu hỏi số {i} {sk}", "family": "revenue/total/-"})
    return out, occupations, kinds, skeletons, families


def test_plan_is_deterministic_and_disjoint():
    _, occupations, kinds, skeletons, families = fake_records()
    p1, p2 = plan(occupations, kinds, skeletons, families, seed=3), plan(occupations, kinds, skeletons, families, seed=3)
    assert p1 == p2
    assert not set(p1["sealed_occupations"]) & set(p1["dev_occupations"])
    assert p1["sealed_kind"] != p1["dev_kind"]
    assert not set(p1["sealed_skeletons"]) & set(p1["dev_skeletons"])
    assert p1["dev_surface"] != "standard"


def test_assign_sealed_precedence_and_no_leakage():
    records, occupations, kinds, skeletons, families = fake_records()
    p = plan(occupations, kinds, skeletons, families, seed=1)
    for r in records:
        r["split"] = assign(r, p)
    dropped = [r for r in records if r["split"] is None]
    assert dropped and all(r["occupation"] not in p["sealed_occupations"] for r in dropped)
    records = [r for r in records if r["split"]]
    assert set(r["split"] for r in records) <= set(SPLITS)
    sealed = [r for r in records if r["split"] == "sealed_syn"]
    assert sealed and all(r["occupation"] in p["sealed_occupations"] for r in sealed)
    assert any(r["projection_kind"] == p["sealed_kind"] for r in sealed) and any(r["skeleton_hash"] in p["sealed_skeletons"] for r in sealed)
    train = [r for r in records if r["split"] == "train_syn"]
    assert all(r["skeleton_hash"] not in p["sealed_skeletons"] + p["dev_skeletons"] for r in train)
    assert all(r["surface_family"] != p["dev_surface"] for r in train)
    assert leakage(records, p) == []
    # a planted leak is caught
    records[0]["split"] = "train_syn"
    records[0]["skeleton_hash"] = p["sealed_skeletons"][0]
    assert any("sealed skeleton" in x for x in leakage(records, p))


def test_dedupe_caps_and_diversity():
    records, occupations, kinds, skeletons, families = fake_records(n=2000)
    p = plan(occupations, kinds, skeletons, families)
    for r in records:
        r["split"] = assign(r, p)
    records = [r for r in records if r["split"]]
    records.append(dict(records[0], sample_id="dup"))  # exact duplicate IR on the same shop
    kept, dropped = dedupe(records, cap_per_skeleton=10)
    assert dropped.get("duplicate_ir_on_shop", 0) >= 1
    per = {}
    for r in kept:
        per[(r["split"], r["skeleton_hash"])] = per.get((r["split"], r["skeleton_hash"]), 0) + 1
    assert max(per.values()) <= 10
    d = diversity(kept, train_skeletons=skeletons[:5])
    assert d["train_syn"]["unique_skeleton"] <= 30 and d["train_syn"]["max_per_skeleton"] <= 10
    assert normalised("Doanh thu, tháng 6/2025?") == "doanh thu thang 6 2025"
