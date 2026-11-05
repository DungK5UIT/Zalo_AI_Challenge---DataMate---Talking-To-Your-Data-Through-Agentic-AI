"""Xưởng v2 bước 1: kiểm loader trên "sổ oái oăm" — không LLM, không GPU.

For occupations x projection kinds x quirks: write the projection, apply ONE quirk, run the real loader/semantic
(validator.prepare) and the ledger audit (pilot.ProjectionChecker). A quirk whose audit adds an issue that the clean
projection of the same shop does not have is a reading bug of the frozen solution.

    python -m tools.xuong.stress --occupations 4 --out work/xuong/stress --kinds csv_pos_lines,excel_monthly_sheets
"""
import argparse
import json
from pathlib import Path
import random
import shutil
import sys
import time
import types

try:  # the loader check never calls an LLM; machines without the client library still run it
    import openai  # noqa: F401
except ImportError:
    sys.modules["openai"] = types.SimpleNamespace(OpenAI=object)

from . import shops, projections, quirks as Q
from .pilot import ProjectionChecker


def run_one(book, meta, kind, quirk_list, out, seed, cache):
    proj = projections.project(book, meta, kind, out, seed)
    done = Q.apply(proj["path"], quirk_list, random.Random(f"{seed}|{','.join(quirk_list)}")) if quirk_list else {}
    if done:
        proj["notes"] = list(proj.get("notes", [])) + [f"quirks {done['quirks']}"]
    try:
        chk = ProjectionChecker(book, meta, proj, cache)
        return sorted(chk.audit), done
    except Exception as e:  # the loader crashed: the strongest kind of reading bug
        return [f"CRASH {type(e).__name__}: {str(e)[:160]}"], done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--occupations", type=int, default=4)
    ap.add_argument("--occ-names", default="")
    ap.add_argument("--kinds", default=",".join(k for k in projections.KINDS if k != "sqlite_multi_table"))
    ap.add_argument("--quirks", default=",".join(Q.QUIRKS))
    ap.add_argument("--out", default="work/xuong/stress")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--budget", type=float, default=1e9, help="stop starting new shops after this many seconds")
    ap.add_argument("--openpyxl", action="store_true", help="read xlsx with openpyxl (machines without python-calamine)")
    a = ap.parse_args()
    if a.openpyxl:
        import pandas as pd
        _EF = pd.ExcelFile
        pd.ExcelFile = lambda path, engine=None, **k: _EF(path, engine="openpyxl", **k)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res_path = out / "results.jsonl"
    done_keys = set()
    if res_path.exists():
        for l in res_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            done_keys.add((r["occupation"], r["kind"], r["quirk"]))
    occs = [shops.BY_NAME[n] for n in a.occ_names.split("|")] if a.occ_names else \
        random.Random(a.seed).sample(shops.OCCUPATIONS, a.occupations)
    t0 = time.time()
    with res_path.open("a", encoding="utf-8") as f:
        for oi, occ in enumerate(occs):
            if time.time() - t0 > a.budget:
                break
            book, meta = shops.generate_shop(occ.name, a.seed * 1000 + oi, scale="small")
            for ki, kind in enumerate(a.kinds.split(",")):
                base = None
                for quirk in [""] + a.quirks.split(","):
                    key = (occ.name, kind, quirk or "clean")
                    if key in done_keys:
                        continue
                    if time.time() - t0 > a.budget:
                        break
                    tmp = out / "shops"
                    issues, info = run_one(book, meta, kind, [quirk] if quirk else [], tmp, a.seed * 10 + ki, out / "cache")
                    if base is None:
                        base = issues if not quirk else run_one(book, meta, kind, [], tmp, a.seed * 10 + ki, out / "cache")[0]
                    new = [i for i in issues if i not in base]
                    rec = {"occupation": occ.name, "kind": kind, "quirk": quirk or "clean", "new_issues": new,
                           "clean_issues": base if not quirk else None, "renames": (info or {}).get("renames")}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    f.flush()
                    print(f"{occ.slug:12s} {kind:34s} {quirk or 'clean':16s} {'OK' if not new else 'BUG ' + new[0][:110]}", flush=True)
                    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
