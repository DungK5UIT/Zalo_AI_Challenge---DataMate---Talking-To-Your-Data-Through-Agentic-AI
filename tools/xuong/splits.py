"""P3: split plan decided BEFORE questions are generated, dedup, caps and diversity report.

Axes: shop, projection kind, occupation, IR skeleton, surface family. The sealed synthetic set takes whole
occupations, one projection kind and a set of skeletons that never appear in train_syn or in any dev set; each dev set
holds out exactly one axis so a drop on it names the axis the student did not generalise over.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import random
import re
import unicodedata

SPLITS = ("train_syn", "dev_unseen_composition", "dev_unseen_projection", "dev_unseen_occupation",
          "dev_unseen_surface", "sealed_syn")


def plan(occupations, kinds, skeletons, families, seed=0, sealed_occupations=2, dev_occupations=2,
         sealed_skeleton_share=.15, dev_skeleton_share=.15, retired=(), quirks=(), sealed_quirks=0):
    """Deterministic hold-out plan. Skeleton ids are the IR skeleton hashes seen in the generator catalogue.
    v2: `retired` occupations (a sealed set whose errors were already read) are never sealed again; `sealed_quirks`
    book distortions (quirks.py) exist only on the sealed shops."""
    rng = random.Random(f"xuong-split-{seed}")
    occ = list(occupations)
    rng.shuffle(occ)
    occ = [o for o in occ if o not in retired] + [o for o in occ if o in retired]
    kinds, families, skeletons = list(kinds), list(families), sorted(set(skeletons))
    rng.shuffle(kinds)
    rng.shuffle(skeletons)
    n_sealed = max(1, int(len(skeletons) * sealed_skeleton_share))
    n_dev = max(1, int(len(skeletons) * dev_skeleton_share))
    return {"seed": seed,
            "sealed_occupations": occ[:sealed_occupations],
            "dev_occupations": occ[sealed_occupations:sealed_occupations + dev_occupations],
            "sealed_kind": kinds[0], "dev_kind": kinds[1] if len(kinds) > 1 else None,
            "dev_surface": [f for f in families if f != "standard"][rng.randrange(max(1, len(families) - 1))],
            "sealed_skeletons": skeletons[:n_sealed], "dev_skeletons": skeletons[n_sealed:n_sealed + n_dev],
            **({"sealed_quirks": sorted(rng.sample(sorted(quirks), sealed_quirks)), "retired": sorted(retired)}
               if sealed_quirks else {})}


def assign(record, p):
    """sealed_syn = every sample of the sealed occupations (so its shops are disjoint from train); the sealed
    projection kind and sealed skeletons exist ONLY there: on any other shop they are dropped (None). Then one
    dev axis each, else train."""
    if record["occupation"] in p["sealed_occupations"]:
        return "sealed_syn"
    if record["projection_kind"] == p["sealed_kind"] or record["skeleton_hash"] in p["sealed_skeletons"]:
        return None
    if record["occupation"] in p["dev_occupations"]:
        return "dev_unseen_occupation"
    if record["projection_kind"] == p["dev_kind"]:
        return "dev_unseen_projection"
    if record["skeleton_hash"] in p["dev_skeletons"]:
        return "dev_unseen_composition"
    if record["surface_family"] == p["dev_surface"]:
        return "dev_unseen_surface"
    return "train_syn"


def normalised(question):
    s = unicodedata.normalize("NFD", question.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def dedupe(records, cap_per_skeleton=60, seed=0):
    """Drop exact IR duplicates and duplicate normalised questions; cap samples per (split, skeleton)."""
    rng = random.Random(seed)
    order = list(records)
    rng.shuffle(order)
    seen_ir, seen_q, per_skeleton, kept = set(), set(), Counter(), []
    dropped = Counter()
    for r in order:
        key_ir, key_q = (r["split"], r["ir_hash"], r["shop_id"]), (r["split"], normalised(r["question"]))
        if key_ir in seen_ir:
            dropped["duplicate_ir_on_shop"] += 1
            continue
        if key_q in seen_q:
            dropped["duplicate_question"] += 1
            continue
        if per_skeleton[(r["split"], r["skeleton_hash"])] >= cap_per_skeleton:
            dropped["skeleton_cap"] += 1
            continue
        seen_ir.add(key_ir)
        seen_q.add(key_q)
        per_skeleton[(r["split"], r["skeleton_hash"])] += 1
        kept.append(r)
    kept.sort(key=lambda r: r["sample_id"])
    return kept, dict(dropped)


def leakage(records, p):
    """Hard checks against the plan: held-out skeletons/occupations/kind never leave sealed_syn, dev axes never
    appear in train_syn, and sealed_syn shares no shop with train_syn."""
    by = defaultdict(set)
    for r in records:
        for axis, key in (("skeleton", "skeleton_hash"), ("occupation", "occupation"), ("kind", "projection_kind"),
                          ("ir", "ir_hash"), ("shop", "shop_id")):
            by[(r["split"], axis)].add(r[key])
        by[(r["split"], "question")].add(normalised(r["question"]))
    problems = []
    for split in SPLITS:
        if split == "sealed_syn":
            continue
        if by[(split, "skeleton")] & set(p["sealed_skeletons"]):
            problems.append(f"sealed skeleton also in {split}")
        if by[(split, "occupation")] & set(p["sealed_occupations"]):
            problems.append(f"sealed occupation also in {split}")
        if p["sealed_kind"] in by[(split, "kind")]:
            problems.append(f"sealed kind also in {split}")
    # the same IR/question text on two different shops are two different questions; shops must be disjoint
    if by[("sealed_syn", "shop")] & by[("train_syn", "shop")]:
        problems.append("sealed_syn shares a shop with train_syn")
    if by[("train_syn", "occupation")] & set(p["dev_occupations"]):
        problems.append("dev occupation in train_syn")
    if p["dev_kind"] in by[("train_syn", "kind")]:
        problems.append("dev kind in train_syn")
    if by[("train_syn", "skeleton")] & set(p["dev_skeletons"]):
        problems.append("dev skeleton in train_syn")
    if p["dev_surface"] in {r["surface_family"] for r in records if r["split"] == "train_syn"}:
        problems.append("dev surface family in train_syn")
    return problems


def diversity(records, train_skeletons=()):
    train_skeletons = set(train_skeletons)
    out = {}
    for split in SPLITS:
        rs = [r for r in records if r["split"] == split]
        if not rs:
            continue
        sk = Counter(r["skeleton_hash"] for r in rs)
        out[split] = {"n": len(rs), "unique_ir": len({r["ir_hash"] for r in rs}), "unique_skeleton": len(sk),
                      "unique_surface_template": len({r["surface_template"] for r in rs}),
                      "shops": len({r["shop_id"] for r in rs}), "occupations": len({r["occupation"] for r in rs}),
                      "kinds": len({r["projection_kind"] for r in rs}),
                      "skeletons_not_in_train_alignment": round(sum(1 for s in sk if s not in train_skeletons) / max(1, len(sk)), 3),
                      "max_per_skeleton": max(sk.values()), "median_per_skeleton": sorted(sk.values())[len(sk) // 2],
                      "by_family": dict(Counter(r["family"] for r in rs).most_common()),
                      "by_surface": dict(Counter(r["surface_family"] for r in rs)),
                      "by_occupation": dict(Counter(r["occupation"] for r in rs)),
                      "by_kind": dict(Counter(r["projection_kind"] for r in rs))}
    return out


def saturation(records, step=500):
    """unique skeletons as a function of sample count (train_syn), to show when generation saturates."""
    rs = [r for r in records if r["split"] == "train_syn"]
    seen, curve = set(), []
    for i, r in enumerate(rs, 1):
        seen.add(r["skeleton_hash"])
        if i % step == 0 or i == len(rs):
            curve.append((i, len(seen)))
    return curve
