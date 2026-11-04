"""Time phrases of a question resolved to H periods, shown to the LLM as hints.

Questions are chat messages ("dthu bua qua", "th3/2026", "quý 1 năm 2025"); the model sometimes reads "bữa qua"
as today, forgets a period or types the dates of a quarter by hand. A regex pass over the unaccented question
finds the usual phrases and names the H call for each, so the model only has to use it.
"""
import re

from .helpers import unaccent

_Y = r"(\d{4}|\d{2})"


def _year(y):
    return int(y) + 2000 if len(y) == 2 else int(y)


# chat spellings of time words, rewritten to the standard ones before matching ("th ni" = "tháng này",
# "tuần trc" = "tuần trước", "tới chừ" = "tới nay", "Q1/2026" = "quý 1/2026")
_CHAT = [
    (r"\bni\b", "nay"),
    (r"\btrc\b", "truoc"),
    (r"\b(toi|den) chu\b", r"\1 nay"),
    (r"\bq\s*([1-4])\b", r"quy \1"),
    (r"\b(?:th|thg)\s*(?=\d)", "thang "),
    (r"\b(?:th|thg)\b(?=\s+(?:nay|truoc|roi|hien tai|lien truoc))", "thang"),
    (r"\bthangs\b", "thang"),
    (r"\bcungf\b", "cung"),
    (r"\bnawm\b", "nam"),  # telex typed into plain text: "nawm" = năm, "quys" = quý, "qui" = quí
    (r"\bquys?\b|\bqui\b", "quy"),
    (r"\bheets\b", "het"),  # "tới heets hnay" = tới hết hôm nay (the 27B read it as a product 'Heets')
    (r"\bees\b", "e"),  # "mặt hàng ees" = ế (unsold)
    (r"\btrawm\b", "tram"),  # "phần trawm" = phần trăm
]
_CHAT = [(re.compile(p), r) for p, r in _CHAT]
# telex keystrokes left as plain letters: told to the model, which otherwise reads them as names
_TELEX = {"heets": "hết", "ees": "ế (unsold)", "trawm": "trăm", "cungf": "cùng", "nawm": "năm", "quys": "quý",
          "thangs": "tháng", "mawtj": "mặt"}
# misspellings that only exist with their accents (unaccented they collide with real words: "tền" -> "ten" = tên)
_MISSPELT = {"tền": "tiền (money)", "tèn": "tiền (money)"}
_MONTH_WORDS = {"mot": 1, "hai": 2, "ba": 3, "tu": 4, "nam": 5, "bay": 7, "tam": 8, "chin": 9,
                "muoi mot": 11, "muoi hai": 12, "muoi": 10}
# not "3 tháng từ th12/2025" (three months from), "2 tháng nay"
_CHAT.append((re.compile(r"(?<!\d )\bthang (" + "|".join(_MONTH_WORDS) + r")\b"
                         r"(?!\s*(?:nay|ngoai|truoc|roi|thang|th|t\s*\d|ngay|mung|dau|hom|khi|luc)\b)"),
              lambda m: f"thang {_MONTH_WORDS[m.group(1)]}"))


def _normalise(question):
    # "tháng sáu" (June) and "tháng sau" (next month) are the same once accents go
    u = unaccent(re.sub(r"tháng\s+sáu", "tháng 6", question.lower())).lower()
    for p, r in _CHAT:
        u = p.sub(r, u)
    return u


