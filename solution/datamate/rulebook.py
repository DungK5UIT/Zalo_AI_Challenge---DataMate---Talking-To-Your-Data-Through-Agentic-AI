"""The split's rulebook against the rulebooks already known (train, public), section by section.

Many rules are baked into the deterministic layer (docs/baked_rules.md). A private rulebook may change or add
rules; the lines of its rulebook that no known rulebook has are shown to the model under their own heading, and
(flag ABSTAIN_ON_RULE_DIFF, off by default) a question that visibly concerns such a line is left unanswered.
"""
import json
import os
import re

from .helpers import unaccent

KNOWN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rulebooks")
_HEAD = re.compile(r"^(#{2,3})\s*(.+?)\s*$")
_SEC_NO = re.compile(r"^(\d+)\.")
_STOP = set("""cua va la khong co theo trong tinh cho den tu voi hay hoac khi thi duoc mot nhung cac neu dung
ngay thang nam nay nhu bang cung ve ra vao hon kem tren duoi tai ket qua chi moi deu noi phai cau hoi dap an luat
mac dinh hang don khach shop file cot tien so lan""".split())


def _norm_line(line):
    return " ".join(line.split())


def sections(text):
    """{section key: [normalised non-empty lines]} in order. Keys: "0" (preamble), the section number of a
    "## N. Title" heading, "N/Sub" for a "### Sub" heading under it. A line is one rule (rulebooks are tables)."""
    out, key = {"0": []}, "0"
    for raw in text.splitlines():
        line = _norm_line(raw)
        if not line:
            continue
        m = _HEAD.match(line)
        if m:
            title = m[2]
            if m[1] == "##":
                n = _SEC_NO.match(title)
                key = n[1] if n else title
            else:
                key = key.split("/")[0] + "/" + title
            out.setdefault(key, [])
            continue
        if line.startswith("|---") or line.startswith("| Luật |") or line.startswith("# "):
            continue  # table rules and the document title carry no rule
        out.setdefault(key, []).append(line)
    return out


def known():
    """{name: text} of the rulebooks shipped with the solution (datamate/rulebooks/*.md)."""
    out = {}
    if os.path.isdir(KNOWN_DIR):
        for f in sorted(os.listdir(KNOWN_DIR)):
            if f.endswith(".md"):
                with open(os.path.join(KNOWN_DIR, f), encoding="utf-8") as fh:
                    out[f[:-3]] = fh.read()
    return out


def diff(text, known_texts):
    """Compare the split's rulebook with the known ones.

    added: {section: [lines]} lines of this rulebook that no known rulebook has (new or changed rules);
    removed: {section: [lines]} lines of the closest known rulebook that this one lacks (dropped or changed);
    closest: the name of that rulebook; new_sections: sections no known rulebook has (a new industry);
    removed_share: the share of the closest rulebook's lines this one lacks (train vs public 0.07, 1.0 when no
    rulebook is known). Many rules are baked into the deterministic layer and the fine-tuned model, so a high
    share means the solution's answers follow rules this split no longer states."""
    mine = sections(text)
    all_lines = set()
    knowns = {}
    for name, t in known_texts.items():
        knowns[name] = sections(t)
        all_lines |= {line for ls in knowns[name].values() for line in ls}
    my_lines = {line for ls in mine.values() for line in ls}
    closest = max(knowns, key=lambda n: len(my_lines & {line for ls in knowns[n].values() for line in ls}),
                  default=None)
    added = {k: [line for line in ls if line not in all_lines] for k, ls in mine.items()}
    added = {k: v for k, v in added.items() if v}
    removed = {}
    if closest:
        for k, ls in knowns[closest].items():
            gone = [line for line in ls if line not in my_lines]
            if gone:
                removed[k] = gone
    known_secs = {k for s in knowns.values() for k in s}
    n_closest = sum(len(ls) for ls in knowns[closest].values()) if closest else 0
    n_removed = sum(len(ls) for ls in removed.values())
    return {"closest": closest, "added": added, "removed": removed,
            "new_sections": [k for k in mine if k not in known_secs],
            "removed_share": round(n_removed / n_closest, 4) if n_closest else 1.0}


def render(added):
    """Markdown block of the added lines for the prompt ('' when there are none)."""
    if not added:
        return ""
    parts = []
    for k, ls in added.items():
        parts.append(f"## Section {k}\n" + "\n".join(ls))
    return "\n\n".join(parts)


_FUNCTION_WORDS = set("va la cua co thi khi hay hoac neu se da dang de ma".split())


def _keywords(text):
    """Content words (>= 4 letters, not stop words) and word pairs (neither a function word) of a text."""
    words = re.findall(r"[a-z0-9]+", unaccent(text).lower())
    single = {w for w in words if len(w) >= 4 and w not in _STOP}
    pairs = {(a, b) for a, b in zip(words, words[1:]) if a not in _FUNCTION_WORDS and b not in _FUNCTION_WORDS}
    return single, pairs


def _title(line):
    """The rule's name: the first cell of a table row ("| Giá nhập bình quân ... | ... |"), else the line."""
    cells = [c.strip() for c in line.strip("|").split("|")] if line.startswith("|") else [line]
    return cells[0]


_TITLE_STOP = _STOP | set("nhieu bao nhat moi tung tong gi nao sau truoc het ke toi tat".split())


def _title_words(title):
    return {w for w in re.findall(r"[a-z0-9]+", unaccent(title).lower()) if len(w) >= 3 and w not in _TITLE_STOP}


def touches(question, added, share=0.6, min_hits=2):
    """The first added rule line whose NAME the question visibly concerns: at least `share` of the name's content
    words (and >= min_hits of them) occur in the question. None when no line does. The rule's body is not
    matched: it is full of generic words (doanh thu, tháng, đơn) and would flag most questions. Coarse by
    design (a question may be flagged for a rule it does not need): the flag is off unless asked for."""
    qw = set(re.findall(r"[a-z0-9]+", unaccent(question).lower()))
    for ls in added.values():
        for line in ls:
            tw = _title_words(_title(line))
            hit = len(tw & qw)
            if tw and hit >= min_hits and hit >= share * len(tw):
                return line
    return None


def report(text, out_path=None):
    """Diff against the known rulebooks; write it as JSON when out_path is given; return the diff."""
    d = diff(text, known())
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    return d
