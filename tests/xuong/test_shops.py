"""P2: shop generator and projections. Round-trips go through the real loader (validator.validate)."""
import csv
from pathlib import Path
import sqlite3
import sys

import pytest

from tools.xuong.invariants import errors
from tools.xuong.ir import IR, Period
from tools.xuong.ledger import LineAdded, StockReceived
from tools.xuong.projections import KINDS, project
from tools.xuong.shops import OCCUPATIONS, generate_shop, name_id
from tools.xuong.validator import validate, MATCH, LOADER

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "solution"))
from datamate.roles import readme_columns  # noqa: E402  (the real README parser decides what "listed" means)
from datamate.helpers import name_key  # noqa: E402

CALENDAR = Path("train/train/calendar.csv").resolve()


@pytest.mark.parametrize("occupation", [o.name for o in OCCUPATIONS])
@pytest.mark.parametrize("seed", [1, 2])
def test_every_occupation_generates_a_valid_ledger(occupation, seed):
    book, meta = generate_shop(occupation, seed, months=3, scale="small")
    assert errors(book) == []
    assert meta["n_orders"] > 0 and meta["n_products"] >= 8
    # recorded is truthful: cost lines exist iff "cost" recorded; no purchases unless the trade keeps them
    lines = [e for e in book.events if isinstance(e, LineAdded)]
    assert all((e.cost is not None) == ("cost" in book.recorded) for e in lines)
    if "purchases" not in book.recorded and not meta["has_cost"]:
        assert not any(isinstance(e, StockReceived) for e in book.events)
    assert "2025-01-01" <= book.coverage_start <= book.coverage_end <= "2026-09-30"


def test_same_seed_same_ledger_and_different_seed_differs():
    a, _ = generate_shop("Tạp hoá", 7)
    b, _ = generate_shop("Tạp hoá", 7)
    c, _ = generate_shop("Tạp hoá", 8)
    assert a.to_dict() == b.to_dict()
    assert a.to_dict() != c.to_dict()


def test_at_least_20_occupations_with_unseen_trades():
    assert len(OCCUPATIONS) >= 20
    assert sum(not o.seen_in_train for o in OCCUPATIONS) >= 8
    assert all(len(o.items) >= 8 for o in OCCUPATIONS)


def test_line_cost_is_weighted_lot_cost_at_sale_time():
    book, _ = generate_shop("Nhà thuốc", 3, months=3, scale="small")
    sales = book.sales()
    checked = 0
    for e in book.events:
        if isinstance(e, LineAdded) and checked < 30:
            checked += 1
            expected = book.weighted_cost(e.product, sales[e.sale_id].ts) * book.factor(e)
            assert abs(expected - __import__("decimal").Decimal(e.cost)) < 1


def test_names_only_customer_identity_matches_the_loader_key():
    from tools.xuong.shops import SURNAMES, MIDDLES, GIVENS, NICKNAMES
    for name in [f"{a} {b} {c}" for a in SURNAMES for b in MIDDLES for c in GIVENS] + NICKNAMES:
        assert name_id(name) == name_key(name).replace(" ", ""), name


def _data_columns(path):
    """{file or file::table: [columns]} of every data file in a shop folder."""
    out = {}
    for f in sorted(path.iterdir()):
        if f.suffix == ".csv":
            with f.open(encoding="utf-8-sig", newline="") as fh:
                out[f.name] = next(csv.reader(fh))
        elif f.suffix == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(f, read_only=True)
            for ws in wb.worksheets:
                rows = [[c for c in r] for r in ws.iter_rows(min_row=1, max_row=10, values_only=True)]
                header = max(rows, key=lambda r: sum(isinstance(v, str) for v in r))
                out.setdefault(f.name, [c for c in header if c is not None])
        elif f.suffix == ".sqlite":
            con = sqlite3.connect(f)
            for (t,) in con.execute("select name from sqlite_master where type='table'"):
                out[f"{f.name}::{t}"] = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
            con.close()
    return out


@pytest.mark.parametrize("kind", KINDS)
def test_every_projection_readme_lists_every_column(tmp_path, kind):
    for occupation in ("Tạp hoá", "Quán ăn", "Văn phòng phẩm"):
        book, meta = generate_shop(occupation, 1, months=3, scale="small")
        pr = project(book, meta, kind, tmp_path, seed=1)
        path = Path(pr["path"])
        described = readme_columns((path / "README.md").read_text(encoding="utf-8"))
        for table, cols in _data_columns(path).items():
            assert table in described, (kind, table, list(described))
            missing = [c for c in cols if c not in described[table]]
            assert not missing, (kind, table, missing)
        assert set(pr["recorded_fields"]) <= set(book.recorded)


def test_projection_is_deterministic(tmp_path):
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    a = project(book, meta, "handwritten_copy", tmp_path / "a", seed=1)
    b = project(book, meta, "handwritten_copy", tmp_path / "b", seed=1)
    for name in ("so_tay.csv", "danh_muc.csv", "README.md"):
        assert (Path(a["path"]) / name).read_bytes() == (Path(b["path"]) / name).read_bytes()


@pytest.mark.parametrize("kind", ["csv_pos_lines", "excel_monthly_sheets", "sqlite_multi_table",
                                  "handwritten_copy", "orders_plus_payments_split", "lines_plus_catalog_plus_purchases", "marketplace_export"])
def test_revenue_round_trips_through_the_real_loader(tmp_path, kind):
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    pr = project(book, meta, kind, tmp_path / "shops", seed=1)
    y, m = map(int, book.coverage_start[:7].split("-"))
    r = validate(IR("revenue", Period("month", (y, m + 1))), book, pr["path"], tmp_path / "cache", CALENDAR, book.coverage_end)
    assert r.status == MATCH, (r.status, r.diagnostics)