def time_hints(question):
    """[(phrase as found, H expression)] in the order they appear."""
    u = _normalise(question)
    found, spans = [], []

    def add(m, expr):
        # a more specific pattern (run earlier) already covered this text
        if any(m.start() < e and s < m.end() for s, e in spans):
            return
        spans.append((m.start(), m.end()))
        found.append((m.start(), m.group(0).strip(), expr))

    # "từ mùng 1 tới hết hôm nay" is this month, not today
    for m in re.finditer(r"\b(?:tu )?(?:dau thang(?: nay)?|(?:mung|ngay) (?:1|mot)(?: (?:cua )?thang nay)?)\s+(?:den|toi)\s+(?:het\s+)?"
                         r"(?:hom nay|hnay|bay gio|nay)\b", u):
        add(m, "H.this_month(AS_OF)  (day 1 of this month to the end of today)")
    d = r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})"
    for m in re.finditer(r"\btu\s+(?:ngay\s+)?" + d + r"\s+(?:den|toi|-)\s+(?:het\s+)?(?:ngay\s+)?" + d, u):
        g = [int(x) for x in m.groups()]
        add(m, f'H.days("{g[2]}-{g[1]:02d}-{g[0]:02d}", "{g[5]}-{g[4]:02d}-{g[3]:02d}")  (both days included)')
    for m in re.finditer(r"\b(?:ngay\s*)?" + d + r"\b", u):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        pre = u[max(0, m.start() - 25):m.start()]
        if re.search(r"(den|toi) het( ngay)?\s*$|tinh den( het)?( ngay)?\s*$", pre):
            add(m, f'H.up_to("{y}-{mo:02d}-{d:02d}")  (status at the end of that day)')
        else:
            add(m, f'H.day("{y}-{mo:02d}-{d:02d}")')
    for m in re.finditer(r"\bquy\s*(\d)\s*(?:/|-|\s+nam\s+)\s*" + _Y + r"\b", u):
        add(m, f"H.quarter({_year(m.group(2))}, {int(m.group(1))})")
    for m in re.finditer(r"\bquy\s*(\d)\b", u):
        add(m, f"quarter {m.group(1)} without a year: this year unless it starts after today, else last year")
    # "th7, th8, th9/2025" / "tháng 3, tháng 4 và tháng 5 năm 2025": the year after the last month is every month's
    for m in re.finditer(r"\b((?:thang|th|t)\s*\d{1,2}(?:\s*(?:,|va|&|\+)\s*(?:(?:thang|th|t)\s*)?\d{1,2})*)\s*(?:,|va|&|\+)"
                         r"\s*(?:(?:thang|th|t)\s*)?(\d{1,2})\s*(?:/|-|\.|\s+nam\s+)\s*" + _Y + r"\b", u):
        y = _year(m.group(3))
        months = [int(x) for x in re.findall(r"\d{1,2}", m.group(1))] + [int(m.group(2))]
        if all(1 <= x <= 12 for x in months):
            add(m, "every month listed, all of year %d: %s" % (y, ", ".join(f"H.month({y}, {x})" for x in months)))
    for m in re.finditer(r"\b(?:thang|th|t)\s*(\d{1,2})\s*(?:/|-|\.|\s+nam\s+)\s*" + _Y + r"\b", u):
        add(m, f"H.month({_year(m.group(2))}, {int(m.group(1))})")
    for m in re.finditer(r"\bthang\s*(\d{1,2})\s+(\d{4})\b", u):  # "tháng 11 2025"
        add(m, f"H.month({m.group(2)}, {int(m.group(1))})")
    for m in re.finditer(r"(?<![/\d])\b(\d{1,2})\s*/\s*" + _Y + r"\b(?!\s*/)", u):
        if 1 <= int(m.group(1)) <= 12:
            note = ("  (M/YY = a MONTH: dates are written day-first, so a day would read "
                    f"{m.group(2)}/{m.group(1)}; never a day)") if len(m.group(2)) == 2 else ""
            add(m, f"H.month({_year(m.group(2))}, {int(m.group(1))})" + note)
    for m in re.finditer(r"(?<![-/\d])\b(\d{1,2})\s*-\s*(\d{4})\b(?!\s*[-/])", u):  # "6-2025"
        if 1 <= int(m.group(1)) <= 12:
            add(m, f"H.month({m.group(2)}, {int(m.group(1))})")
    # "tháng trước" / "cùng kỳ năm trước" next to a named month is relative to THAT month, not to today
    named = [tuple(map(int, re.findall(r"\d+", e)[:2])) for _, _, e in found if e.startswith("H.month(")]
    if len(set(named)) == 1:  # with a range of months, "tháng trước" is each month's previous one
        y, mo = named[0]
        py, pm = (y, mo - 1) if mo > 1 else (y - 1, 12)
        for m in re.finditer(r"\b(?:thang|th)\s+(?:truoc|roi|lien truoc|ngay truoc)(?:\s+do)?\b", u):
            add(m, f"H.month({py}, {pm})  (the month before {mo}/{y})")
        for m in re.finditer(r"\b(?:cung ky|cung thang)\s*(?:cua\s+)?(?:nam truoc|nam ngoai|nam roi|nam kia|nam)\b", u):
            add(m, f"H.month({y - 1}, {mo})  (same month one year earlier)")
    simple = [
        (r"\b(tu dau nam|dau nam (toi|den|cho den|toi het|den het) (nay|hnay|hom nay|bua nay|gio|bay gio)|tu 1/1 nam nay)\b",
         "H.year_to_date(AS_OF)"),
        (r"\bcung ky thang (?:truoc|roi)\b|\bcung (?:so )?ngay(?: dau)? (?:cua )?thang truoc\b",
         "H.prev_month_same_days(AS_OF)"),
        (r"\b(hom nay|hnay|bua nay|ngay hom nay)\b", "H.today(AS_OF)"),
        (r"\b(hom qua|hqua|bua qua|ngay hom qua)\b", "H.yesterday(AS_OF)"),
        (r"\btuan nay\b", "H.this_week(AS_OF)"),
        (r"\btuan (truoc|roi)\b", "H.last_week(AS_OF)"),
        (r"\b(thang nay|thang hien tai)\b", "H.this_month(AS_OF)"),
        (r"\bthang (truoc|roi)\b", "H.last_month(AS_OF)"),
        (r"\bnam nay\b", "H.year_to_date(AS_OF) (this year up to today)"),
        (r"\bnam (ngoai|truoc|roi)\b", "H.year(AS_OF.year - 1)"),
        (r"\b(dip tet|mua tet|tet)\b", "H.tet(lunar_year, CAL)"),
    ]
    for pat, expr in simple:
        for m in re.finditer(pat, u):
            add(m, expr)
    for m in re.finditer(r"\bnam\s+(\d{4})\b", u):
        add(m, f"H.year({m.group(1)})")
    for m in re.finditer(r"\b(\d+)\s*ngay\s*(gan (day|nhat)|qua|vua qua|cuoi)\b", u):
        add(m, f"H.last_n_days({m.group(1)}, AS_OF)")
    for m in re.finditer(r"\b(\d+)\s*ngay\s*(toi|sap toi|nua)\b", u):
        add(m, f"from today to the END of day today + {m.group(1)} (both included): AS_OF.normalize() <= x <= "
               f"AS_OF.normalize() + pd.Timedelta(days={m.group(1)})")
    for m in re.finditer(r"\b(\d+)\s*ngay\s*(ke tu|tu)\b", u):
        add(m, f"H.next_n_days({m.group(1)}, <that day>)")
    for m in re.finditer(r"\bthang\s*(\d{1,2})\b(?!\s*(?:/|-|\.|\d))", u):
        add(m, f"H.month_no_year({int(m.group(1))}, AS_OF)")
    # "từ 02/2025 tới 04/2025": every month of the range, not only its two ends
    months = sorted((s, e, tuple(map(int, re.findall(r"\d+", x[2])[:2])))
                    for (s, e), x in zip(spans, found) if x[2].startswith("H.month("))
    for (s1, e1, a), (s2, e2, b) in zip(months, months[1:]):
        if re.fullmatch(r"\s*(?:den|toi|-|cho den)\s+(?:het\s+)?", u[e1:s2] + " ") and a < b:
            ms, (y, mo) = [], a
            while (y, mo) <= b and len(ms) < 24:
                ms.append(f"H.month({y}, {mo})")
                y, mo = (y, mo + 1) if mo < 12 else (y + 1, 1)
            found.append((s1, u[s1:e2], "every month of the range, both ends included: " + ", ".join(ms)))
    found.sort()
    # rulebook §2: "tháng này" compared with "tháng trước" takes the same number of days of last month, whether or
    # not the question says "cùng kỳ" ("Tháng này tới giờ so với tháng trước tăng mấy %")
    if any(x[2] == "H.this_month(AS_OF)" for x in found):
        found = [(s, p, "H.prev_month_same_days(AS_OF)  (this month vs last month: the same number of days of last "
                        "month, rulebook)") if e == "H.last_month(AS_OF)" else (s, p, e) for s, p, e in found]
    out, seen = [], set()
    for _, phrase, expr in found:
        if (phrase, expr) not in seen:
            seen.add((phrase, expr))
            out.append((phrase, expr))
    return out


