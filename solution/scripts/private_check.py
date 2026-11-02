"""Kiểm điểm PRIVATE thử — ước điểm bản đóng băng trên private test và soát Rule 7 / Rule 8 (theo AI-Engineer-OS §0.25).

Private test của DataMate khác public ở ba chỗ: SHOP MỚI (không ai soi tay), có NGÀNH MỚI (rules.md: "business types that do
not appear in the training or public test data"), và điểm cuối = lượt BTC CHẠY LẠI Docker (|PA tải lên − PA chạy lại| ≤ 0.03,
≤ 6 giờ trên 2×RTX 5090). Public LB vì thế là mức LẠC QUAN: 14 shop public đã được rà README/bảng thô nhiều vòng.

    python scripts/private_check.py \
        --public ../submissions/v26_s14i_student.jsonl --ref ../submissions/v29_ref27b_sel.jsonl --ref-lb 0.929 \
        --public-logs ../runs/s14j --labeled ../runs/s14j_hard --rerun ../runs/s14i_hard ../runs/s14j_hard \
        --timing ../runs/s14j [--lb 0.883] [--n-private 1000 --k-private 14 --new-share 0.3 --audit-gain 0.093]

Các lăng kính (lens), mỗi cái trả lời một câu hỏi:
  L1 public   — bản này được bao nhiêu trên public? (LB nếu có --lb, không thì ước theo độ trùng với bản tham chiếu đã có LB:
                est = trùng/N·(2p−1) − 0.6·khác/N, p = precision của bản tham chiếu; đã khớp LB thật 3 lần ±0.001)
  L2 shop     — điểm ước theo TỪNG shop public, gộp theo ngành cũ / ngành mới, khuôn file cũ / mới (work/shop_groups.json)
                ⇒ khoảng cách "ngành mới" đo trên chính public
  L3 nhãn     — trên train có nhãn (--labeled): PA bộ đối chứng (200 câu ngẫu nhiên, không lệch), bộ khó, theo shop có/không
                nằm trong dữ liệu chưng cất (work/e2_holdout.json), bootstrap theo SHOP; precision theo số phiếu dẫn đầu
                · theo NGÀNH (work/shop_groups.json mục train) và theo HỌ LỖI (--labels work/hardset_v1.jsonl)
  L4 tái lập  — hai lượt cùng cấu hình (--rerun A B): số câu đổi đáp án, |ΔPA| (có nhãn: chính xác; không: ước) so với 0.03
  L5 thời gian — (--timing RUN) phút thực của lượt chạy ⇒ ước private N câu so với 6 giờ (chừa 20%)
  L6 rulebook — đọc logs/_rulebook_diff.json của lượt chạy: rulebook split khác bản đã biết ở mục nào
Kết: điểm private ước theo 3 kịch bản (lạc quan / trung tâm / bi quan) ± 2·SE của một lát private K shop.
Chỉ là công cụ đánh giá: solution không đọc gì ở đây (Rule 4), không dùng đáp án public (không có), không train trên test (Rule 6).
"""
import argparse
import glob
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SOL = os.path.dirname(HERE)
ROOT = os.path.dirname(SOL)
sys.path.insert(0, SOL)
from datamate.score import norm_str, score  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

LIMIT_REPRO = 0.03
LIMIT_HOURS = 6.0


def _jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_sub(path):
    p = os.path.join(path, "submission.jsonl") if os.path.isdir(path) else path
    return {r["id"]: r for r in _jsonl(p)}


