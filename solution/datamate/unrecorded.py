"""Questions about something the shop's files do not record (rulebook §7: "shop không ghi loại thông tin câu hỏi
cần thì không trả lời được"): customer gender or street, or a personal quality nobody writes down ("khách khó
tính nhất", "nhân viên thân thiện nhất"). Every such train question is unanswerable; the model instead computes
something from other columns. Decided from the question text and the shop's columns, before the LLM.
"""
import ast
import re

import pandas as pd

from .helpers import norm, unaccent

# question pattern, column-name pattern that would record it (None: no column can), what is missing
_KINDS = [
    (re.compile(r"\bkhach (hang )?(nu|nam)\b|gioi tinh|\b(khach|nguoi) (dan ong|phu nu|dan ba)\b"),
     re.compile(r"gioitinh|gender|^phai$|^nu$"), "customer gender"),
    (re.compile(r"\b(o|tai|nha o|khach) duong [a-z]|\bdia chi\b|"
                r"\bkhach (hang )?(o|song o|nha o) (?!lai\b)[a-z]"),
     re.compile(r"diachi|addr|address|^duong$"), "customer address"),
    # gross profit needs the cost written on the sales lines; the rulebook forbids rebuilding it from purchases
    (re.compile(r"\blaix? gop|loi nhuan gop|\blai rong|\bloi nhat|(lai|loi) (cao|nhieu) nhat|cho loi|lai that"),
     re.compile(r"giavon|^cost|costprice"), "the cost of goods sold"),
    (re.compile(r"\bchat luong (tot |cao |kem |te )?nhat\b|\b(tot|kem) nhat ve chat luong|\bngon nhat\b"),
     re.compile(r"chatluong|danhgia|rating|review|sao$"), "product quality"),
    # "kho tinh theo gia von" is stock valued at cost, not "khó tính"
    (re.compile(r"trung thuc|kho tinh nhat|(khach|nguoi|ai) (hay |rat )?kho tinh|than thien|le phep|chu dao|"
                r"nhiet tinh|vui ve|de thuong|tot bung|lich su|tu te|de chiu|kho chiu|hai long nhat|"
                r"lanh nghe|tay nghe|tan tam|quy men|hay khen|duoc khen|"
                # trust is a quality too ("nhà cung cấp uy tín nhất"); "cỡ tầm" (about) also reads "co tam"
                r"\buy tin\b|\bdang tin\b|\btin cay\b|\bco tam (nhat|hon)\b|"
                r"\b(nguoi|nhan vien|nv|tho|ncc|nha cung cap|ben|tiem|shop) (nao )?(lam (viec )?)?co tam\b"),
     None, "a personal quality"),
    # advice from outside knowledge (dose, pregnancy), never in a shop's files
    (re.compile(r"\bnen uong\b|\blieu (dung|luong)\b|\bmoi lan (uong )?(may|bao nhieu) (vien|goi|ml|thia|giot|ong)\b|\bba bau\b|"
                r"\b(phu nu )?mang thai\b|\bcho con bu\b"),
     None, "advice that is not shop data"),
]


def _key(c):
    return re.sub(r"[^a-z0-9]", "", unaccent(str(c)).lower())


def recorded(tables, min_filled=0.05):
    """Column-name keys of the shop that hold data (an all-blank column records nothing)."""
    out = set()
    for df in tables.values():
        for c in df.columns:
            if str(c).endswith("__raw"):
                continue
            s = df[c]
            filled = s.notna() & (s.astype(str).str.strip() != "")
            if len(s) and filled.mean() >= min_filled:
                out.add(_key(c))
    return out


def missing(question, cols):
    """What the question needs that the shop does not record, or None."""
    u = unaccent(question).lower()
    for q_pat, col_pat, what in _KINDS:
        if q_pat.search(u) and (col_pat is None or not any(col_pat.search(c) for c in cols)):
            return what
    return None


# ---- periods outside the data (rulebook §7: "kỳ nằm hoàn toàn ngoài khoảng ngày có dữ liệu") ----
_PURCHASE = re.compile(r"nhap hang|tien nhap|gia nhap|nhap vao|nhap ve|phieu nhap|nha cung cap|\bncc\b|"
                       r"\b(cat|danh|lay) hang\b")
