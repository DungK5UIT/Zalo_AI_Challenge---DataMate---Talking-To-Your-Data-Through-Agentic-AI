"""Group the non-KHỚP samples of a pilot/corpus run by status x family x projection kind, with one example each.

    python -m tools.xuong.mismatches work/xuong/pilot_p2/records.jsonl [--examples 2]
"""
import argparse
from collections import Counter, defaultdict
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("--examples", type=int, default=1)
    args = ap.parse_args()
    rows = [json.loads(l) for l in open(args.records, encoding="utf-8")]
    bad = [r for r in rows if r["status"] != "KHỚP"]
    print(f"{len(rows)} samples, {len(bad)} not KHỚP: {dict(Counter(r['status'] for r in bad))}")
    groups = defaultdict(list)
    for r in bad:
        groups[(r["status"], r["family"], r["projection_kind"])].append(r)
    for key, rs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"\n== {key[0]} | {key[1]} | {key[2]}: {len(rs)}")
        for r in rs[:args.examples]:
            ir = r["ir"]
            print(f"  q: {r['question']}")
            print(f"  ir: metric={ir['metric']} period={ir['period']} agg={ir['aggregation']} filters={ir['filters']} group_by={ir.get('group_by')} "
                  f"shape={ir.get('output_shape')} mean_per={ir.get('mean_per')} cmp={ir.get('comparison')} unit={ir.get('unit')}")
            print(f"  oracle={r['oracle_answer']}  actual={r['actual']}")
            print(f"  diag={[str(d)[:200] for d in r['diagnostics']][:3]}")


if __name__ == "__main__":
    main()