def load_logs(run_dir):
    out = {}
    for f in glob.glob(os.path.join(run_dir, "logs", "q_*.json")):
        try:
            x = json.load(open(f, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        x["_mtime"] = os.path.getmtime(f)
        out[x["id"]] = x
    return out


def answered(rec):
    return rec is not None and rec.get("type") not in (None, "abstain")


def key(rec):
    """Hai đáp án mà máy chấm coi là một thì cùng khoá (chuỗi chuẩn hoá, % làm tròn 2, bảng: dòng là tập, bỏ tên cột)."""
    if not answered(rec):
        return None
    t, v = rec["type"], rec.get("answer")

    def cell(x):
        if isinstance(x, str):
            return norm_str(x)
        if isinstance(x, float):
            return round(x, 6)
        return x
    if t == "percent" and isinstance(v, (int, float)):
        v = round(v, 2)
    elif t in ("string",):
        v = cell(v)
    elif t == "list" and isinstance(v, list):
        v = [cell(x) for x in v]
    elif t == "table" and isinstance(v, dict):
        v = sorted(json.dumps([cell(x) for x in r], ensure_ascii=False) for r in v.get("rows", []))
    elif t == "unanswerable":
        v = None
    elif isinstance(v, float):
        v = round(v, 6)
    return json.dumps([t, v], ensure_ascii=False, sort_keys=True)


def ref_precision(ref, ids, lb):
    cov = sum(answered(ref.get(i)) for i in ids) / len(ids)
    return (lb / cov + 1) / 2, cov


def expected_scores(cand, ref, ids, p, w_diff):
    """Điểm kỳ vọng từng câu khi chỉ biết độ trùng với bản tham chiếu."""
    out = {}
    for i in ids:
        c, r = cand.get(i), ref.get(i)
        if not answered(c):
            out[i] = 0.0
        elif answered(r) and key(c) == key(r):
            out[i] = 2 * p - 1
        else:
            out[i] = -w_diff
    return out


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def sd(xs):
    xs = list(xs)
    if len(xs) < 2:
        return float("nan")
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def shop_bootstrap(per_q, biz_of, n_boot=2000, seed=2026):
    by = defaultdict(list)
    for i, s in per_q.items():
        by[biz_of[i]].append(s)
    shops = sorted(by)
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        pick = [rng.choice(shops) for _ in shops]
        tot = sum(sum(by[b]) for b in pick)
        n = sum(len(by[b]) for b in pick)
        vals.append(tot / n)
    vals.sort()
    return vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot)]


def hr(title):
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