_CALL = re.compile(r"^H\.(day|days|month|month_no_year|quarter|year|today|yesterday|this_month|last_month|this_week|"
                   r"last_week|last_n_days|year_to_date|prev_month_same_days|up_to)\([^()]*\)$")


# ---- capabilities (card.py): what the question needs that the shop's files do not record at all ----
# (question pattern on the unaccented lower-case text, pattern on the accented text or None, capability,
#  what is missing). Conservative: a capability is "absent" only on card.py's negative evidence.
_CAPS = [
    (re.compile(r"\bca (sang|chieu|toi|dem)\b|\bbuoi (sang|chieu|toi)\b|khung gio|gio cao diem|\bcao diem\b|"
                r"\b(luc|vao|tu|den|truoc|sau|khoang) \d{1,2} ?(h|gio)\b"),
     re.compile(r"\b(mấy|bao nhiêu|bnhiu|bn) giờ\b|\bgiờ nào\b|đông khách nhất.{0,12}\bgiờ\b"), "time_of_day",
     "the time of day of orders (shifts, hours)"),
    (re.compile(r"\bkhach (nao|hang nao)\b|\b(bao nhieu|bn|bnhiu|so|dem so|may) khach\b|\bkhach (da )?mua\b|"
                r"\bkhach (quen|moi|cu|quay lai|tro lai|than thiet|vip|trung thanh)\b|khach mua (it nhat|nhieu|tu|>=)|"
                r"\bai la khach\b|\bkhach hang (mua|co|nao|dat)\b|\btop \d+ khach\b"),
     None, "customer_identity", "who the customer of each order is (no customer code or name)"),
    (re.compile(r"\bnhom khach\b|\bkhach (hang )?nhom\b|\bloai khach\b|\bkhach (vip|than thiet|si)\b|"
                r"\bnhom (vip|than thiet)\b"), None, "customer_group", "customer groups / types"),
    # "nhóm <tên>" of goods (§3 "theo cột nhóm hàng"): not a customer group, a debt-age bucket ("nhóm 0–7 ngày"),
    # a period or a question word; never "nhôm" (aluminium: "nhôm phosphat", "nhôm kính"), see _written_nhom
    (re.compile(r"\bnhom (hang|san pham|sp|mat hang|mon|thuoc)\b|"
                # "mỗi / từng / các nhóm" alone refers back to buckets the question listed (tuổi nợ 0-7, 8-15, ...)
                r"(?<!\bmoi )(?<!\btung )(?<!\bcac )(?<!\bnhung )\bnhom (?!(khach|kh|than thiet|vip|si|le|tuoi|no|ngay|"
                r"nao|gi|cua|thang|tuan|nam|quy|tu|tren|duoi|nay|kia|nhan vien|nv|tho|phosphat|hydroxyd|hydroxit|kinh|"
                r"xingfa|dinh hinh|bao|bn|bnhiu|bnhieu|bnh|may|nhieu|nhiu|la|thi|the|ra|duoc|dc|co|chiem|ban)\b)[a-z]{2,}"),
     None, "product_group", "product groups (no group column; §3 groups by the shop's group column)"),
    (re.compile(r"\b(tai quay|qua dien thoai|qua zalo|zalo oa|online|offline|shopee|lazada|tiktok|grab|facebook|"
                r"kenh (ban|nao)|moi kenh|tung kenh|theo kenh|giao tan noi|an tai cho|ban mang ve|ban tai cho)\b"),
     None, "channel", "the sales channel of orders"),
    (re.compile(r"\b(cod|vi dien tu|momo|zalopay|vnpay|chuyen khoan|tien mat|quet ma|tra bang|thanh toan bang|"
                r"hinh thuc thanh toan|phuong thuc thanh toan|the tin dung|quet the)\b"),
     None, "payment_method", "the payment method of orders"),
    (re.compile(r"\bnhan vien\b|\bnv\b|\bnguoi ban\b|\bthu ngan\b"), None, "staff", "which staff sold each order"),
    (re.compile(r"\bhan (su )?dung (tu|den|toi|truoc|sau|trong|con|la|nao|gan|sap|vao)\b|\bhet han\b|\bhsd\b"),
     re.compile(r"hạn (sử )?d[uù]ng|hết hạn|cận date|\bdate\b"), "expiry", "expiry dates of goods"),
    (None, re.compile(r"\blô\b|số lô|theo lô"), "lot", "lot numbers of goods"),
    (re.compile(r"\b(nha cung cap|ncc)\b"), None, "supplier", "suppliers"),
    (re.compile(r"nhap hang|tien nhap|gia nhap|nhap vao|nhap ve|phieu nhap|(cat|danh|lay) hang\b|gia von binh quan|"
                r"nhap (bao nhieu|bn|bnhiu|may|nhieu)"), None, "purchases", "purchases (nhập hàng)"),
    (re.compile(r"gia nhap|nhap (vao )?(gia|binh quan)|binh quan .{0,30}(mot|1) (hop|thung|cay|chai|lon|kg|goi|cai|vien|cuon)|"
                r"nhap .{0,40}binh quan"), None, "purchase_lines", "purchase prices per product"),
    (re.compile(r"\bton kho\b|\btrong kho\b|\bkho con\b|\bcon ton\b|\bhet hang\b|\bton cuoi\b|\bhang ton\b|"
                r"\bcon (\w+ )?(bao nhieu|bn|bnhiu|may|nhieu) (lon|hop|cai|vien|chai|thung|cay|cuon|goi|kg|tui|bao|bich|vi|"
                r"ong|chiec|bo|san pham|mat hang|hang|thanh|tam|met|m)\b"),
     None, "stock", "stock (no stock table and no purchase records to derive it from)"),
    (re.compile(r"\bcong no\b|\bcon no\b|\bghi no\b|\btra no\b|\bthu no\b|\bthu hoi\b|\bmua chiu\b|\bcon thieu\b|"
                r"\bno (nhieu|bao nhieu|bn|bnhiu|them)\b|\bkhach no\b|\bdang no\b|\bno qua han\b|\btuoi no\b"),
     re.compile(r"\bnợ\b|\bthiếu\b.{0,20}\btiền\b"), "debt", "customer debt / payments"),
    (None, re.compile(r"trả góp|kỳ góp|tiền góp|(?<!đóng )\bgóp\b(?! mặt| phần| ý| vốn)"), "installments",
     "instalment payments"),
    (re.compile(r"\bvi (loi|giao tre|mua nham|hong|doi y|khong (vua|hai long|ung))\b|\bnguyen nhan\b|"
                r"\b(tra|hoan|huy|doi)\b.{0,40}\bvi\b.{0,16}\b(loi|nham|hong|doi y)\b|\b(goi|dat|mua|chon) nham\b|"
                r"\b(huy|tra( lai)?|hoan|doi)\b.{0,30}\b(vi sao|tai sao|ly do|nguyen nhan)\b"),
     re.compile(r"\blý do\b"), "reasons", "the reason of cancellations / returns"),
]