_TH_MONTH = re.compile(r"\bth ?\d{1,2}\b(?! ?(h|gio))")  # on the raw text, before "th4" becomes "thang 4"
_TH_MONTH_NOTE = ("'thN' / 'th N' in this chat style is tháng N (a MONTH: th4 = April, 'th 5/25' = May 2025); weekdays "
                  "are written 'thứ N' / 'T2'. 'th4, th5, th6' = the months April, May, June; a year written after "
                  "the last one ('th7, th8, th9/2025') belongs to every month listed; without a year, the months of "
                  "the data closest before today.")
_TOPICS = [
    (r"\b(va|ruot|nhot|lap|sua dien|bao duong|ve sinh noi|lam noi|rua xe|bugi|ac quy|bong den)\b.*\b(phieu|luot|xe|lan)\b|"
     r"\b(phieu|luot|xe)\b.*\b(va|ruot|nhot|lap|sua dien|bao duong|ve sinh noi|rua xe|bugi|ac quy)\b",
     "Repair jobs: slips that did a job = R[H.job_mask(R, '<job>')] (canonical words: vá, ruột, nhớt, nhớt láp, "
     "sửa điện, bảo dưỡng, vệ sinh nồi, rửa, bóng đèn, ắc quy, lốp, bugi, phanh, xích); count slips (rows) or "
     "distinct plates as asked; warranty slips are not counted as doing the job (rulebook)."),
    (r"ton kho|trong kho|kho con|con ton|het hang|dut hang|ton cuoi|hang ton|gia tri (hang )?ton|"
     r"con (lai |ton )?(bao nhieu|bn|bnhiu|may|nhieu) (lon|hop|cai|vien|chai|thung|cay|cuon|goi|kg|tui|bao|bich|vi|ong|"
     r"chiec|bo|san pham|mat hang|hang|thanh|tam|met|m|binh|lo|tuyp|xe|phan|dia|to|con|ly|ke|mieng)\b|"
     r"(hop|thung|vi|loc|cay|cuon|xe|bao|tui|goi|bo) (chan|nguyen)\b",
     "Stock (rulebook §5): s = H.stock_at(L, N, product_key, day, K) = stock in base units at the END of the day "
     "(K = report at the end of the last data day, adjusted for purchases / sales after the day; without K: "
     "purchases minus sales). 'còn bao nhiêu <unit>' = int(s // H.unit_factor(U, product_key, '<unit>')); "
     "'mấy <big> chẵn, mấy <base> lẻ' = H.split_units(s, H.unit_factor(U, product_key, '<big>')) as a list; a plain "
     "'còn mấy <big>' (no odd part asked) = ONE number, s // factor, type number, never a [whole, remainder] list. "
     "Stock value = s × the catalog cost per base unit, summed over products with s > 0. Out-of-stock at the "
     "end of a day = s == 0 for goods bought for resale."),
    (r"cong no|con no|ghi no|tra no|thu no|mua chiu|no them|dang no|no bao|khach no|so no|no qua han|"
     r"tra bot|mua thieu|ban thieu|thieu tien|con thieu|tuoi no",
     "Debt (rulebook §4): call H.debt_at(O, P, day) or H.debt_flows(O, P, period) with the FULL O and P (never "
     "pre-filter them), then filter the result rows (customer_key, age). Repayments = debt_flows(...).repaid, "
     "not all payments."),
    (r"nhap hang|tien nhap|gia nhap|nhap vao|nhap ve|phieu nhap|nha cung cap|\bncc\b|\b(cat|danh|lay) hang\b",
     "Purchases: use N. Spend = H.purchase_spend(N, period); average purchase price = "
     "H.avg_purchase_price(N, product_key, period) with the product_key found by H.find_names on N.product_name."),
    (r"tra gop|\bgop\b|ky gop|tien gop",
     "Instalments: when G is not None use I = H.installments_at(G, P, day): 'còn lại chưa góp, kể cả kỳ chưa tới "
     "hạn' = I.unpaid.sum(); 'tới hạn mấy kỳ' = I.due_by count; 'quá hạn' = I[I.overdue] (count customer_key / "
     "sum unpaid; 'tiền chậm góp' = unpaid of overdue instalments). One customer: I[I.customer_name.map(H.name_key).str.contains(H.name_key('<name>'), "
     "regex=False, na=False)] (names may carry a phone). Total debt questions still use "
     "H.debt_at(O, P, day) (installments included)."),
    (r"giao hang|dot giao|luot giao|chuyen giao|lan giao|\b(may|bao nhieu|bn|nhiu|tong cong)\s+dot\b|\bdot hang\b",
     "Deliveries: use D. Count = D[H.in_period(D.ts, period)][['order_id', 'round']].drop_duplicates() rows."),
    (r"^(?=.*\bdat\b)(?=.*(?:\b(da|duoc|tong cong)\s+(giao|cho|chuyen|cho di|giao di)\b|\b(cho|giao)\s+(di|den|toi)\b))",
     "Delivered quantity for orders placed in a period: ids = O.loc[O.counts & H.in_period(O.ts, period), 'order_id']; "
     "qty = D.loc[D.order_id.isin(ids) & (D.product_name == name), 'qty_base'].sum(). The period selects the ORDER "
     "date; the delivery dates are whatever they are (D already stops at today). Never filter D.ts by the order period."),
    (r"\b(tai|o|ban)\s+(quay|cua hang|tiem|shop|cho)\b|\btai cho\b|\bban truc tiep\b",
     "Counter / in-store sales ('tại quầy', 'tại cửa hàng', 'bán trực tiếp'): only the rows of the store channel "
     "(L.channel / O.channel; see L.channel.unique(), normally 'store'); the app / delivery / online channels are not "
     "counter sales. A share of counter sales is over ALL counted revenue of the period. Never skip the channel filter."),
    (r"(?<!ngay )(?<!han )(?<!ngay phai )\b(phai|can) tra\b|\btien bot\b|\bbot (tien|gia)\b|\bthu (mua |lai )?may cu\b|"
     r"\bmay cu thu lai\b|\bthu cu\b|\bthu lai\b|\btrade.?in\b|\btong tien (don|hoa don|bill)\b",
     "Order-level money (order_total = what the customer pays after the order discount and the trade-in; trade_in; "
     "order_discount; paid; debt) is ONE value per order: sum it from O (one row per order), never from L, where it is "
     "repeated on every line. 'tiền thu máy cũ / thu lại' = O.trade_in (a used phone SOLD is a line with "
     "L.product_type 'máy cũ', unrelated); 'khách phải trả (đã trừ bớt và máy cũ)' = O.order_total, not revenue and "
     "not L.paid; an average per order = O.order_total.sum() / counted orders."),
    (r"\b(trung bi(?:nh|n|h)|bi(?:nh|n) quan|tb|bq)\b.{0,40}\b(moi|1|mot)\s+(don|dh|o do|hoa don|bill)\b|"
     r"\b(moi|1|mot)\s+(don|dh|o do|hoa don)\b.{0,30}\b(trung bi(?:nh|n|h)|bi(?:nh|n) quan|bq)\b|"
     r"\b(trung bi(?:nh|n|h)|bi(?:nh|n) quan|bq)\s+(gia tri\s+)?(don|dh|o do|hoa don)\b",
     "Average per order: revenue of the counted lines of the period / number of counted orders "
     "(O[O.counts & in period].order_id.nunique()), never / number of lines."),
    (r"\b(may|bao nhieu|bnhiu|bn)\s+(ngay|bua|hom)\b(?!\s*(nay|qua|truoc|kia|roi|nua|toi|gan|dau)\b)",
     "Counting days: build the daily total first (counted lines of the period grouped by L.ts.dt.normalize(), "
     "sum of amount), then count the days meeting the condition (e.g. >= the amount); days without sales have "
     "0. The answer is a number of days, not money."),
    (r"\bhuy\b",
     "Cancelled orders: O[(H.order_status(O.status) == 'cancelled') & H.in_period(O.ts, period)]. Their counts "
     "is False, so never combine a cancelled filter with O.counts (that always gives 0)."),
    (r"\b(tra|thanh toan|tt)\s+(bang|qua)\b|\b(chuyen khoan|tien mat|vi dien tu|quet the|momo|zalopay|qr|cod|xi o di|xi-o-di)\b",
     "Payment method: 'trả bằng / thanh toán bằng X' is how a sale was paid (O.payment_method, compare with "
     "H.name_key or contains, any spelling), not a returned order; revenue = counted orders paid that way. "
     "Chat spellings: 'xi ô đi' / 'xi-ô-đi' = COD (its own method, neither cash nor transfer), 'ck' = chuyển khoản "
     "(transfer), 'tm' = tiền mặt (cash), 'ví' = ví điện tử (e-wallet)."),
    (r"\b(lan luot|lan nuot|lan luoc|moi ben|tung ben|moi kenh|tung kenh|tung thang|moi nhom|tung nhom|moi loai|tung loai)\b",
     "Several values asked: answer type list, one value per item in the order the question names them."),
    (r"\bthang (nao|mo)\b","Which month: answer type date 'YYYY-MM' (e.g. \"2025-05\"), not text."),
    (r"^(?!.*\b(may|mi|bao nhieu|bnhiu|bn|nhiu|nhieu tien|nao|ai|gi|j|mo|lan luot|lan nuot|top)\b)"
     r"(.*\b(co|deu|luon|lien tuc)\b.*\b(khong|khoong|ko|hong|hok|ha|chu)|.*\b(phai|dung)\s+(khong|ko|hong))"
     r"\s*[?.!]*\s*$",
     "Yes / no question: answer type boolean (true / false), not the numbers behind it."),
    (r"\b(ca) (thang|tuan|nam|quy)\b", "'ca tháng / cả tuần' = cả (the whole period), not a shift."),
    (r"\bdh\b|\bo do\b|\b(may|mi|bao nhieu|bnhiu|bn|nhiu)\s+(don|dh)\b", "'đh' / 'dh' / 'o đờ' = đơn hàng: orders (count distinct counted orders when asked "
     "'mấy / bao nhiêu đh')."),
    (r"dong may|iphone|samsung|xiaomi|redmi|oppo|vivo|realme|nokia|(?<!mat )\bhang (nao|gi)\b",
     "Phones: if L has `model_line` it is the dòng máy (name before the …GB capacity) and `maker` the hãng "
     "(iPhone = Apple); match a line with H.find_names(L.model_line.unique(), question) and count "
     "qty_base of the lines whose model_line is it."),
    (r"hoat chat", "Active ingredient: L.active_ingredient == the ingredient exactly (combinations excluded)."),
    (r"ke don", "Prescription drugs: L.prescription (True); every other product is non-prescription."),
    (r"\bsize\b|sua (bot )?so \d|\bso \d\b",
     'Size / milk number: if L has a `size_label` column (from the catalog) use it: a product with it blank has no '
     'size, even if its name holds a number; a share of a size or brand is over the units of ALL diaper '
     'products of the period. Without that column, sizes are in the name: "(M)" / "(L)" (regex=False).'),
    (r"voucher|vau cho|dung diem|diem thanh vien|tru diem|phi ship|phi giao|tien ship",
     "Vouchers / points / shipping fees are three DIFFERENT kinds of X rows; a question that names one kind sums "
     "ONLY that kind: 'voucher / vâu chơ' = X[X.product_name == 'Voucher'] alone; 'dùng điểm / trừ điểm' = "
     "X[X.product_name.str.contains('điểm')] alone (the rows read 'Dùng 1200 điểm' with the real number: never type "
     "'<n>'); 'phí ship' = X[X.product_name.str.contains('ship')] alone; add kinds only when the question names "
     "them all or asks for every discount; never sum X without one of these filters; "
     "answered as POSITIVE money: total = X.loc[m, 'amount'].abs().sum() (voucher and point amounts are stored "
     "negative, shipping fees positive; never negate blindly), by the invoice date, only invoices whose order "
     "counts (X.counts). "
     "'voucher' alone = the Voucher rows only ('Dùng điểm' is a different discount: include it only when the "
     "question asks about points or about discounts in general)."),
    (r"\b(ngay|han) phai tra\b|\bhan (tra|thanh toan)( no| tien)?\b|\bngay (phai )?thanh toan\b|\bden han (tra|thanh toan)\b",
     "Credit due dates ('ngày phải trả', 'hạn trả / hạn thanh toán' of credit sales = O.due_date): 'tới hôm nay / "
     "hiện tại' sees only the orders placed up to today (O[H.in_period(O.ts, H.up_to(AS_OF))]), then compare "
     "due_date with H.today(AS_OF).start: 'sau / muộn hơn hôm nay' = due_date > today (the day itself excluded when "
     "the question says so), 'trước / sớm hơn' = due_date < today; count counted orders (O.counts)."),
    (r"\b(ncc|nha cung cap) (nao|mo|gi)\b|\bnhap .{0,30}\b(ncc|nha cung cap)\b.{0,12}\b(nhieu|lon|cao) (tien )?nhat\b",
     "Which supplier: n = N[~N.cancelled & H.in_period(N.ts, period)]; n.groupby('supplier')['amount'].sum() (or "
     "the slip totals once per purchase_id), take the largest -> answer type string. H.purchase_spend gives only "
     "the period's total, it has no per-supplier table."),
    (r"\b(don|dh|don hang|order)\b.{0,40}\btien hang\b|\btien hang\b.{0,24}\b(tu|tren|duoi|hon|it hon|nhieu hon|>=|<=)\b",
     "Orders by their goods money: count rows of O (one per order, O.counts) with O.goods_total (the goods money "
     "before order discount and shipping; O.revenue when the shop has no goods_total) compared with the amount; "
     "never count lines of L (an order has several lines)."),
    (r"\b(lai|loi) (gop|rong)\b.{0,30}\b(nhieu|cao|lon) nhat\b|\b(hang|sp|san pham|mat hang) (nao|mo|gi)\b.{0,30}\b(lai|loi)\b",
     "Which product earns the most gross profit: group the counted lines of the period by product_name, "
     "gp = amount - qty * cost, take the top name -> answer type string (the product name, not the money)."),
    (r"\b(ton kho|hang ton|con du|con trong kho|ton|du trong kho)\b.{0,40}\b(gia von|tinh tien|bao nhieu tien|gia tri|tri gia)\b|"
     r"\bgia tri (hang )?ton\b|\btien (hang )?ton\b",
     "Stock value: H.stock_all(L, N, day, K) gives every product's stock at the end of the day; value = sum of "
     "stock.clip(lower=0) * the cost of one base unit written in the product catalogue (giá vốn, in T; not "
     "purchase prices, not an average cost) or, failing that, the product's latest L.cost."),
    (r"thanh vien moi|dang ky moi|khach moi dang ky",
     "New members of a month: customers in the customer list whose registration date is in that month, "
     "bought or not (raw customer table in T)."),
    (r"\b(hoa|hue) hong\b",
     "Commission (hoa hồng / huê hồng) of a mechanic or staff member = the amount of the counted slips (R.amount, "
     "R.counts) or counted orders they did in the period × their commission % from the staff list shown in the "
     "profile / 100 - never the amount alone. A commission table lists that money per person (one row each, "
     "highest first when asked); 'ai hoa hồng cao nhất' ranks by that money, not by the rate, unless the question "
     "asks for the rate itself ('tỉ lệ / % hoa hồng'). Names in the slips may be short forms of the staff list "
     "names ('A.Phúc' = 'Đoàn Bảo Phúc'): map by H.name_key / the last word of the full name."),
    (r"\bnhap\b.{0,25}\btru\b.{0,20}\bban\b",
     "'nhập trừ bán' / 'số nhập trừ số bán' / 'chênh lệch nhập trừ bán' of a product in a period = purchases of "
     "the period (N, not cancelled, qty_base) MINUS counted sales of the period (L.counts, qty_base), in base units "
     "(or the unit asked, via H.unit_factor) - one number, negative when more was sold than bought; not the sales alone."),
    (r"\b(hon|nhieu|it|kem|thua) hay (kem|it|hon|nhieu|thua)\b.{0,40}(%|phan tram|bao nhieu|bnhiu|bn|may)|"
     r"\b(hon|kem|thua) (nhau )?(bao nhieu|bnhiu|bn|may) (%|phan tram)",
     "'A hơn hay kém B bao nhiêu %' / 'A hơn B mấy %' = the change of A relative to B: H.pct_change(A, B) = "
     "(A - B) / B × 100, signed (negative when A < B) - never A's share of A + B and never A / B × 100."),
    (r"(\bncc\b|nha cung cap|\bnha cc\b).{0,40}(nhieu tien|nhieu nhat|cao nhat|lon nhat|it nhat|thap nhat)|"
     r"(tien nhap|nhap hang|nhap).{0,30}(ncc|nha cung cap) nao",
     "Spend per supplier = sum of N.amount (the line cost) over the not-cancelled lines of the period, grouped by "
     "supplier; N.purchase_total is the WHOLE SLIP total repeated on every line of the slip - never sum it over lines "
     "(take it once per purchase_id if used at all). Ties: the supplier name."),
    (r"(tu |\b)2 lan tro len|\bxe quen\b|khach quen|(vo|toi|den|ghe) (sua )?(nhieu|tu 2) lan",
     "Regular vehicles / repeat visits (rulebook): a vehicle is its plate; count only PAID slips (R.paid) - a warranty "
     "slip is not a visit; 'xe vô sửa từ 2 lần trở lên' in a period = plates with >= 2 paid slips dated in the period. "
     "A span of months ('th9 đến hết th11') is ONE half-open period (first month start, last month end), e.g. "
     "(H.month(2025, 9)[0], H.month(2025, 11)[1]) - do not pd.concat periods."),
    (r"\bca (sang|chieu)\b",
     "Shift: H.shift_mask(O.ts, 'morning') = 06:00-13:59, 'afternoon' = 14:00-21:59, by order time; revenue of "
     "a shift = counted orders of the period in that shift."),
    (r"\b(may|bao nhieu|bao nheiu|bn|bnhiu|bnhieu|nhieu|nheiu|nhiu|tong cong|tong so)\s+(ly|lon|chai|hop|goi|bich|bao|vien|vi|tuyp|thung|"
     r"cay|kg|tam|bo|cai|chiec|may)\b(?!\s*(nhieu|nhiu|nheiu)\b)",  # not "tổng cộng bao nhiêu"
     "Counting in a unit word ('mấy ly', 'bao nhiêu lon'): sum qty_base only over lines whose base_unit (or unit "
     "when there is no base_unit) is that unit; goods sold in other units (toppings in 'phần', cakes in 'cái') "
     "are not counted."),
    (r"trung thanh nhat", "Most loyal customer: the customer_key with the most DISTINCT days with a counted "
     "order in the period."),
    (r"khach sop|sop nhat", "Biggest spender ('khách sộp'): highest average revenue per counted order, only "
     "customers with >= 3 counted orders in the period."),
    (r"doi y nhat", "Customer who changes their mind most: the most cancelled orders in the period."),
    (r"ua chuong nhat", "Most popular product: present in the most distinct counted orders in the period."),
    (r"cham chi nhat", "Most hard-working staff: the most distinct days with at least one order they handled "
     "(warranty slips included)."),
    (r"dat khach nhat", "Busiest day: the day with the most counted orders in the period."),
    (r"(trung binh|binh quan|tb) (1|mot|moi) (may|cai|chiec|sp|san pham|mon|ly|phan|bich|lon|hop|dia|chai|thung|"
     r"cay|cuon|goi|vien|kg|tui|bao|vi|bo)\b.{0,40}(tien|dong|gia|bao nhieu|bnhiu|nhieu)",
     "Average per unit sold ('trung bình 1 máy / mỗi cái ... bao nhiêu tiền'): total line amount of the counted "
     "lines / total quantity sold (qty), never per line or per order - one line can hold several units."),
    (r"\b(may|bao nhieu|bn|bnhiu|nhieu) phan\b(?! tram)",
     "'mấy phần / bao nhiêu phần X' asks how many PORTIONS of X were sold (sum of qty_base of X, whose unit is "
     "'phần'): type number. A share is asked only with 'phần trăm' / '%' (type percent)."),
    (r"\b(mat |mon |san pham |sp )?(hang |mon )?(bi )?e( han)?\b(?! oi)|\bban cham\b|"
     r"\b(khong|ko|k|hong) (ai )?(ban|mua)( duoc| dc| ra)?( duoc| dc)? (cai|lan|mon|san pham|chiec|bich|lon) nao\b|"
     r"\bkhong ban ra duoc\b|\bkhong (ban|mua) (duoc|dc)\b|\bban (khong|ko|k|hong) (duoc|dc) (cai|mon|san pham|chiec) nao\b",
     "Unsold items ('ế', 'không bán được cái nào', 'không ai mua'): H.unsold(L, period, U) = products of the "
     "catalog (U; all products ever sold when U is None) with no counted sale in the period - never only the "
     "products sold before the period; the answer is len(H.unsold(...)) or its product_name list."),
    (r"(dthu|doanh thu|doanh so|ban duoc|thu ve).{0,30}\b(cao|lon|nhieu|khung|dinh) nhat|"
     r"\b(ngay|thang|tuan|quy|nam) (nao|mo|gi).{0,30}(dthu|doanh thu|doanh so)",
     "Highest-revenue day / month: rank the days (months) by revenue = sum of the counted line amounts, never "
     "by the number of orders ('đắt khách nhất' alone is the order count); ties -> the earliest."),
    (r"thang sau (luon |deu )?(cao|nhieu|lon) hon thang truoc|tang (lien tuc|dan|deu)|thang nao cung tang",
     "Month-over-month inside 'từ A đến B': compare each consecutive pair of months within A..B only (the month "
     "before A is not involved); 'luôn cao hơn' = strictly higher at every step."),
    (r"\b(so|sl|so luong) (don|dh|don hang)\b.{0,60}(%|phan tram|cao hon|thap hon|nhieu hon|it hon|hon|tang|giam|so voi|gap)",
     "'số đơn' in a comparison or % question is still the NUMBER of counted orders (len of the O rows that count in "
     "each period / shift / group), never their revenue: compare the two counts."),
    (r"^(?!.*\bhuy\b).*(\bchiem\b.{0,30}(%|phan tram)[^?]{0,25}\b(tong|so|tong so) don\b|"
     r"\b(%|phan tram|ti le|ty le)\b[^?]{0,25}\b(tren |trong )?(tong|tong so) don\b)",
     "Share of orders ('chiếm ... % tổng đơn', '% trên tổng số đơn'): numerator and denominator are both COUNTED "
     "orders (O.counts: not cancelled, not returned - the rulebook's 'số đơn'); only the cancellation rate "
     "('tỉ lệ huỷ') is taken over every order placed."),
    (r"cao diem|khung gio|gio nao", "Peak hour: the whole hour (h:00 to before h+1:00) of the order time with "
     "the most counted orders; answer the starting hour h as type number."),
    # only "chính": "uy tín / đáng tin cậy" is a personal quality nobody records (unrecorded.py, rulebook §7)
    (r"(nha cung cap|ncc) chinh\b", "Main supplier: the most non-cancelled purchase slips (distinct "
     "purchase_id) in the period, not the most money."),
    (r"\b(moi|cac|1|mot)\s+(ngay\s+)?(thu\s+(hai|ba|tu|nam|sau|bay|[2-7])|chu nhat)\b",
     "Average per weekday X: divide by the NUMBER of weekday-X days in the period, days without orders "
     "included. Vietnamese weekdays: thứ 2 = Monday (ts.dt.weekday 0), thứ 3 = Tuesday (1), thứ 4 = Wednesday (2), "
     "thứ 5 = Thursday (3), thứ 6 = Friday (4), thứ 7 = Saturday (5), chủ nhật = Sunday (6)."),

    (r"dong may|phu kien|\bmay moi\b|\bmay cu\b|so may\b|may (dien thoai|dt)\b|"
     r"\b(may|bao nhieu|bnhiu|bn|nhieu|nhiu) may\b|\bmay (samsung|iphone|xiaomi|oppo|vivo|apple|nokia|realme)\b",
     "Phones: when L has product_type, a phone ('máy') is a line with product_type 'máy mới' or 'máy cũ'; "
     "'phụ kiện' lines are never phones (left out of phone counts, dòng máy, hãng). Dòng máy = product_name before "
     "the capacity, digits included: name.str.split(r'\\s*\\d+\\s*GB', regex=True).str[0].str.strip() "
     "('iPhone 16 Pro Max 256GB Titan' -> 'iPhone 16 Pro Max'; the whole name when there is no GB: 'Nokia 105 "
     "4G'); hãng = first word of the name, "
     "'iPhone' -> Apple. Phones customers trade in are not phones sold."),
    (r"bao hanh",
     "Warranty (rulebook industry section): count warranty visits by their received date in the period (table W, "
     "ts), visits of phones / vehicles sold earlier included. Phone shop rate = visits / phones sold in the same "
     "period (product_type 'máy mới' + 'máy cũ', counts True). 'Phones sold in month X that came back' = "
     "sold = H.imeis(L[L.counts & H.in_period(L.ts, p) & L.product_type.isin(['máy mới', 'máy cũ'])].imei); "
     "answer = len(sold & H.imeis(W.imei)) (distinct phones; a line with two IMEIs 'a / b' is two phones)."),
    (r"\blaix? gop|\blai rong|loi nhuan|\bloi nhat|\b(lai|loi) that|\b(lai|loi) (cao|nhieu) nhat|\btien (lai|loi)\b",
     "Profit: gross profit (lãi gộp) = revenue - sum(qty * cost) over counted lines, with qty in the line's own "
     "unit (the unit of unit_price and cost), NOT qty_base; 'lai gop' / 'lãi gộp' / 'tiệm lãi' written without "
     "accents is this gross profit - not instalments ('trả góp'), not repaid debt, and answerable whenever L has a "
     "cost column. 'Lãi gộp' / 'lời gộp' = gross profit ONLY (never "
     "subtract expenses). Only 'lãi ròng' / 'lợi nhuận ròng' / 'trừ hết chi phí' = gross profit - every expense of "
     "the period in the expense book: H.expenses(E, period)."),
    (r"het han|can date|han dung(?! hom| ngay hom)|\bhsd\b",  # not "hạn đúng hôm nay" (a due date)
     "Lots / expiry: use the LOT table (one row per lot: expiry, remaining = received - sold + returned, "
     "cost_base). Nearest-expiry lot = among lots with remaining > 0 and expiry >= today, the earliest expiry. "
     "Expiring in the next N days = lots with remaining > 0 and expiry from today to the end of today + N; their "
     "cost = remaining x cost_base. A LIST of products by expiry (which products expire in a window / are in stock "
     "with expiry in a window) is ordered by each product's EARLIEST qualifying expiry, soonest first, ties by "
     "product_code (never by product_key alone): "
     "g = lots.groupby('product_key').agg(name=('product_name', 'first'), exp=('expiry', 'min')); "
     "codes = L.drop_duplicates('product_key').set_index('product_key').product_code (L always has product_code; "
     "P may not, and L.set_index without drop_duplicates fails on repeated keys); g['code'] = g.index.map(codes); "
     "g.sort_values(['exp', 'code']).name.tolist()."),
    (r"\b\d+ ngay (ngay |lien )?truoc (dip )?tet\b|\btruoc (dip )?tet \d+ ngay\b",
     "'N ngày (ngay) trước Tết' = the N days ending the day before Tết starts: tet = H.tet(year, CAL); "
     "before = (tet[0] - pd.Timedelta(days=N), tet[0]) (half-open, works with H.in_period) - NOT H.before(tet) "
     "(that has Tết's own length) and NOT H.next_n_days(N, tet[0]) (that is inside Tết)."),
    (r"\bdoi gia|\btang gia|\blen gia",
     "Price-increase effect: D = the day of the increase (first time it reached that price, per PR). Compare "
     "qty_base of the product in H.next_n_days(N, D) with H.before(that period) (N days right before D), both "
     "with counts True: H.pct_change(after, before)."),
    (r"\bgia\b(?! von).{0,40}\bngay\b|\bngay\b.{0,60}\b(gia|don gia)\b(?! von)",
     "Price on day D: unit_price on the product's sales lines of orders on H.day(D), per base unit (unit_price "
     "* qty / qty_base), before line discount, lines of cancelled and returned orders included."),
]
_TOPICS = [(re.compile(p), t) for p, t in _TOPICS]


