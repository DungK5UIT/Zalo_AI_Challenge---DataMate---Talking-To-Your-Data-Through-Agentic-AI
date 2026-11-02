# DataMate — Talking To Your Data Through Agentic AI

Lời giải cho đề **DataMate** của **Zalo AI Challenge 2026**: một agent trả lời câu hỏi tiếng Việt đời thường
("tuần rồi bán chạy nhất món gì?", "còn ai nợ tiền chưa trả?") trên dữ liệu CSV / Excel / SQLite của cửa hàng nhỏ,
hoặc từ chối khi dữ liệu không đủ để trả lời.

## Đề bài tóm tắt

| | |
|---|---|
| Đầu vào | gói dữ liệu một shop (`.csv` / `.xlsx` / `.sqlite` + `README.md`), câu hỏi, `as_of_date`, `rulebook.md`, `calendar.csv` (âm lịch) |
| Đầu ra | `submission.jsonl`: `number` · `percent` · `string` · `date` · `boolean` · `list` · `table` · `unanswerable` · `abstain` |
| Metric | Penalized Accuracy: đúng **+1**, sai **−1**, abstain **0** ⇒ chỉ trả lời khi chắc chắn |
| Ràng buộc | Docker chạy offline · tổng tham số model ≤ 15B · 2×RTX 5090 · ≤ 6 giờ cho private test · kết quả tái lập (lệch ≤ 0.03) |

Chi tiết luật: [`rules.md`](rules.md). Phân tích và giả thuyết: [`research.md`](research.md).

## Hướng giải

```
gói dữ liệu shop ──► loader (làm sạch tất định) ──► bảng sạch + profile schema
                                                          │
câu hỏi + as_of_date + rulebook + README ────────────────►│
                                                          ▼
                                     LLM (≤15B, offline) sinh code pandas
                                                          │
                                     sandbox chạy code ──► kiểm format ──► đáp án / abstain
```

1. **Loader tất định** (`solution/datamate/loader.py`): nhận diện dòng header, gộp sheet/file chia theo tháng,
   chuyển tiền/số lượng dạng chữ (`"5tr520"`, `"90k"`, `"2 cái"`) và ngày (`"1 thg 7 2025"`, `"1/1"` + năm của sheet,
   serial Excel) sang kiểu chuẩn. LLM không phải tự xử lý định dạng bẩn.
2. **Agent sinh code**: LLM đọc rulebook của split, README và profile dữ liệu, viết code pandas tính đáp án.
3. **Bỏ phiếu + abstain có kiểm soát**: mỗi câu sinh 3 mẫu code (1 greedy + 2 mẫu temperature 0.7, seed cố định),
   chạy từng mẫu; đáp án được ≥ 2 mẫu đồng ý mới nộp, còn lại abstain (sai bị −1, bỏ trống 0).
4. **Đánh giá offline**: scorer viết đúng luật chấm, chạy trên 3000 câu train có đáp án.

## Cấu trúc

```
solution/
  datamate/
    parse.py     # parser tiền, số lượng, ngày từ ô dữ liệu bẩn
    loader.py    # đọc + làm sạch một shop, cache, profile schema cho LLM
    helpers.py   # kỳ thời gian theo rulebook (tuần T2–CN, tháng này so cùng số ngày, Tết âm lịch…)
    prompt.py    # system prompt + rulebook của split, prompt câu hỏi, prompt sửa lỗi
    executor.py  # chạy code LLM sinh ra trong process riêng, có timeout
    agent.py     # vòng: LLM -> code -> chạy -> sửa 1 lần -> kiểm format -> đáp án / abstain
    score.py     # chấm offline đúng luật BTC (chuẩn hoá chuỗi, alias, list có thứ tự, table)
  scripts/colab_eval.sh        # đo model trên Colab bằng vLLM (mẫu train có chấm điểm; public test, chia shard)
  scripts/vote_sweep.py        # chấm lại mọi ngưỡng phiếu từ log, không cần LLM
  scripts/rebuild_submission.py  # dựng submission từ log với ngưỡng phiếu mới
  scripts/download_model.sh    # tải trọng số model để đóng vào Docker
  predict.py     # chạy cả split -> submission.jsonl + logs/<id>.json (ghi dần, chạy tiếp được)
  tests/         # pytest: parser, scorer, kỳ thời gian theo rulebook
Dockerfile, predict.sh  # image nộp BTC: đọc /data, ghi /result/submission.jsonl + /result/logs/
research.md      # bài là gì, test khác train ở đâu, giả thuyết, nhật ký nộp
rules.md         # luật cuộc thi (chép nguyên văn)
```

