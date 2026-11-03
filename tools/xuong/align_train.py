"""Conservative AST alignment of correct TRAIN teacher programs, followed by real execution.

Unsupported programs stay in the coverage denominator. No eval/exec of teacher text during mapping.
The sealed business list is applied before opening teacher logs or inspecting question text.
"""
import argparse
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from .ir import IR, Period, Filter
from .forbidden import require, Unsupported
from .compiler import compile_ir
from .validator import prepare, run, is_correct, ROOT

SEALED = frozenset("biz_104 biz_108 biz_111 biz_117 biz_118 biz_120 biz_121 biz_123 biz_128 biz_130".split())


@dataclass(frozen=True)
class Mask:
    period: Period | None = None
    filters: tuple = ()
    valid: bool = False

    def combine(self, other):
        if not isinstance(other, Mask):
            raise Unsupported("mask is not a supported conjunction")
        if self.period and other.period and self.period != other.period:
            raise Unsupported("multiple periods in a single mask")
        return Mask(self.period or other.period, self.filters + other.filters, self.valid or other.valid)


@dataclass(frozen=True)
class Frame:
    name: str
    mask: Mask = Mask()


@dataclass(frozen=True)
class Column:
    frame: Frame
    name: str


COLUMN_FILTERS = {"product_code": "product", "product_key": "product", "customer_key": "customer",
                  "group": "group", "customer_group": "customer_group", "channel": "channel",
                  "payment_method": "payment", "staff": "staff", "base_unit": "base_unit",
                  "active_ingredient": "active_ingredient"}


def map_program(code):
    """Map a closed, small expression grammar. Any unconsumed statement rejects the whole program."""
    env = {"L": Frame("L"), "O": Frame("O"), "AS_OF": "AS_OF"}

    def measure(column, fn):
        frame = column.frame
        if not frame.mask.valid or not frame.mask.period:
            raise Unsupported("missing explicit valid-order/date mask")
        metric = {("L", "amount", "sum"): "revenue", ("O", "revenue", "sum"): "revenue",
                  ("L", "qty_base", "sum"): "qty_base", ("L", "order_id", "nunique"): "order_count",
                  ("O", "order_id", "nunique"): "order_count", ("L", "customer_key", "nunique"): "customer_count",
                  ("O", "customer_key", "nunique"): "customer_count"}.get((frame.name, column.name, fn))
        if metric is None:
            raise Unsupported("unsupported aggregate expression")
        return IR(metric, frame.mask.period, filters=frame.mask.filters)

    def visit(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, (ast.List, ast.Tuple)):
            return tuple(visit(x) for x in n.elts)
        if isinstance(n, ast.Attribute):
            base = visit(n.value)
            if isinstance(base, Frame):
                return Mask(valid=True) if n.attr == "counts" else Column(base, n.attr)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitAnd):
            left, right = visit(n.left), visit(n.right)
            if isinstance(left, Mask):
                return left.combine(right)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Eq, ast.NotEq)):
            col, value = visit(n.left), visit(n.comparators[0])
            if isinstance(col, Column) and col.name in COLUMN_FILTERS and isinstance(value, (str, int, float)):
                return Mask(filters=(Filter(COLUMN_FILTERS[col.name], (value,), "not_in" if isinstance(n.ops[0], ast.NotEq) else "in"),))
        if isinstance(n, ast.Subscript):
            if isinstance(n.value, ast.Attribute) and n.value.attr == "loc":
                frame = visit(n.value.value)
                mask, col = visit(n.slice)
                if isinstance(frame, Frame) and isinstance(mask, Mask) and isinstance(col, str):
                    return Column(Frame(frame.name, frame.mask.combine(mask)), col)
            base, index = visit(n.value), visit(n.slice)
            if isinstance(base, Frame):
                if isinstance(index, Mask):
                    return Frame(base.name, base.mask.combine(index))
                if isinstance(index, str):
                    return Mask(valid=True) if index == "counts" else Column(base, index)
        if isinstance(n, ast.Call) and not n.keywords:
            if isinstance(n.func, ast.Name) and n.func.id in {"int", "float", "round"}:
                if len(n.args) not in {1, 2} or (len(n.args) == 2 and (n.func.id != "round" or visit(n.args[1]) != 0)):
                    raise Unsupported("unsupported rounding wrapper")
                return visit(n.args[0])
            if isinstance(n.func, ast.Name) and n.func.id == "len" and len(n.args) == 1:
                frame = visit(n.args[0])
                if isinstance(frame, Frame) and frame.name == "O":
                    return measure(Column(frame, "order_id"), "nunique")
            if isinstance(n.func, ast.Attribute):
                name = n.func.attr
                if isinstance(n.func.value, ast.Name) and n.func.value.id == "H":
                    args = tuple(visit(a) for a in n.args)
                    if name == "in_period" and len(args) == 2 and isinstance(args[0], Column) and args[0].name == "ts" and isinstance(args[1], Period):
                        return Mask(period=args[1])
                    if name in {"today", "yesterday", "this_month", "last_month", "this_week", "last_week", "year_to_date", "prev_month_same_days"} and args == ("AS_OF",):
                        return Period(name)
                    if name in {"last_n_days", "month_no_year"} and len(args) == 2 and args[1] == "AS_OF":
                        return Period(name, args[:1])
                    if name in {"month", "quarter", "year", "day", "days"} and all(isinstance(a, (int, str)) for a in args):
                        return Period("range" if name == "days" else name, args)
                base = visit(n.func.value)
                if name == "copy" and isinstance(base, Frame) and not n.args:
                    return base
                if name in {"sum", "nunique"} and isinstance(base, Column) and not n.args:
                    return measure(base, name)
                if name == "isin" and isinstance(base, Column) and base.name in COLUMN_FILTERS and len(n.args) == 1:
                    values = visit(n.args[0])
                    if isinstance(values, tuple) and all(isinstance(v, (str, int, float)) for v in values):
                        return Mask(filters=(Filter(COLUMN_FILTERS[base.name], values),))
        if isinstance(n, ast.Dict):
            return {visit(k): visit(v) for k, v in zip(n.keys, n.values)}
        raise Unsupported("unsupported AST: " + ast.dump(n, include_attributes=False)[:160])

    try:
        tree = ast.parse(code)
        for statement in tree.body:
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
                env[statement.targets[0].id] = visit(statement.value)
            else:
                raise Unsupported("unsupported statement: " + type(statement).__name__)
        result = env.get("ANSWER")
        if not isinstance(result, dict) or set(result) != {"type", "answer"} or result["type"] != "number" or not isinstance(result["answer"], IR):
            raise Unsupported("answer is not a supported scalar measure")
        ir = result["answer"]
        require(ir)
        return ir
    except (KeyError, TypeError, SyntaxError, AttributeError, ValueError) as exc:
        raise Unsupported(str(exc)) from exc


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