def topic_hints(question):
    """Recipes for question kinds the model tends to compute its own way (debt, purchases, drugs, size, price)."""
    u = _normalise(question)
    # "mọi loại / mọi kênh" (ALL of them, one total) unaccents like "mỗi loại" (EACH, a list): hide it from that rule
    u_each = _normalise(re.sub(r"(?i)\bmọi\b", "moij", question))
    # unaccented chat: "tinh moi loai do uong" = tính MỌI loại (all of them, one total; 3 of 3 train references
    # are numbers), while "A va B moi loai bnhiu" = MỖI loại (one value each, a list)
    u_each = re.sub(r"\btinh (ca |het |tat ca |toan bo )?moi loai\b", "tinh moij loai", u_each)
    out = [t for p, t in _TOPICS if p.search(u_each if t.startswith("Several values") else u)]
    if any(t.startswith("Price-increase") for t in out):  # its "ngày D" is the change day, not a price question
        out = [t for t in out if not t.startswith("Price on day")]
    return out


# money written the chat way: "10 củ" / "1tr5" = millions, "190k" = thousands, "9.500.000đ"
_MONEY = re.compile(r"(?<![\d.,/-])(\d+(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(cu|trieu|tr|k|nghin|ngan|d|dong|vnd)"
                    r"(?:\b|(?=\d))(\d)?(?!\s*(?:gb|kg|g|ml|l)\b)")