def lens_public(a, groups):
    hr("L1 · PUBLIC — điểm của bản này trên 1000 câu public")
    qs = {q["id"]: q for q in _jsonl(os.path.join(a.public_split, "questions.jsonl"))}
    ids = sorted(qs)
    cand = load_sub(a.public)
    ref = load_sub(a.ref)
    p, cov_ref = ref_precision(ref, ids, a.ref_lb)
    exp = expected_scores(cand, ref, ids, p, a.diff_weight)
    n = len(ids)
    same = sum(1 for i in ids if answered(cand.get(i)) and answered(ref.get(i)) and key(cand[i]) == key(ref[i]))
    ans = sum(answered(cand.get(i)) for i in ids)
    est = mean(exp.values())
    print(f"tham chiếu: {os.path.basename(a.ref)} · LB {a.ref_lb:+.3f} · trả lời {cov_ref:.1%} ⇒ precision p = {p:.3f}")
    print(f"bản kiểm:   {os.path.basename(a.public)} · trả lời {ans}/{n} · trùng tham chiếu {same} · khác {ans - same} · bỏ {n - ans}")
    print(f"⇒ ước public theo độ trùng = {est:+.3f}" + (f" · LB thật {a.lb:+.3f} (lệch {a.lb - est:+.3f})" if a.lb is not None else ""))
    base = a.lb if a.lb is not None else est

    hr("L2 · THEO SHOP — ngành cũ vs ngành MỚI (private có thêm ngành chưa từng thấy)")
    biz_of = {i: qs[i]["business_id"] for i in ids}
    by = defaultdict(list)
    for i in ids:
        by[biz_of[i]].append(i)
    g = groups.get("public", {})
    print(f"{'shop':<9}{'ngành':<16}{'khuôn file':<30}{'n':>5}{'ước PA':>9}{'trùng':>8}{'bỏ':>5}  nhóm")
    shop_est = {}
    for b in sorted(by):
        e = mean(exp[i] for i in by[b])
        shop_est[b] = e
        sm = sum(1 for i in by[b] if answered(cand.get(i)) and answered(ref.get(i)) and key(cand[i]) == key(ref[i]))
        ab = sum(1 for i in by[b] if not answered(cand.get(i)))
        info = g.get(b, {})
        tag = ("NGÀNH MỚI" if info.get("new_type") else ("khuôn mới" if info.get("new_layout") else ""))
        print(f"{b:<9}{info.get('type', '?')[:15]:<16}{info.get('layout', '?')[:29]:<30}{len(by[b]):>5}{e:>+9.3f}"
              f"{sm / len(by[b]):>8.1%}{ab:>5}  {tag}")

    def grp(pred):
        qi = [i for i in ids if pred(g.get(biz_of[i], {}))]
        return (mean(exp[i] for i in qi), len(qi)) if qi else (float("nan"), 0)
    old_t, n_old = grp(lambda x: not x.get("new_type"))
    new_t, n_new = grp(lambda x: x.get("new_type"))
    old_l, _ = grp(lambda x: not x.get("new_layout"))
    new_l, n_newl = grp(lambda x: x.get("new_layout"))
    gap_type = old_t - new_t
    print(f"\nngành cũ {old_t:+.3f} ({n_old} câu) · ngành MỚI {new_t:+.3f} ({n_new} câu) ⇒ khoảng cách ngành mới = {gap_type:+.3f}")
    print(f"khuôn cũ {old_l:+.3f} · khuôn MỚI {new_l:+.3f} ({n_newl} câu) ⇒ khoảng cách khuôn mới = {old_l - new_l:+.3f}")
    print("  ⚠ ước theo độ trùng với bản 27B: shop nào 27B cũng sai nhiều thì ở đây trông 'tốt' — đây là cận dưới của khoảng cách thật,")
    print("    và cả 4 shop ngành mới ĐÃ được rà tay ⇒ ngành mới thật ở private (không ai rà) sẽ kém hơn mức đo ở đây.")
    vals = list(shop_est.values())
    sd_shop = sd(vals)
    per_q = list(exp.values())
    se_q = sd(per_q) / math.sqrt(a.n_private)
    se_shop = sd_shop / math.sqrt(a.k_private)
    print(f"\nđộ lệch giữa shop sd = {sd_shop:.3f} ⇒ SE một lát private {a.k_private} shop ≈ {se_shop:.3f}; "
          f"SE theo câu ({a.n_private} câu) ≈ {se_q:.3f}")
    return base, gap_type, max(se_shop, se_q)


def by_industry(ids, biz_of, groups_path):
    """{industry: ids} from the 'train' section of work/shop_groups.json ('biz_104__cols' counts as biz_104)."""
    if not groups_path or not os.path.exists(groups_path):
        return {}
    with open(groups_path, encoding="utf-8") as f:
        types = {b: v.get("type", "?") for b, v in json.load(f).get("train", {}).items()}
    out = defaultdict(list)
    for i in ids:
        out[types.get(biz_of[i].split("__")[0], "?")].append(i)
    return dict(sorted(out.items()))


def by_family(ids, labels_path):
    """{error family: ids} from the hard-set labels (work/hardset_v1.jsonl: one row per id and category)."""
    if not labels_path or not os.path.exists(labels_path):
        return {}
    fam = defaultdict(set)
    for r in _jsonl(labels_path):
        fam[r["id"]].add(r.get("category") or "?")
    out = defaultdict(list)
    for i in ids:
        for c in sorted(fam.get(i, ())):
            out[c].append(i)
    return dict(sorted(out.items(), key=lambda kv: -len(kv[1])))


