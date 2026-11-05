# Xưởng v2 — kế hoạch chạy bằng Colab CLI (05/11/2026)

Mục tiêu: nâng học sinh s14o cho shop lạ bằng **RFT on-policy**. Học sinh tự giải câu xưởng, oracle chấm, chỉ học lại chương trình
ĐÚNG của chính nó (đúng nguyên văn prompt + câu trả lời). Thầy 27B chỉ dạy những câu học sinh 0/6. Trộn ≥ 70 % dữ liệu cũ để chống quên.
Ngân sách: ~200 unit cho vòng 1 (trần 400). Phòng thi kín **sealed_v2** chỉ mở một lần ở bước 7.

Quy ước lệnh: chạy trong PowerShell. "**[DỰ ÁN]**" = `D:\Claude\ai-foundation\Zalo - Ai - Challenge  - 2`,
"**[GỐC]**" = `D:\Claude\ai-foundation` (nơi có `kit\colab_run.py` và các thư mục `_stage_*`), giống mọi job trước.
Đầu mỗi phiên PowerShell: `$env:PYTHONIOENCODING="utf-8"`.

| Bước | Ở đâu | Thời gian | Unit | Ra gì |
|---|---|---|---|---|
| 0. Kiểm + commit | máy bạn | ~30′ | 0 | code sạch trong git (stage lấy `git archive HEAD`) |
| 1. Sinh kho v2 | máy bạn (CPU) | ~1 h | 0 | `work/xuong/corpus_v2` |
| 2. Job A: học sinh thi | Colab G4 | ~4–5 h | ~50 | `runs/v2h_*` |
| 3. Gặt học sinh | máy bạn | ~10′ | 0 | `sft_rft_student.jsonl`, `rft_zero_ids.json` |
| 4. Job B: thầy 27B | Colab G4 | ~1,5–2 h | ~20 | `runs/v2t_trainsyn` → `sft_rft_teacher.jsonl` |
| 5. Job C: preflight + smoke | Colab G4 | ~2 h | ~20 | kiểm trôi + 200 câu holdout |
| 6. Job D (train full) ‖ Job E (mốc s14o) | 2 × Colab G4 song song | ~5–6 h | ~110 | `runs/v2rft_*`, `runs/v2base_*` |
| 7. Cổng (mở sealed_v2) | máy bạn | ~5′ | 0 | quyết định bật / không bật |

---

## Bước 0 — Kiểm trên Windows rồi commit (bắt buộc: Colab chạy code trong git HEAD)

Máy ảo của Claude không có `python-calamine`, nên phải chạy lại trên Windows.

```powershell
cd "D:\Claude\ai-foundation\Zalo - Ai - Challenge  - 2"
$env:PYTHONIOENCODING="utf-8"
cd solution; python -m pytest tests -q -p no:cacheprovider; cd ..
python -m pytest tests/xuong -q -p no:cacheprovider
```
Mong đợi: xanh hết (mới: `tests/test_loader_quirks.py` 11 test, 3 test mới trong `test_card.py`).

Khoá an toàn với calamine. So code cũ với code mới trên 44 shop thật, mỗi lượt ~15–20′:
```powershell
git stash
python tools/xuong/semhash.py win_base
git stash pop
python tools/xuong/semhash.py win_new
python tools/xuong/semhash.py --compare win_base win_new
```
Mong đợi **đúng 2 khác biệt** (đã soi trên máy ảo):
- `biz_124 sem [...]`: bảng dòng có thêm `base_unit`. Chạy lại 118 câu × 6 chương trình thì 2 câu đổi, cả 2 tốt hơn.
- `dev_013 raw [...]`: loại 21 dòng "Ghi chú", bảng chuẩn y nguyên.

Khác biệt nào ngoài 2 dòng đó thì **DỪNG**, gửi output cho Claude.