_SCALE = {"cu": 10 ** 6, "trieu": 10 ** 6, "tr": 10 ** 6, "k": 1000, "nghin": 1000, "ngan": 1000}


def money_amounts(question):
    """[(text, amount in đồng)] for amounts written with a unit or thousands dots."""
    out = []
    for m in re.finditer(_MONEY, _normalise(question)):
        num, unit, tail = m.groups()
        if re.fullmatch(r"\d+(?:[.,]\d{3})+", num) and unit not in ("cu", "trieu", "tr") or unit in ("d", "dong",
                                                                                                   "vnd"):
            if tail:
                continue
            v = int(re.sub(r"\D", "", num))
        else:
            v = float(num.replace(",", ".")) * _SCALE[unit] + (int(tail) * _SCALE[unit] // 10 if tail else 0)
        if unit in _SCALE or v >= 1000:
            out.append((m.group(0).strip(), int(round(v))))
    return out


def _hint_parts(question):
    """The hints of a question as lists of items, one list per section of hint_text()."""
    words = set(re.findall(r"[a-z]+", unaccent(question.lower())))
    raw = set(re.findall(r"\w+", question.lower()))
    return {"amounts": money_amounts(question), "time": time_hints(question),
            "th_month": [_TH_MONTH_NOTE] if _TH_MONTH.search(unaccent(question.lower())) else [],
            "telex": [(w, v) for w, v in _TELEX.items() if w in words] + [(w, v) for w, v in _MISSPELT.items() if w in raw],
            "topics": topic_hints(question)}


def _render(parts):
    out = []
    if parts["amounts"]:
        out.append("Amounts in the question (in đồng): " + "; ".join(f'"{t}" = {v}' for t, v in parts["amounts"]))
    if parts["time"]:
        out.append("Time phrases found in the question (build every period with these H calls, never type dates "
                   "by hand):\n" + "\n".join(f'- "{p}" -> {e}' for p, e in parts["time"]))
    out += parts["th_month"]
    if parts["telex"]:
        out.append("Chat typing (telex keys left as letters, not names): "
                   + ", ".join(f"'{w}' = '{v}'" for w, v in parts["telex"]))
    if parts["topics"]:
        out.append("How to compute this kind of question:\n" + "\n".join(f"- {x}" for x in parts["topics"]))
    return "\n\n".join(out)


def hint_text(question):
    return _render(_hint_parts(question))


# what makes two hint items the same hint: an amount by its value, a time phrase by its H call, the rest by text
_SAME = {"amounts": lambda x: x[1], "time": lambda x: x[1], "th_month": lambda x: x, "telex": lambda x: x,
         "topics": lambda x: x}


def hint_union(question, rewritten):
    """--vilex: the hints of the question plus the NEW hints of its rewritten form (chat / dialect / typo words
    spelled out by datamate/vilex.py); a hint of the original is never lost. Returns (text, added, dropped), where
    `dropped` = hints only the original triggers (kept in the text, listed for the log: maybe a word read wrongly)."""
    p0, p1 = _hint_parts(question), _hint_parts(rewritten)
    merged, added, dropped = {}, [], []
    for k, same in _SAME.items():
        seen0, seen1 = {same(x) for x in p0[k]}, {same(x) for x in p1[k]}
        new = list({same(x): x for x in p1[k] if same(x) not in seen0}.values())
        merged[k] = p0[k] + new
        added += [(k, x) for x in new]
        dropped += [(k, x) for x in p0[k] if same(x) not in seen1]
    return _render(merged), added, dropped
