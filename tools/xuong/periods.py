"""Independent date interpretation, train rulebook §2 (stdlib only)."""
from calendar import monthrange
from datetime import date, datetime, timedelta

DAY = timedelta(days=1)


def day(value):
    return value.date() if isinstance(value, datetime) else date.fromisoformat(str(value)[:10])


def month(year, number):
    start = date(int(year), int(number), 1)
    return start, start + timedelta(days=monthrange(start.year, start.month)[1])


def resolve(period, as_of, calendar=()):
    """§2: return a half-open date interval; no inference about data coverage here."""
    a, k, p = day(as_of), period.kind, period.args
    if k == "range":
        result = day(p[0]), day(p[1]) + DAY
    elif k == "day":
        result = day(p[0]), day(p[0]) + DAY
    elif k in ("today", "yesterday"):
        s = a - (DAY if k == "yesterday" else timedelta())
        result = s, s + DAY
    elif k == "month":
        result = month(*p)
    elif k == "month_no_year":
        m = int(p[0])
        result = month(a.year - (m > a.month), m)
    elif k == "quarter":
        y, q = map(int, p)
        s = date(y, 3 * (q - 1) + 1, 1)
        result = s, month(y, s.month + 2)[1]
    elif k == "quarter_no_year":
        q = int(p[0])
        s = date(a.year, 3 * (q - 1) + 1, 1)
        y = a.year - (s > a)
        result = date(y, s.month, 1), month(y, s.month + 2)[1]
    elif k == "year":
        result = date(int(p[0]), 1, 1), date(int(p[0]) + 1, 1, 1)
    elif k == "year_to_date":
        result = date(a.year, 1, 1), a + DAY
    elif k == "this_month":
        result = a.replace(day=1), a + DAY
    elif k in ("last_month", "prev_month_same_days"):
        last = a.replace(day=1) - DAY
        result = last.replace(day=1), (last if k == "last_month" else
                                     last.replace(day=min(a.day, last.day))) + DAY
    elif k in ("this_week", "last_week"):
        monday = a - timedelta(days=a.weekday())
        result = (monday, a + DAY) if k == "this_week" else (monday - 7 * DAY, monday)
    elif k == "last_n_days":
        if int(p[0]) < 1:
            raise ValueError("N must be positive")
        result = a - (int(p[0]) - 1) * DAY, a + DAY
    elif k == "up_to":
        result = date.min, day(p[0] if p else a) + DAY
    elif k in ("tet", "before_tet"):
        y = int(p[0])
        def lookup(yy, mm, dd):
            hits = [day(r["date"]) for r in calendar if int(r["lunar_year"]) == yy
                    and int(r["lunar_month"]) == mm and int(r["lunar_day"]) == dd
                    and str(r["lunar_leap"]).lower() in ("0", "false")]
            if len(hits) != 1:
                raise ValueError("Calendar must contain exactly one matching lunar date")
            return hits[0]
        s, e = lookup(y - 1, 12, 23), lookup(y, 1, 10) + DAY
        result = (s, e) if k == "tet" else (s - (e - s), s)
    else:
        raise ValueError(f"unsupported period: {k}")
    if result[0] >= result[1]:
        raise ValueError("Empty or reversed period")
    return result
