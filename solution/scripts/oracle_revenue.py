"""Check the standard sales tables against the train answers, without an LLM.

    python scripts/oracle_revenue.py ../train/train [--cache ../work/cache] [--show 3]

Picks the plain "shop revenue of a period" questions (month, quarter, yesterday, today, a day; no product,
group, customer or comparison) with a regex, computes them from semantic.build() and reports per shop how many
match the reference answer. A shop that fails here has a wrong sales table, whatever the LLM does later.
"""
import argparse
import json
import os
import pickle
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import helpers as H, loader, semantic  # noqa: E402

_REV = re.compile(r"doanh thu|dthu|tien ban|ban (duoc|dc|duoc|đươc)?.{0,25}tien|thu ve")
_OTHER = re.compile(r"mat hang|mon |nhom|khach|kenh|\bca |%|phan tram|tang|giam|so voi|trung binh|moi |ngay nao|"
                    r"cao nhat|nhieu nhat|thap nhat|it nhat|don|bao nhieu (kg|ly|dia|cai|hop|vien|m3|bao|cay|goi|lon|chai)|"
                    r"hang nao|tuan|nam nay|dau nam|lai|von|nhap|no\b|ton|zalo|shopee|facebook|grab|tai quan|online|"
                    r"thanh toan|tien mat|chuyen khoan|gio|tet|sang|chieu|toi|tu ngay|den ngay|tro len|duoi|tren")


_ITEM = re.compile(r"(dthu|doanh thu|tien ban) (cua )?(?!cua hang|cua tiem|quan|tiem|shop|nha thuoc|thang|quy|hom|"
                   r"bua|ngay|trong|tu|nam|la|duoc|dc|rieng|ca )[a-z]|nhan vien|hoat chat|thuoc|ban [a-z ]{3,40} (duoc|dc)")


def period_of(u, as_of):
    m = re.search(r"(?:thang|th)\s*(\d{1,2})\s*(?:/|nam|-)\s*(\d{4})", u)
    if m:
        return H.month(int(m.group(2)), int(m.group(1)))
    m = re.search(r"quy\s*(\d)\s*(?:/|nam|-)\s*(\d{4})", u)
    if m:
        return H.quarter(int(m.group(2)), int(m.group(1)))
    if re.search(r"hom qua|hqua|bua qua", u):
        return H.yesterday(as_of)
    if re.search(r"hom nay|hnay|bua nay", u):
        return H.today(as_of)
    m = re.search(r"ngay (\d{1,2})/(\d{1,2})/(\d{4})", u)
    if m:
        return H.day(f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split_dir")
    ap.add_argument("--cache", default="../work/cache")
    ap.add_argument("--show", type=int, default=2)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    qs = [json.loads(line) for line in open(os.path.join(args.split_dir, "questions.jsonl"), encoding="utf-8")]
    ans = {a["id"]: a for a in map(json.loads, open(os.path.join(args.split_dir, "answers.jsonl"), encoding="utf-8"))}
    by_biz = defaultdict(list)
    for q in qs:
        u = H.unaccent(q["question"])
        if ans[q["id"]]["type"] != "number" or not _REV.search(u) or _OTHER.search(u) or _ITEM.search(u):
            continue
        p = period_of(u, q["as_of_date"])
        if p is not None:
            by_biz[q["business_id"]].append((q, p))
    tot = ok_tot = 0
    for biz in sorted(by_biz):
        if args.only and biz not in args.only.split(","):
            continue
        d = os.path.join(args.split_dir, "data", biz)
        pk = os.path.join(args.cache, biz + ".pkl")
        T = pickle.load(open(pk, "rb")) if os.path.exists(pk) else loader.load_business(d)
        S = semantic.build(T, open(os.path.join(d, "README.md"), encoding="utf-8").read())
        if not S:
            print(f"{biz}: no sales table")
            continue
        L = S["orders"]  # revenue = sum of the counted orders' line amounts
        ok, bad = 0, []
        for q, p in by_biz[biz]:
            as_of = pd_ts(q["as_of_date"])
            m = L["counts"] & H.in_period(L["ts"], p) & (L["ts"] < as_of + H.DAY)
            got = int(round(L.loc[m, "revenue"].sum()))
            ref = ans[q["id"]]["answer"]
            if got == ref:
                ok += 1
            else:
                bad.append((q["question"], got, ref))
        tot += len(by_biz[biz])
        ok_tot += ok
        print(f"{biz}: {ok}/{len(by_biz[biz])}")
        for b in bad[:args.show]:
            print("    ", b)
    print(f"TOTAL {ok_tot}/{tot}")


def pd_ts(s):
    import pandas as pd
    return pd.Timestamp(s)


if __name__ == "__main__":
    main()