def lens_labeled(a):
    hr("L3 · CÓ NHÃN (train) — đối chứng không lệch · bộ khó · shop trong / ngoài dữ liệu chưng cất")
    ans = {r["id"]: r for r in _jsonl(os.path.join(a.train_split, "answers.jsonl"))}
    qs = {q["id"]: q for q in _jsonl(os.path.join(a.train_split, "questions.jsonl"))}
    ids_f = json.load(open(a.hard_ids, encoding="utf-8"))
    hold = set(json.load(open(a.sft_holdout, encoding="utf-8"))["holdout"])
    sub = load_sub(a.labeled)
    logs = load_logs(a.labeled) if os.path.isdir(a.labeled) else {}
    sets = {"đối chứng (200 ngẫu nhiên)": ids_f["control_ids"], "bộ khó (226)": ids_f["hard_ids"]}
    extra = sorted(i for i in sub if i in ans and i not in set(ids_f["control_ids"]) | set(ids_f["hard_ids"]))
    if len(extra) >= 100:  # vd lượt chạy đủ 10 shop giữ riêng (1182 câu): đây mới là thước "shop mới" trung thực nhất có nhãn
        sets = {"MỌI câu có nhãn ngoài bộ khó": extra, **sets}
    biz_of = {i: qs[i]["business_id"] for i in qs}
    for name, ids in sets.items():
        per = {i: score(sub.get(i), ans[i]) for i in ids}
        lo, hi = shop_bootstrap(per, biz_of)
        c = Counter(per.values())
        print(f"{name:<28} PA {mean(per.values()):+.3f}  [{lo:+.3f}, {hi:+.3f}] (bootstrap theo shop) · "
              f"đúng {c[1]} / bỏ {c[0]} / sai {c[-1]}")
        for lab, pred in (("  shop CÓ trong dữ liệu chưng cất", lambda b: b not in hold),
                          ("  shop GIỮ RIÊNG (không chưng cất)", lambda b: b in hold)):
            qi = [i for i in ids if pred(biz_of[i])]
            if qi:
                print(f"{lab:<36} PA {mean(per[i] for i in qi):+.3f} ({len(qi)} câu)")
        for title, part in (("ngành", by_industry(ids, biz_of, a.groups)), ("họ lỗi", by_family(ids, a.labels))):
            if part:
                print("  theo " + title + ": " + " · ".join(
                    f"{g} {mean(per[i] for i in qi):+.3f} ({len(qi)})" for g, qi in part.items()))
    if logs:
        print("\nprecision theo số phiếu dẫn đầu (mọi câu có nhãn của lượt chạy):")
        buck = defaultdict(lambda: [0, 0])
        for i, x in logs.items():
            if i not in ans or not answered(sub.get(i)):
                continue
            top = (x.get("votes") or [0])[0]
            routed = (x.get("select") or {}).get("routed")
            b = "bộ chọn" if routed else ("luật trước LLM" if not x.get("attempts") else f"{top}/6 phiếu")
            buck[b][0] += 1
            buck[b][1] += score(sub[i], ans[i]) == 1
        for b in sorted(buck, key=lambda s: (s == "bộ chọn", s)):
            n, ok = buck[b]
            print(f"  {b:<10} {ok}/{n} = {ok / n:.1%}")
    print("  ⚠ bộ khó được chọn từ lỗi của các lượt chạy trên shop giữ riêng ⇒ so trong/ngoài chưng cất ở bộ khó bị lệch;"
          " so công bằng là ở bộ đối chứng.")
    print("  ⚠ shop train đã dùng để viết hint/luật ⇒ mọi số ở đây LẠC QUAN cho private; giá trị chính là so tương đối"
          " (trong vs ngoài chưng cất, theo số phiếu).")


