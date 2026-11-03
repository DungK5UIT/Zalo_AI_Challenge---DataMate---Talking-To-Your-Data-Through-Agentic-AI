"""Surface transforms for the Vietnamese renderer: the inverse of what solution/datamate/vilex.py undoes.

Each transform takes (text, rng, protected) and returns text. `protected` is a list of shop spellings (product,
customer, staff names ...) that must stay exactly as the shop writes them; only `no_accent` touches them (a user who
types without accents strips the whole sentence). Nothing here imports datamate; the telex round trip is checked
in tests by importing solution.datamate.vilex read-only.
"""
import re
import unicodedata

from .lexicon_vi import CHAT_ABBR, DIALECT, TELEX_CANDIDATES

_TONE_KEY = {"́": "s", "̀": "f", "̉": "r", "̃": "x", "̣": "j"}
_BASE_KEY = {"â": "aa", "ê": "ee", "ô": "oo", "ă": "aw", "ơ": "ow", "ư": "uw", "đ": "dd"}
WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


# ----------------------------------------------------------------------------------------------- helpers
def _segments(text, protected):
    """Split text into (segment, is_protected) so transforms skip shop spellings."""
    names = sorted({p for p in protected if p}, key=len, reverse=True)
    if not names:
        return [(text, False)]
    pat = re.compile("|".join(re.escape(n) for n in names))
    out, pos = [], 0
    for m in pat.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out


def _apply_unprotected(text, protected, fn):
    return "".join(seg if prot else fn(seg) for seg, prot in _segments(text, protected))


def _replace_word(text, std, variant, rng, prob=1.0, follow=None):
    """Replace whole-word occurrences of std (case preserved on the first letter) with variant."""
    pat = re.compile(r"(?<![^\W\d_])" + re.escape(std) + r"(?![^\W\d_])" + (follow or ""), re.IGNORECASE)

    def sub(m):
        if rng.random() > prob:
            return m.group(0)
        v = variant
        if m.group(0)[:1].isupper():
            v = v[:1].upper() + v[1:]
        return v
    return pat.sub(sub, text)


# ----------------------------------------------------------------------------------------------- no_accent
def no_accent(text, rng=None, protected=()):
    """Strip every diacritic, đ -> d (case kept). Users who type without accents strip names too."""
    s = unicodedata.normalize("NFD", text)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D")


# ----------------------------------------------------------------------------------------------- telex
def telex_encode(word):
    """Inverse of vilex.telex_decode for one lowercase word: tiền -> tieenf, được -> dduwowcj, tháng -> thangs.
    Returns None when the word has nothing to encode."""
    w = unicodedata.normalize("NFC", word.lower())
    tone, out = "", []
    for ch in w:
        parts = unicodedata.normalize("NFD", ch)
        for t in parts:
            if t in _TONE_KEY:
                tone = _TONE_KEY[t]
        base = unicodedata.normalize("NFC", "".join(t for t in parts if t not in _TONE_KEY))
        out.append(_BASE_KEY.get(base, base))
    enc = "".join(out) + tone
    return None if enc == w else enc


def telex_typo(text, rng, protected=(), decode=None, max_words=3):
    """Leave 1..max_words common words as raw telex keystrokes. `decode` (vilex.telex_decode or a copy of it) gates
    each word: only words whose encoding decodes back to the original are touched, so the transform is lossless."""
    cands = {p.text for p in TELEX_CANDIDATES}

    def fn(seg):
        toks = list(WORD_RE.finditer(seg))
        hits = [m for m in toks if m.group().lower() in cands and telex_encode(m.group())]
        if decode:
            hits = [m for m in hits if decode(telex_encode(m.group())) == m.group().lower()]
        if not hits:
            return seg
        rng.shuffle(hits)
        chosen = sorted(hits[:rng.randint(1, max_words)], key=lambda m: m.start())
        out, pos = [], 0
        for m in chosen:
            out.append(seg[pos:m.start()])
            out.append(telex_encode(m.group()))
            pos = m.end()
        out.append(seg[pos:])
        return "".join(out)
    return _apply_unprotected(text, protected, fn)