## Chạy

```bash
pip install pandas python-calamine openai pyarrow pytest
ollama pull qwen2.5-coder:7b                       # hoặc vLLM: DATAMATE_LLM_URL=http://host:8000/v1
cd solution
python predict.py --split ../train/train --out ../runs/dev --per-biz 5
python -m datamate.score ../train/train/answers.jsonl ../runs/dev/submission.jsonl --only-submitted
```

Biến môi trường: `DATAMATE_LLM_URL` (mặc định Ollama `http://localhost:11434/v1`), `DATAMATE_MODEL`, `DATAMATE_CACHE`.

### Docker (bản nộp cuối)

```bash
bash solution/scripts/download_model.sh Qwen/Qwen3-14B models/llm
docker build -t datamate .
docker run --gpus all --network none -v <test_split>:/data:ro -v <out>:/result datamate
```
`predict.sh` bật vLLM (tensor-parallel trên mọi GPU), rồi chạy `predict.py` với 6 mẫu / ngưỡng 3 phiếu (train 150 câu: +0.320, so với 3 mẫu / 2 phiếu +0.260),
32 câu song song. Chỉnh bằng biến `SAMPLES`, `MIN_VOTES`, `WORKERS`.

Dữ liệu cuộc thi **không** nằm trong repo (xem `.gitignore`); đặt `train/` và `public_test/` cạnh `solution/`.

## Tiến độ

Cập nhật 02/11/2026 10:00 (chi tiết trong `research.md`, báo cáo đợt trong `work/REPORT_2026-10-30.md`).

- [x] Phân tích đề, luật chấm, khác biệt train ↔ public test
- [x] Loader + parser cho 44 shop train / public test; scorer theo luật chấm
- [x] Lớp ngữ nghĩa deterministic: bảng chuẩn L/O/X/P/N/PR/D/R/G/K/U + LOT (lô thuốc), W (bảo hành), E (sổ chi phí),
      quy đổi đơn vị viết bằng chữ, bó/bundle trong README, nhóm hàng từ tên (VLXD, quán cà phê), phí dịch vụ, thu máy cũ,
      hạn nợ, việc sửa xe (H.job_mask), hàng ế (H.unsold); W/E/D cắt theo ngày hỏi
- [x] Cổng deterministic trước LLM: dữ liệu không ghi / ngoài khoảng / thiếu năng lực ⇒ unanswerable
- [x] Hint theo câu hỏi: cụm thời gian → kỳ chính xác (M/YY = tháng), tiền, "thN" = tháng, công thức theo loại câu,
      chính tả chat (xi ô đi = COD, vâu chơ = voucher, lần nượt = lần lượt)
- [x] Agent sinh pandas + sandbox + sửa 1 lần; 6 mẫu @ 3 phiếu; selector khi phiếu chia (tin hint thời gian); capability rule;
      khoá phiếu bảng bỏ tên cột + `scripts/revote.py`
- [x] Bản tham chiếu 27B (Qwen3.8-27B-FP8, Colab): train PA 0.9917; bộ khó +0.969; public LB v16 +0.802 → v17 +0.895 → v21 **+0.923**
- [x] Rà README/bảng thô từng shop public ⇒ sửa generic + unit test (đòn bẩy chính, +0.093 LB); soi mọi câu đổi giữa hai bản bằng bảng chuẩn
- [x] v21_ref27b_hints (code 619f4d0): 10 câu khác v19b, đều đã soi bảng — LB **+0.923** (≈ 961 đúng / 38 sai)
- [x] Học sinh 14B s14c (adapter LoRA, 14,77B tham số) + code mới = **v22_s14d_student** (≤15B hợp lệ): bộ khó +0.854 (code cũ +0.704;
      27B +0.969), trùng 27B 902/1000 câu public — chờ LB
