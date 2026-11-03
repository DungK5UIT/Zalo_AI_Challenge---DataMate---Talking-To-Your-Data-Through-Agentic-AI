"""Conservative AST alignment of correct TRAIN teacher programs, followed by real execution.

Unsupported programs stay in the coverage denominator. No eval/exec of teacher text during mapping.
The sealed business list is applied before opening teacher logs or inspecting question text.
"""
import argparse
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from .ir import IR, Period, Filter
from .forbidden import require, Unsupported
from .compiler import compile_ir
from .validator import prepare, run, is_correct, ROOT

SEALED = frozenset("biz_104 biz_108 biz_111 biz_117 biz_118 biz_120 biz_121 biz_123 biz_128 biz_130".split())


from .mapper import map_program  # noqa: E402  (closed symbolic grammar; see mapper.py)


def evaluate_gate(families, property_families=()):
    """No vacuous pass: at least one measured >=20 family, and every supported family is checked."""
    eligible = [name for name, r in families.items() if r["supported"] >= 20]
    failures = []
    for name, r in families.items():
        n = r["supported"]
        if not n:
            continue
        if n >= 20 and r["correct"] / n < .99:
            failures.append(name + ": compiler accuracy below 99%")
        if n < 20 and name not in property_families:
            failures.append(name + ": fewer than 20 examples; no recorded property-test evidence")
    if not eligible:
        failures.append("no family has at least 20 executed supported questions")
    return {"pass": not failures, "failures": failures}


# Families with fewer than 20 train questions are accepted only through these property tests (tests/xuong).
COMMON = ("test_split_line_and_convert_unit_and_shuffle", "test_stock_identity_and_ids",
          "test_independent_raw_import_with_dedup_return_and_blanks", "test_mapper_rejects_label_fitting_shapes")
FAMILY_TESTS = {
    "qty_base/total/-": COMMON + ("test_real_loader_executor[qty_base-extra3]",),
    "cancel_rate/total/-": COMMON + ("test_cancel_rate_and_cancelled_count_use_every_order_by_order_date", "test_real_loader_new_families[ir0]"),
    "cancelled_count/total/-": COMMON + ("test_cancel_rate_and_cancelled_count_use_every_order_by_order_date", "test_real_loader_new_families[ir1]"),
    "revenue/argmax/day": COMMON + ("test_day_argmax_shift_filter_and_staff_ranking", "test_real_loader_new_families[ir2]"),
    "revenue/argmax/staff": COMMON + ("test_day_argmax_shift_filter_and_staff_ranking", "test_real_loader_new_families[ir3]"),
    "revenue/argmax/customer": COMMON + ("test_day_argmax_shift_filter_and_staff_ranking", "test_real_loader_new_families[ir4]"),
    "order_count/count_where/customer": COMMON + ("test_count_where_over_customers_and_products_and_product_name_filter", "test_real_loader_new_families[ir5]"),
    "order_count/count_where/product": COMMON + ("test_count_where_over_customers_and_products_and_product_name_filter", "test_real_loader_new_families[ir6]"),
    "qty_base/count_where/product": COMMON + ("test_count_where_over_customers_and_products_and_product_name_filter", "test_real_loader_new_families[ir6]"),
    "gross_profit/total/-": COMMON + ("test_count_where_over_customers_and_products_and_product_name_filter", "test_real_loader_new_families[ir9]",
                                      "test_weighted_cost_is_not_average_of_prices_or_profit_recomputation"),
    "revenue/count_where/order": COMMON + ("test_threshold_inclusive_and_strict", "test_real_loader_executor[revenue-extra8]"),
    "revenue/share_percent/-": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_new_families[ir10]"),
    "revenue/pct_change/-": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_new_families[ir11]"),
    "revenue/diff/-": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_new_families[ir12]"),
    "qty_base/argmax/product": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_new_families[ir13]"),
    "qty_base/topk/product": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_executor[qty_base-extra9]"),
    "revenue/topk/customer": COMMON + ("test_shares_comparisons_ranking", "test_real_loader_new_families[ir14]"),
    "avg_order_value/total/-": COMMON + ("test_hand_computed_totals", "test_real_loader_executor[avg_order_value-extra6]"),
    "customer_count/total/-": COMMON + ("test_hand_computed_totals", "test_real_loader_executor[customer_count-extra2]"),
    "debt_at/total/-": COMMON + ("test_hand_computed_totals", "test_outside_period_and_debt_payment_not_revenue"),
    "debt_repaid/total/-": COMMON + ("test_hand_computed_totals", "test_outside_period_and_debt_payment_not_revenue"),
    "debt_added/total/-": COMMON + ("test_hand_computed_totals", "test_outside_period_and_debt_payment_not_revenue"),
    "purchase_spend/total/-": COMMON + ("test_hand_computed_totals",),
    "net_profit/total/-": COMMON + ("test_hand_computed_totals", "test_missing_data_not_zero"),
}


