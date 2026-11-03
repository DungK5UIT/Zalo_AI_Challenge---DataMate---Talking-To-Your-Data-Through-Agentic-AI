"""P2 acceptance run: occupations x projection kinds x basic IRs through the REAL loader (validator.validate).

    python -m tools.xuong.projection_roundtrip [--occupations a,b,...] [--kinds k1,k2] [--out work/xuong/p2_roundtrip]

Writes the table to tools/xuong/reports/<date>_projection_roundtrip.md. Statuses are the validator's
(KHỚP / LỆCH_LOADER / LỆCH_COMPILER / LỖI_CHẠY); "BỎ" = the projection does not record a field the IR needs, so
the sample is unanswerable on that projection and is not validated. "answer=" says whether the compiled answer
still equals the oracle's even when the validator refuses the label (e.g. no standard L table).
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import time

from .ir import IR, Period
from .oracle import answer
from .projections import KINDS, project
from .shops import generate_shop
from .validator import validate, MATCH

ROOT = Path(__file__).resolve().parents[2]
CALENDAR = ROOT / "train/train/calendar.csv"
DEFAULT_OCCUPATIONS = ["Tạp hoá", "Quán ăn", "Nhà thuốc", "Thời trang online", "Văn phòng phẩm"]
NEEDS = {"revenue": {"sales"}, "order_count": {"sales"}, "qty_base": {"sales", "product"}, "customer_count": {"sales", "customer"}}


def irs(book):
    """Four metric totals over a whole month in the middle of the data (§2 month)."""
    y, m = map(int, book.coverage_start[:7].split("-"))
    m += 1
    if m > 12:
        y, m = y + 1, 1
    return [IR(metric, Period("month", (y, m))) for metric in NEEDS]


def run(occupations, kinds, out):
    import csv
    with open(CALENDAR, encoding="utf-8") as f:
        calendar = list(csv.DictReader(f))
    out = Path(out)
    records, started = [], time.time()
    for occ in occupations:
        i = DEFAULT_OCCUPATIONS.index(occ) + 1 if occ in DEFAULT_OCCUPATIONS else len(DEFAULT_OCCUPATIONS) + 1 + occupations.index(occ)
        book, meta = generate_shop(occ, i, months=3, scale="small")
        as_of = book.coverage_end
        for kind in kinds:
            pr = project(book, meta, kind, out / "shops", seed=i)
            for ir in irs(book):
                expected = answer(ir, book, as_of, calendar)
                rec = {"occupation": occ, "kind": kind, "metric": ir.metric, "expected": expected}
                if not NEEDS[ir.metric] <= set(book.recorded):
                    rec.update(status="BỎ_SỔ", note="ledger does not record " + ",".join(sorted(NEEDS[ir.metric] - set(book.recorded))))
                elif not NEEDS[ir.metric] <= set(pr["recorded_fields"]):
                    rec.update(status="BỎ", note="projection drops " + ",".join(sorted(NEEDS[ir.metric] - set(pr["recorded_fields"]))))
                else:
                    r = validate(ir, book, pr["path"], out / "cache", str(CALENDAR), as_of)
                    rec.update(status=r.status, actual=r.actual, diagnostics=[str(d)[:300] for d in r.diagnostics if d],
                               answer_agrees=(r.actual == r.expected))
                records.append(rec)
                print(f"[{time.time() - started:6.0f}s] {occ:18s} {kind:34s} {ir.metric:15s} {rec['status']:14s} {rec.get('note', '')}", flush=True)
    return records


def report(records, path):
    kinds = sorted({r["kind"] for r in records}, key=KINDS.index)
    statuses = ["KHỚP", "LỆCH_LOADER", "LỆCH_COMPILER", "LỆCH_ORACLE", "LỖI_CHẠY", "BỎ", "BỎ_SỔ"]
    statuses = list(dict.fromkeys(statuses))
    lines = [f"# Vòng lặp chiếu sổ P2 — {date.today().isoformat()}", "",
             f"{len({r['occupation'] for r in records})} nghề × {len(kinds)} kiểu sổ × 4 IR (revenue, order_count, qty_base, customer_count; "
             "Period month giữa dữ liệu; tiệm nhỏ 3 tháng, seed 1..5). Trạng thái do `validator.validate` gán; "
             "`BỎ` = kiểu sổ không ghi trường IR cần (unanswerable trên sổ đó, không chạy); `BỎ_SỔ` = sổ sự kiện không ghi trường đó.", "",
             "## Theo kiểu sổ", "", "| Kiểu sổ | " + " | ".join(statuses) + " | đáp án trùng oracle (trong số đã chạy) |",
             "|---|" + "---|" * (len(statuses) + 1)]
    for k in kinds:
        rs = [r for r in records if r["kind"] == k]
        c = Counter(r["status"] for r in rs)
        ran = [r for r in rs if "answer_agrees" in r]
        agree = sum(r["answer_agrees"] for r in ran)
        lines.append(f"| `{k}` | " + " | ".join(str(c.get(s, 0)) for s in statuses) + f" | {agree}/{len(ran)} |")
    total = Counter(r["status"] for r in records)
    lines += ["", "Tổng: " + ", ".join(f"{s} {total.get(s, 0)}" for s in statuses) + f" / {len(records)} mẫu.", "", "## Theo kiểu sổ × IR", "",
              "| Kiểu sổ | IR | " + " | ".join(statuses) + " |", "|---|---|" + "---|" * len(statuses)]
    for k in kinds:
        for metric in NEEDS:
            c = Counter(r["status"] for r in records if r["kind"] == k and r["metric"] == metric)
            lines.append(f"| `{k}` | {metric} | " + " | ".join(str(c.get(s, 0)) for s in statuses) + " |")
    lines += ["", "## Lệch / lỗi — chẩn đoán", ""]
    groups = defaultdict(list)
    for r in records:
        if r["status"] not in {"KHỚP", "BỎ", "BỎ_SỔ"}:
            key = (r["kind"], r["status"], tuple(r.get("diagnostics", [])[:1]))
            groups[key].append(f"{r['occupation']}/{r['metric']}")
    if not groups:
        lines.append("Không có.")
    for (k, s, diag), who in sorted(groups.items()):
        lines.append(f"- `{k}` — {s} ({len(who)}: {', '.join(who[:6])}{'…' if len(who) > 6 else ''}): {diag[0] if diag else ''}")
    lines += ["", "## Trường bị kiểu sổ bỏ (BỎ)", ""]
    for r in records:
        if r["status"] == "BỎ":
            lines.append(f"- `{r['kind']}` {r['occupation']}/{r['metric']}: {r['note']}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--occupations", default=",".join(DEFAULT_OCCUPATIONS))
    ap.add_argument("--kinds", default=",".join(KINDS))
    ap.add_argument("--out", default="work/xuong/p2_roundtrip")
    ap.add_argument("--report", default=f"tools/xuong/reports/{date.today().isoformat()}_projection_roundtrip.md")
    a = ap.parse_args()
    records = run(a.occupations.split(","), a.kinds.split(","), a.out)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    store = Path(a.out) / "records.json"   # merged across partial runs (one occupation per call fits a shell timeout)
    merged = {(r["occupation"], r["kind"], r["metric"]): r for r in (json.loads(store.read_text(encoding="utf-8")) if store.exists() else [])}
    merged.update({(r["occupation"], r["kind"], r["metric"]): r for r in records})
    records = list(merged.values())
    store.write_text(json.dumps(records, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(report(records, a.report))


if __name__ == "__main__":
    main()