def lens_rerun(a):
    hr("L4 · TÁI LẬP (Rule 8: |PA tải lên − PA BTC chạy lại| ≤ 0.03)")
    A, B = (load_sub(x) for x in a.rerun)
    ids = sorted(set(A) | set(B))
    diff = [i for i in ids if key(A.get(i)) != key(B.get(i))]
    print(f"{len(ids)} câu · đổi đáp án {len(diff)} ({len(diff) / len(ids):.1%})")
    ans_p = os.path.join(a.train_split, "answers.jsonl")
    ans = {r["id"]: r for r in _jsonl(ans_p)}
    if all(i in ans for i in ids):
        pa = [mean(score(S.get(i), ans[i]) for i in ids) for S in (A, B)]
        d = pa[1] - pa[0]
        print(f"PA lượt A {pa[0]:+.3f} · lượt B {pa[1]:+.3f} · |ΔPA| = {abs(d):.3f}")
    else:
        d = 2 * len(diff) / len(ids)
        print(f"không có nhãn ⇒ cận trên |ΔPA| ≤ 2·đổi/N = {d:.3f}")
    worst = 2 * len(diff) / len(ids)
    ok = abs(d) <= LIMIT_REPRO / 2
    print(("✅" if ok else "⚠") + f" |ΔPA| {abs(d):.3f} so với ngưỡng {LIMIT_REPRO} (mục tiêu ≤ {LIMIT_REPRO / 2}); "
          f"cận xấu nhất 2·đổi/N = {worst:.3f}")
    print("  (hai lượt KHÁC code thì đây là cận trên; muốn đo thật: chạy predict.sh hai lần đúng một image)")
    return abs(d)


def lens_timing(a):
    hr("L5 · THỜI GIAN (Rule 7: cả private ≤ 6 giờ trên 2×RTX 5090, tính cả nạp model)")
    logs = load_logs(a.timing)
    m = sorted(x["_mtime"] for x in logs.values())
    n = len(m)
    wall = (m[-1] - m[0]) / 60 if n > 1 else float("nan")
    per1000 = wall / n * 1000
    proj = a.load_min + per1000 * a.n_private / 1000 / a.speed
    print(f"{os.path.basename(a.timing)}: {n} câu trong {wall:.1f} phút (từ log đầu tới log cuối) ⇒ {per1000:.1f} phút / 1000 câu")
    print(f"private {a.n_private} câu, tốc 2×5090 / máy đo = ×{a.speed}, nạp model {a.load_min} phút ⇒ ≈ {proj:.0f} phút")
    budget = LIMIT_HOURS * 60 * 0.8
    print(("✅" if proj <= budget else "⚠") + f" so với 80% × 6 giờ = {budget:.0f} phút · số câu tối đa vừa ngân sách ≈ "
          f"{int((budget - a.load_min) * a.speed / per1000 * 1000)}")
    return proj