(Tuỳ chọn, ~15′) quét sổ oái oăm bằng calamine: `python -m tools.xuong.stress --occ-names "Tạp hoá|Sửa xe" --out work/xuong/stress_win`.
Mong đợi không có dòng `BUG`.

Commit:
```powershell
git add solution/datamate/loader.py solution/datamate/parse.py solution/datamate/roles.py solution/datamate/unrecorded.py `
        solution/tests/test_card.py solution/tests/test_loader_quirks.py `
        tools/xuong/quirks.py tools/xuong/stress.py tools/xuong/semhash.py tools/xuong/harvest.py tools/xuong/colab_teacher.sh `
        tools/xuong/corpus.py tools/xuong/splits.py tools/xuong/lexicon_vi.py tools/xuong/p5_gates.py tools/xuong/stage_colab.py `
        tools/xuong/colab_s14x.sh work/KE_HOACH_XUONG_V2.md work/KE_HOACH_XUONG_V2_COLAB.md research.md
git commit -m "Xưởng v2: sổ oái oăm + kiểm loader (6 sửa loader/roles, Ghi nợ là hình thức TT), kho v2 + gặt RFT on-policy"
```

## Bước 1 — Sinh kho v2 (CPU máy bạn, 10 tiến trình, ~1 h)

Kế hoạch chia tập đã khoá theo seed 2. Kho in ra `plan.json`; nếu khác, đừng chạy tiếp.
- **sealed_v2** = Hoa quà, Phòng khám thú y, Tiệm vàng + kiểu sổ `csv_orders_only` + 2 biến dạng chỉ có ở sealed.
- dev nghề lạ = Spa salon, Cho thuê. dev kiểu sổ = `lines_plus_catalog_plus_purchases`.
- Không nghề nào của train/public thật được làm sealed.

```powershell
0..9 | ForEach-Object { Start-Process python -NoNewWindow -ArgumentList "-m tools.xuong.corpus --v2 --seed 2 --shops-per-occupation 3 --per-projection 40 --out work/xuong/corpus_v2 --shard $_/10" -RedirectStandardOutput "work/xuong/corpus_v2_s$_.log" -RedirectStandardError "work/xuong/corpus_v2_s$_.err" }
```
Lần trước laptop hết RAM. Nếu RAM trống < 12 GB, chạy 5 tiến trình: `0..4` với `--shard $_/5`.
Chờ mọi tiến trình xong (mỗi log có dòng `shard i/N: ... records`), rồi gộp:
```powershell
python -m tools.xuong.corpus --v2 --seed 2 --shops-per-occupation 3 --per-projection 40 --out work/xuong/corpus_v2 --merge
```
Kiểm `work/xuong/corpus_v2/report.json`:
- `by_status`: KHỚP ≥ 99 % (v1 99,87 %).
- `leakage` rỗng.
- `splits.train_syn` khoảng 7–9k câu, `sealed_syn` khoảng 1,5–2k.

**LỆCH_LOADER mới** = loader đọc sai một sổ oái oăm, tức lỗi thật của solution. Gửi `python -m tools.xuong.mismatches work/xuong/corpus_v2` cho Claude
sửa bằng luật chung TRƯỚC bước 2. Mỗi lần sửa loader phải qua lại bước 0 và sinh lại kho.

## Bước 2 — Job A: học sinh s14o thi kho v2 (G4, ~4–5 h, ~50 unit)

