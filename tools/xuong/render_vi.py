"""IR -> Vietnamese question, one of nine surface families. Meaning is fixed by the rulebook wording in lexicon_vi.

    q = render(ir, as_of, ctx, "standard", random.Random(7))
    qs = render_all(ir, as_of, ctx, seed=7)           # {family: question}

Standard family uses rulebook-sourced phrasings for every slot that has them (so the discriminating words of §1/§2/§3
are always present); the other families may use handbook / dictionary / own synonyms and then one or two surface
transforms (surface_vi). Never imports solution/.

TODO(multi-part): output_shape "list_respectively" ("lần lượt", "từng bên") needs a multi-metric IR; `render` raises
NotImplementedError for it so the hook is explicit — see _render_multi.
"""
import hashlib
import random
import re
from dataclasses import dataclass, field

from . import lexicon_vi as L
from . import surface_vi as S

FAMILIES = ["standard", "no_accent", "chat", "telex_typo", "north", "central", "south", "reordered", "hedged"]


@dataclass
class ShopCtx:
    """Shop vocabulary the renderer needs. Keys of the *_names maps are the codes/values stored in IR filters."""
    occupation: str = "default"
    product_names: dict = field(default_factory=dict)      # code -> display name
    product_units: dict = field(default_factory=dict)      # code or name -> base unit ("chai")
    group_names: dict = field(default_factory=dict)
    channel_names: dict = field(default_factory=dict)
    payment_names: dict = field(default_factory=dict)
    staff_names: dict = field(default_factory=dict)
    customer_names: dict = field(default_factory=dict)
    customer_group_names: dict = field(default_factory=dict)
    unit_names: dict = field(default_factory=dict)         # unit code -> display ("ly")
    order_word: str | None = None                           # override ORDER_WORD table

    def display(self, fld, value):
        table = {"product": self.product_names, "product_name": self.product_names, "group": self.group_names,
                 "channel": self.channel_names, "payment": self.payment_names, "staff": self.staff_names,
                 "customer": self.customer_names, "customer_group": self.customer_group_names,
                 "base_unit": self.unit_names}.get(fld, {})
        return str(table.get(value, value))


@dataclass
class Rendered:
    question: str
    template: str          # skeleton of the frames used, for diversity reports
    protected: list        # shop spellings that appear in the question
    period_text: str


# ----------------------------------------------------------------------------------------------- choice policy
def _pick(rng, phrases, family):
    """Standard: rulebook wording when the slot has any; otherwise any phrasing of the slot."""
    if family == "standard":
        canon = [p for p in phrases if p.source.startswith("rulebook")]
        if canon:
            phrases = canon
    return rng.choice(phrases)