def _local_telex_decode(w):
    """Copy of vilex.telex_decode (kept in sync by tests) so the renderer never imports solution/."""
    _tone = {"s": "́", "f": "̀", "r": "̉", "x": "̃", "j": "̣"}
    t = w.lower()
    tone = None
    if len(t) < 3:
        return None
    if len(t) > 2 and t[-1] in _tone and re.search(r"[aeiouyâêôăơư]", t[:-1]):
        tone, t = t[-1], t[:-1]
    for a, b in (("dd", "đ"), ("uow", "ươ"), ("uwow", "ươ"), ("aa", "â"), ("ee", "ê"), ("oo", "ô"), ("aw", "ă"),
                 ("ow", "ơ"), ("uw", "ư"), ("w", "ư")):
        t = t.replace(a, b)
    if tone:
        m = list(re.finditer(r"[aeiouyâêôăơư]", t))
        if not m:
            return None
        mod = [x for x in m if x.group() in "âêôăơư"]
        if mod:
            pos = mod[-1].start()
        elif re.search(r"[aeiouy][^aeiouy]+$", t) or len(m) == 1:
            pos = m[-1].start()
        else:
            pos = m[-2].start()
        t = unicodedata.normalize("NFC", t[:pos + 1] + _tone[tone] + t[pos + 1:])
    return t


# ----------------------------------------------------------------------------------------------- chat
_THANG_FOLLOW = r"(?= ?(\d|này|nay|trước|rồi|ni|sau))"


def chat(text, rng, protected=(), max_rules=4):
    """Chat abbreviations (handbook table "Viết tắt, kiểu chat"), at most max_rules different words per sentence."""
    rules = list(CHAT_ABBR)
    rng.shuffle(rules)

    def fn(seg):
        applied = 0
        for std, variants in rules:
            if applied >= max_rules:
                break
            follow = _THANG_FOLLOW if std.text == "tháng" else None
            new = _replace_word(seg, std.text, rng.choice(variants).text, rng, prob=0.8, follow=follow)
            if new != seg:
                applied += 1
                seg = new
        return seg
    out = _apply_unprotected(text, protected, fn)
    if rng.random() < 0.7:
        out = out[:1].lower() + out[1:]
    if rng.random() < 0.5:
        out = out.rstrip("?").rstrip()
    return out


# ----------------------------------------------------------------------------------------------- dialect
def dialect(text, rng, protected=(), region="south", max_rules=3):
    """Lexical swaps of one region (handbook table "Tiếng địa phương"; north from dictionary knowledge).
    Multi-word entries first so "hôm nay" wins over "nay"."""
    rules = sorted(DIALECT[region], key=lambda r: -len(r[0].text))

    def fn(seg):
        applied = 0
        for std, variants in rules:
            if applied >= max_rules:
                break
            v = rng.choice(variants).text
            if v == std.text:
                continue
            new = _replace_word(seg, std.text, v, rng, prob=0.9)
            if new != seg:
                applied += 1
                seg = new
        return seg
    return _apply_unprotected(text, protected, fn)


# ----------------------------------------------------------------------------------------------- reorder
def reorder(text, period_phrase, rng, tail=""):
    """Move the period phrase to the other end of the sentence (meaning kept: the period scopes the whole question).
    A politeness tail ("ạ", "nhỉ") stays at the very end."""
    body = text.rstrip("?").rstrip()
    if tail and body.lower().endswith(" " + tail.lower()):
        body = body[:-len(tail) - 1].rstrip()
    else:
        tail = ""
    tail = (" " + tail) if tail else ""
    if not period_phrase or period_phrase.lower() not in body.lower():
        return text
    low, lp = body.lower(), period_phrase.lower()
    if low.startswith(lp):
        rest = body[len(period_phrase):].lstrip(" ,")
        new = rest[:1].upper() + rest[1:] + " " + period_phrase
    elif low.endswith(lp):
        rest = body[:len(body) - len(period_phrase)].rstrip(" ,")
        new = period_phrase[:1].upper() + period_phrase[1:] + rng.choice([", ", " "]) + rest[:1].lower() + rest[1:]
    else:
        i = low.index(lp)
        rest = (body[:i].rstrip() + " " + body[i + len(period_phrase):].lstrip()).strip()
        rest = re.sub(r"\s+", " ", rest).strip(" ,")
        if rng.random() < 0.5:
            new = period_phrase[:1].upper() + period_phrase[1:] + ", " + rest[:1].lower() + rest[1:]
        else:
            new = rest[:1].upper() + rest[1:] + " " + period_phrase
    return new + tail + "?"