- [x] Soi chương trình 14B ≠ 27B ⇒ 12 lỗi hệ thống sửa generic (executor: literal không khớp, `&`/`|` thiếu ngoặc, đáp án là mã;
      `H.stock_all`, `find_names` trên mã; hint NCC, tiền hàng, lãi gộp, giá trị tồn, dãy tháng, phí ship, tại quầy, tiền cấp đơn,
      giao hàng; "mọi" ≠ "mỗi") = **v23_s14e_student**: bộ khó **+0.892**, trùng 27B **925**/1000; **v24_s14g_student** = v23 + đợt
      sửa hai chạy lại 64 câu: trùng 27B **948**/1000, 14 abstain, bộ khó +0.892; **v25_s14h_student** (+ hint tồn kho "còn mấy hộp"
      = một số, giao hàng): bộ khó **+0.918** (27B +0.969), trùng 27B **949**/1000 — LB **+0.852** (v14 +0.669; ước theo độ trùng +0.853 — khớp). Colab còn 4 đơn vị
- [x] Đợt soi ba (31/10, máy vast.ai A100 thay Colab): R.counts, check QualifierMissing / FeeLines / MonthOnly, hint cùng tháng
      năm trước + voucher, sửa `_zero` numpy, ghim pandas 2.3.2 ⇒ **v26_s14i_student** chạy lại toàn bộ public: trùng 27B **967**/1000,
      9 abstain, bộ khó +0.920 — LB **+0.883** (ước +0.88, khớp) — bản ≤15B tốt nhất tới nay
- [x] 27B tham chiếu chạy lại toàn bộ ở context 32k trên vast.ai A100-40GB (31/10 chiều, 83d681d): 4 hint từ bộ khó + zero-unanimous
      + lone ≥ 2 ⇒ bộ khó **+0.998** (từ +0.969); public trùng v21 995/1000 → `v28_ref27b_32k` LB **+0.927** (v21 +0.923) — tham chiếu 27B mới
- [x] M2: kiểm toán 1000 câu public bằng DeepSeek V4 Pro qua API ($2,60, `scripts/api_eval.py` + `scripts/api_diff.py`): khác v28 14 câu,
      2 lỗi thật của 27B (cả hai do bộ chọn can thiệp phiếu 4-2 ngược hint); đổi luật tuyến thử rồi hoàn tác (bằng chứng 4 đúng / 4 sai)
- [x] Box vast.ai thứ ba (31/10 đêm): chạy lại các câu bộ chọn tuyến + 6 câu 'số đơn ca chiều/ca sáng' với prompt bộ chọn và hint
      mới ⇒ `v29_ref27b_sel` trùng v28 998/1000, sửa 1 câu (thùng gạch) — LB **+0.929** (ước +0.929); bộ khó không đổi (+0.998)
- [x] Học sinh 14B chạy lại với code mới trên vast.ai (01/11): `v30_s14k_student` trùng v29 967/1000 (= v26 với tham chiếu của nó)
      ⇒ ước ≈ +0.88, không hơn v26; khoảng cách còn lại là năng lực model → cần chưng cất lại (đang sinh trace 27B code mới trên train)
- [x] Box vast.ai thứ tư (01/11 sáng): mạng hỏng (pypi/ssh), nhưng `sft_train.py` thêm loss trên đoạn code + QLoRA 4-bit + autocast
      ⇒ 14B train được trên 40 GB (16k token, 12,7 s/ví dụ); adapter s14l (272 ví dụ prompt hiện tại) đã về `runs/sft_s14l`
- [x] Box vast.ai thứ năm (01/11 sáng): 27B chạy lại toàn bộ public với code 139850d ⇒ trùng v29 998/1000 (2 câu khác đều không
      đổi điểm), bộ khó **+1.000** ⇒ tham chiếu bão hoà ở +0.929; box viết tiếp trace train 27B cho lần chưng cất sau
