"""Per-shop facts the deterministic unanswerable layer needs, pickled for rebuild_submission.py --facts.

    python scripts/shop_facts.py ../public_test/public_test --out ../work/facts_public.pkl [--cache ../work/cache]

{business_id: {"recorded": column keys, "ranges": data date ranges, "caps": capability list (card.py)}} so an
old run can be re-decided with today's unrecorded rules (column kinds, out-of-range periods, capabilities)
without an LLM.
"""
import argparse
import glob
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import card, loader, semantic, unrecorded  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default="../work/cache")
    args = ap.parse_args()
    facts = {}
    for bdir in sorted(glob.glob(os.path.join(args.split_dir, "data", "*"))):
        b = os.path.basename(bdir)
        _, tables = loader.load_cached(bdir, args.cache)
        rp = os.path.join(bdir, "README.md")
        readme = open(rp, encoding="utf-8").read() if os.path.exists(rp) else ""
        try:
            sem = semantic.build(tables, readme)
        except Exception as e:  # noqa: BLE001
            print(f"[semantic] {b} failed: {type(e).__name__}: {e}", flush=True)
            sem = {}
        caps, _ = card.build(sem, tables, readme)
        facts[b] = {"recorded": unrecorded.recorded(tables), "ranges": unrecorded.data_ranges(sem), "caps": caps}
        print(b, "absent:", [k for k, (h, _) in caps.items() if not h], flush=True)
    with open(args.out, "wb") as f:
        pickle.dump(facts, f)
    print(f"{len(facts)} shops -> {args.out}")


if __name__ == "__main__":
    main()