def property_evidence(path):
    """Require a successful, current JUnit report with the specific quantity invariants."""
    if not path or not Path(path).is_file():
        return (), {"accepted": False, "reason": "JUnit evidence not supplied"}
    path = Path(path)
    root = ET.parse(path).getroot()
    cases = root.findall(".//testcase")
    successful = {c.attrib["name"] for c in cases if not any(c.find(t) is not None for t in ("failure", "error", "skipped"))}
    required = {"test_split_line_and_convert_unit_and_shuffle", "test_stock_identity_and_ids",
                "test_real_loader_executor[qty_base-extra3]", "test_independent_raw_import_with_dedup_return_and_blanks"}
    sources = [*sorted((ROOT / "tools/xuong").glob("*.py")), *sorted((ROOT / "tests/xuong").glob("*.py"))]
    stale = [str(p.relative_to(ROOT)) for p in sources if p.stat().st_mtime > path.stat().st_mtime]
    accepted = bool(cases) and len(successful) == len(cases) and required <= successful and not stale
    return (("qty_base/total/-",) if accepted else ()), {
        "accepted": accepted, "path": str(path), "sha256": sha256(path.read_bytes()).hexdigest(),
        "tests": len(cases), "stale_sources": stale,
        "missing_cases": sorted(required - successful)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", default=["runs/t38_0", "runs/t38_1", "runs/t31_train"])
    parser.add_argument("--out", default="work/xuong/p1_alignment")
    parser.add_argument("--tests-xml", default="work/xuong/p1_tests.xml")
    args = parser.parse_args()
    split = ROOT / "train/train"  # deliberately no arbitrary split/test override
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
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
