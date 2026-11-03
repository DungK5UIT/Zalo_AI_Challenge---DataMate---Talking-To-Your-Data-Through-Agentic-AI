from dataclasses import replace
from pathlib import Path
import pytest

from tools.xuong.ir import IR, Period, Filter
from tools.xuong.compiler import compile_ir
from tools.xuong.validator import validate, MATCH, LOADER, ORACLE
from tools.xuong.align_train import map_program, evaluate_gate
from tools.xuong.forbidden import Unsupported
from fixtures import book, write_shop

CALENDAR = Path("train/train/calendar.csv").resolve()
P = Period("month", (2026, 2))


@pytest.mark.parametrize("metric,extra", [
    ("revenue", {}), ("order_count", {}), ("customer_count", {}), ("qty_base", {}),
    ("qty_in_unit", {"unit": "chai"}), ("gross_profit", {}), ("avg_order_value", {}),
    ("revenue", {"filters": (Filter("channel", ("Online",)),)}),
    ("revenue", {"aggregation": "count_where", "group_by": "order", "threshold_op": "ge", "threshold": 24000}),
    ("qty_base", {"aggregation": "topk", "group_by": "product", "k": 2, "output_shape": "list_ordered"}),
])
def test_real_loader_executor(tmp_path, metric, extra):
    b = book()
    shop = write_shop(b, tmp_path / "shop", duplicate=True, blanks=True, shuffled=True)
    r = validate(IR(metric, P, **extra), b, shop, tmp_path / "cache", CALENDAR, "2026-02-28")
    assert r.status == MATCH, r


def test_loader_corruption_is_not_compiler_failure(tmp_path):
    b = book()
    shop = write_shop(b, tmp_path / "shop")
    path = shop / "ban_hang.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("144000", "144001"), encoding="utf-8")
    r = validate(IR("revenue", P), b, shop, tmp_path / "cache", CALENDAR, "2026-02-28")
    assert r.status == LOADER


def test_short_readme_unit_loss_is_detected_even_if_revenue_matches(tmp_path):
    b = book()
    shop = write_shop(b, tmp_path / "shop", short_readme=True)
    r = validate(IR("revenue", P), b, shop, tmp_path / "cache", CALENDAR, "2026-02-28")
    assert r.status == LOADER
    assert r.actual == r.expected
    assert "sales multiset differs" in r.diagnostics[0]


def test_external_reference_does_not_relabel_oracle(tmp_path):
    b = book()
    r = validate(IR("revenue", P), b, tmp_path / "nonexistent", tmp_path / "cache", CALENDAR,
                 "2026-02-28", reference={"type": "number", "answer": 1})
    assert r.status == ORACLE and r.expected["answer"] == 174000


def test_ast_alignment_consumes_every_statement():
    code = '''p = H.month(2026, 2)
m = L.counts & H.in_period(L.ts, p) & (L.channel == "Online")
ANSWER = {"type": "number", "answer": int(round(L.loc[m, "amount"].sum()))}
'''
    ir = map_program(code)
    assert ir == IR("revenue", P, filters=(Filter("channel", ("Online",)),))
    assert compile(compile_ir(ir), "<compiled>", "exec")
    for bad in (code + "print('extra')", code.replace("L.counts & ", ""), code.replace('L.channel', 'L.unknown')):
        with pytest.raises(Unsupported):
            map_program(bad)


def test_gate_never_passes_empty_or_unvalidated_small_families():
    assert not evaluate_gate({})["pass"]
    assert not evaluate_gate({"revenue/total/-": {"supported": 25, "correct": 24}})["pass"]
    assert not evaluate_gate({"revenue/total/-": {"supported": 1, "correct": 1}})["pass"]
    assert evaluate_gate({"revenue/total/-": {"supported": 25, "correct": 25}})["pass"]


def test_compiler_uses_order_table_when_no_lines(tmp_path):
    from tools.xuong.validator import prepare, run
    path = tmp_path / "shop"
    path.mkdir()
    (path / "orders.csv").write_text('Mã đơn hàng,Ngày bán,Trạng thái,Tiền hàng\nO1,2026-02-01,Hoàn thành,150\nO2,2026-02-28,Trả hàng,200\n', encoding="utf-8")
    (path / "README.md").write_text('## Cột trong `orders.csv`\n- **Tiền hàng**: tiền hàng của đơn.\n', encoding="utf-8")
    biz = prepare(path, tmp_path / "cache")
    actual, _, error = run(compile_ir(IR("revenue", P)), biz["pickle"], str(CALENDAR), "2026-02-28", semantic_path=biz.get("semantic"))
    assert not error and actual == {"type": "number", "answer": 150}