def test_orders_only_projection_is_refused_by_the_validator_but_answers_agree(tmp_path):
    """validator.audit_sales needs the standard L table; a book without lines never gets a KHỚP label even
    when the compiled answer (O fallback) equals the oracle. Recorded here as a known validator limit."""
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    pr = project(book, meta, "csv_orders_only", tmp_path / "shops", seed=1)
    assert "product" in pr["dropped"]
    y, m = map(int, book.coverage_start[:7].split("-"))
    r = validate(IR("revenue", Period("month", (y, m + 1))), book, pr["path"], tmp_path / "cache", CALENDAR, book.coverage_end)
    assert r.status == LOADER and r.diagnostics[0] == "standard sales fields missing"
    assert r.actual == r.expected


def test_expense_book_has_exactly_one_amount_role(tmp_path):
    """Regression: the header "Khoản chi" matched the loader's expense-amount role, so E was built from a text
    column and came out empty (net profit = gross profit). The expense book must expose one amount column."""
    from datamate import loader, roles
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    assert "expenses" in book.recorded
    pr = project(book, meta, "lines_plus_catalog_plus_purchases", tmp_path, seed=1)
    T = loader.load_business(str(pr["path"]))
    RL = roles.assign(T, (Path(pr["path"]) / "README.md").read_text(encoding="utf-8"))
    expense_cols = [c for c, r in RL["chi_phi.csv"].items() if r == "expense"]
    assert expense_cols == ["Số tiền chi"], RL["chi_phi.csv"]


def test_vocabulary_only_offers_recorded_filter_fields():
    """A one-channel shop writes no channel column (recorded has no 'channel'): the sampler must not draw channel filters."""
    from tools.xuong.sampler import vocabulary
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    assert "channel" not in book.recorded
    v = vocabulary(book)
    assert v["channel"] == [] and v["payment"]


def test_orders_only_book_has_no_balance_columns(tmp_path):
    """Paid / unpaid end-of-data balances are not a dated payments book: the loader would turn them into payments on
    the order day and answer debt-flow questions the book cannot support (pilot P2: 12 oracle-unanswerable vs number)."""
    book, meta = generate_shop("Tạp hoá", 1, months=3, scale="small")
    assert "payments" in book.recorded
    pr = project(book, meta, "csv_orders_only", tmp_path, seed=1)
    header = (Path(pr["path"]) / "danh_sach_hoa_don.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    assert "Da tra" not in header and "Chưa trả" not in header
    assert "payments" not in pr["recorded_fields"]


def test_notebook_of_a_code_shop_identifies_customers_by_name(tmp_path):
    """§3: a book without customer codes identifies customers by the written name. The notebook of a shop that keeps
    codes writes names only, so customer questions on it are answered by name (corpus P3: 63 samples were labelled
    unanswerable while the loader, correctly, answered by name)."""
    from tools.xuong.pilot import ProjectionChecker, load_calendar
    occ = next(o for o in OCCUPATIONS if o.customer_mode == "ids")
    book, meta = generate_shop(occ.name, 1, months=3, scale="small")
    pr = project(book, meta, "handwritten_copy", tmp_path / "shops", seed=1)
    assert pr["customers_by_name"] and "customer" in pr["recorded_fields"]
    checker = ProjectionChecker(book, meta, pr, tmp_path / "cache")
    y, m = map(int, book.coverage_start[:7].split("-"))
    items = [(IR("customer_count", Period("month", (y, m + 1))), book.coverage_end, "q"),
             (IR("revenue", Period("month", (y, m + 1)), aggregation="argmax", group_by="customer", output_shape="string"),
              book.coverage_end, "q")]
    for expected, actual, program, status, diagnostics in checker.check_many(items, load_calendar()):
        assert expected["type"] != "unanswerable"
        assert status == MATCH, (expected, actual, diagnostics)


@pytest.mark.parametrize("occupation", ["Tạp hoá", "Quán ăn", "Nhà thuốc"])
def test_shop_data_range_is_first_to_last_order_day(occupation):
    """§7 'khoảng ngày có dữ liệu của shop' = first..last order day (corpus P3: a quiet last day made 'hôm qua'
    answerable for the oracle but outside the data for a reader of the book)."""
    from tools.xuong.periods import day
    book, meta = generate_shop(occupation, 3, scale="small")
    days = [day(e.ts) for e in book.events if type(e).__name__ == "SaleCreated"]
    assert book.coverage_start == min(days).isoformat() and book.coverage_end == max(days).isoformat()


def test_purchase_spend_coverage_is_the_shop_range_not_the_purchase_book(tmp_path):
    """No purchase slip on the last days of the data is spending 0, not 'outside the data' (§7)."""
    from tools.xuong.pilot import ProjectionChecker, load_calendar
    occ = next(o for o in OCCUPATIONS if o.records_purchases)
    book, meta = generate_shop(occ.name, 1, months=3, scale="small")
    pr = project(book, meta, "lines_plus_catalog_plus_purchases", tmp_path / "shops", seed=1)
    checker = ProjectionChecker(book, meta, pr, tmp_path / "cache")
    items = [(IR("purchase_spend", Period(k, ())), book.coverage_end, "q") for k in ("today", "yesterday", "this_week")]
    for expected, actual, program, status, diagnostics in checker.check_many(items, load_calendar()):
        assert expected["type"] == "number", expected
        assert status == MATCH, (expected, actual, diagnostics)