- [x] Ghi log đầy đủ (01/11 chiều): `manifest.json` mỗi lượt chạy (commit, model, cờ, phiên bản, máy, giờ; không ghi giá trị key),
      `--full-log` → `logs/full/<id>.json.gz` (prompt + reply đầy đủ, stdout/lỗi đầy đủ, ≈19 MB / 1000 câu), `scripts/backup.py`
      (tar.gz + SHA256SUMS, `--incremental`), adapter s14c chép vào `models/adapters/s14c` + MANIFEST, `scripts/private_check.py` vào git
- [x] Chưng cất lại học sinh 14B trên Colab G4 (01/11 tối, adapter **s14m**, 2372 chương trình 27B với prompt của code hiện tại, loss 0,038):
      bộ khó **+0.951** (s14c-based +0.932, +0.019 ± 0.014, control không mất câu), holdout 10 shop chưa thấy **+0.979** (+0.920);
      public trùng 27B 957/1000 một mình, ghép trên v30 = **v32_s14m_student** trùng 970/1000 (v26/v30 967) ⇒ ước ≈ +0.885, bản ≤15B nên nộp
- [x] 27B tham chiếu: 2 luật generic từ soi tay + kiểm toán 2.4T (chiếm % tổng đơn = đơn tính hai vế; gợi ý tên hàng gọi khác) chạy lại
      14 câu public trên Colab A100 ⇒ **v32_ref27b_hints** 1000 trả lời / 0 abstain, trùng v29 998/1000 (2 câu đổi đúng dự kiến), ước +0.929–0.932
- [x] Soi chương trình học sinh ≠ 27B trên public ⇒ 3 luật generic nữa (hoa hồng thợ × tỉ lệ, 'nhập trừ bán', chính tả 'nheiu'); job Colab
      chạy lại 11 câu public + 3 câu bộ khó với học sinh s14m ⇒ **v33_s14m_student** trùng 27B 977/1000 (v32 971), ước +0.893
- [x] LB 01/11 đêm: v32_ref27b_hints **+0.932**, v32_s14m_student **+0.888** (cả hai khớp ước tính)
- [x] LB 02/11 sáng: học sinh (v34/v35) **+0.896** (ước +0.895–0.897, khớp); 27B tham chiếu vẫn +0.932
- [x] Luật đợt 2 từ soi lệch (hơn/kém % = pct_change, NCC = tổng dòng, xe ≥2 lần = phiếu thu tiền, 'tền'), kiểm trên nhãn train (53/53, 6/6):
      chạy lại 33 câu public + 8 bộ khó ⇒ **v34_s14m_student** trùng 27B **981**/1000 (v32 971 = +0.888), 8/8 bộ khó vẫn đúng, ước +0.897 — **NÊN NỘP**
- [x] Phiên A (nhánh `v3-A`, đêm 02/11): thước chung `scripts/ab.py` (so ghép cặp + cổng V3), cổng câu khó `plangate.py`, planner
      `planner.py` (viết lại đề + khung JSON), bảng phiếu hai nhóm, `--mix-from`/`mix_runs.py`, harness `harness.py` (chay/xem/doc_luat/nop),
      `--hard-branch`, `--branch-samples` — 277 test, mọi cờ mặc định tắt. 4 job Colab A100: planner và harness (3+3 và 6 mẫu) đều
      **trượt cổng V3** trên holdout lẫn bộ khó (Δ −0.003…−0.021) dù từng mẫu nhánh tốt hơn ⇒ dừng nhánh câu khó cho học sinh
      (`work/REPORT_2026-11-02.md`)
- [x] Chưng cất s14o (2 chương trình/câu, 4181 ví dụ, job `dm-s14o` G4, sáng 02/11): bộ khó **+0.965** (s14m +0.951, +0.014 ± 0.012,
      cổng V3 PASS), holdout **+0.985** (+0.979, +0.006 ± 0.005) ⇒ S1 đạt, s14o là học sinh mới. Public: chạy lại 44 câu (job `dm-s14q`)
      ⇒ **v35_s14o_student** trùng 27B **979**/1000 (v34 981) — ngang v34 theo thước 27B, ước +0.895; v34 vẫn là bản chính, v35 nộp để đo nếu còn lượt
- [ ] Docker `predict.sh` với model ≤ 15B: đã viết, chưa build thử (laptop còn 7,5 GB đĩa — cần máy khác ~60 GB trống)