def lens_rulebook(a):
    hr("L6 · RULEBOOK của split so với bản đã biết")
    for r in a.rulebook_runs:
        p = os.path.join(r, "logs", "_rulebook_diff.json")
        if not os.path.exists(p):
            print(f"{r}: chưa có _rulebook_diff.json (code cũ hơn bước kiểm rulebook)")
            continue
        x = json.load(open(p, encoding="utf-8"))
        nd = len(x.get("added", {})) + len(x.get("removed", {})) + len(x.get("new_sections", []))
        print(f"{os.path.basename(r)}: gần nhất với bản '{x.get('closest')}' · khác {nd} chỗ"
              + ("" if nd == 0 else f" ⇒ ⚠ luật cứng hoá có thể lệch: {list(x.get('added', {}))[:5]} {x.get('new_sections', [])[:5]}"))
    print("  Private rulebook có thể thêm mục ngành mới / đổi định nghĩa: lượt private PHẢI xem file này trước khi tải lên.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--public", help="submission.jsonl (hoặc thư mục run) của bản cần ước trên public")
    ap.add_argument("--ref", help="bản tham chiếu đã có LB")
    ap.add_argument("--ref-lb", type=float)
    ap.add_argument("--lb", type=float, help="LB public thật của bản cần ước, nếu đã nộp")
    ap.add_argument("--diff-weight", type=float, default=0.6, help="điểm kỳ vọng của một câu khác tham chiếu (đã hiệu chuẩn 0.6)")
    ap.add_argument("--labeled", help="thư mục run trên train có nhãn (bộ khó + đối chứng)")
    ap.add_argument("--rerun", nargs=2, help="hai lượt cùng cấu hình")
    ap.add_argument("--timing", help="thư mục run để đo thời gian")
    ap.add_argument("--rulebook-runs", nargs="*", default=[])
    ap.add_argument("--public-split", default=os.path.join(ROOT, "public_test", "public_test"))
    ap.add_argument("--train-split", default=os.path.join(ROOT, "train", "train"))
    ap.add_argument("--groups", default=os.path.join(ROOT, "work", "shop_groups.json"))
    ap.add_argument("--hard-ids", default=os.path.join(ROOT, "work", "hardset_v1_ids.json"))
    ap.add_argument("--labels", default=os.path.join(ROOT, "work", "hardset_v1.jsonl"),
                    help="nhãn họ lỗi của bộ khó (L3 in điểm theo họ lỗi; thiếu file thì bỏ qua)")
    ap.add_argument("--sft-holdout", default=os.path.join(ROOT, "work", "e2_holdout.json"))
    ap.add_argument("--n-private", type=int, default=1000, help="số câu private giả định (BTC chưa công bố)")
    ap.add_argument("--k-private", type=int, default=14, help="số shop private giả định")
    ap.add_argument("--new-share", type=float, default=0.3, help="tỉ lệ câu private thuộc ngành mới (public: 21%)")
    ap.add_argument("--audit-gain", type=float, default=0.093,
                    help="phần điểm public có nhờ rà tay shop public (v16 → v17 +0.093) — ngành mới ở private không có phần này")
    ap.add_argument("--speed", type=float, default=1.0, help="tốc 2×RTX 5090 so với máy đã đo (chưa đo ⇒ 1.0, bảo thủ)")
    ap.add_argument("--load-min", type=float, default=15.0)
    a = ap.parse_args()
    groups = json.load(open(a.groups, encoding="utf-8")) if os.path.exists(a.groups) else {}

    base = gap = se = None
    if a.public and a.ref and a.ref_lb is not None:
        base, gap, se = lens_public(a, groups)
    if a.labeled:
        lens_labeled(a)
    rep = lens_rerun(a) if a.rerun else None
    proj = lens_timing(a) if a.timing else None
    if a.rulebook_runs or a.timing:
        a.rulebook_runs = a.rulebook_runs or [a.timing]
        lens_rulebook(a)

    if base is not None:
        hr("KẾT LUẬN · ĐIỂM PRIVATE ƯỚC TÍNH (3 kịch bản, ± 2·SE một lát private)")
        g = max(gap, 0.0)
        opt = base
        mid = base - a.new_share * g
        pes = base - a.new_share * (g + a.audit_gain)
        for name, v, why in (("lạc quan", opt, "private giống public, mọi sửa tay đều chuyển được"),
                             ("trung tâm", mid, f"{a.new_share:.0%} câu thuộc ngành mới, kém đúng bằng khoảng cách đo ở L2 ({g:+.3f})"),
                             ("bi quan", pes, f"ngành mới còn mất thêm toàn bộ phần nhờ rà tay ({a.audit_gain:+.3f})")):
            print(f"  {name:<10} {v:+.3f}  [{v - 2 * se:+.3f}, {v + 2 * se:+.3f}]   ← {why}")
        print("\nSoát luật:")
        print("  Rule 2 (≤15B): Qwen3-14B + LoRA gộp = 14,77 tỉ tham số — một model, không model phụ ✅")
        if rep is not None:
            print(f"  Rule 8 (tái lập): |ΔPA| {rep:.3f} " + ("✅" if rep <= LIMIT_REPRO / 2 else "⚠ sát/vượt ngưỡng"))
        if proj is not None:
            print(f"  Rule 7 (6 giờ): ước {proj:.0f} phút cho {a.n_private} câu " + ("✅" if proj <= 288 else "⚠"))
        print("  Docker chưa build ⇒ toàn bộ điểm private = 0 nếu image hỏng: đây vẫn là rủi ro số 1.")


if __name__ == "__main__":
    main()