# "thanh toán bằng Ghi nợ", "hình thức Ghi nợ": "Ghi nợ" named as a PAYMENT METHOD of orders (a value of the
# payment column, filtered like "Tiền mặt"), not a question about customer debt (a debt book / payments, §4)
_PAY_DEBT = re.compile(r"\b(thanh toan( bang)?|tra bang|hinh thuc( thanh toan)?|phuong thuc( thanh toan)?|ht( tt)?|pttt|httt) "
                       r"(la )?(ghi no|no)\b")


def _pay_values(caps):
    """Unaccented lower-case payment-method values of the shop that mention debt ("ghi no", "no", "cong no"), read
    from the data card's payment_method line ("payment method: 97% of orders filled, values ['Tiền mặt', 'Ghi nợ']")."""
    h = caps.get("payment_method") if caps else None
    if not h or not h[0]:
        return []
    m = re.search(r"values (\[.*\])", str(h[1]))
    try:
        vals = ast.literal_eval(m.group(1)) if m else []
    except (ValueError, SyntaxError):
        return []
    out = [re.sub(r"\s+", " ", unaccent(str(v)).lower()).strip() for v in vals]
    # two words or more ("ghi no", "cong no"): a bare "nợ" value would also blank "khách nợ" of a real debt question
    return [v for v in out if re.search(r"\bno\b", v) and len(v.split()) >= 2]


