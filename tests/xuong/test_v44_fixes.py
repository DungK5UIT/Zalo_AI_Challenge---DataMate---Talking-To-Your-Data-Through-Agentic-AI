"""v44 regression cases built on the factory's own fake shop (fixtures.book / write_shop), no public data:
total rows typed without accents or without a label,."""
import csv
from pathlib import Path

import pytest

from tools.xuong.ir import IR, Period
from tools.xuong.validator import validate, MATCH
from fixtures import book, write_shop

CALENDAR = Path("train/train/calendar.csv").resolve()
P = Period("month", (2026, 2))


def _append_rows(shop, rows):
    path = shop / "ban_hang.csv"
    with path.open(encoding="utf-8", newline="") as f:
        cols = next(csv.reader(f))
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


@pytest.mark.parametrize("label", ["Tong cong", "TONG CONG:", "cong ngay 28/02", "Tổng cộng", ""])
@pytest.mark.parametrize("metric", ["revenue", "order_count"])
def test_total_rows_with_or_without_accents_are_not_sales(tmp_path, label, metric):
    b = book()
    shop = write_shop(b, tmp_path / "shop")
    with (shop / "ban_hang.csv").open(encoding="utf-8") as f:
        amounts = [int(float(r["Thành tiền"])) for r in csv.DictReader(f)]
    # a hand-added footer: the label in the first column (or none at all) and the sum of every line above
    _append_rows(shop, [{"Mã đơn hàng": label, "Thành tiền": str(sum(amounts))}])
    r = validate(IR(metric, P), b, shop, tmp_path / "cache", CALENDAR, "2026-02-28")
    assert r.status == MATCH, r
