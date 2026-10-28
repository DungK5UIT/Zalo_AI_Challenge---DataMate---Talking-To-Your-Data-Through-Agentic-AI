"""Questions about something the shop's files do not record (rulebook §7: "shop không ghi loại thông tin câu hỏi
cần thì không trả lời được"): customer gender or street, or a personal quality nobody writes down ("khách khó
tính nhất", "nhân viên thân thiện nhất"). Every such train question is unanswerable; the model instead computes
something from other columns. Decided from the question text and the shop's columns, before the LLM.
"""
import re

from .helpers import unaccent

# question pattern, column-name pattern that would record it (None: no column can), what is missing
_KINDS = [
    (re.compile(r"\bkhach (hang )?(nu|nam)\b|gioi tinh|\b(khach|nguoi) (dan ong|phu nu|dan ba)\b"),
     re.compile(r"gioitinh|gender|^phai$|^nu$"), "customer gender"),
    (re.compile(r"\b(o|tai|nha o|khach) duong [a-z]|\bdia chi\b"),
     re.compile(r"diachi|addr|address|^duong$"), "customer address"),
    # gross profit needs the cost written on the sales lines; the rulebook forbids rebuilding it from purchases
    (re.compile(r"\blaix? gop|loi nhuan gop|\blai rong|\bloi nhat|(lai|loi) (cao|nhieu) nhat|cho loi|lai that"),
     re.compile(r"giavon|^cost|costprice"), "the cost of goods sold"),
    # "kho tinh theo gia von" is stock valued at cost, not "khó tính"
    (re.compile(r"trung thuc|kho tinh nhat|(khach|nguoi|ai) (hay |rat )?kho tinh|than thien|le phep|chu dao|"
                r"nhiet tinh|vui ve|de thuong|tot bung|lich su|tu te|de chiu|kho chiu|hai long nhat"),
     None, "a personal quality"),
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