def _blank(text, spans):
    for s, e in spans:
        text = text[:s] + " " * (e - s) + text[e:]
    return text


def _written_nhom(question, i):
    """The word at position i of the unaccented question is written "nhóm" or "nhom" (no accent), not "nhôm"."""
    a = norm(question)  # unaccent(question) is this text with the marks removed, character for character
    return len(a) == len(unaccent(question)) and a[i:i + 4] in ("nhóm", "nhom")


def missing_capability(question, caps):
    """What the question needs that the shop does not record, by the data card's capability list, or None."""
    if not caps:
        return None
    u = unaccent(question).lower()
    a = question.lower()
    for pat_u, pat_a, cap, what in _CAPS:
        if cap != "stock" and (cap not in caps or caps[cap][0]):
            continue
        if cap == "product_group":
            hit = any(_written_nhom(question, m.start()) for m in pat_u.finditer(u))
        elif cap == "debt" and (_PAY_DEBT.search(u) or _pay_values(caps)):
            spans = [m.span() for m in _PAY_DEBT.finditer(u)]
            for v in _pay_values(caps):  # the shop's own payment values ("Ghi nợ") named in the question
                spans += [m.span() for m in re.finditer(r"\b" + re.escape(v) + r"\b", u)]
            u2 = _blank(u, spans)
            a2 = _blank(a, spans) if len(a) == len(u) else u2
            hit = bool(pat_u.search(u2) or pat_a.search(a2))
        else:
            hit = (pat_u is not None and pat_u.search(u)) or (pat_a is not None and pat_a.search(a))
        if not hit:
            continue
        if cap == "stock" and (caps.get("purchases", (False,))[0] or caps.get("stock_table", (False,))[0]):
            continue  # stock = purchases minus sales (rulebook §5) when purchases are recorded, or a stock table
        if cap == "purchase_lines" and not caps.get("purchases", (False,))[0]:
            return "purchases (nhập hàng)"
        return what
    return None


def side_absent(sem, name):
    """True only when semantic.build found no `name` table in the shop's files (status "absent"). A table that
    exists but failed to read ("error: ...") or was never tried is not evidence that the shop does not record it."""
    return bool(sem) and (sem.get("status") or {}).get(name) == "absent"


def data_ranges(sem):
    """{standard table: (first day, last day)} from its ts column, for the tables that have rows."""
    out = {}
    for k in ("lines", "orders", "repairs", "purchases"):
        df = sem.get(k) if sem else None
        if df is not None and "ts" in df:
            ts = pd.to_datetime(df["ts"], errors="coerce").dropna()
            if len(ts):
                out[k] = (ts.min().normalize(), ts.max().normalize())
    return out


def out_of_range(question, as_of, ranges):
    """A period of the question that lies wholly outside the days the shop has data for, or None."""
    from . import helpers as H
    from .hints import time_hints
    u = unaccent(question).lower()
    keys = ("purchases",) if _PURCHASE.search(u) else ("lines", "orders", "repairs")
    rng = next((ranges[k] for k in keys if k in ranges), None)
    if rng is None:
        return None
    first, last = rng[0], rng[1] + pd.Timedelta(days=1)
    for phrase, expr in time_hints(question):
        call = expr.split("  (")[0].strip()
        if not _CALL.match(call):
            continue
        try:
            s, e = eval(call, {"H": H, "AS_OF": pd.Timestamp(as_of)})  # our own H expressions only
        except Exception:  # an unusual phrase: no claim
            continue
        if e <= first or s >= last:
            return f"data for '{phrase}' ({s.date()} to {(e - pd.Timedelta(days=1)).date()}): its data runs " \
                   f"from {first.date()} to {rng[1].date()}"
    return None