def property_evidence(path):
    """Accept a family only from a successful, current JUnit report that contains all of its listed tests."""
    if not path or not Path(path).is_file():
        return (), {"accepted": False, "reason": "JUnit evidence not supplied"}
    path = Path(path)
    root = ET.parse(path).getroot()
    cases = root.findall(".//testcase")
    successful = {c.attrib["name"] for c in cases if not any(c.find(t) is not None for t in ("failure", "error", "skipped"))}
    sources = [*sorted((ROOT / "tools/xuong").glob("*.py")), *sorted((ROOT / "tests/xuong").glob("*.py"))]
    stale = [str(p.relative_to(ROOT)) for p in sources if p.stat().st_mtime > path.stat().st_mtime]
    all_green = bool(cases) and len(successful) == len(cases) and not stale
    accepted = tuple(sorted(f for f, tests in FAMILY_TESTS.items() if all_green and set(tests) <= successful))
    return accepted, {
        "accepted": bool(accepted), "path": str(path), "sha256": sha256(path.read_bytes()).hexdigest(),
        "tests": len(cases), "failed_or_skipped": len(cases) - len(successful), "stale_sources": stale,
        "families_with_evidence": list(accepted),
        "families_missing_tests": {f: sorted(set(t) - successful) for f, t in FAMILY_TESTS.items() if f not in accepted}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", default=["runs/t38_0", "runs/t38_1", "runs/t31_train"])
    parser.add_argument("--out", default="work/xuong/p1_alignment")
    parser.add_argument("--tests-xml", default="work/xuong/p1_tests.xml")
    parser.add_argument("--regate", action="store_true", help="recompute the gate of an existing records.jsonl with the current property evidence")
    args = parser.parse_args()
    split = ROOT / "train/train"  # deliberately no arbitrary split/test override
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.regate:
        records = [json.loads(l) for l in (out / "records.jsonl").read_text(encoding="utf-8").splitlines()]
        families = defaultdict(lambda: Counter(total=0, supported=0, correct=0, runtime_error=0, wrong=0))
        for r in records:
            fam = families[r["family"]]
            fam["total"] += 1
            if r["supported"]:
                fam["supported"] += 1
                fam["correct" if r["correct"] else "runtime_error" if r.get("error") else "wrong"] += 1
        checked_families, evidence = property_evidence(args.tests_xml)
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        report.update(families=dict(families), gate=evaluate_gate(families, checked_families), property_evidence=evidence,
                      source_sha256={str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "tools/xuong").glob("*.py"))})
        (out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"families": report["families"], "gate": report["gate"], "property_evidence": evidence}, ensure_ascii=False, indent=1))
        return
    questions = [q for q in map(json.loads, (split / "questions.jsonl").read_text(encoding="utf-8").splitlines()) if q["business_id"] not in SEALED]
    ids = {q["id"] for q in questions}
    refs = {r["id"]: r for r in map(json.loads, (split / "answers.jsonl").read_text(encoding="utf-8").splitlines()) if r["id"] in ids}
    families = defaultdict(lambda: Counter(total=0, supported=0, correct=0, runtime_error=0, wrong=0))
    records, businesses = [], {}
    for q in questions:
        mapped, reasons, evidence = None, [], None
        for directory in args.runs:
            path = (ROOT / directory / "logs" / (q["id"] + ".json")).resolve()
            if not path.is_relative_to((ROOT / "runs").resolve()):
                raise ValueError("teacher paths must be under runs/")
            if not path.exists():
                continue
            lg = json.loads(path.read_text(encoding="utf-8"))
            if lg.get("business_id") != q["business_id"]:
                raise ValueError("teacher log business does not match train question")
            for a in lg.get("attempts", []):
                if a.get("error") or not isinstance(a.get("answer"), dict) or not a.get("code") or not is_correct(a["answer"], refs[q["id"]]):
                    continue
                try:
                    mapped = map_program(a["code"])
                    evidence = {"path": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes()).hexdigest(),
                                "program_sha256": sha256(a["code"].encode()).hexdigest(), "seed": a.get("seed")}
                    break
                except Unsupported as exc:
                    reasons.append(str(exc))
            if mapped:
                break
        record = {"id": q["id"], "business_id": q["business_id"], "supported": mapped is not None}
        family = mapped.family if mapped else "unsupported"
        families[family]["total"] += 1
        if mapped:
            families[family]["supported"] += 1
            b = q["business_id"]
            if b not in businesses:
                businesses[b] = prepare(split / "data" / b, out / "cache")
            biz = businesses[b]
            program = compile_ir(mapped)
            if not biz:
                actual, error = None, "prepare_business failed"
            else:
                actual, _, error = run(program, biz["pickle"], str(split / "calendar.csv"), q["as_of_date"],
                    semantic_path=biz.get("semantic"), question=q["question"])
            correct = bool(actual is not None and not error and is_correct(actual, refs[q["id"]]))
            families[family]["correct" if correct else "runtime_error" if error else "wrong"] += 1
            record.update(ir=mapped.to_dict(), ir_hash=mapped.ir_hash, skeleton_hash=mapped.skeleton_hash,
                          program=program, actual=actual, reference=refs[q["id"]], correct=correct, error=error,
                          provenance=evidence)
        else:
            record["reason"] = reasons[0] if reasons else "no label-correct teacher program found"
        record["family"] = family
        records.append(record)
        if len(records) % 100 == 0:
            print(f"aligned {len(records)}/{len(questions)}; supported={sum(r['supported'] for r in records)}", flush=True)
    checked_families, evidence = property_evidence(args.tests_xml)
    report = {"eligible_questions": len(questions), "sealed_shops_excluded": sorted(SEALED),
              "supported": sum(r["supported"] for r in records), "families": dict(families),
              "gate": evaluate_gate(families, checked_families), "property_evidence": evidence,
              "source_sha256": {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "tools/xuong").glob("*.py"))},
              "oracle_on_train": {"status": "separate_report", "path": "oracle_summary.json", "reason": "Run tools.xuong.train_import after alignment; never infer oracle success from compiler accuracy"}}
    (out / "records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