def _cap(s):
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,?)])", r"\1", s).replace("( ", "(")
    return s[:1].upper() + s[1:] if s else s


# ----------------------------------------------------------------------------------------------- numbers / dates
def _dots(n):
    return f"{int(n):,}".replace(",", ".")


def _dec(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def money(n, family, rng):
    """270.000 đồng / 270k / 270 nghìn / 1tr2 ... (handbook "Tiền nói kiểu đời thường" + dictionary)."""
    n = float(n)
    if n != int(n) or n < 1000:
        return _dec(n) + " đồng"
    n = int(n)
    if n % 1_000_000 == 0:
        mm = n // 1_000_000
        tab = L.MONEY_MILLIONS_CHAT if family == "chat" else L.MONEY_MILLIONS
        return _pick(rng, tab, family).text.format(mm=mm)
    if n >= 1_000_000 and n % 100_000 == 0:
        mm, frac = n // 1_000_000, (n % 1_000_000) // 100_000
        tab = L.MONEY_MIXED_CHAT if family == "chat" else L.MONEY_MIXED
        return _pick(rng, tab, family).text.format(mm=mm, frac=frac)
    if n % 1000 == 0 and n < 1_000_000:
        kk = n // 1000
        if family == "standard":
            tab = L.MONEY_STANDARD + L.MONEY_THOUSANDS[:2]
        elif family == "chat":
            tab = L.MONEY_THOUSANDS[2:] + L.MONEY_STANDARD[1:]
        elif family == "south":
            tab = L.MONEY_THOUSANDS_SOUTH + L.MONEY_STANDARD
        else:
            tab = L.MONEY_STANDARD + L.MONEY_THOUSANDS
        return _pick(rng, tab, family).text.format(dots=_dots(n), kk=kk)
    return _pick(rng, L.MONEY_STANDARD, family).text.format(dots=_dots(n))


def fmt_date(iso, family, rng, with_day_word=True):
    y, m, d = str(iso)[:10].split("-")
    cands = list(L.DATE_FORMATS)
    if int(d) > 10:
        cands = [p for p in cands if not p.text.startswith("mùng")]
    if family == "standard":
        cands = cands[:3]
    if not with_day_word:
        cands = [p for p in cands if not p.text.startswith(("ngày", "mùng"))]
    return rng.choice(cands).text.format(dd=d, mm=m, yyyy=y, d=int(d), m=int(m))


def _number(x):
    x = float(x)
    return str(int(x)) if x == int(x) else _dec(x)


# ----------------------------------------------------------------------------------------------- slots
def period_text(period, as_of, family, rng, as_comparison=False):
    k, a = period.kind, period.args
    if k == "up_to" and (not a or str(a[0])[:10] == str(as_of)[:10]):
        return _pick(rng, L.PERIOD["up_to_today"], family).text
    if k == "up_to":
        return _pick(rng, L.PERIOD["up_to"], family).text.format(d=fmt_date(a[0], family, rng, with_day_word=False))
    if k == "prev_month_same_days" and family == "standard":
        return L.PERIOD[k][0].text                         # §2: "so với tháng trước" is the whole meaning
    tpl = _pick(rng, L.PERIOD[k], family).text
    if k == "range":
        return tpl.format(d1=fmt_date(a[0], family, rng, with_day_word=False), d2=fmt_date(a[1], family, rng, with_day_word=False))
    if k == "day":
        return tpl.format(d=fmt_date(a[0], family, rng, with_day_word=not tpl.startswith(("ngày", "hôm", "trong ngày"))))
    if k == "month":
        return tpl.format(y=a[0], m=int(a[1]))
    if k == "quarter":
        return tpl.format(y=a[0], q=int(a[1]))
    if k == "year":
        return tpl.format(y=a[0])
    if k == "month_no_year":
        return tpl.format(m=int(a[0]))
    if k == "quarter_no_year":
        return tpl.format(q=int(a[0]))
    if k == "last_n_days":
        return tpl.format(n=int(a[0]))
    if k in ("tet", "before_tet"):
        return tpl.format(y=a[0])
    return tpl


def _values(flt, ctx, family, rng, protected):
    vals = []
    for v in flt.values:
        if flt.field == "shift":
            vals.append(L.SHIFT_NAME[v].text)
        else:
            disp = ctx.display(flt.field, v)
            protected.append(disp)
            vals.append(disp)
    joiner = _pick(rng, L.VALUE_JOIN, family).text if len(vals) > 1 else ""
    if len(vals) > 2 and joiner != ", ":
        return ", ".join(vals[:-1]) + joiner + vals[-1]
    return joiner.join(vals)


def _is_subject_phrase(p):
    return not p.text.startswith(("của ", "do ", "trong ", "vào ", "qua ", "trên ", "bán qua "))


def filter_text(flt, ctx, family, rng, protected, subject=False):
    """subject=True: the clause is the grammatical subject of a verb question ("nhân viên Lan bán được ...")
    or is negated, so phrases starting with của/do/trong are not used."""
    v = _values(flt, ctx, family, rng, protected)
    phrases = L.FILTER[flt.field]
    if subject or flt.op == "not_in":
        phrases = [p for p in phrases if _is_subject_phrase(p)] or phrases
    core = _pick(rng, phrases, family).text.format(v=v)
    if flt.op == "not_in":
        core = _pick(rng, L.NEGATE_FILTER, family).text.format(x=core)
    return core


def filters_text(filters, ctx, family, rng, protected, subject=False):
    """Leading-space clause: ' của nhóm Đồ uống kênh Online' or ''."""
    parts = [filter_text(f, ctx, family, rng, protected, subject) for f in filters]
    return (" " + " ".join(parts)) if parts else ""


def exclusion_text(excl, ctx, family, rng, protected):
    pred = filter_text(type(excl.predicate)(excl.predicate.field, excl.predicate.values, "in"), ctx, family, rng, protected, subject=True)
    tab = L.ONLY if excl.predicate.op == "not_in" else L.NEGATE
    return _pick(rng, tab, family).text.format(x=pred)


def _order_word(ctx, family, rng):
    if ctx.order_word:
        return ctx.order_word
    tab = L.ORDER_WORD.get(ctx.occupation, L.ORDER_WORD["default"])
    return _pick(rng, tab, family).text


def _unit_name(ir, ctx):
    return ctx.display("base_unit", ir.unit) if ir.unit else ""


# ----------------------------------------------------------------------------------------------- frames
def _total(ir, as_of, ctx, family, rng, slots, protected):
    m = ir.metric
    if m == "qty_base" and len(ir.filters) == 1 and ir.filters[0].field in ("product", "product_name") and len(ir.filters[0].values) == 1:
        unit = ctx.product_units.get(ir.filters[0].values[0]) or ctx.product_units.get(slots["filt"].strip())
        if unit:                                              # "bán được bao nhiêu chai Nước cam" (§3, base unit of that item)
            slots["unit"] = unit
            slots["vq"] = _pick(rng, L.METRIC_VQ["qty_in_unit"], family).text.format(**slots)
            frame = L.P("{period} {vq}{filt}", "rulebook §3")
            return frame, frame.text.format(**slots)
    subject_ok = all(f.field in ("staff", "channel", "shift", "group", "product", "product_name") for f in ir.filters)
    use_vq = m in L.METRIC_VQ and rng.random() < 0.5 and (subject_ok or not ir.filters)
    if family == "standard" and not any(p.source.startswith("rulebook") for p in L.METRIC_VQ.get(m, ())):
        use_vq = False
    if use_vq:
        slots["vq"] = _pick(rng, L.METRIC_VQ[m], family).text.format(**slots)
        if ir.filters:
            slots["filt"] = filters_text(ir.filters, ctx, family, rng, protected, subject=True)
            frames = L.TOTAL_VQ_FRAMES_FILTERED
        elif m in ("debt_at", "debt_added", "debt_repaid", "cancel_rate", "cancelled_count"):
            frames = L.TOTAL_VQ_FRAMES_NOSHOP
        else:
            frames = L.TOTAL_VQ_FRAMES
    else:
        slots["np"] = _pick(rng, L.METRIC_NP[m], family).text.format(**slots)
        slots["ask"] = _pick(rng, L.ASK_PCT if ir.output_shape == "percent" else L.ASK, family).text
        frames = L.TOTAL_NP_FRAMES
    frame = _pick(rng, frames, family)
    return frame, frame.text.format(**slots)


def _compare(ir, as_of, ctx, family, rng, slots, protected):
    slots["np"] = _pick(rng, L.METRIC_NP[ir.metric], family).text.format(**slots)
    slots["cmpperiod"] = period_text(ir.comparison, as_of, family, rng, as_comparison=True)
    slots["cmp"] = _pick(rng, L.COMPARE_WITH, family).text.format(**slots)
    slots["unitword"] = _pick(rng, L.METRIC_UNITWORD[ir.metric], family).text.format(**slots)
    frames = L.PCT_FRAMES if ir.aggregation == "pct_change" else L.DIFF_FRAMES
    if ir.comparison.kind == "prev_month_same_days":           # "so với tháng trước" must be adjacent to the period
        frames = [f for f in frames if "{period} {cmp}" in f.text] or frames
    frame = _pick(rng, frames, family)
    return frame, frame.text.format(**slots)


def _share(ir, as_of, ctx, family, rng, slots, protected):
    den = set(ir.denominator_filters)
    num = [f for f in ir.filters if f not in den]
    slots["np"] = _pick(rng, L.METRIC_NP[ir.metric], family).text.format(**slots)
    slots["numfilt"] = filters_text(num, ctx, family, rng, protected, subject=True)
    slots["denfilt"] = filters_text(ir.denominator_filters, ctx, family, rng, protected)
    num_excl = [e for e in ir.exclusions if e.scope == "numerator"]
    slots["numexcl"] = "".join(" (" + exclusion_text(e, ctx, family, rng, protected) + ")" for e in num_excl)
    frame = _pick(rng, L.SHARE_FRAMES, family)
    return frame, frame.text.format(**slots)


def _mean(ir, as_of, ctx, family, rng, slots, protected):
    slots["np"] = _pick(rng, L.METRIC_NP[ir.metric], family).text.format(**slots)
    frame = _pick(rng, L.MEAN_FRAMES[ir.mean_per], family)
    return frame, frame.text.format(**slots)


def _count_where(ir, as_of, ctx, family, rng, slots, protected):
    if ir.group_by in ("customer", "product"):
        n = money(ir.threshold, family, rng) if ir.metric == "revenue" else _number(ir.threshold)
        slots["thr"] = _pick(rng, L.THRESHOLD[ir.threshold_op], family).text.format(n=n)
        frame = _pick(rng, L.COUNT_WHERE_GROUP_FRAMES[(ir.group_by, ir.metric)], family)
        return frame, frame.text.format(**slots)
    slots["thrnp"] = _pick(rng, L.COUNT_WHERE_NP[ir.metric], family).text
    n = money(ir.threshold, family, rng) if ir.metric in ("revenue", "gross_profit") else _number(ir.threshold)
    slots["thr"] = _pick(rng, L.THRESHOLD[ir.threshold_op], family).text.format(n=n)
    frame = _pick(rng, L.COUNT_WHERE_FRAMES, family)
    return frame, frame.text.format(**slots)


def _rank(ir, as_of, ctx, family, rng, slots, protected):
    slots["crit"] = _pick(rng, L.RANK_CRIT[(ir.group_by, ir.metric)], family).text
    topk = ir.aggregation == "topk"
    if ir.group_by == "day":
        slots["k"] = str(ir.k)
        frame = _pick(rng, L.RANK_FRAMES_DAY_TOPK if topk else L.RANK_FRAMES_DAY, family)
        return frame, frame.text.format(**slots)
    slots["obj"] = _pick(rng, L.RANK_OBJ[ir.group_by], family).text
    slots["who"] = "ai" if ir.group_by in ("customer", "staff") else "gì"
    if topk:
        slots["k"] = str(ir.k)
        frame = _pick(rng, L.RANK_FRAMES_TOPK, family)
    else:
        frame = _pick(rng, L.RANK_FRAMES_ARGMAX, family)
    return frame, frame.text.format(**slots)


def _render_multi(ir, *_):
    # TODO(multi-part): "lần lượt" / "từng bên" questions need an IR with several metrics or several periods and an
    # ordered output; render each part with the frames above and join with "lần lượt" once the IR carries them.
    raise NotImplementedError("list_respectively (lần lượt) is not in the IR yet")


# ----------------------------------------------------------------------------------------------- main
def render_ex(ir, as_of, ctx, family, rng):
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family}")
    if ir.output_shape == "list_respectively":
        return _render_multi(ir)
    base_family = family if family in ("standard", "chat", "north", "central", "south") else "standard"
    if family in ("no_accent", "telex_typo", "reordered", "hedged"):
        base_family = "hedged" if family == "hedged" else "standard"
    lex_family = "standard" if base_family in ("standard", "hedged") else base_family
    # a non-standard family (chat / dialect) may use any synonym; standard-based ones keep rulebook wording
    protected = []
    slots = {"period": period_text(ir.period, as_of, lex_family, rng), "shop": _pick(rng, L.SHOP_WORD, lex_family).text,
             "order": _order_word(ctx, lex_family, rng), "unit": _unit_name(ir, ctx), "filt": ""}
    if ir.aggregation != "share_percent":
        slots["filt"] = filters_text(ir.filters, ctx, lex_family, rng, protected)
    builder = {"total": _total, "diff": _compare, "pct_change": _compare, "share_percent": _share, "mean_per": _mean,
               "count_where": _count_where, "topk": _rank, "argmax": _rank}[ir.aggregation]
    frame, text = builder(ir, as_of, ctx, lex_family, rng, slots, protected)
    # exclusions outside the numerator
    tails = []
    for e in ir.exclusions:
        if e.scope == "numerator":
            continue
        neg = exclusion_text(e, ctx, lex_family, rng, protected)
        tab = L.EXCL_BOTH if e.scope == "both" else L.EXCL_WHOLE
        tails.append(_pick(rng, tab, lex_family).text.format(neg=neg))
    text = text + "".join(tails)
    template = f"{frame.text}|{'+'.join(sorted(set(e.scope for e in ir.exclusions)))}"
    # politeness / tail
    hedge = None
    std_like = family in ("standard", "reordered", "telex_typo", "no_accent")
    imperative = text.lower().startswith(("đếm ", "liệt kê ", "top "))
    if family == "hedged" or (std_like and rng.random() < 0.25):
        hedge = _pick(rng, L.HEDGE_IMPERATIVE if imperative else L.HEDGE, "own")
        if imperative and text.lower().startswith("top "):
            hedge = None
    elif family == "chat" and rng.random() < 0.5 and not imperative:
        hedge = _pick(rng, L.HEDGE_CHAT, "own")
    tail_tab = L.TAIL.get(family, L.TAIL["standard"])
    tail = rng.choice(tail_tab).text if not std_like or rng.random() < 0.3 else ""
    if hedge:
        text = hedge.text.format(q=text[:1].lower() + text[1:])
        template += "|H"
    text = _cap(text + tail) + "?"
    # surface transforms
    if family == "no_accent":
        text = S.no_accent(text)
        if rng.random() < 0.5:
            text = text.lower()
    elif family == "telex_typo":
        text = S.telex_typo(text, rng, protected, decode=S._local_telex_decode)
    elif family == "chat":
        text = S.chat(text, rng, protected)
    elif family in ("north", "central", "south"):
        text = S.dialect(text, rng, protected, region=family)
    elif family == "reordered":
        text = S.reorder(text, slots["period"], rng, tail.strip())
        template += "|R"
    text = re.sub(r"\s+", " ", text).strip()
    if len(_TEMPLATES) > 200_000:
        _TEMPLATES.clear()
    _TEMPLATES[(ir.skeleton_hash, family, text)] = template
    return Rendered(text, template, protected, slots["period"])


_TEMPLATES = {}   # (skeleton_hash, family, question) -> frame skeleton, filled by render_ex


def render(ir, as_of, ctx, family, rng):
    """IR -> one Vietnamese question of the given surface family; deterministic for a given rng state."""
    return render_ex(ir, as_of, ctx, family, rng).question


def render_all(ir, as_of, ctx, seed):
    return {f: render(ir, as_of, ctx, f, random.Random(f"{seed}:{f}")) for f in FAMILIES}


def surface_template_id(ir, family, question):
    """Stable id of the surface skeleton (unique_surface_template reports): the frame skeleton recorded when this
    question was rendered in this process, hashed with the IR skeleton and the family. For a question rendered
    elsewhere, falls back to the question with numbers and capitalised words (shop spellings) replaced."""
    skel = _TEMPLATES.get((ir.skeleton_hash, family, question))
    if skel is None:
        toks = question.split()
        toks = ["#" if re.search(r"\d", t) else ("NAME" if i and t[:1].isupper() else t.lower()) for i, t in enumerate(toks)]
        skel = "~" + " ".join(toks)
    return hashlib.sha256(f"{ir.skeleton_hash}|{family}|{skel}".encode()).hexdigest()[:16]


if __name__ == "__main__":        # python -m tools.xuong.render_vi [--out file] [--n 40] [--seed 2026]
    import argparse
    import sys
    sys.path.insert(0, ".")
    from tests.xuong.render_fixtures import IRS, CTX, AS_OF
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    lines = [f"# {a.n} rendered questions, mixed families, seed {a.seed}, fixtures tests/xuong/render_fixtures.py (as_of {AS_OF})",
             "# family | IR family | threshold/period | question"]
    for i in range(a.n):
        ir = rng.choice(IRS)
        fam = rng.choice(FAMILIES)
        q = render(ir, AS_OF, CTX, fam, random.Random(rng.random()))
        lines.append(f"{fam:10s} | {ir.family:28s} | {ir.period.kind}{(' ' + ir.threshold_op) if ir.threshold_op else ''} | {q}")
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
