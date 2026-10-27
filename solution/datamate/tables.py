"""Table dict for generated code: finds a table by the names the README and the question use.

A table is stored as "<file>" or "<file>::<sheet or sqlite table>"; files split by year/month are merged
under a name with "*" in place of the digits ("BanHang_TongHop_*.xlsx::BanHang"). Code may ask for
the file, the sheet / sqlite table alone, one of the split files, with or without accents, case or extension.
"""
import re
from fnmatch import fnmatchcase

from . import helpers as H

_EXT = re.compile(r"\.(xlsx|xlsm|xls|csv|sqlite3?|db)$")


def key(name):
    """Comparable form of a table name: unaccented, lowercase, no extension, only letters/digits/'*'."""
    parts = [_EXT.sub("", H.unaccent(p).lower()) for p in str(name).split("::")]
    return "::".join(re.sub(r"[^a-z0-9*]", "", p) for p in parts)


def aliases(name):
    """Every name a table answers to: full name, its file, and its sheet / sqlite table."""
    file, _, part = key(name).partition("::")
    out = {key(name), file}
    if part and part != "*":
        out.add(part)
    return out


class Tables(dict):
    def __missing__(self, name):
        k = key(name)
        k_file, _, k_part = k.partition("::")

        def file_of(n):
            return key(n).partition("::")[0]

        def part_of(n):
            return key(n).partition("::")[2]

        def like(want, have):
            return want == have or ("*" in have and fnmatchcase(want, have))

        stages = (  # most specific first
            lambda n: like(k, key(n)),
            lambda n: part_of(n) not in ("", "*") and (k_part or k) == part_of(n),
            lambda n: like(k_file, file_of(n)),
            lambda n: len(k) >= 4 and any(w in a or a in w for w in {k, k_file, k_part} - {""} for a in aliases(n)),
        )
        for stage in stages:
            found = [n for n in self if stage(n)]
            if len(found) > 1:  # e.g. "SoBanHang.xlsx": the merged monthly sheets beat a side sheet
                main = [n for n in found if n.endswith("::*") or "::" not in n]
                found = main if len(main) == 1 else found
            if len(found) == 1:
                return dict.__getitem__(self, found[0])
            if found:
                raise KeyError(f"table {name!r} is ambiguous: {found}")
        raise KeyError(f"table {name!r} not found; tables are: {list(self)}")

    def get(self, name, default=None):
        try:
            return self[name]
        except KeyError:
            return default