```powershell
python tools/xuong/stage_colab.py ../_stage_v2 --corpus work/xuong/corpus_v2
cd ..
python kit/colab_run.py run _stage_v2 --name v2-harvest --gpu G4 --budget 330 --cmd "env MODE=baseline OUT_TAG=v2h EVAL='trainsyn devocc devcomp' bash {comp}/tools/xuong/colab_s14x.sh"
```
Cờ y như `predict.sh` (`--vilex2 --abstain-unread`, 6 mẫu, log đầy đủ). KHÔNG đưa `sealed` vào job này.
Xong thì fetch như mọi job: kéo `runs/v2h_trainsyn`, `runs/v2h_devocc`, `runs/v2h_devcomp` về `[DỰ ÁN]\runs\`.

## Bước 3 — Gặt chương trình đúng của học sinh (máy bạn, ~10′)

```powershell
cd "D:\Claude\ai-foundation\Zalo - Ai - Challenge  - 2"
python -m tools.xuong.harvest --split work/xuong/corpus_v2/splits/train_syn --run runs/v2h_trainsyn --out work/xuong/sft_rft_student.jsonl --zero-out work/xuong/rft_zero_ids.json
python -m tools.xuong.harvest --split work/xuong/corpus_v2/splits/dev_unseen_occupation --run runs/v2h_devocc --out work/xuong/sft_rft_dev_occ.jsonl --easy-share 1
python -m tools.xuong.harvest --split work/xuong/corpus_v2/splits/dev_unseen_composition --run runs/v2h_devcomp --out work/xuong/sft_rft_dev_comp.jsonl --easy-share 1
```
Mỗi lệnh in số ví dụ và phân bố "correct k/6". Gửi 3 dòng đó cho Claude.
- Nếu `zero` > 2000: báo Claude để lấy mẫu ngẫu nhiên 1500 câu cho thầy.
- Nếu `no exact prompt` > 0: dừng (prompt không dựng lại được nguyên văn).

## Bước 4 — Job B: thầy 27B trên câu học sinh 0/6 (G4, ~1,5–2 h, ~20 unit)

```powershell
python tools/xuong/stage_colab.py ../_stage_v2 --corpus work/xuong/corpus_v2
cd ..
python kit/colab_run.py run _stage_v2 --name v2-teacher --gpu G4 --budget 180 --cmd "bash {comp}/tools/xuong/colab_teacher.sh"
```
Fetch `runs/v2t_trainsyn`. Gặt, rồi ghép dữ liệu học:
```powershell
cd "D:\Claude\ai-foundation\Zalo - Ai - Challenge  - 2"
python -m tools.xuong.harvest --split work/xuong/corpus_v2/splits/train_syn --run runs/v2t_trainsyn --out work/xuong/sft_rft_teacher.jsonl --source teacher --easy-share 1
python -c "import sys; open(sys.argv[1],'w',encoding='utf-8',newline='\n').writelines(l for f in sys.argv[2:] for l in open(f,encoding='utf-8'))" work/xuong/sft_rft_v2.jsonl work/xuong/sft_rft_student.jsonl work/xuong/sft_rft_teacher.jsonl
python -c "import sys; open(sys.argv[1],'w',encoding='utf-8',newline='\n').writelines(l for f in sys.argv[2:] for l in open(f,encoding='utf-8'))" work/xuong/sft_old_v2.jsonl work/xuong/sft_old.jsonl work/xuong/sft_rft_train_self.jsonl
```
`sft_rft_train_self.jsonl` (1767 ví dụ) đã có sẵn: chương trình đúng của chính học sinh trên 20 shop train thật, gặt từ `runs/stu_train`.
(Đừng ghép bằng `Get-Content | Set-Content`: PowerShell 5 thêm BOM làm hỏng dòng JSON đầu.)

## Bước 5 — Job C: preflight + smoke (G4, ~2 h, ~20 unit)

```powershell
python tools/xuong/stage_colab.py ../_stage_v2 --corpus work/xuong/corpus_v2
cd ..
python kit/colab_run.py run _stage_v2 --name v2-smoke --gpu G4 --budget 150 --cmd "env MODE=smoke STEPS=50 OUT_TAG=v2rft_smoke OLD=work/xuong/sft_old_v2.jsonl NEW=work/xuong/sft_rft_v2.jsonl DEV='work/xuong/sft_dev_old.jsonl work/xuong/sft_rft_dev_occ.jsonl work/xuong/sft_rft_dev_comp.jsonl' SFT_ARGS='--lr 1e-5 --old-share 0.7' EVAL=hosmall bash {comp}/tools/xuong/colab_s14x.sh"
```

**Đạt smoke** = cả hai điều sau:
1. `runs/sft_v2rft_smoke/train.log` không có dòng dừng vì trôi: loss dev cũ ≤ 1,25 × bước 0. Lần s14x trôi ×1,4–2,1 ngay bước 25.
2. 200 câu holdout (`runs/v2rft_smoke_hosmall`) **≥ 0,995**. s14o được 1,000; s14x được 0,935 / 0,955.

**Không đạt** ⇒ DỪNG, gửi log cho Claude. Không tự đổi lr / tỉ lệ trộn.

## Bước 6 — Job D (train đủ) và Job E (mốc s14o cùng code), chạy song song trên 2 máy G4

```powershell
python kit/colab_run.py run _stage_v2 --name v2-full --gpu G4 --budget 420 --cmd "env MODE=full STEPS=150 OUT_TAG=v2rft OLD=work/xuong/sft_old_v2.jsonl NEW=work/xuong/sft_rft_v2.jsonl DEV='work/xuong/sft_dev_old.jsonl work/xuong/sft_rft_dev_occ.jsonl work/xuong/sft_rft_dev_comp.jsonl' SFT_ARGS='--lr 1e-5 --old-share 0.7' EVAL='ho hard tv sealed devocc devcomp' bash {comp}/tools/xuong/colab_s14x.sh"
python kit/colab_run.py run _stage_v2 --name v2-base --gpu G4 --budget 300 --cmd "env MODE=baseline OUT_TAG=v2base EVAL='ho hard tv sealed' bash {comp}/tools/xuong/colab_s14x.sh"
```
Fetch:
- `runs/sft_v2rft/` (adapter + `manifest.json` + `train.log`) và `runs/v2rft_*`.
- `runs/v2base_*`.
- Mốc `devocc` / `devcomp` của s14o đã có từ job A, chỉ cần đổi tên thư mục: `runs/v2h_devocc` → `runs/v2base_devocc`, `runs/v2h_devcomp` → `runs/v2base_devcomp`.

**Đừng mở log sealed** trước bước 7.

## Bước 7 — Cổng (mở sealed_v2 đúng một lần)

```powershell
python -m tools.xuong.p5_gates --a-tag v2base --b-tag v2rft --corpus work/xuong/corpus_v2 --sets "ho hard tv devocc devcomp sealed" --min-delta tv=-0.003 --out tools/xuong/reports/v2_gates.json
```

| tập | điều kiện bật |
|---|---|
| holdout 1182, bộ khó 426 (control mất 0) | Δ ≥ −0,003 |
| tv 1674 | Δ ≥ −0,003 |
| devocc, devcomp | Δ ≥ −0,003 |
| **sealed_v2** | **Δ ≥ +0,02 và > 2σ_shop** |
| mọi tập | precision unanswerable không giảm · thời gian ≤ 1,3× · ngành / kiểu sổ kém nhất ≥ −0,01 |

- **ĐẠT** ⇒ adapter `runs/sft_v2rft/adapter` thành học sinh mới (s14v2). Claude cập nhật `models/adapters`, manifest, Docker.
- **KHÔNG ĐẠT** ⇒ giữ s14o. Không chỉnh rồi đo lại trên cùng sealed_v2. Vòng 2, nếu làm, phải sinh phòng thi mới.

## Mốc thời gian

| Ngày | Việc |
|---|---|
| 06/11 | Bước 0–1, phóng job A buổi tối |
| 07/11 | Bước 3–4, phóng job C |
| 08/11 | Job D ‖ E |
| 09/11 | Bước 7 |
| 10–15/11 | Docker (hạn 16/11). Image từ v44 + các sửa loader dựng song song ngay khi có máy; nếu s14v2 đạt thì thay adapter |

Sau mỗi job, dán dòng tóm tắt cuối log (hoặc file report) vào chat để Claude ghi `research.md` và soát số trước bước tiếp.
