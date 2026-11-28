# research.md — Zalo AI 2026 · DataMate

## §1. Bài thật sự là gì
- KHÔNG phải tabular Kaggle: là **agent hỏi-đáp tiếng Việt trên file CSV/Excel/SQLite** của shop nhỏ.
  `kit/solve.py`, bakeoff, folds… **không áp dụng**.
- Metric PA: đúng +1, sai −1, abstain 0 ⇒ **chỉ trả lời khi chắc**; câu không chắc phải abstain.
  Trả lời sai một câu unanswerable cũng −1.
- Ràng buộc: chạy offline trong Docker, tổng ≤ 15B tham số, 2×RTX 5090, ≤ 6 giờ cho cả private test,
  không hard-code theo id câu/shop, phải tái lập (|PA lệch| ≤ 0.03 ⇒ cần deterministic: temperature 0, seed cố định).
- Mốc: Docker nộp trước **16/11/2026**; private test 20–23/11.

## §2. Test khác train ở đâu
- Train: 30 shop (biz_101–130), 3000 câu có đáp án. Public test: 14 shop (dev_001–014), 1000 câu.
- Public test có **ngành mới** (sửa xe, điện thoại, mẹ và bé) và **rulebook khác** (thêm ~20 luật:
  khách trung thành, giờ cao điểm, trả góp, bảo hành…). Private còn thêm ngành chưa thấy.
  ⇒ Không thể làm bộ luật cứng theo train; agent phải **đọc rulebook của split** lúc chạy.
- Định dạng file mỗi shop một kiểu (CSV phẳng, Excel nhiều sheet theo tháng, sổ ghi tay, SQLite, nhiều file nối mã).

## §3. Data sinh ra thế nào
- Câu hỏi sinh từ **template theo intent** (doanh thu kỳ, % thay đổi, top-k bán chạy, tỉ lệ huỷ, công nợ, giá nhập
  bình quân, lãi gộp/ròng, hiệu ứng tăng giá…) rồi viết lại kiểu chat (không dấu, viết tắt "dthu", "bn", gõ sai telex).
- Đáp án tính tự động theo rulebook ⇒ câu chuẩn là **chính xác tuyệt đối**, cạm bẫy nằm ở luật
  (bỏ cả đơn có trả một phần, tháng này so cùng số ngày, tuần T2–CN, dòng trùng trong cùng đơn tính 1 lần…).
- Loại đáp án train: number 1884, percent 578, list 193, date 145, string 88, unanswerable 70, boolean 23, table 19.

## §4. Giả thuyết / hướng
- H1 (kiến trúc chính): **LLM sinh code pandas** + thư viện helper đã cài sẵn luật chung
  (resolve kỳ thời gian, lọc đơn hợp lệ, quy đổi đơn vị, chuẩn hoá tên). LLM chỉ chọn helper & ghép.
- H2: Bước **hiểu dữ liệu một lần mỗi shop** (đọc README + header + mẫu dòng → map sang bảng chuẩn:
  lines / orders / products / units / purchases / payments / expenses) rồi cache; câu hỏi chạy trên bảng chuẩn.
- H3: **Abstain có kiểm soát**: chạy k mẫu (khác prompt/seed cố định) → các đáp án không đồng thuận ⇒ abstain.
  Ước lượng trên train: chọn ngưỡng tối đa hoá PA, không phải accuracy.
- H4: Đánh giá offline bằng scorer viết đúng luật chấm (normalize string, alias, list/table) trên 3000 câu train,
  chia **theo shop** (test là shop mới).
- Model ứng viên (≤ 15B, public trước 1/10/2026): họ Qwen coder/instruct ~14B (chốt sau khi đo).

## §7. Nhật ký nộp
| bản | CV (train, chia theo shop) | public LB | ghi chú |
|---|---|---|---|
| v0_smoke | PA −0.400 (30 câu, 1 câu/shop; đúng 0, abstain 18, sai 12) | — | qwen2.5-coder:7b Q4 (Ollama, RTX 4060), sinh code 1 lần + sửa 1 lần. Lỗi chính: dùng sai helper kỳ, không loại đơn huỷ/trả, trả 0 |
| e4_coder14b_awq | 150 câu train (5/shop, seed 7), 3 mẫu: min_votes=1 PA −0.193 · =2 0.000 · **=3 +0.080** (27 đúng/15 sai/108 bỏ) | — | Qwen2.5-Coder-14B-AWQ, L4. Yếu: percent 1/16, list 0/7 |

| e4_qwen3_14b_awq | 150 câu train (cùng mẫu), 3 mẫu: min_votes=1 PA −0.093 · **=2 +0.093** (45/31/74) · =3 +0.093 (26/12/112) | — | Qwen3-14B-AWQ, no-think, L4. Sai ít hơn Coder ở mọi ngưỡng ⇒ chọn Qwen3-14B |
| e5 (69bfc92) | 150 câu train cùng mẫu, 3 mẫu, Qwen3-14B-AWQ: @1 +0.120 · **@2 +0.227** (61/27/62) · @3 +0.167. Ghép cặp vs e4: @2 Δ **+0.133 ± 0.059** (SE), @1 +0.213 ± 0.072 ⇒ thật (> 2·SE) | — | loader bỏ dòng "Tổng ngày" ở mọi cột, tên bảng theo README + tra tên mềm, KeyError in cột thật, bảng cụm từ → hàm kỳ, luật khách lẻ / tỉ lệ huỷ / kiểu đáp án |
| e5 + cổng unanswerable | mô phỏng trên log e5: @2 **+0.253** (e4 tương tự 0.093 → 0.107) | — | b0c4447: model nói unanswerable 0/15 lần đúng ⇒ không cho bỏ phiếu |
| e7 (b2ac281) | 150 câu, 3 mẫu: @1 +0.160 · **@2 +0.260** (72/33/45) · @3 +0.173. Ghép cặp vs e5 (có cổng): @2 Δ +0.007 ± 0.060 ⇒ **nhiễu** (31 thắng/29 thua) | — | ví dụ 2 bảng, viết tắt chat, 3 dòng mẫu trong profile, helper chịu dùng sai. Trả lời nhiều hơn (45 bỏ vs 62) nhưng sai cũng nhiều hơn |
| gộp mẫu (mô phỏng) | e5+e7 = 6 mẫu: @3 **+0.307** (102 câu trả lời) · e4+e5+e7 = 9 mẫu: @4 **+0.320** | — | thêm mẫu giúp; ngưỡng tốt ≈ 40–50% số mẫu (chọn trên chính 150 câu ⇒ hơi lạc quan). Thời gian: 6 mẫu vẫn vừa 6 giờ trên 2×5090 |
| cổng khách lẻ + list toàn 0 (55439c1) | mô phỏng: e5 @2 +0.253→+0.260 · e7 @2 +0.260→+0.267 · gộp 6 mẫu @3 +0.307→**+0.320** (số câu đúng giữ nguyên, bớt 1–2 câu sai) | — | train không có đáp án nào là "khách lẻ" hay list chứa 0 ⇒ chặn an toàn |
| e8 THINK=1 (b2ac281, A100 bf16) | 150 câu, 3 mẫu: @1 +0.260 · **@2 +0.313** (82/35/33) · @3 +0.227. Ghép cặp vs e7 (cổng hiện tại): @2 Δ **+0.047 ± 0.074** ⇒ nhiễu (33 thắng/27 thua) | — | **Bỏ**: 499 s/câu vs 53 s (×9.4) ⇒ 1000 câu × 3 mẫu ≈ 10 h/A100, vượt 6 h. Gộp e5+e7+e8 (9 mẫu) @3 +0.380 nhưng không mua được bằng thời gian |
| H5 lọc trạng thái (768a246) | xem e9 | — | 26 câu sai của gộp e5+e7: nhiều tổng tiền/số lượng **cao hơn** đáp án 1–6%. biz_107: bỏ đơn "Không giao được" ⇒ đúng 1 040 000; biz_101 "số đơn hqua": lọc huỷ/đổi trả ⇒ đúng 44. Regex trong prompt cũ sót "Không giao được", "cancel", "Hoàn trả" ⇒ thêm `H.order_status` / `H.is_sale` |
| e9 (768a246, A100 bf16, 6 mẫu) | 150 câu: @3 +0.247 · **@4 +0.300** (66/21/63). Ghép cặp vs gộp e5+e7 (cũng 6 mẫu): @3 Δ −0.073 ± 0.055 · @4 +0.007 ± 0.050 ⇒ **nhiễu** | — | helper sửa đúng các ca đã soi tay (384 850 400, 142, −3.56, 63 đều khớp) nhưng mẫu ngẫu nhiên đổi câu khác. Gộp e5+e7+e9 (12 mẫu) @6 **+0.367** (75/20). Lần thứ 3 liền trong nhiễu (e7, e8, e9) ⇒ đổi trục: chữa shop bỏ nhiều câu |
| H6 bố cục bảng (67ed465) | e10 (A100, 6 mẫu): @4 +0.293. Ghép cặp vs e9: @2..@5 Δ −0.013..+0.027 ± 0.04–0.06 ⇒ **nhiễu trên train** (train ít shop bố cục B) | — | dev_010 bỏ 69%: ~100 KeyError 'Số CT'/'Xử lý'/'Date' vì model ffill cột đơn lên bảng dòng; status tiếng Anh ("cancelled") ⇒ đếm huỷ = 0 bị cổng chặn (H5 đã chữa). Prompt: chọn bố cục (A) một bảng / (B) đơn + dòng trước |
| **H7 executor bền hơn** (29c5836, 7a75dac, 2c402b6) + `reexecute.py` | chạy lại lần lỗi của e9 bằng executor mới (không LLM): @4 +0.300→**+0.327**, @5 +0.293→**+0.333**, Δ +0.027..+0.040 ± 0.013..0.016 (**> 2·SE**), 6 câu tốt hơn / **0** tệ hơn | — | 3 lỗi hệ thống không cần LLM: `str.contains` trên ô trống (na=False), so cột ngày với kỳ H (`<= H.today`, `== yesterday`, in_period(kỳ, kỳ)), `pd.read_excel("<file của shop>")` ⇒ bảng trong T. Log public p3: 147/157 + 19/29 lần lỗi giờ ra đáp án. Hồi quy: 120/120 lần chạy thành công giữ nguyên đáp án. **Cải tiến đầu tiên vượt nhiễu sau 3 lần nhiễu** |
| **v1_qwen3_3s_2v** (submissions/) | cùng cấu hình e5 + cổng unanswerable: train @2 +0.253 (150 câu, SE ≈ 0.06) | chưa nộp | public 1000 câu = p2 (code 69bfc92, Qwen3-14B-AWQ, L4, 2 shard, 3 mẫu) dựng lại @2 phiếu: 541 trả lời / 459 abstain |
| **v2_pool6_3v** (submissions/) | cấu hình tương đương trên train: gộp 6 mẫu @3 **+0.320** (vs v1 tương đương +0.253–0.267) | chưa nộp | public = p2 (69bfc92) + p3 (5a2d116, tables.py + loader + chuẩn hoá tháng) gộp 6 mẫu @3, cổng hiện tại: **564 trả lời** / 436 abstain (v1: 541). Shop yếu vẫn yếu: dev_010 18/59, dev_014 15/63, dev_006 37/111 |
| **v3_pool6_3v_rx** (submissions/) — **NÊN NỘP** | train tương đương: gộp 6 mẫu @3 +0.320 + chạy lại bằng executor mới (+0.027..+0.040 trên e9, 0 câu tệ hơn) | chưa nộp | = v2 + `reexecute.py` trên log p2/p3 (p2 shard 1 chỉ 252/509 log được chạy lại — máy hết RAM giữa chừng). **597 trả lời** / 403 abstain: giữ nguyên 563 câu của v2, thêm 33 câu, đổi 1 |
| **v4_sem_3v** (submissions/) — **ĐÃ NỘP** | lớp ngữ nghĩa + gợi ý; mẫu MỚI seed 11 (cfab386): @3 **+0.687** (114/11/25); seed 7 (e14): @3 +0.580 | **+0.359** (≈ 567 đúng / 208 sai, precision 73% vs train 91%) | public p15 (b5e967a, A100 + RTX PRO 6000 bf16, 2 shard, 6 mẫu) @3: **775 trả lời** / 225 abstain. Trên 142 câu v3_6v cũng trả lời: trùng 104, khác 38 (v3_6v sai ≈ 39) |
| v4_sem_6v (submissions/) — dự phòng | mẫu mới seed 11 @6 +0.567 (87/2/61) | chờ user | cùng run, 6/6 phiếu: 481 trả lời. Nộp nếu v4_sem_3v ra LB thấp hơn kỳ vọng (gap train→public lớn như lần trước) |
| **v5_audit_3v** (submissions/) — **ĐÃ NỘP** | train seed 23 mới (abde582) @3 **+0.700** (117/12/21) | **+0.419** (≈ 612 đúng / 193 sai, precision 76%) | public p16 (abde582, RTX PRO 6000 bf16) @3: **805 trả lời** / 195. So v4: đổi đáp án nhiều nhất ở dev_014 (16), dev_012 (14) — đúng các shop vừa dựng bảng; trả lời thêm dev_011 +8, dev_014 +9, dev_012 +6, dev_006 +6 |
| **v6_fixes_3v** (submissions/) — đề xuất nộp | train seed 31 mới, chạy lại mẫu nợ @3 **+0.727** (117/8/25), @1 +0.793 | — | p18 (ea70278) 804 câu + p19 (dev_008, nợ trong ghi chú) + p20 (97 câu: sổ nợ/sổ góp dev_014, lãi gộp, lô); mẫu gọi debt/installments_at chạy lại với helper cuối (3219284); 13 unanswerable "không ghi". @3 **833 trả lời** / 167. So v5: 84 đổi đáp án, 69 thêm, 41 bỏ |
| **ref_q38_27b** (submissions/) — **ĐÃ NỘP, tham chiếu >15B** | — (chưa chạy train) | **+0.781** (≈ 880 đúng / 99 sai, precision 90%) | Pipeline v11, model Qwen3.8-27B FP8: 979 trả lời / 21 abstain. Không dùng làm bản cuối (Rule 2: ≤15B) |
| **v17_ref27b_audit** (submissions/) — **ĐÃ NỘP, tham chiếu >15B** | hard set 426: **+0.951** (h7 +0.939) | **+0.895** (+0.093 vs v16; ước +0.82–0.85) | Chạy lại toàn bộ public (2 shard + chạy lại dev_003 sau sửa hint lãi gộp, 27B, 6@3 + select split + lone + `--caps`, code 75dd20d): 989 trả lời / 11 abstain; trùng v16 926/1000, khác 71 (29 số→số, 16 %→%, 5 list, 4 abstain→số, 4 số→abstain…). Gồm 11 lỗ hổng đọc dữ liệu vá sau khi rà README 14 shop public: L.fee, hệ số chữ/dây chuyền, bó, nhóm hàng từ tên, khách mang trả, thu máy cũ, LOT, W, E, hạn nợ, giảm giá đơn |
| v18_ref27b_jobs (submissions/) — tham chiếu >15B, **chưa nộp** (chờ v19) | h10 đang chạy | — | Code 021d6b0 (việc sửa xe, W/IMEI, thN = tháng). 26 câu khác v17: 10 abstain→trả lời (đã soi bảng: đúng), 2 lùi đã tìm ra lỗi hệ thống (xem mục 30/10 19:00) |
| **v19_ref27b_fix** (submissions/) — tham chiếu >15B | hard set 426: **+0.967** (h10; h9 +0.951, +0.016 ± 0.012, control 0 đúng→sai) | chưa nộp | Code 3eff080. 22 câu khác v18: 8 sửa đúng dự kiến (dev_001 true, dev_002 35.1, dev_003 top3, dev_004 ngày 31/05 + hàng ế 6, dev_014 bảo hành 5, dev_008 unanswerable); 4 câu thành abstain (bảng nợ, phiếu chia theo tên cột); dev_004 hạn nợ 152→1015 nhiễu |
| **v19b_ref27b_revote** (submissions/) — **NÊN NỘP** (thay v19), tham chiếu >15B | = v19 | chưa nộp | v19 + 3 câu abstain bảng nợ/hoa hồng bỏ phiếu lại với khoá bảng bỏ tên cột (1d2d2e1, scripts/revote.py): 998 trả lời / 2 abstain |
| **v20_ref27b_unsold** (submissions/) — tham chiếu >15B | hard set 426: **+0.969** (h11; so h10 +0.002 ± 0.011, 4/4, control 0 đúng→sai) | chưa nộp | Code 0f1ced1 + revote. 13 câu khác v19b: 8 đúng theo bảng (2 lãi gộp dev_006, gạch đã chở 39, hạn nợ 152, lượt xe thứ 3 = 14, 2 list đồng thuận 6/6), 2 theo luật hàng ế (5, 4), 3 lùi do phiếu chia (ví/tiền mặt 'lần nượt' → hiệu; hạn nợ 2444; voucher 4 cách) → hint, chạy lại ở v21 |
| **v21_ref27b_hints** (submissions/) — **ĐÃ NỘP**, tham chiếu >15B | = v20 (+0.969) | **+0.923** (≈ 961 đúng / 38 sai, precision 96%; +0.028 vs v17) | v20 + 5 hint generic (hạn nợ as-of, voucher, 'xi ô đi' = COD, 'lần nượt', M/YY = tháng; selector tin hint thời gian), chạy lại 4 shop (dev_003/004/013 282 câu, dev_006 111, dev_013 57: mỗi lần chỉ đổi đúng câu nhắm tới). 10 câu khác v19b, đều soi bảng; 999 trả lời / 1 abstain |
| **v22_s14d_student** (submissions/) — **hợp lệ ≤15B** (Qwen3-14B + LoRA s14c = 14,77B) | hard set 426: **+0.854** (cùng adapter, code cũ +0.704: +0.150 ± 0.024; 27B h11 +0.969: −0.115 ± 0.022; control +0.975) | chưa nộp | Code 0f1ced1 (stage dựng trước 5 hint của v21), job dm-s14d (52′ G4). 965 trả lời / 35 abstain; trùng v21 902/1000, khác 63 (46 number), abstain 35; ước LB ≈ +0.77 (v14 học sinh cũ +0.669) |
| **v23_s14e_student** (submissions/) — **hợp lệ ≤15B**, cùng adapter s14c | hard set 426: **+0.892** (v22 +0.854: +0.038 ± 0.017, 17 hơn / 9 kém, control không mất câu nào; 27B h11 +0.969: −0.077 ± 0.020) | chưa nộp | Code 58fe339, job dm-s14e (54′ G4). 978 trả lời / 22 abstain (revote 3); trùng v21 **925**/1000, khác 53; ước LB ≈ +0.80. So với v22: 74 câu đổi, 38 về đáp án 27B, 16 rời đi (đa số là chia phiếu bộ chọn 14B quyết khác + 1 hint sai của tôi: phí ship bị đổi dấu, sửa ở ce58cfe) |
| **v24_s14g_student** (submissions/) — **hợp lệ ≤15B**, cùng adapter | hard set 426: **+0.892** (= v23, +0.000 ± 0.010, control +0.985; 27B −0.077 ± 0.021) | chưa nộp | v23 + đợt sửa hai (code 4dde4f9) chạy lại 64 câu public + 22 câu bộ khó (job dm-s14g, 17′ G4). 986 trả lời / 14 abstain; trùng v21 **948**/1000, khác 38; 30 câu đổi so v23: 25 về đáp án 27B, 2 rời (chia phiếu); ước LB ≈ +0.82 |
| **v25_s14h_student** (submissions/) — **hợp lệ ≤15B, bản cuối** | hard set 426: **+0.918** (v24 +0.892: +0.026 ± 0.011, 6 hơn / 0 kém, control 1.000; 27B −0.052 ± 0.018) | **+0.852** (≈ 919 đúng / 67 sai, precision 93%; v14 +0.669; ước +0.853 — khớp) | v24 + hint tồn kho một số / giao hàng (code 65c1b14) chạy lại 11 câu public + 49 câu bộ khó (job dm-s14h, 29′ G4). 986 trả lời / 14 abstain; trùng v21 **949**/1000 (1 câu đổi so v24, về đáp án 27B); ước LB ≈ +0.82 |
| **v26_s14i_student** (submissions/) — **hợp lệ ≤15B, bản cuối** | hard set 426 (chạy lại toàn bộ): **+0.920** (v25 +0.918: +0.002 ± 0.012, 5 hơn / 5 kém, control 1.000; 27B −0.049 ± 0.018) | **+0.883** (ước +0.88) | v25 + đợt soi ba (R.counts, QualifierMissing / FeeLines / MonthOnly, hint cùng tháng năm trước + voucher, pct(ratio), _zero numpy) chạy lại **toàn bộ** public trên vast.ai A100 (code 06b7571, 36′ public + 19′ bộ khó). 991 trả lời / 9 abstain; trùng v21 **967**/1000 (21 về 27B, 2 rời); ước LB ≈ **+0.88** |
| **v28_ref27b_32k** (submissions/, tham chiếu >15B) | hard set 426: **+0.998** (h11 +0.969: +0.029 ± 0.012; control 1.000) | chưa nộp | 27B-FP8 ở context 32k trên A100-40GB (vast.ai), code 83d681d: 4 hint từ bộ khó (hạn dùng xếp theo hạn, tinh moi loai, telex, mấy phần), zero-unanimous, lone ≥ 2, prompt bộ chọn; chạy lại **toàn bộ** public (2 h 15′) + 13 câu nhắm. 999 trả lời / 1 abstain; trùng v21 **995**/1000: 2 list hạn dùng đổi thứ tự (luật §9), 1 'khách phải trả' = order_total, 1 câu bộ chọn chia 8 (nghi sai). LB **+0.927** (ước v21 ± 0.003 — khớp) |
| **v29_ref27b_sel** (submissions/) — **ĐÃ NỘP**, tham chiếu >15B | hard set 426: **+0.998** (= v28) | **+0.929** (ước +0.929 — khớp; v28 +0.927) | v28 + chạy lại 11 câu bộ chọn định tuyến (prompt bộ chọn: chỉ dựa dữ kiện từ output chương trình) + 6 câu 'số đơn ca chiều/sáng %'. 999 trả lời / 1 abstain; 998/1000 = v28. |
| **v30_s14k_student** (submissions/) — **hợp lệ ≤15B** | hard set 426: s14j **+0.933** (415 câu chấm được) | chưa nộp (ước ≈ +0.88 = v26) | Học sinh s14c + code mới (s14j toàn public, s14k 43 câu sửa hint); trùng v29 967/1000 (v26: 967) ⇒ không hơn v26. |
| **v32_ref27b_hints** (submissions/) — **ĐÃ NỘP**, tham chiếu >15B | hard set không đổi (+0.998) | **+0.932** (ước +0.929–0.932 — khớp; v29 +0.929) | = pub31 (= v29) + 14 câu public chạy lại 27B trên Colab A100 (code dfea0a6) sau 2 luật generic: 'chiếm % tổng đơn' đếm đơn tính hai vế (q_3a9665052018 4,60 thay 4,58, 6/6), gợi ý tên hàng gần (q_9ee4a6de0ca1 300.000 thay abstain, 5/6). 1000 trả lời / 0 abstain; 998/1000 = v29. |
| **v32_s14m_student** (submissions/) — **ĐÃ NỘP, hợp lệ ≤15B, bản cuối** | bộ khó 426: **+0.951** (s14j +0.932: +0.019 ± 0.014, control 0 mất); holdout 1182: **+0.979** (s14c +0.920) | **+0.888** (ước +0.885 ± 0.005 — khớp; v26 +0.883) | Adapter s14m (chưng cất lại với prompt code hiện tại, 2372 ví dụ) + code dfea0a6, s14m_public ghép trên v30; trùng v29 970/1000, 10 abstain. |
| **v44_code_student** (submissions/) — **hợp lệ ≤15B**, chờ user nộp | s14o_v44 vs s14o_base: holdout 1182 **+0.9898** (Δ 0), bộ khó 426 **+0.9836** (+0.0023 ± 0.0062, control 0 mất), tv 1674 +0.9946 (Δ 0), sealed 1635 +0.7590 (−0.0018 ± 0.0039, prompt trùng hệt ⇒ nhiễu) | — (v38 +0.914) | s14o + cờ v38 + 7 sửa code chung (22b852e; mục "v44" cuối file). Lượt public đủ 1000 câu mới + 5 câu imeis chạy lại: 986 trả lời / 14 abstain; 52 câu khác v38 (24 dòng "Tong cong" dev_004). Trùng 27B 942 (v38 985) — không dùng để ước: 27B cũng đếm dòng tổng |
| **v44b_code_fill** (submissions/) — **hợp lệ ≤15B, NÊN NỘP** (thay v44) | = v44 | — | v44 + luật ghép cũ: 11 câu v44 bỏ trống (phiếu yếu) lấy đáp án v38, đã kiểm đáp án đó không dùng phần code v44 đổi; q_25af2ef67065 giữ bỏ trống (đáp án v38 chọn giữa các mẫu dính bug imeis). 997 trả lời / 3 bỏ; 41 câu khác v38; ước LB ≈ +0.95 (+0.92 → +0.97) |
| **v16_ref27b_stock** (submissions/) — **ĐÃ NỘP, tham chiếu >15B** | hard set 426: **+0.939** (h0 +0.840) | **+0.802** (ước +0.80–0.83; +0.005 vs v15) | Chạy lại toàn bộ public (2 shard, 27B, 6@3 + select split + lone + `--caps`, code 2287bce): 990 trả lời / 10 abstain; trùng v15 961/1000, khác 37 (13 số→số, 5 abstain→số, 4 số→abstain, 1 số→unanswerable do luật năng lực: dev_004 không ghi lý do huỷ). Gồm lớp tồn kho K/U, qty_base nhập theo U, luật năng lực, giờ trong ngày, tên NV, hạng khách |
| **v15_ref27b_fixes** (submissions/) — **ĐÃ NỘP, tham chiếu >15B** | — | **+0.797** (+0.016 vs ref_q38_27b) | = ref_q38_27b, chỉ thay 16 câu thuộc 5 sửa đọc dữ liệu (size_label, base_unit §10, tên Bắc/Nam, model_line §6, luật unanswerable) ⇒ +16 điểm trên 16 câu: mọi câu đổi đều đúng. Xác nhận hướng "tìm lỗi đọc dữ liệu im lặng" |
| **v14_s14_distilled** (submissions/) — **ĐÃ NỘP, hợp lệ ≤15B** | holdout 10 shop **+0.904** (14B gốc +0.838) | **+0.669** (≈ 787 đúng / 119 sai, precision 87%) | Qwen3-14B LoRA chưng cất từ 27B (1749 code đúng trên train). 906 trả lời. Ước trước khi nộp +0.67 ± 0.03 (theo độ trùng với q38) ⇒ phép ước khớp. Bản ≤15B tốt nhất hiện tại |
| **v8_p21p22_6of12** (submissions/) — **ĐÃ NỘP** | train seed 31: 12 mẫu (e17_rx+e18) @6 **+0.867** vs 6 mẫu @3 +0.833 | **+0.612** (≈ 735 đúng / 123 sai, precision 86%) | p21 (d91f02a, chạy lại helper) + p22 (c4a887b), 12 mẫu, ≥6 phiếu: 858 trả lời / 142 abstain. So v5 (+0.419): +123 đúng, −70 sai — các sửa tất định v6→v8 + gộp mẫu |

## §8. Báo cáo sáng 28/10 + trạng thái resume

**File nên nộp: `submissions/v3_pool6_3v_rx.jsonl`** (1000 dòng, đã kiểm id/kiểu). Chưa nộp — chờ user nói "nộp".

Ledger rút gọn (150 câu train, 5 câu/shop, PA = +1 đúng / 0 bỏ / −1 sai; SE ghép cặp ≈ 0.04–0.06):
| cấu hình | PA | ghi chú |
|---|---|---|
| e4 Qwen3-14B, 3 mẫu @2 | +0.093 | mốc đầu |
| e5 (loader + prompt), 3 mẫu @2 + cổng | +0.260 | Δ +0.133 ± 0.059 vs e4 — thật |
| gộp e5+e7, 6 mẫu @3 + cổng mới | **+0.320** | cấu hình của v2 |
| e8 Qwen3 "thinking" @2 | +0.313 | Δ +0.047 ± 0.074 vs e7 — nhiễu, chậm ×9 ⇒ bỏ |
| e9 (lọc trạng thái) 6 mẫu @4 | +0.300 | nhiễu so với gộp e5+e7 |
| e9 + executor mới (chạy lại) @4 / @5 | **+0.327 / +0.333** | Δ +0.027..+0.040 ± 0.013..0.016 — thật, 0 câu tệ hơn ⇒ v3 |
| e10 (prompt bố cục bảng) @4 | +0.293 | nhiễu so với e9 trên train |

Vì sao v3: thêm mẫu (6 thay vì 3) và ngưỡng ~50% số mẫu giảm câu sai mạnh hơn mất câu đúng; executor mới
sửa 3 lỗi chạy code có hệ thống (ô trống, so ngày với kỳ, mở file theo tên) — sửa *máy móc* nên không làm hỏng
câu đang đúng (kiểm 120/120). Trên public v3 trả lời 597 câu, v2 564, v1 541.

Đang dở / việc tiếp (cần user chạy lại vì laptop hết RAM, Claude Code đã dừng các tác vụ nền lúc ~05:00):
1. p5 (public, code 67ed465: lọc trạng thái + prompt bố cục bảng, 6 mẫu) bị dừng ở 90/491 và 108/509 — máy Colab
   đã tắt. Chạy lại: `python kit/colab_run.py run _stage_p4 --name dm_p5a --gpu A100,L4 --budget 200 --cmd "env TRAIN=0
   PUBLIC=1 SHARD=0/2 SAMPLES=6 WORKERS=16 bash _stage_p4/solution/scripts/colab_eval.sh p5 0 Qwen/Qwen3-14B"` (+ shard 1/2),
   rồi `reexecute.py` trên p5 và v4 = gộp p2+p3+p5 (12 mẫu) @6. Nhắm dev_010/dev_006/dev_014 (đang trả lời 21/59, 41/111, 16/63).
2. `reexecute.py` p2 shard 1 còn dở (252/509) và e5/e7 chưa chạy lại — chạy khi máy rảnh RAM:
   `python scripts/reexecute.py ../runs/p2_Qwen3-14B_public_1 ../public_test/public_test --out ../runs/p2_Qwen3-14B_public_1_rx`.
3. Docker: chưa build/thử; base image phải theo hướng dẫn BTC. `predict.sh` đã mặc định 6 mẫu / 3 phiếu.

## §9. Public LB 28/10 — hướng cũ sai, làm lại

| bản | public LB | suy ra |
|---|---|---|
| v3_pool6_3v_rx (597 trả lời) | **−0.023** | ≈ 287 đúng / 310 sai → precision 48% (train cùng cấu hình ≈ 75%) |
| v3_pool6_6v_rx (151 trả lời, 6/6 phiếu) | **+0.073** | ≈ 112 đúng / 39 sai → precision 74% (train 6/6: 89–92%) |

LB top: 1.0, ~30 đội ≥ 0.85 sau 2 ngày ⇒ bài giải gần trọn được; trần của "LLM viết code từ đầu cho từng câu + bỏ phiếu" quá thấp.

Chẩn đoán (lỗi train e9_rx có ≥ 4/6 phiếu đồng ý — sai mà model rất chắc):
- Phần lớn là **hiểu sai data của shop**, lặp lại có hệ thống: doanh thu lệch 0.3–2% (biz_117 Q1 6/6 phiếu sai,
  biz_125, biz_128, biz_123 — khử trùng / trả hàng / chiết khấu dòng), đơn vị (biz_118 m3), giá bán theo đơn vị cơ bản
  (biz_101 480000 vs 12000), số đơn (biz_110 111 vs 6236), đếm ngày ra 134 > 30 ngày (biz_118).
- Mỗi câu model tự đoán lại ngữ nghĩa shop từ đầu ⇒ cùng một sai lầm của shop lặp ở mọi câu; bỏ phiếu không chữa
  được sai có hệ thống (6/6 phiếu vẫn sai).
- Public thêm 3 loại shop + ~15 định nghĩa mới trong rulebook mà prompt/ví dụ (chỉnh trên train) kéo model lệch.

Hướng mới (làm lại):
1. **Lớp ngữ nghĩa theo shop, làm MỘT lần, kiểm kỹ**: mỗi shop → bảng chuẩn (dòng bán: mã đơn, ngày đặt, trạng thái
   chuẩn, khách, mặt hàng, SL theo đơn vị cơ bản, tiền dòng sau CK; đơn; nhập; nợ/thu nợ; tồn; danh mục + quy đổi).
   LLM viết code chuẩn hoá cho cả shop (nhiều mẫu), chọn bằng kiểm tra tự nhất quán (tổng dòng = tổng đơn, ngày trong
   kỳ dữ liệu, SL > 0…). Lỗi shop sửa một chỗ thay vì đoán lại ở 100 câu.
2. **Câu hỏi → họ câu + tham số** (JSON có cấu trúc), họ câu lấy từ 3000 câu train; mỗi họ một hàm tất định theo
   rulebook trên bảng chuẩn. Câu không khớp họ nào → LLM viết code nhưng trên bảng chuẩn (dễ hơn nhiều).
3. **Thước đo trung thực**: giữ riêng một nhóm shop train không dùng để chỉnh; mẫu lớn hơn (≥ 300 câu) để SE ≈ 0.03.

### Tiến độ làm lại (28/10)
Lớp ngữ nghĩa `semantic.py` (vai trò cột từ README → bảng chuẩn), kiểm bằng đáp án train **không cần LLM**:
| bảng / hàm | họ câu kiểm | khớp |
|---|---|---|
| L/O (dòng bán, đơn) | doanh thu cả shop theo tháng/quý/ngày | 151/155 (4 lệch = câu theo mặt hàng lọt bộ lọc) |
| O | số đơn theo kỳ (câu trơn) | đúng hết; lệch chỉ do bộ lọc đọc sai "từ đầu năm" / câu có ngưỡng |
| P + H.debt_at / H.debt_flows | tổng nợ đến ngày X / số khách nợ / thu nợ trong tháng | 10/11 · 15/15 · 32/32 |
| N (nhập hàng) | tổng tiền nhập theo tháng | 29/29 |
Lỗi lớn tìm ra: bỏ dòng trùng **trước** khi điền ô cấp đơn làm mất ~40% doanh thu ở shop kiểu "DonHang_ChiTiet"
(dòng tiếp theo của đơn trống mã đơn ⇒ bị coi là trùng giữa các đơn). LLM cũ mắc đúng kiểu lỗi này ở mọi câu.
Kết quả (150 câu train seed 7, 6 mẫu, PA ± SE ghép cặp):
| run | thay đổi | PA @1 | PA @3 | so với trước |
|---|---|---|---|---|
| e9_rx | prompt cũ, bảng thô | | +0.273 | |
| e11 | L/O + prompt mới | +0.420 | +0.460 (90 đúng/21 sai) | Δ@3 +0.187 ± 0.073 vs e9_rx (thật) |
| e12 | + P/N/PR | +0.473 | +0.467 | Δ@1 +0.053 ± 0.056 vs e11 (nhiễu) |
Lỗi e12 còn lại phần lớn là **truy cập dữ liệu**, đã sửa tất định (đã kiểm đáp án không LLM):
gợi ý cụm thời gian (bữa qua, quý, khoảng ngày) · N có tên hàng (giá nhập bình quân) · danh mục thuốc nối vào L
(hoạt chất, kê đơn) · nối danh mục theo name_key (tên không dấu) · công thức theo chủ đề (nợ dùng H.debt_flows với
O/P đầy đủ, tăng giá, giá bán ngày D theo dòng bán, size).
| e13 | + tên chuẩn, find_names | +0.567 | +0.527 | Δ@1 +0.093 ± 0.053 vs e12 (≈1.8 SE) |
| e14 | + gợi ý thời gian/chủ đề, N có tên, thuốc (máy L4 = AWQ!) | +0.580 | +0.580 | Δ@3 +0.053 ± 0.060 vs e13 (nhiễu, lẫn AWQ) |
| **e14h** | như e14, **mẫu MỚI seed 11** (A100 bf16) | +0.693 | @2 **+0.707** (120/14/16) | thước trung thực |
Từ lỗi e14h sửa tiếp (b5e967a): "3 m3" bị đọc thành 3 triệu (6 shop VLXD, có dev_004 public), "so với tháng trước" của
tháng có tên, bảng D đợt giao, H.purchase_spend / H.avg_purchase_price. Lần đo sau phải dùng seed khác (11 đã nhìn).
Public p15 (code b5e967a, 2 shard) đang chạy → v4.

### Public LB v4 = +0.359 (28/10) → audit shop public (abde582)
775 trả lời ⇒ ≈ 567 đúng / 208 sai, precision 73% (train held-out 91%). Câu dính định nghĩa mới của rulebook public
chỉ ~1 câu/loại ⇒ không giải thích được khoảng hở. Nguyên nhân chính: **bố cục file shop public chưa gặp ở train**.
`scripts/audit_semantic.py` (không cần đáp án: vai trò cột, cột không vai trò, ô trống, trạng thái, doanh thu đơn vs
tổng tiền hàng, số sản phẩm) tìm ra:
| shop | lỗi | sửa |
|---|---|---|
| dev_006 (111 câu), train biz_123 | danh mục có cột giá bán bị coi là bảng lịch sử giá ⇒ L không có tên hàng | chỉ coi là lịch sử giá khi có cả cột ngày |
| dev_010 | mã hàng dính khoảng trắng ⇒ 15.6% dòng không tên | strip mọi cột mã |
| dev_002 | topping ghi chung ô món ⇒ 351 "sản phẩm" | tách topping thành dòng riêng (luật public) ⇒ 50 |
| dev_011, dev_014 | tên hàng ghi tắt + sheet Ghi tắt; dev_014 "cùng **STT** là một đơn" bị đọc là số dòng (10282 "đơn"); tên khách kèm SĐT viết khác nhau | bảng ghi tắt → tên đầy đủ + loại hàng; đọc quy ước README; khoá khách bỏ khoảng trắng ⇒ 6334 đơn |
| dev_012 sửa xe | không có bảng chuẩn | bảng R: phiếu, dòng xe gộp viết tắt (ab = air blade…), biển số, thợ = họ tên |
| dev_013 mẹ và bé | Số / Size, Hãng, Tên gọi khác không dùng | nối vào L, tên gọi khác vào profile |
| mọi shop | 3 regex chứa ký tự backspace thay vì \b ⇒ không bao giờ khớp | sửa |
Train oracle doanh thu giữ 151/155; 88/88 test. Đang chạy: p16 (public, 2 shard) + e15 (train seed 23 mới).

### Public LB v5 = +0.419 (28/10) → vì sao vẫn còn ~190 câu sai (ea70278)
Hiệu chỉnh theo phiếu: trên train, top-vote 6/5/4/3 đúng 171/178, 29/37, 16/17, 16/22. Áp vào phân bố phiếu của public
thì kỳ vọng ≈ +0.66, thực tế +0.419 ⇒ khoảng 120 câu sai **dù các mẫu đồng ý** (lỗi hệ thống, vote không cứu được).
| phát hiện | ảnh hưởng | sửa |
|---|---|---|
| Public viết thời gian kiểu chat: "th ni", "6-2025", "Q1/2026", "tuần trc", "tới chừ", "tháng ba", "cùng số ngày đầu th trước" | 92/1000 câu public không có gợi ý thời gian (train chỉ 26/3000); vd "thang trc" bị đọc thành cùng tháng năm ngoái ⇒ Infinity 5/6 phiếu | chuẩn hoá cách viết chat trước regex ⇒ còn 8 câu; "tháng sáu" ≠ "tháng sau" (giữ dấu) |
| Mã đơn / mã hàng dính khoảng trắng (" ORD000002") ở phiếu thu dev_003 (20%), dev_010 (12% + 16% mã hàng) | đơn đã trả đủ bị coi là nợ: dev_003 11.813 đơn nợ → đúng là 42; dev_010 3.079 → 57 ⇒ mọi câu nợ 2 shop sai | loader strip mọi ô chữ (train không có ô nào như vậy) |
| Shop điện thoại: "top 3 dòng máy" trả ốp lưng, kính cường lực (6/6 phiếu) | dev_014, dev_011 | gợi ý: máy = product_type máy mới/máy cũ, dòng máy = tên trước "…GB", hãng = chữ đầu (iPhone → Apple), tỉ lệ bảo hành |
| Đáp án NaN làm sập cả câu; "March 2025" ≠ "2025-03"; tên khách có / không kèm SĐT tách phiếu | vài câu | NaN/inf = mẫu không hợp lệ; tháng tiếng Anh là date; vote bỏ SĐT đuôi (rulebook nhận cả hai) |
| Giá trị tồn theo giá vốn bị gắn gợi ý "giá bán ngày D"; "nhà cung cấp uy tín" | 3 + 2 câu | gợi ý riêng theo rulebook public |
Bỏ phiếu lại trên log train: không câu nào tụt (e14 @3 +0.580 → +0.613, còn lại bằng). 96/96 test.
Còn mở: sổ nợ / sổ góp của shop điện thoại chưa vào P (≈ 15 câu dev_014), lãi ròng / chi phí, khách "trung thực".
Đang chạy: public p18 (ea70278, 2 shard G4) → v6; train e16 (e113bbe, **seed mới 31**).

### Gợi ý từ repo Learn-Kaggle (AIMO3 hạng 1, Nemotron), xét 28/10
Đối chiếu rules.md: fine-tune được (luật 2), dữ liệu tự sinh được (luật 6), **private có loại shop không có ở train/public** (dòng 67),
6 h / 2×5090, chạy tất định.
| ý | quyết định | lý do |
|---|---|---|
| 1. LLM chỉ phân tích câu → (họ câu, tham số), hàm tất định tính | **không thay pipeline; dùng một phần** | Phần tất định đã có và đang lớn dần đúng theo ý này: lớp ngữ nghĩa L/O/P/N/G + helper (debt_at, installments_at, purchase_spend…) + gợi ý công thức; LLM chỉ viết vài dòng pandas trên đó. Một bộ họ câu đóng sẽ gãy với loại shop / câu hỏi mới ở private, còn code tự do thì không. Mọi lỗi lớn tìm được hôm nay (khoảng trắng mã đơn, sổ nợ/sổ góp, nợ trong ghi chú, Period ở debt_at) là lỗi **đọc dữ liệu**, sửa ở lớp tất định ⇒ đúng tinh thần "LLM làm máy tính". SFT LoRA cho bước phân tích: để sau, cần nhãn họ câu (suy từ oracle) — chưa đủ thời gian trước 16/11 |
| 2. Dừng sớm theo đồng thuận + dồn thời gian cho câu chia phiếu | **làm (cho Docker)** | Không đổi đáp án khi k mẫu đầu đồng ý (6/6 đúng 171/178 trên train), tiết kiệm thời gian 6 h. THINK cho câu chia phiếu: e8 Δ +0.047 ± 0.074 (nhiễu), ×9 chậm ⇒ chỉ thử nếu dư thời gian sau khi đo runtime Docker |
| 3. Nhiều lượt: chạy code xem dữ liệu rồi mới trả lời | **chưa** | Lỗi "6/6 cùng sai" soi được đều do bảng chuẩn sai — đã sửa tất định, rẻ hơn và không tốn token. Xem lại nếu v6 vẫn còn nhiều câu đồng thuận sai |
| 4. Entropy logprob làm cổng abstain | **để sau** | Cần log logprobs (chưa lưu); precision train (6 phiếu 96%) ≠ public (~76%) nên hiệu chỉnh trên train dễ lệch. Phiếu bầu hiện là tín hiệu tự tin đã đo được |

### Soi v6 theo từng shop → lỗi đọc câu kiểu chat (600d6fe, d91f02a), 28/10 chiều
Đọc lại 1000 đáp án v6 (kèm số phiếu) theo shop, tìm câu "nhiều phiếu nhưng vô lý":
| phát hiện | ví dụ | sửa |
|---|---|---|
| model bỏ vế sau của câu chat, trả tổng doanh thu | "9/2025 bình quân 1 đơn" = 285.872.900 (6/6); "bao nhiêu ngày dthu từ 9.500.000d" = doanh thu tháng; "bnhiu đh" / "o đờ" = doanh thu | gợi ý: trung bình mỗi đơn (÷ số đơn, không ÷ số dòng), đếm ngày ≥ ngưỡng, đh = đơn hàng |
| tiền viết kiểu chat | "10 củ", "1tr5", "190k" | dòng "Amounts in the question" đổi sẵn ra đồng |
| đếm đơn huỷ = 0 ⇒ bị cổng chặn | model lọc `O.counts & status == cancelled` | gợi ý: đơn huỷ không bao giờ có counts |
| "trả bằng chuyển khoản" đọc thành đơn trả hàng | 180.000 (6/6) | gợi ý phương thức thanh toán |
| "từ mùng 1 tới hết hôm nay" = hôm nay; "từ 02/2025 tới 04/2025" mất tháng 3; "3 tháng từ" = tháng tư | −89%, list 2 phần tử | mẫu thời gian mới |
| "cất hàng" = nhập hàng; "Ca th8" = cả tháng; "tổng cộng bao nhiêu" ăn nhầm đơn vị "bao" | 146.562.947 = giá trị tồn | gợi ý / sửa regex |
| "Tháng 3" (chuỗi) thay vì "2026-03"; tỉ trọng âm −82% | 3 + 1 câu | hậu xử lý tất định |
| §7: chất lượng / ngon nhất, khách ở phố X (không có cột địa chỉ), lời khuyên thuốc (bà bầu, liều), tay nghề | 5 câu public | unrecorded |
| §7: kỳ nằm hẳn ngoài khoảng ngày có dữ liệu | train: 23 câu | `out_of_range` |
Train (tham chiếu): luật "không trả lời được" bắt **35/70** câu unanswerable (trước 12), **0 báo nhầm** trên 2930 câu còn lại.
Gợi ý mới bật trên public: 55 trung bình/đơn, 124 đh, 42 huỷ, 19 đếm ngày, 60 câu có tiền kiểu chat.
v6b_post_3v = mẫu v6 dựng lại với hậu xử lý mới: 8 câu đổi (đều theo luật). 109 test pass.
Đang chạy: p21 (public, d91f02a, 2 shard G4) + e17 (train seed 31 lại, ghép cặp với e16).

### Đo trên train (seed 31, cùng 150 câu, ghép cặp) — 28/10 tối
| run | code | @3 | so với e16_rx |
|---|---|---|---|
| e16_rx | 3219284 | +0.727 (117/8/25) | — |
| e17_rx | d91f02a gợi ý chat + đơn huỷ + thanh toán + kỳ ngoài dữ liệu, giá nhập làm tròn | **+0.800** | Δ +0.073 ± 0.034 (16/5) |
| e18 | + gợi ý tên (entities.py: tên hàng/nhóm/kênh/nhóm khách/NV/NCC/khách có trong data) | **+0.833** | Δ **+0.107 ± 0.048** (23/7); vs e17_rx +0.033 ± 0.037 (nhiễu, cùng chiều) |
Thắng chủ yếu: đếm đơn huỷ (5 câu, trước 0 bị cổng chặn), thanh toán ví/chuyển khoản/tiền mặt, kỳ ngoài dữ liệu, giá nhập bình quân.
Public p21 (d91f02a) → **v7_p21_3v**: 868 trả lời / 132 abstain; vs v6b: 744 trùng, 62 đổi (phần lớn sửa đúng các lỗi đã soi: bình quân/đơn, "đh", đếm ngày, chuyển khoản, từ đầu tháng, chậm góp, dòng máy).
Lỗi còn thấy ở p21: "…bao nhieu tien vay?" đọc "vay" = vay nợ (sửa bảng từ chat); 2 prompt vượt 24k token trên Colab (nâng 32k như Docker); "nhóm bình sữa" bỏ lọc nhóm (gợi ý tên nhắm vào).
Dừng sớm (Docker): chính xác (thử vét cạn mọi dãy 6 mẫu), ước tính dùng ~59% số mẫu.
Đang chạy: p22 (public, code mới nhất) → gộp p21+p22 = 12 mẫu.

### Public LB v8 = +0.612 (28/10)
v8_p21p22_6of12: +0.612 (≈ 735 đúng / 123 sai / 142 abstain). CV↔LB cùng chiều (train +0.867). Khoảng cách train→public còn ~0.25. Đang thử E2 (selector chọn giữa các đáp án đã chạy khi phiếu chia; nhánh e2-selector): dev 150 câu +0.833→+0.880 (9 câu chuyển, 4 tốt / 0 xấu), chờ holdout 10 shop (work/e2_holdout.json, 1182 câu). Public: 243 câu chuyển, E2 trả lời thêm 96 câu v8 bỏ qua — chỉ nhận nếu holdout cho thấy các câu đó đúng đủ nhiều.

### E2 holdout (28/10, 10 shop giữ riêng, 1182 câu, run mới 6 mẫu @3)
| | PA | đúng | bỏ | sai |
|---|---|---|---|---|
| vote | +0.7758 | 999 | 101 | 82 |
| E2 toàn bộ (r1 / r2) | +0.8139 / +0.8080 | 1045 | 54 | 83 |
| E2 chỉ split vote (r1 / r2) | +0.8080 / +0.8046 | | | |
| luôn chọn A (đối chứng) | +0.7851 | | | |
- Paired Δ E2 toàn bộ +0.038 ± 0.011, shop bootstrap [+0.008, +0.069]; 7/10 shop tốt hơn. Rerun 132/148 quyết định giống.
- Split vote (83 câu): vote +9 → E2 +47 (đối chứng A +9). Vote abstains (65 câu): E2 +7 / +4, đối chứng A +11 ⇒ E2 không hơn hạ ngưỡng; độ chính xác câu "cứu" ~55%, public thấp hơn train ⇒ không dùng.
- Quyết định: v9 = v8 + E2 chỉ trên split vote (35 đổi đáp án, 6 thành bỏ; 852 trả lời). Chọn biến thể sau khi xem holdout (thiên lệch nhẹ), dev đồng chiều (+0.833 → +0.873).

### Pipeline mới trên holdout + v11 (29/10)
- Sửa: cột loại khách (LoaiKhachHang / Nhóm khách hàng) → customer_group (5 shop: biz_109, biz_123, dev_006-008; public 11 câu nhóm khách trước đều abstain); chạy code model viết không có ``` (public dev_006/dev_013: 90/1275 mẫu bị vứt).
- Holdout 10 shop, pipeline mới đúng cấu hình predict.sh (6@3 + selector split + lone): **+0.838** (1050/72/60) vs luật v10 trên run cũ +0.824; paired +0.014, shop bootstrap [−0.003, +0.030]. biz_123 (nhóm khách) +0.051.
- 12 mẫu (gộp run cũ + mới) vs 6 mẫu code mới, vote+lone: +0.801 vs +0.801 ⇒ gộp 12 mẫu không lợi.
- v11_p23 = public p23 chạy thẳng predict.py như Docker: 915 trả lời / 85 bỏ. vs v10: 889 trùng, 34 đổi, 66 chỉ v11, 11 chỉ v10. Thời gian: ~35′/500 câu trên 1 RTX PRO 6000 ⇒ 1000 câu ≈ 70′.
- Sự cố: 2 lần mất máy Colab vì đăng nhập Google hết hạn (20:28, 00:31) — đổi tài khoản Colab.

### Public LB v11 = +0.605 (29/10) — train ↔ public NGƯỢC CHIỀU
- v11_p23 (915 trả lời) +0.605 < v8 (858) +0.612 ⇒ ≈ 760 đúng / 155 sai: so v8 thêm ~25 đúng, ~32 sai. Câu "trả lời thêm" ở public đúng ~45%, holdout báo 76%.
- Holdout precision 94–96% ở mọi ngưỡng; public ~83–86% ⇒ holdout (shop train) KHÔNG đại diện cho câu biên ở public; mọi nới ngưỡng (6@3, lone) có lợi trên train nhưng không trên public.
- Bài học: trên public chỉ tin thay đổi KHÔNG thêm câu trả lời biên. Lần nộp sau: v9 (= v8 + selector chỉ trên split vote: 35 đổi, 6 bỏ, 0 thêm) để tách riêng tác dụng selector trên public.
- Docker: chưa đổi mặc định cho tới khi có LB v9; hướng cẩn trọng: bỏ --lone.

### Model lớn làm tham chiếu (29/10) — Qwen3.8-27B FP8 trên public
- Cùng pipeline v11 (6@3 + select split + lone), chỉ đổi model. 1000 câu, 2×G4, ~27′/nửa.
- Trả lời 979 câu (v8 858, p23 915). So với v8: giống 801, khác đáp án 68, trả lời thêm 126, bỏ 5.
- Ước PA nếu độ chính xác 83–88% (v8 ≈ 85.7%): +0.65 … +0.74 ⇒ nộp `submissions/ref_q38_27b.jsonl` để đo trần (không phải bản cuối, vượt 15B).
- v12 (14B + sửa đọc cột dev_003/007/008, run p24): thay đổi ngang nhiễu lấy mẫu ⇒ không nộp riêng.
- Qwen3.8-27B bf16 lỗi khởi động engine; bản FP8 + `--limit-mm-per-prompt {"image":0,"video":0}` chạy được.

### Public LB ref_q38_27b = +0.781 (29/10) — model là nút thắt chính
- Qwen3.8-27B FP8, cùng pipeline: +0.781 vs v8 +0.612 (Qwen3-14B). ≈ 880 đúng / 99 sai / 21 abstain ⇒ vừa trả lời nhiều hơn (979 vs 858) vừa chính xác hơn (90% vs 86%).
- Bài học: mọi tinh chỉnh pipeline trên 14B (selector, lone, sửa cột) chỉ ±0.01; đổi model +0.17. Hướng chính từ giờ: đưa sức mạnh của 27B về ≤15B cho Docker.
- Kế hoạch: (1) thử model ≤15B mới cùng họ (Qwen3.5-9B) — hợp lệ ngay; (2) chưng cất: 27B viết code cho 3000 câu train, giữ code ra đúng đáp án train, fine-tune model ≤15B (không dùng dữ liệu test để train — Rule 6).

### Qwen3.5-9B trên public + thầy 27B trên train (29/10 chiều)
- q35s9 (Qwen3.5-9B, không fine-tune, cùng pipeline): trả lời 889 câu. Trùng q38 (LB +0.781) 826, khác/q38 bỏ 63; v8 tương ứng 768 / 73.
  Ước theo độ trùng với q38 (hiệu chỉnh trên v8 = +0.612): **≈ +0.67 ± 0.03** ⇒ model ≤15B tốt nhất hiện có, hợp lệ cho Docker. File: `submissions/v13_q35_9b.jsonl`.
- Thầy Qwen3.8-27B trên 3000 câu train (t38_0/1): 2907 câu có ít nhất một mẫu ra đúng đáp án ⇒ đủ dữ liệu chưng cất.
- Đang chạy chưng cất (1 epoch, LoRA r32, 10 shop holdout loại khỏi train): s14 (học trò Qwen3-14B), s35 (Qwen3.5-9B); mỗi job xong tự chạy holdout + public.

### 27B: lỗi public là lỗi hệ thống, không phải lỗi lấy mẫu (29/10 tối)
- Train (t38, 3000 câu): 6/6 mẫu đồng thuận ⇒ 2686/2694 đúng (99.7%); chia phiếu 133/152; phiếu thấp 42 đúng / 5 sai / 106 bỏ.
- Public q38: 836 câu đồng thuận 6/6, 108 chia phiếu, 18 phiếu thấp trả lời. LB ≈ 99 sai ⇒ phần lớn câu sai nằm trong nhóm ĐỒNG THUẬN (model chắc chắn nhưng hiểu sai câu/dữ liệu shop dev_*). Train không đại diện (shop biz_* khác shop dev_*).
- Ghép model (q36moe + v8 + 9B cùng phản đối q38): chỉ 12 câu ⇒ ghép/thêm mẫu lợi ≤ +0.01.
- Thử: Qwen3.8-27B THINKING (3 mẫu @2, budget 12k token) trên public — suy luận có thể sửa lỗi hiểu sai mà no-think lặp lại. s35 (fine-tune 9B) tắt: 5.5′/bước, không kịp ngân sách.
- Thinking shard 0 (491 câu): 464/474 câu cùng trả lời giống q38 no-think, khác 7, thêm 7, bỏ 3 ⇒ thinking ≈ no-think, không phải hướng lớn.
- **Chưng cất s14 (Qwen3-14B LoRA r32, 1 epoch, 1749 ví dụ thầy 27B, 110 bước, loss ~0.07):** holdout 10 shop (1182 câu) **+0.904** (1094/26/62) vs 14B gốc +0.838, thầy 27B +0.950 ⇒ thu hẹp ~60% khoảng cách. Public đang chạy.
- Public s14 (14B chưng cất): trả lời 906, trùng q38 834, khác 72 ⇒ ước ≈ +0.67 ± 0.03 (ngang 9B gốc). Holdout +0.07 nhưng public chỉ ≈ +0.06 so v8 ⇒ cần LB để biết. File `submissions/v14_s14_distilled.jsonl`.
- Thinking đủ 1000 câu: trả lời 966, trùng q38 931, khác 35 ⇒ ≈ q38, không nộp.

### Lỗi "im lặng" ở shop public (29/10 tối) — train không có, model không thấy
- Public đồng thuận 6/6 mà vẫn sai ⇒ tìm bug khiến code chạy được nhưng ra số sai (dấu hiệu: nhiều mẫu ra 0 / bị cổng "zero answer").
- **L.size** (c08aa09): cột Số/Size của danh mục tên `size` trùng thuộc tính `DataFrame.size` (số ô) ⇒ `L.size == "Số 4"` luôn False ⇒ dev_013 mọi câu số sữa / size bỉm ra 0 (9 câu, 3 bỏ). Đổi tên `size_label`. Quét mọi bảng mọi shop: chỉ còn `deliveries.round` (model dùng `['round']`, train đúng 100%).
- **base_unit trống** (c08aa09): dev_002 chỉ có bảng quy đổi cho hàng có đơn vị lớn ⇒ ly / phần không có base_unit ⇒ "bán mấy ly" = 0. Rulebook §10: đơn vị không có dòng quy đổi là đơn vị cơ bản ⇒ điền. Đổi dữ liệu 4 shop (dev_002, biz_102–104); chạy lại code thầy trên biz_102–104: 26/26 đáp án giữ nguyên.
- **unanswerable khi ≥ min_votes mẫu nói vậy** (91f15eb): train thầy +20 / 28 câu, holdout s14 +11 / 8 câu; public q38 đổi 5 câu.
- Đang chạy: q38f = 27B + 3 sửa trên public (tham chiếu mới).
- Thêm (080d697, 95333e6): từ Bắc/Nam cho tên hàng (rán/chiên, lợn/heo, ngao/nghêu, đậu phụ/hũ, pho mát/phô mai, cốc/củ sạc, hoa quả/trái cây, cá tràu/lóc, găng tay/bao tay, tất/bao chân) — 0 tên bị gộp nhầm ở 44 shop; cột model_line / maker cho shop điện thoại (§6).
- q38g = 27B + 5 sửa, chạy lại public: so ref cũ trùng 951, khác 19, thêm 18, bỏ 9 (phần lớn ngoài nhóm sửa = nhiễu lấy mẫu).
- **v15_ref27b_fixes** = ref_q38_27b, chỉ thay 16 câu thuộc nhóm sửa (cột size/model_line 7, tên vùng miền 6, luật unanswerable 3) ⇒ đo đúng tác dụng sửa, không lẫn nhiễu. 991 trả lời.

### Public LB v15 = +0.797 (29/10 tối)
- 16/16 câu đổi đều thành đúng ⇒ lỗi còn lại của 27B chủ yếu là lỗi đọc dữ liệu shop public, sửa tổng quát được. Hướng tiếp: tìm thêm lỗi kiểu này (cột trùng thuộc tính, tên vùng miền, cột chưa nối) + mang sửa sang bản 14B (s14b đang train lại).
- **Qwen3.5-122B-A10B GPTQ-Int4** (1×G4; cần `--max-num-seqs 16 --max-num-batched-tokens 8192 --gpu-memory-utilization 0.95`, mặc định lỗi lúc đo bộ nhớ): public 978 trả lời, trùng v15 (+0.797) 934 câu; lần chạy lại 27B trùng v15 967/988 ⇒ 122B ≈ ngang hoặc kém 27B (ước +0.77–0.80), không phải hướng lớn. File `submissions/ref_q122.jsonl` (không đề xuất nộp).
- Đang chạy: s14b = chưng cất Qwen3-14B lại với code đã sửa, lưu adapter LoRA về `_stage_tr/runs/sft_s14b/adapter` (cần cho Docker).

### Kế hoạch tiếp (để user lên kế hoạch lại)
1. Mang 5 sửa sang bản ≤15B: chờ s14b (holdout + public) ⇒ bản nộp hợp lệ mới.
2. Tìm thêm lỗi đọc dữ liệu im lặng ở shop public (mỗi lỗi vài câu, v15 cho thấy đúng 16/16).
3. Docker: model 14B + adapter LoRA, kiểm thời gian 6 h trên 2×5090.

## §10. Đợt cải tiến 30/10 (kế hoạch `work/PROMPT_CLAUDE_CODE.md`)

### P0 — công cụ đo + sửa nhỏ (30/10 sáng)
- `predict.py --ids`, `scripts/eval_subset.py` (hard 226 + control 200 câu, `work/hardset_v1_ids.json`), `scripts/hard_report.py`
  (PA / đúng-bỏ-sai / coverage / precision / oracle@k theo nhóm lỗi, loại câu, kiểu đáp án; ghép cặp 2 run, đếm control đúng→sai).
  `compare_runs.py` chấm trên toàn manifest (thiếu log = abstain).
- `vote_key` bảng: cột sắp theo tên, giá trị hoán vị theo cột. `semantic._safe` ghi `S["status"]` = ok / absent / error
  (quét 44 shop: không shop nào "error"). `unrecorded.side_absent` chỉ tin "absent".
- Rulebook diff (`datamate/rulebook.py`, `datamate/rulebooks/{train,public}.md`): so từng mục; dòng mới vào prompt dưới
  tiêu đề "RULES OF THIS RULEBOOK NOT SEEN BEFORE"; `logs/_rulebook_diff.json`; cờ `ABSTAIN_ON_RULE_DIFF` (mặc định tắt,
  so theo TÊN luật — thô: public vs train sẽ bỏ ~138/1000 câu nếu bật). `docs/baked_rules.md`: 101 luật đã cứng hoá
  gắn mục rulebook, 31 luật chưa cứng hoá, 21 chỗ code không có câu rulebook.
- `scripts/merge_lora.py` (gộp LoRA vào trọng số + đếm tham số ≤ 15B); `colab_sft.sh` đo thêm hard set.

### Lỗi đọc dữ liệu im lặng tìm thêm được (30/10) — đều sửa tất định
| lỗi | shop | sửa | kiểm |
|---|---|---|---|
| Giờ đặt nằm ở cột "Thời gian tạo" (không có vai trò); cột "Thời gian" (vai trò datetime) chỉ có ngày ⇒ O.ts không có giờ ⇒ mọi câu ca sáng/chiều ra 0, bị cổng chặn | biz_106, biz_109 | `semantic._time_of_day`: lấy giờ từ cột datetime không vai trò cùng bảng, trùng ngày với cột ngày ≥ 95% dòng (sinh nhật / ngày thu không bao giờ được chọn) | biz_109 9/2025: 638 đơn ca sáng = đáp án. Chạy lại code thầy 27B (reexecute, shard 0, 1499 câu): **+16 câu đúng / 0 sai**, Δ +0.011 ± 0.003 |
| Nhân viên ghi mã NV001, câu hỏi gọi tên ("nhan vien Bui Dung Lan") | biz_123, dev_006 (có bảng nhân viên) | `_join_staff`: thêm `staff_name` từ bảng nhân viên; `staff` giữ mã (đáp án train dùng mã) | test |
| Cột "Hạng" (thân thiết / sỉ / lẻ) của danh sách khách bị unaccent thành "hang" ⇒ product_name; "Customer ID" không có vai trò ⇒ khách không nối được nhóm | biz_124 (7 câu nhóm khách train), dev_010 | roles: so tên có dấu trước (`hạng` → customer_group, `hãng` → brand); `customerid` → customer_id; `phanloai` → group | O.customer_group biz_124: 8582 thân thiết / 3732 sỉ |
| "tháng này so với tháng trước" (không có "cùng kỳ") gợi ý cả tháng trước; rulebook §2: cùng số ngày | public 2 câu, train 0 | `hints.time_hints` đổi `H.last_month` → `H.prev_month_same_days` khi câu có cả "tháng này" | test |

### E1.2 — thẻ dữ liệu + danh sách năng lực (30/10)
- `datamate/card.py`: năng lực shop (giờ, mã khách, nhóm khách, kênh, thanh toán, nhân viên, giá vốn, hạn dùng, lô, bảng tồn,
  nhập hàng / dòng nhập có giá, NCC, công nợ, trả góp, trả hàng, lý do, lịch sử giá, giao hàng) kèm bằng chứng; thẻ bảng
  O/L/N/P (distinct, non-null, min/max, top 4) ≤ 4.500 ký tự (TB 2.400). Cờ `--card` (vào prompt), `--caps`
  (`unrecorded.missing_capability`: unanswerable khi câu cần năng lực shop không có).
- Đo tất định trên train: **70/70 câu unanswerable bắt được (trước 35), 0 báo nhầm trên 2.930 câu còn lại**.
  Public: thêm 2 câu bị bỏ (dev_001 kênh bán — v15 cũng unanswerable; dev_004 "huỷ vì giao trễ" — không có cột lý do,
  v15 trả 19 = số đơn huỷ, cùng mẫu lỗi với biz_118 train).
- Chưa đo tác dụng của thẻ trong prompt (`--card`) lên model: chờ job 27B.

### E1.1 — verify + 1 lượt sửa (30/10, `predict.py --verify`)
- `datamate/verify.py`: mẫu bị cổng chặn / code lỗi ⇒ `diagnose()` chạy trong executor (tên trong câu ↔ số dòng khớp
  trong data, kỳ ↔ khoảng ngày có dữ liệu, phân bố giờ cho câu ca, đơn vị hàng khớp, cột bảng đã dùng, số dòng sau từng
  câu lệnh của code) ≤ 40 dòng ⇒ một lượt sửa temperature 0 ⇒ kết quả THAY mẫu cũ. Test giả lập: mẫu 0 do sai tên → sửa đúng.
- Đang chạy Colab `dm-h27`: 27B trên hard + control, không verify (h0_27b) và có verify (h1_27b_verify), cùng code mới.
- Đang chạy Colab `dm-s14c`: chưng cất lại Qwen3-14B với code mới (job s14b cũ chết lúc đang chạy public, mất adapter),
  tự đo hard / holdout / public, giữ adapter `runs/sft_s14c/adapter`.

### Tồn kho tất định (30/10 trưa) — nhóm lỗi lớn nhất của hard set (49 câu "hộp chẵn / viên lẻ")
- Soi 64 câu tồn kho train: model tự tính tồn mỗi kiểu một khác. Oracle (`scripts/oracle_stock.py`) thử 3 định nghĩa:
  **báo cáo tồn = tồn cuối ngày cuối có dữ liệu** (README của mọi shop có báo cáo) ⇒ tồn hết ngày D = báo cáo − nhập sau D + bán sau D;
  shop không có báo cáo nhưng bán theo **lô** (nhà thuốc biz_121/122): tồn = lô nhập − (bán theo lô − trả về lô) — khớp 3/3 ví dụ,
  còn "nhập − bán theo L" sai (725 so với 89); biz_123: thẻ kho `the_kho.TonCuoi` = số dư sau từng giao dịch.
- Cài: `S["stock"]` (K: snapshot / sổ cái / sổ cái lô), `S["conversions"]` (U: hệ số quy đổi từ bảng quy đổi, README, danh mục,
  tỉ lệ qty_base/qty quan sát, tên hàng "hộp 3 vỉ x 10 viên"), `H.stock_at(L, N, pk, day, K)`, `H.unit_factor(U, pk, unit)`,
  `H.split_units(s, f)`; N có `qty_base`; bảng phụ ghi theo tên lấy product_key của L (biz_124 N/K trước đây không nối).
- **Oracle train: 52/53 câu tồn kho tái lập đúng từ helper** (câu còn lại chỉ do regex tách câu của oracle). Prompt + gợi ý
  trỏ câu tồn kho vào helper; chưa đo trên model (job Colab tiếp theo chạy đủ sửa + caps + card).

### E1.1 đo trên 27B (30/10, job dm-h27, hard 226 + control 200, 6@3 + select split + lone, code trước tồn kho/card)
| run | ALL (426) | hard (226) | control (200) | ghi chú |
|---|---|---|---|---|
| h0_27b (baseline code 30/10 sáng) | **+0.840** (383/18/25) | +0.699 (183/18/25) | +1.000 | ca sáng/chiều 22/22 (trước đây toàn 0), gated zero 0.917 |
| h1_27b_verify (verify mọi mẫu bị cổng chặn) | +0.793 | +0.624 | +0.985 | Δ **−0.047 ± 0.018** (8 thắng / 23 thua), control 1 câu đúng→sai |
- Vì sao thua: 379 lượt verify / 427 câu, 72 sửa được giữ; phần lớn ở nhóm **U-missed** (−0.30): mẫu phán "unanswerable" bị
  cổng chặn ⇒ verify "sửa" thành một con số ⇒ sai. Nhóm code lỗi +0.06 (5/3), hiệu ứng tăng giá +0.125 (2/1). Thời gian +25%.
- Quyết định: KHÔNG bật verify ở dạng này. Thu hẹp (`VERIFY_REASONS`: chỉ 0 / rỗng / tỉ lệ ngoài khoảng / code lỗi, không
  đụng phán quyết unanswerable) và đo lại trong job dm-h27c (h6) cùng với tồn kho + caps + card.

### E1.2 / E1.4 đo trên 27B (30/10, job dm-h27b, cùng hard + control, cùng code với h0)
| run | ALL | hard | control | Δ vs h0 (ghép cặp) |
|---|---|---|---|---|
| h2_27b_card (`--caps --card`) | +0.843 | +0.708 | +0.995 | +0.002 ± 0.020 (17/16) |
| h0 + luật năng lực áp offline (= `--caps` không có card) | **+0.869** | **+0.752** | +1.000 | **+0.028 (9 thắng / 0 thua)** |
| card so với h0+caps (tác dụng riêng của thẻ trong prompt) | | | | **−0.026 ± 0.018** (8/16): thẻ làm model lạc hướng ở câu thường ("khác" −0.20, gated zero −0.10) |
| h3_27b_plan (`--plan`, chú thích chốt cách tính) | +0.791 | +0.611 | +0.995 | **−0.049 ± 0.021** (10/26); U-missed −0.40, hiệu ứng tăng giá −0.375 |
- Quyết định: **bật `--caps` mặc định trong predict.sh** (tất định, train 70/70 & 0 báo nhầm, hard set +0.028 không thua câu nào);
  **không** dùng `--card` (thẻ trong prompt) và **không** dùng `--plan`. Cùng bài học với verify: mọi thứ khuyến khích model
  "cố trả lời" đều làm mất điểm ở câu unanswerable; lớp tất định rẻ và chắc hơn.

### Tồn kho / verify hẹp đo trên 27B (30/10, job dm-h27c, hard 226 + control 200; luật năng lực áp offline để so cùng điều kiện)
| run | ALL | hard | control | Δ ghép cặp |
|---|---|---|---|---|
| h0 + caps (mốc) | +0.869 | +0.752 | +1.000 | |
| h4_27b_stock + caps (K/U/H.stock_at, chưa sửa lỗi) | +0.887 | +0.796 | +0.990 | **+0.019 ± 0.024** (19/16), control 1 câu đúng→sai; tồn kho **+0.568 (14/1)**, giá nhập bình quân −0.194 (2/6), khác −0.163 (1/5) |
| h5 (stock + caps + card) | +0.883 | +0.783 | +0.995 | card so với h4+caps: −0.005 ± 0.016 (9/10) → vẫn bỏ card |
| h6 (h5 + verify hẹp `VERIFY_REASONS`) | +0.892 | +0.796 | +1.000 | **+0.009 ± 0.015** (9/6), control 0 câu đúng→sai → trong nhiễu, không bật |
- h4 không có `--caps`: 36 câu unanswerable rơi từ +0.667 xuống 0.000 (bảng K/U làm model "cố trả lời"); caps kéo lại đủ 36/36.
  ⇒ `--caps` là bắt buộc khi có K/U (đã là mặc định).
- Soi 16 câu thua của h4 → 3 lỗi tất định, đã sửa (commit 2287bce), test 170 pass, oracle tồn kho vẫn 52/53:
  1. `N.qty_base = qty` ở biz_123 (bảng quy đổi khoá theo mã hàng, hàm tra theo tên) → "nhập trừ bán" sai cả 6/6 mẫu.
     Giờ qty_base lấy từ U (bảng/README/base/tỉ lệ dòng bán/tên hàng). Salonpas 1/2026 = 10 ✓, Telfast 3/2025 = −28 ✓.
  2. `H.avg_purchase_price(N, <tên>, p)` trả None vì model đưa tên (kết quả `H.find_names`) thay vì khoá → 3–5/6 mẫu lỗi
     hoặc phán "không nhập". Giờ mọi helper nhận tên lẫn khoá (`H.product_key_of`). OMO 6/2025 = 507613 ✓.
  3. "còn mấy lon bia" → selector chọn `[6, 19]` (thùng, lẻ) vì doc `split_units` quá rộng → doc chỉ cho phép khi câu nêu
     cả đơn vị lớn lẫn phần lẻ.
- Đang đo lại: job dm-h27d → `runs/h7_27b_stockfix` (code đã sửa, `--caps`), so ghép cặp với h0+caps.

### h7_27b_stockfix (30/10 14:26, job dm-h27d, code 2287bce, `--caps`, cùng hard + control) — CHẤP NHẬN
| run | ALL (426) | hard (226) | control (200) | Δ vs h0 (ghép cặp) |
|---|---|---|---|---|
| h0_27b (mốc sáng) | +0.840 | +0.699 | +1.000 | |
| **h7_27b_stockfix** | **+0.939** (ok/abs/bad 419/4/…) | **+0.885** | +1.000 | **+0.099 ± 0.024** (32 thắng / 6 thua), control 0 câu đúng→sai |
- Theo nhóm: tồn kho +0.591 (15/1, giờ +0.955), unanswerable 36/36, khách hàng +0.500 (5/0), nợ +0.556 (3/0),
  giá nhập bình quân +0.129 (3/0, giờ 31/31), list +0.594 (11/2). 6 câu thua đều là phiếu lệch kiểu trả lời / đếm 12 vs 13
  ở biz_130 (cả hai run đều chia phiếu), không thấy lỗi tất định mới.
- So với h0+caps (+0.869): +0.070 là phần của tồn kho K/U sau khi sửa 3 lỗi. Trên bộ này oracle 0.98, precision ≈ 0.99.
- Tiếp: chạy 27B trên public (2 shard, job dm-pub16a/b) → `submissions/v16` (tham chiếu >15B, cùng cách v15).

### v16_ref27b_stock (30/10 15:00, job dm-pub16a/b, 2 × 25 phút trên G4 Blackwell)
- `submissions/v16_ref27b_stock.jsonl` + `_description.txt` + `_short.txt`; dựng bằng `scripts/merge_submission.py` từ `runs/pub16_0`, `runs/pub16_1`.
- So với v15 (+0.797): 961 câu y hệt; 37 câu khác. Nhóm đổi đáng chú ý: nhập−bán (dev_003: −121→23, −88→−34, do N.qty_base theo U),
  ca sáng (dev_004: 947M→119M, giờ trong ngày đã đọc được), lô/hạn dùng dev_006 (3 câu list đổi), nợ (3 câu abstain→bảng, cột `customer_name/owed`),
  "huỷ vì giao trễ" dev_004 → unanswerable (không có cột lý do, đúng luật năng lực). 8 câu v15 có trả lời nay abstain (phiếu lệch / selector bỏ phiếu).
- Mức trùng 96% ngang mức nhiễu lấy mẫu đã đo (27B chạy lại trùng v15 967/988) ⇒ phần khác chủ yếu là các sửa có chủ đích.
- Không nộp tự động; user nộp. Bản ≤15B: chờ s14c (đang chấm hard 333/426).

### Public LB v16 = +0.802 (30/10 15:30) — chỉ +0.005 so với v15
- 990 trả lời ⇒ đúng ≈ 896, sai ≈ 94 (precision 90.5%). Bộ khó train +0.939 nhưng public +0.802: phần lớn điểm mất ở public
  không nằm trong các nhóm vừa sửa (tồn kho, năng lực) mà ở lỗi đọc dữ liệu / luật riêng của 14 shop public.
- Hướng tiếp (user: tập trung model lớn, hoãn 14B): soi các câu public mà 3 run lớn (27B v11, 122B, 27B v16) bất đồng và các luật
  rulebook public không có trong train (`_rulebook_diff.json`) → tìm lỗi đọc dữ liệu tất định theo shop, không sửa theo câu.

### Rà 14 shop public: README/bảng thô so với lớp đọc dữ liệu (30/10 chiều, 3 agent + tự soi dev_004)
Vì sao: 3 run lớn đồng ý 926/1000 mà vẫn ~94 câu sai ⇒ lỗi hệ thống theo shop, không phải nhiễu. Train cũ đã 0.935 ⇒ luật khớp train,
chưa khớp shop public. Chỉ nhìn README + dữ liệu shop (không dùng câu hỏi/đáp án), mọi sửa đều là luật chung có test.

| Lỗ hổng (shop public bị ảnh hưởng) | Bằng chứng | Sửa (commit) |
|---|---|---|
| "Phí phục vụ" là một dòng hàng, xếp hạng/đếm như món (dev_007, dev_008; train biz_125–130) | biz_130: "mặt hàng xuất hiện ≥202 đơn" = 13 có phí / **12 không phí = đáp án** | `L.fee`, prompt: xếp hạng/đếm với `~L.fee` (3410746) |
| Hệ số quy đổi dạng chữ: "15 vỉ" (dây chuyền, dev_005: 2 153 dòng sai) và "1 thùng = 4 bịch" (dev_013: U toàn 1.0) | dev_005: khớp bảng lô 100% khi tính dây chuyền (94.7% trước) | `_conversion_cell` + `_resolve_chain`, qty_base dòng bán lấy từ U theo product_key (3410746) |
| Ghi chú "khách mang trả" không thành trả hàng (dev_011 11 đơn, dev_014 22 đơn) | README: "đơn khách trả lại ghi ở ghi chú" | `_RETURNED` += mang trả / trả máy; "trả hết/trả nợ" không phải trả hàng (3410746) |
| Cột lý do `NguyenNhan` không được nhận ⇒ luật năng lực phán "unanswerable" nhầm (dev_006) | tra_hang.NguyenNhan 266/352 giá trị | vai trò `reason`, caps.reasons (3410746) |
| Giảm giá cấp đơn rơi khỏi O (dev_006 3 639 đơn, dev_010 14 181 đơn) | | bảng đơn: `discount` → `order_discount` (3410746) |
| dev_004: "1 bó = 10 cây" (159 dòng ×10), không có cột nhóm hàng dù hỏi "nhóm điện", sổ hạn nợ không vai trò | 60 sản phẩm = danh mục biz_115/116/118 (có cột nhóm) ⇒ luật tên→nhóm kiểm được 60/60 | `readme_bundles`, `group_from_name`, O.due_date/term_days (990170f) |
| Thu máy cũ không vào bảng chuẩn; "Khách trả" là tổng đơn nhưng O không có order_total; H.debt_at crash khi P=None (dev_011/014, dev_007, dev_009) | dev_011: Khách trả = Σ thành tiền − bớt − thu máy cũ 100% | O.trade_in (cột hoặc sổ thu máy cũ), order_total = paid + debt, P từ cột đã trả (958e914) |
| IMEI không vào L; sổ bảo hành bị bỏ (dev_014 ~8 câu) | 100% IMEI bảo hành có trong sổ bán | L.imei, bảng W (c5859c8) |
| Không có bảng lô (dev_005, dev_006 ~7 câu) | remain = nhập − bán + trả: 164 lô > 0, không lô âm | bảng LOT (c5859c8) |
| Sổ chi phí bị bỏ (dev_003 3 câu; train biz_124) | | bảng E + H.expenses (c5859c8) |
| Dòng chú thích cuối sheet thành dòng bán (dev_013 21 dòng); topping tách ra mất đơn vị (dev_002) | | `_drop_footers`, topping = "phần" (958e914) |
Chưa làm (thấp): báo cáo ca `BaoCaoCa`, giá vốn trong K, từ điển việc sửa xe, năng lực "nhóm hàng", vài khoá lexicon (PTTT, Tiền thu…).
Đo: chạy lại bộ khó 226+200 (so với h7 +0.939) rồi public → v17. Build 1 shop 50s → 11s sau khi bỏ name_key theo dòng (2b123e4).

### Bản đồ lỗi toàn train với 27B (30/10 16:00, job dm-tr16a/b, code 2287bce + `--caps`, 2 shard × ~1h G4)
- `runs/tr16_0`, `runs/tr16_1`: **PA 0.9917** (2985 đúng / 10 sai / 5 abstain trên 3000). Train đã bão hoà ⇒ khoảng cách tới public
  (+0.802) nằm trọn ở lỗi đọc dữ liệu theo shop public, không phải ở model hay prompt.
- 10 câu sai: 3 câu biz_130 "mặt hàng xuất hiện ≥N đơn" (dòng "Phí phục vụ" bị đếm — đã sửa `L.fee`), "số đơn quys 3/2025" đọc thành
  tháng 3 và "tháng 9 nawm 2025" đọc thành năm nay (lỗi gõ telex trong câu — đã sửa `_CHAT` trong hints, commit 6d11665), 1 câu lời gộp
  biz_106 (5/6 mẫu dùng tháng sai vì cùng lỗi "nawm"), còn lại là phiếu lệch kiểu trả lời (percent/table thay vì number).
- Học sinh 14B s14c (adapter `_stage_tr/runs/sft_s14c/adapter`, runs `s14c_hard/ho/public` đã kéo về): hard set **+0.704** so với 27B
  +0.939 (61 câu đúng→abstain, 22 đúng→sai); để lại theo ưu tiên "model lớn trước".

### Đo code sau rà soát trên bộ khó 27B (30/10 16:30–17:15, jobs dm-h27e / dm-h27f)
| run | ALL | hard | control | Δ vs h7 (+0.939) |
|---|---|---|---|---|
| h8_27b_audit (đợt 1 + 2a + 2b, code 2b123e4) | +0.925 | +0.867 | +0.990 | −0.014 ± 0.016 (6/10), control 1 đúng→sai |
| **h9_27b_audit2** (sửa 3 lỗi bảng mới, code c47b20c) | **+0.951** | **+0.907** | +1.000 | **+0.012 ± 0.014** (6/4), control 0 đúng→sai |
- 10 câu thua của h8 lộ 3 lỗi của chính bảng mới (đã sửa, kiểm bằng đáp án train): LOT không đọc bảng bán theo lô khi cột số lượng
  mang vai trò `qty_base` (SLQuyDoi / "SL quy ra lẻ") ⇒ remaining NaN ⇒ "không có lô" (biz_123 3 câu, biz_124 2 câu); sổ chi phí biz_124
  không nhận ra (cột "So tien") ⇒ lãi ròng thiếu 73M (câu control); hạn nợ (due_date) bị coi là có công nợ ⇒ biz_117 trả lời câu unanswerable.
- h9 trong nhiễu so với h7 (train không có các đặc thù shop public), không mất gì ⇒ dùng để chạy public: jobs dm-pub17a/b → v17.
- 14B s14c: hard +0.704 (ghi để đó).

### v17_ref27b_audit (30/10 17:55, jobs dm-pub17a/b + dm-pub17d3)
- `submissions/v17_ref27b_audit.jsonl` + `_description.txt` + `_short.txt`; gộp bằng `scripts/merge_submission.py` từ `runs/pub17_d3`
  (dev_003 chạy lại sau sửa hint), `runs/pub17_0`, `runs/pub17_1`.
- 71 câu khác v16, tập trung ở shop đã vá: dev_014 23 (đơn trả "khách mang trả", thu máy cũ, W), dev_004 11 (bó: ống PVC 41→77, 69→123;
  nhóm điện; "ca sáng th 5/25" = 946,996,800 — v16 đọc nhầm "th 5" là thứ 5), dev_013 10 (bịm theo bịch sau quy đổi "1 thùng = 4 bịch"),
  dev_011 8, dev_006 5 (LOT), dev_005 3 (hệ số dây chuyền: hiệu ứng tăng giá Tiffy Dey), dev_008 2 (≥N đơn 15→14, 14→13 không tính phí).
- Hồi quy đã bắt và sửa trước khi gộp: "lãi gộp" bị trừ chi phí khi shop có sổ E (dev_003) → hint tách rõ lãi gộp / lãi ròng (75dd20d),
  chạy lại 129 câu dev_003: 2 câu đổi (lãi gộp về 164,406,262 = v16; 1 câu abstain→list).
- Còn thấy: selector bỏ phiếu khi đa số 4/6 (dev_007 ngày doanh thu cao nhất, dev_013 voucher) — chưa đo, để sau.

### Public LB v17 = +0.895 (30/10 18:05) — +0.093 so với v16
- 989 trả lời ⇒ đúng ≈ 942, sai ≈ 47, abstain 11 (precision 95.2%). 71 câu đổi so với v16 cho +93 điểm ⇒ gần như mọi câu đổi đều
  từ sai thành đúng. Xác nhận: điểm mất ở public là lỗi đọc dữ liệu theo shop; rà README từng shop là đòn bẩy chính.
- Tiếp: (1) 11 câu abstain của v17 — vì sao (lỗi code / phiếu lệch / selector bỏ phiếu khi đa số 4/6); (2) câu v17 khác bản 122B
  (ref_q122) và v16 — soi dữ liệu xem bên nào đúng, tìm lỗi hệ thống còn lại; (3) các mục rà còn để lại (báo cáo ca, giá vốn trong K,
  từ điển việc sửa xe, lexicon PTTT…).

### v18_ref27b_jobs (30/10 18:30, jobs dm-pub18a/b, code 021d6b0) — soi 26 câu đổi so với v17 bằng bảng chuẩn
- `submissions/v18_ref27b_jobs.jsonl` + `_description.txt` + `_short.txt` (gộp `runs/pub18_0`, `runs/pub18_1`). 998 quyết định / 2 abstain.
- Kết quả kéo về nằm ở `D:/Claude/ai-foundation/_stage_pub/runs/` (colab_run giải nén vào thư mục stage, không phải project) — chép sang `runs/`.
- Đúng hơn v17 (đối chiếu H.debt_at / H.installments_at / bảng R, W, LOT): dev_003 "dthu th4, th5, th6" = tháng 4–6/2026 (v17 đọc thứ);
  dev_012 "sửa điện" 25 (v17 6: chỉ khớp chuỗi "sửa điện", bỏ "làm điện"); dev_012 "vá ruột" 98; dev_014 quá hạn 40.2M (= helper; v17 39.2M);
  dev_014 bảo hành máy bán 8/2025 = 5; dev_004 Dulux chở 23 thùng; dev_006 top 3 nợ 8/5 (= H.debt_at); dev_007 ngày dthu cao nhất 7/2026 = 05/07
  (cao nhất cả theo doanh thu lẫn số đơn); dev_014 bình quân đơn 8/2026 = 3,702,376 (= mean order_total = mean paid).
- Lùi so với v17, mỗi cái lộ một lỗi hệ thống (đã sửa 3eff080, test_wave3.py):
  1. dev_004 "ngày mô dthu lên cao nhất" 31/05 → 29/05: 6/6 mẫu ĐẾM ĐƠN (31/05 có một đơn 1.21 tỷ). v17 cũng chia 3/3, selector chọn đúng.
     ⇒ hint: "doanh thu cao nhất" xếp theo doanh thu, "đắt khách nhất" mới là số đơn.
  2. dev_014 máy bán 7/2026 đã bảo hành 5 → 8: code join W không lọc ts ≤ AS_OF (W có lượt sau ngày hỏi). ⇒ executor cắt W và E sau AS_OF.
  3. dev_008 "trả vì lỗi hay gọi nhầm" abstain → "bằng nhau": shop không có cột lý do nhưng cổng unrecorded không bắt câu này. ⇒ mở rộng regex.
  4. dev_002 "nhóm cà phê chiếm % dthu 10/2025" 16.07 → 15.73 — CẢ HAI có lẽ sai: luật nhóm café không gắn vào L vì lúc build tên hàng
     còn 78 cách viết (không dấu, hai dấu cách), luật phủ 70/78 < 90%. Theo luật nhóm (khớp 100% danh mục 3 quán train) cà phê = 35.1%.
     ⇒ khớp lỏng (bỏ dấu, gộp khoảng trắng) khi đã biết ngành hàng.
  5. dev_001 "12/25→2/26 tháng sau luôn cao hơn" true → false: nhiễu 3/6 (một mẫu so cả 11/25 với 12/25). ⇒ hint so từng cặp trong khoảng.
  6. dev_003 top 3 nợ 12/06: selector chọn ứng viên 2/6 (mẫu lấy `H.up_to(d)[1]` = đầu ngày 13 nên rớt một khách) thay vì 4/6.
     Đếm trên pub17/pub18: selector đi ngược đa số ≥3 phiếu 11+6 / 10+4 câu mỗi shard — có đúng có sai (dev_003 tháng 4–6 đúng nhờ nó).
- Bảng: tên cột đổi qua lại (customer_name/owed ↔ khach_hang/so_tien_no) vô hại — rulebook: "tên không khớp thì so theo vị trí".
- dev_004 "mặt hàng ế 15–21/02" 3 → 7: mẫu chia 4 cách (danh mục 60 món ⇒ 6 chưa bán; "từng bán trước đó" ⇒ 3). Chưa có luật; để đó.
- Tiếp: v19 = chạy lại toàn bộ public với 3eff080 (dm-pub19a/b) + h10 bộ khó train (no-harm). User cho phép train trên RTX 4060 (8 GB) tại chỗ.

### v19_ref27b_fix / v19b (30/10 19:10–20:00, jobs dm-pub19a/b + dm-h10)
- Số liệu ở dòng §7; báo cáo đợt: `work/REPORT_2026-10-30.md`. Khoá phiếu bảng bỏ tên cột (1d2d2e1): rulebook so bảng theo vị trí khi tên
  không khớp, nên hai cách đặt tên cột là một đáp án; `scripts/revote.py` bỏ phiếu lại các câu abstain từ log (không gọi model) → v19b.
- v20 (0f1ced1: H.unsold, cắt D theo ngày, hint giá/đơn vị, "lai gop" không dấu) chạy public 2 shard (dm-pub20a/b) + h11 bộ khó (20:12);
  pub20b chết lúc upload (ghép mảnh sai kích thước) → chạy lại 20:20.
- Thí nghiệm offline ngưỡng phiếu (log `s14c_hard`, chấm bằng đáp án train, khoá phiếu mới): học sinh 14B final +0.704 (330/30/66);
  đa số thuần @3 +0.657, @2 +0.653; final rồi mới @2 cho câu abstain +0.692 (thêm 3 đúng, 8 sai). ⇒ abstain của học sinh là phiếu chia thật,
  hạ ngưỡng không cứu được; chỉ model tốt hơn (chưng cất lại) hoặc nhiều mẫu hơn mới giúp. 27B h10: final +0.967, final|@2 +0.965.
- Kế hoạch ≤15B với ~35 đơn vị Colab còn lại: KHÔNG chưng cất lại (s14c mất 3.3 h G4 ≈ 33 đơn vị cho 1749 ví dụ); chạy học sinh s14c
  (adapter cũ) với code mới trên public + bộ khó trong MỘT job (gộp adapter 491 MB vào stage `_stage_s14`) → ứng viên hợp lệ v21.
  Docker: laptop còn 7.5 GB đĩa, không build được image vLLM + 14B (~45 GB) → cần máy khác (ghi ở báo cáo).

### v20_ref27b_unsold (30/10 20:50, jobs dm-pub20a/b + dm-h11, code 0f1ced1) — soi 13 câu đổi so với v19b bằng bảng chuẩn
- `submissions/v20_ref27b_unsold.jsonl` + `_description.txt` + `_short.txt`; gộp bằng `scripts/revote.py` (4 câu abstain bảng bỏ phiếu lại).
- h11 vs h10 (bộ khó 426, ghép cặp): +0.969 vs +0.967, Δ +0.002 ± 0.011, 4 hơn / 4 kém, control 0 đúng→sai; nhóm "hàng ế" 4/8 → 6/8.
  8 câu đổi đều là nhiễu phiếu (list thanh toán, danh sách hết hạn), không có lỗi hệ thống.
- 13 câu public đổi: **đúng hơn** dev_006 lãi gộp T5 (Blackmores 8,69M, trước abstain) và 11/25 (75.697.557, trước unanswerable), dev_004 gạch
  đã chở tới hôm nay 133→39 (cắt D), dev_004 hạn nợ 1015→152, dev_012 lượt xe thứ 3 60→56 → 14 (bảng R: 2+1+1+1 ngày… 56 dòng / 4 thứ 3),
  dev_006 2 list 6/6 (v19 selector chọn ứng viên 1/6). **Theo luật mới**: hàng ế dev_004 6→5, dev_013 3→4 (H.unsold).
  **Lùi**: dev_003 "ví điện tử với tiền mặt lần nượt" 5/6 ra hiệu số (typo 'lần nượt' không khớp hint 'lan luot'); dev_004 "ghi ngày phải trả
  muộn hơn hôm nay" 145→2444 (5/6 quên lọc đơn đặt ≤ hôm nay — câu sibling thì ngược lại 1015→152: mẫu dao động giữa 2 quy ước);
  dev_013 voucher 12/2025 chia 2/2/1/1 (có/không X.counts, có/không 'Dùng điểm') → abstain; dev_006 "đơn trả xi ô đi" 89,67M (transfer)
  thay vì COD 12,36M (3/6 đọc thành tiền mặt; v19b đúng nhờ selector).
- Sửa generic (b35cab7, 94ddd9c; 201 test): hint hạn nợ "tới hôm nay" chỉ tính đơn đặt ≤ hôm nay rồi so due_date; 'voucher' = dòng Voucher,
  X.counts, 'vâu chơ'; 'lần nượt/lần luộc' = lần lượt; 'xi ô đi' = COD (phương thức riêng), ck/tm/ví.
- Chạy lại chỉ các shop bị ảnh hưởng (282 câu dev_003/004/013 = dm-pub21r; 111 câu dev_006 = dm-pub21s) → v21 = v20 ghi đè bằng kết quả mới.
- Học sinh 14B: job dm-s14d (adapter s14c + code mới, gộp LoRA trên Colab rồi chạy public + bộ khó, 1 job); lần 1 chết vì torchao 0.10
  (peft đòi ≥ 0.16) → gỡ torchao trước khi gộp, chạy lại 20:47.

### v21_ref27b_hints (30/10 21:20, jobs dm-pub21r/s/t, code b35cab7 → 94ddd9c → 619f4d0)
- `submissions/v21_ref27b_hints.jsonl` + `_description.txt` + `_short.txt` = v20 ghi đè bằng 3 run chạy lại (`revote.py pub21_t pub21_s pub21_r pub20_0 pub20_1`).
- Chạy lại dev_003/004/013 (282 câu, ~3 đơn vị): 5 câu đổi — 3 câu nhắm tới về đúng với 6/6 (ví/tiền mặt list, hạn nợ 145, voucher 5.880.000),
  câu hạn nợ thứ ba 2219→164 (6/6, cùng quy ước đơn đặt ≤ hôm nay), và 1 câu LÙI: "5/26 tiệm thu phí ship" 4.825.000→200.000 vì selector (3-3)
  chọn chương trình đọc "5/26" là ngày 26/5, cãi lại hint H.month(2026, 5).
- Sửa generic (619f4d0): hint thời gian ghi rõ "M/YY = THÁNG, ngày viết D/M nên ngày sẽ là 26/5; không bao giờ là ngày"; prompt selector:
  "hint thời gian là chuẩn, chương trình dùng kỳ khác là sai". Chạy lại dev_013 (57 câu): đúng 1 câu đổi → 4.825.000 (6/6).
- Chạy lại dev_006 (111 câu, hint 'xi ô đi' = COD): đúng 1 câu đổi → [12.361.000, 30.121.300] (bảng: cod 12.361.000, transfer 89.669.000).
- Kết quả: 10 câu khác v19b (v20 là 13; 3 câu lùi đã hết), 999 trả lời / 1 abstain. Mỗi run chạy lại chỉ đổi đúng câu nhắm tới ⇒ 27B ổn định
  theo mẫu (110/111 và 56/57 trùng), hint là đòn bẩy đáng tin.
- Colab: 29.6 đơn vị lúc 21:05; đang chạy dm-s14d (học sinh 14B gộp LoRA 14,77B tham số, public rồi bộ khó).

### v22_s14d_student — học sinh 14B với code v20 (30/10 21:45, job dm-s14d, code 0f1ced1 — stage dựng trước 5 hint của v21)
- Gộp LoRA s14c vào Qwen3-14B trên Colab (`merge_lora.py`, 14.768.307.200 tham số ≤ 15B), chạy public (1000) rồi bộ khó (426) trong một job
  (52′ G4 ≈ 9 đơn vị; lần 1 chết vì torchao 0.10 — gỡ trước khi gộp).
- Bộ khó: **+0.854** vs +0.704 cùng adapter với code tháng trước (Δ +0.150 ± 0.024, 66 hơn / 10 kém) ⇒ phần lớn tiến bộ từ v16→v21 nằm ở lớp
  deterministic + hint và chuyển sang 14B. So 27B h11 +0.969: −0.115 ± 0.022; thua ở "abstain: split, right sample existed" (34 câu: +0.706 vs
  +1.000) và number (+0.843 vs +0.985); control +0.975 (4 câu đúng→sai).
- Public so v21: 902 trùng, 63 khác (46 number, 7 list, 4 percent, 3 string, 2 string→number, 1 →unanswerable), 35 abstain (16 number, 7 list…).
  Khác nhiều ở dev_004 (11), dev_014 (10), dev_006 (9), dev_008 (8), dev_013 (7), dev_012 (6), dev_003 (6); dev_007/009 trùng 100%.
  Ước LB ≈ +0.77 (giả định precision 0,948 của v21 cho câu trùng, −0,6/câu khác) — v14 học sinh cũ trùng 834 ⇒ +0.669 LB.
- `submissions/v22_s14d_student.jsonl` + `_description.txt` + `_short.txt`. Revote offline không cứu câu nào (abstain của 14B là chia phiếu thật).
- Tiếp (hết ~20 đơn vị Colab): (1) chưng cất lại từ tr16 + h7–h11 (code mới, 3000 câu) ≈ 33 đơn vị — chờ user nạp Colab; (2) Docker với
  model gộp (cần máy ~60 GB đĩa); (3) soi 63 câu khác giữa 14B và 27B để tìm thêm luật generic (14B hay sai ở đâu, hint ở đó).

### Lỗi hệ thống của 14B so với 27B trên public (30/10 22:00–22:30, commit 58fe339) → chạy lại học sinh = v23 (job dm-s14e)
- Soi 63 câu khác + 35 abstain của v22 bằng chương trình của 27B (`runs/s14d_pub` vs `runs/pub2x`). Nhóm lỗi lặp lại của 14B:
  1. **Tên hàng so bằng `==` với chữ gõ trong câu** ("Đậu phụ rán giòn" ≠ "Đậu phụ rán giòn (phần)") ⇒ 0 ⇒ cổng chặn ⇒ abstain (≥ 6 câu
     dev_008/010/014, cả 6 mẫu cùng lỗi). 27B dùng `H.find_names`. Sửa generic trong executor: đáp án 0/rỗng + literal không có trong
     cột tên ⇒ lỗi `LiteralMismatch` kèm giá trị thật ⇒ đi đường sửa lỗi thường (không cần --verify; test_verify cập nhật).
  2. `H.purchase_spend(N, p)` bị dùng như bảng theo NCC ⇒ AttributeError cả 12 lượt (3 câu "ncc nào nhiều tiền nhất") → hint "Which supplier".
  3. `H.stock_at` gọi cho mọi sản phẩm ⇒ lỗi ("tồn kho tính giá vốn", 2 câu) → `H.stock_all(L, N, day, K)` + hint giá trị tồn.
  4. "th7, th8, th9/2025" ⇒ 14B lấy th7, th8 của năm nay (hint thời gian liệt kê month_no_year) → hint thời gian gộp cả dãy về một năm
     (2 câu dev_003/008/013); "đầu năm đến hnay" không khớp year_to_date → mở rộng.
  5. "đơn có tiền hàng từ X trở lên" đếm dòng L thay vì đơn O.goods_total (3 câu) → hint; "sp nào lãi gộp nhiều nhất" trả số tiền (2 câu)
     → hint trả tên; "mỗi nhóm bao nhiêu" (tuổi nợ) chia list/table (4 câu) → thêm vào hint list.
  Còn lại: thiếu hint của v21 (hạn nợ 2444, COD, voucher âm: 8 câu — v23 có), và lỗi riêng của model (bỏ lọc size "số 4", Air Blade,
  dòng máy, thu máy cũ) chưa có luật.
- 27B v21 chưa chạy lại với 58fe339 (các câu liên quan 27B đã đúng; còn ~21 đơn vị, ưu tiên học sinh).

### v23_s14e_student — học sinh 14B với code 58fe339 (30/10 22:55, job dm-s14e, 53,6′ G4, còn 11,9 đơn vị)
- Bộ khó 426 ghép cặp với v22: **+0.892** vs +0.854 (+0.038 ± 0.017; 17 hơn / 9 kém; set:hard +0.748 → +0.814; control +0.975 → +0.980,
  không mất câu nào). Nhóm tăng đúng như dự đoán từ soi lỗi: `abstain: split, right sample existed` +0.147, `khác (doanh thu, số đơn, top-k)`
  +0.143, `type:list` +0.156, `type:string` +0.429, `kênh / thanh toán` +0.273. So với 27B h11: −0.077 ± 0.020 (v22: −0.115).
- Public: 1000 câu, 978 trả lời / 22 abstain (revote cứu 3). Trùng v21 **925**/1000 (v22: 902), khác 53. Ước LB thô ≈ +0.80.
- 74 câu đổi so với v22 (soi từng câu với chương trình 27B): **38 về đúng đáp án 27B** (hạn nợ 2444→145, đơn ≥ X tiền hàng, NCC nào, tuổi nợ 3 nhóm,
  tháng 7-8-9/2025 cùng năm, giá trị tồn 72 tỷ→102 triệu, tên món có "(phần)", lãi gộp trả tên…), 20 trung tính (abstain↔khác), **16 rời đi**:
  - 3 câu **phí ship bị đổi dấu** (cả 6 mẫu `-X.amount.sum()`): hint voucher của tôi (94ddd9c) viết "mọi dòng X âm" — thật ra voucher/điểm âm,
    phí ship dương; 27B bỏ qua ghi chú sai, 14B tin. → `X.loc[m,'amount'].abs().sum()` (ce58cfe).
  - 7 câu bộ chọn split-vote của 14B chọn nhóm ít phiếu (1–2 phiếu thắng 4 phiếu: lô hạn dùng, Nature's Bounty /30, nhóm máy mới + máy cũ,
    `paid` thay `order_total`…) hoặc chọn thứ tự list ngược. **Đo trên bộ khó (có đáp án)**: khi mẫu chia phiếu, bộ chọn 14B = +0 (s14e) / +0
    (s14d) so với đa số thuần +2 / +5 trên 12–15 câu; 27B: bộ chọn +11 vs đa số +3 trên 13 câu. Thay bộ chọn bằng đa số (offline, từ log):
    hard s14e +0.892 → +0.897, s14d +0.854 → +0.866; public (proxy = trùng v21) +0.871 → +0.874, s14d +0.839 → +0.837. Trong nhiễu ⇒ **giữ
    bộ chọn** (nhất quán với 27B), không thêm cờ. Revote abstain offline: hard ±0, public ±1 ⇒ giữ.
  - 2 câu revote cứu abstain nhưng sai so với 27B (thay dầu láp 389 vs 20; thợ hoa hồng cao nhất) — 3-2-1 phiếu, bộ chọn đã ABSTAIN đúng.
  - còn lại lỗi riêng của model (Tết 1 mẫu sống, "từng bên" liệt kê 5 kênh).
- 9 câu bộ khó kém đi: 4 câu tồn kho hôm nay abstain vì 5/6 mẫu gọi `H.find_names(L.product_key.unique(), tên)` (mã SP… không bao giờ khớp)
  → IndexError; s14d cũng gặp ở 2/7 mẫu nhưng đủ 3 mẫu đúng. → `find_names` trên toàn mã sản phẩm mà không khớp thì raise lỗi chỉ cách
  làm đúng (đi đường sửa lỗi) (ce58cfe). 1 câu "tính **mọi** loại đồ uống" (= tổng) bị luật "Several values" (khớp `moi loai` không dấu =
  mỗi loại) ép thành list → luật này nhìn chữ có dấu, "mọi" bị loại (ce58cfe). 209 test.
- `submissions/v23_s14e_student.jsonl` + `_description.txt` + `_short.txt`.
- Chạy lại có mục tiêu với ce58cfe (job dm-s14f, ~3–4 đơn vị): public 32 câu (7 câu hint đổi — voucher/ship dev_013, 1 câu lỗi find_names,
  25 abstain của run thô) + bộ khó 17 câu lỗi find_names; gộp bằng revote (run mới trước) → v24.

### Soi tiếp 27 câu v23 vẫn khác 27B (30/10 23:05–23:30, commit 1f47356 + 4dde4f9, 212 test) → job dm-s14g
- 27 câu v23 kế thừa khác biệt từ v22 (cả 6 mẫu đồng ý, tức là điểm mù của model chứ không phải chia phiếu). Nhóm lặp:
  1. **`m = L.counts & (type == "máy mới") | (type == "máy cũ")`** — ưu tiên toán tử: `|` gộp cả máy cũ mọi thời kỳ (top-3 dòng máy, 2 câu;
     9 câu public có mẫu mắc). → executor quét tĩnh trước khi chạy: dòng có cả `&` và `|` ngoài ngoặc ⇒ `PrecedenceError` kèm cách sửa
     (`.isin`) ⇒ đi đường sửa lỗi. Cờ `no_precedence_check`.
  2. **Trả `customer_key` thay vì tên** ("giangphuonghung") → sau khi chạy, đáp án chuỗi nằm trong O/L.customer_key (hoặc product_key) mà
     không nằm trong cột tên ⇒ `KeyAnswer` ⇒ sửa. Cờ `no_key_check`.
  3. "Dthu **tháng 5, 6, 7/2025**" (chỉ tháng đầu có chữ "tháng") không khớp luật dãy tháng → tháng 5, 6 thành month_no_year (= 2026).
     → regex cho phép số trần sau tháng đầu; test cả "th5, 6 va 7/2025".
  4. **"tại quầy" bỏ lọc kênh** (3 câu: dthu tại quầy = tổng dthu, 5.72 % vs 89.94 %) → hint "Counter / in-store sales" (L.channel 'store').
  5. **Tiền cấp đơn lấy từ L** (trade_in, order_total, paid lặp trên từng dòng ⇒ gấp đôi/ba: 6 câu điện thoại dev_011/014) → hint
     "Order-level money": tổng từ O; "khách phải trả (đã trừ bớt & máy cũ)" = O.order_total; thu máy cũ = O.trade_in. Thu hẹp sau khi thấy
     hint bắn vào "ngày phải trả" (hạn nợ) và "máy cũ bán được" (product_type) — 4dde4f9.
  6. **Giao hàng cho đơn đặt tháng M**: 14B lọc D.ts theo tháng đặt (2 câu) → hint "Delivered quantity": lấy order_id của O đặt trong kỳ
     rồi D.order_id.isin.
  Còn lại: đếm mặt hàng không bỏ dòng phí (~L.fee, 3 câu lệch 1 — prompt đã ghi, 14B bỏ qua), Air Blade không lọc model, "số 4" không lọc
  size (hint đã có), "ly" không lọc base_unit (hint có nhưng "nheiu" sai chính tả) — không sửa thêm luật.
- Job dm-s14f (32 + 17 câu, code ce58cfe) đang gộp LoRA thì dừng (mất ~1 đơn vị) để gộp với đợt hai: **dm-s14g** = 64 câu public (7 hint
  voucher/ship + 1 find_names + 25 abstain + 34 hint mới + 9 mẫu precedence) + 22 câu bộ khó (17 find_names + 5 hint), code 4dde4f9.
  Gộp bằng `revote.py ../runs/s14g_pub ../runs/s14e_pub` (run mới trước) → v24; bộ khó: ghép s14g_hard lên s14e_hard rồi hard_report.
  Còn 10,66 đơn vị trước job.

### v24_s14g_student — v23 + đợt sửa hai, chạy lại có mục tiêu (30/10 23:34, job dm-s14g 16,9′ G4, còn 7,58 đơn vị)
- 64 câu public chạy lại với code 4dde4f9, ghép lên s14e_pub (run mới thắng): **30 câu đổi, 25 về đúng đáp án 27B** (phí ship 3, tại quầy 3,
  tiền cấp đơn từ O 7, giao hàng cho đơn đặt 3, dãy tháng 1, top-3 dòng máy (precedence) 1, abstain → trả lời 7), 2 rời: q_1019063a351e
  (thu máy cũ: 3 phiếu = 27B, bộ chọn lấy nhóm 2 phiếu) và q_e0ac213834f6 (trung bình "khách phải trả" = O.order_total theo hint mới; 27B
  dùng revenue — hint có lý hơn, giữ). Trùng v21 **948**/1000 (v23 925, v22 902), 14 abstain.
- Bộ khó: 22 câu chạy lại ghép lên s14e_hard → **+0.892 = v23** (9 câu đổi: +2 −2 ±0 abstain↔sai 6). Control +0.985, không mất câu nào.
  Lộ 2 thói quen mới của 14B trên shop train: (a) tồn kho hỏi "còn mấy tuýp/lọ" trả **list [chẵn, lẻ]** `[95, 0]` thay vì số (4 câu, bộ chọn
  chọn list 3–4 phiếu) — hint tồn kho ghi rõ "còn mấy <đơn vị lớn>" = MỘT số, list chỉ khi hỏi chẵn/lẻ; (b) hint "Delivered quantity" mới
  bắn vào "tháng 8 xe đã giao mấy đợt" (đếm dòng D của đơn đặt trong tháng = 1690 thay vì 729 đợt) → hint đòi có "đặt" (lookahead đầu
  chuỗi), hint đếm đợt thêm "mấy đợt / đợt hàng". Commit 65c1b14, 213 test.
- Hint tồn kho đổi ⇒ 49 câu bộ khó + 11 câu public (đều đã trùng 27B trừ 2) đổi prompt → job **dm-s14h** (code 65c1b14) chạy lại đúng các
  câu đó để kiểm hint không lùi (≈ 3 đơn vị); public: nếu đổi thì thành v25, không thì v24 là bản cuối ≤15B.
- `submissions/v24_s14g_student.jsonl` + `_description.txt` + `_short.txt`.

### v25_s14h_student — kiểm hint tồn kho / giao hàng (31/10 00:15, job dm-s14h 29,3′ G4, còn 4,12 đơn vị — hết Colab)
- Bộ khó: 49 câu tồn kho + đợt giao chạy lại với 65c1b14, ghép lên s14g: **+0.892 → +0.918** (+0.026 ± 0.011; 6 hơn / 0 kém; control 0.985 → **1.000**).
  Nhóm `tồn kho / hộp chẵn-lẻ` +0.727 → +0.864: 4 câu `[95, 0]` → 95, 1 câu abstain (find_names) → 38, "mấy đợt hàng" 1690 → 729; 16 câu hỏi
  chẵn/lẻ thật vẫn trả list đúng. Cách 27B còn −0.052 ± 0.018 (v22: −0.115).
- Public: 11 câu đổi prompt chạy lại → 1 câu đổi (q_393267cfdee1 giá trị lô theo hạn dùng 102 triệu → 7,9 triệu = 27B). Trùng v21 **949**/1000,
  14 abstain. `submissions/v25_s14h_student.jsonl` + `_description.txt` + `_short.txt` — **bản ≤15B cuối cùng của đợt này**.
- Tổng kết chuỗi học sinh 14B cùng một adapter, chỉ đổi code/hint: v22 +0.854 / 902 → v23 +0.892 / 925 → v24 +0.892 / 948 → v25 **+0.918 / 949**.
  Colab còn 4,12 đơn vị: không đủ cho lượt chạy nào nữa (một job có mục tiêu ≈ 3–4,5 đơn vị).

### Điểm LB 31/10 sáng: v21 **+0.923**, v25 **+0.852**
- 27B v21: +0.923 (v17 +0.895 → +0.028 nhờ 5 đợt sửa generic v18–v21; 999 trả lời ⇒ ≈ 961 đúng / 38 sai, precision 0,962).
- Học sinh 14B v25: +0.852 (986 trả lời ⇒ ≈ 919 đúng / 67 sai, precision 0,932). Phép ước "trùng × (2p−1) − 0,6 × khác" cho +0.853 ⇒
  cách ước theo độ trùng với bản tham chiếu đúng tới ±0.001 (lần trước v14: ước +0.67, thật +0.669). Dùng tiếp để chọn bản không cần LB.
- Chênh 27B − 14B = 0.071 nằm trọn trong 52 câu không trùng (38 khác + 14 abstain): ≈ 42 câu 27B đúng mà 14B sai/abstain.
  Colab còn 4,12 đơn vị (một job nhắm ≤ 60 câu ≈ 3–3,5 đơn vị — đủ đúng một lần, không có đường lùi).

### Đợt soi thứ ba: 51 câu v25 ≠ v21 (31/10 sáng, code 1721eb2) — máy vast.ai A100-40GB thay Colab
- User cấp máy vast.ai (A100 40 GB, 100 GB đĩa, phiên 6 giờ). Dựng: venv + vLLM, tải Qwen3-14B, upload adapter s14c + code + data
  (780 MB), gộp LoRA trên CPU 2 phút (14.768.307.200 tham số). Chạy `run_s14i.sh`: public 1000 + bộ khó 426, 6@3 split lone caps.
- Soi 51 câu lệch (38 khác + 14 abstain; LB nói ≈ 42 câu trong đó 27B đúng), chương trình hai bên, không dùng đáp án. Họ lỗi 14B:
  - `R.counts` (R không có cột này) → 8 câu dev_012 abstain / mất mẫu. **Sửa**: R có `counts` (luôn True), ghi vào mô tả bảng.
  - Bỏ rơi điều kiện đề nêu (giá trị của cột phân loại): "sữa bột **số 4**" không lọc size_label (405 vs 44), "xe **Air Blade**"
    không lọc R.model (368 vs 61), "**vâu chơ**" cộng cả X (11,4 tr vs 5,88 tr), "máy mới" gộp cả máy cũ. **Sửa**: executor kiểm tra
    tĩnh `QualifierMissing` (giá trị cột size_label/model/product_type/group/channel/payment_method/supplier/brand có trong câu hỏi mà
    chương trình không đụng cột đó và không có literal chứa nó) → lỗi + hướng dẫn, đi đường sửa lỗi; cờ `no_qualifier_check`.
  - Đếm "mặt hàng" tính cả dòng phí (3 câu dev_008 lệch 1; "bao nhiêu ly" dev_003 6616 vs 5868). **Sửa**: `FeeLines` — L có dòng phí
    và chương trình groupby / nunique theo product mà không có `fee` → lỗi hướng dẫn `~L.fee`; cờ `no_fee_check`.
  - `.dt.month == 5` không năm (khách đăng ký mới th5/26: 43 vs 15). **Sửa**: `MonthOnly`; cờ `no_month_check`.
  - "cùng tháng năm trước" không khớp hint cùng kỳ (−94% vs −20%) → regex nhận `cung thang nam truoc/ngoai/roi`.
  - `H.pct(rate)` thiếu đối số (3 mẫu chết) → `whole=1` mặc định. Hint voucher/điểm ghi hẳn filter code (`== 'Voucher'`,
    `str.contains('điểm')`, không gõ '<n>').
  - Lỗi còn lại là ngữ nghĩa riêng (Tết 17 ngày trước, nhập trừ bán, hoa hồng thợ bảng, xe ≥ 2 lần = phiếu có thu tiền…) — không
    có luật generic an toàn.
- Nhiều câu lệch nằm ở run s14e_pub (code 58fe339, trước KeyAnswer / PrecedenceError) chưa được chạy lại (khách trung thành
  "giangphuonghung", Zalo OA PrecedenceError) ⇒ chạy lại **toàn bộ** public trên vast.ai thay vì nhắm.
- Bộ chọn split-vote của 14B trên public (so 27B): 35 câu rẽ nhánh, 7 câu đổi so đa số: 3 về đúng 27B / 3 rời / 1 không đổi ⇒ ±0,
  khớp đo trên bộ khó → giữ nguyên.
- Hint diff: 16 câu public / 11 train đổi prompt (voucher/ship dev_013 + câu "cùng kỳ" chỉ đổi nhãn cụm từ). 218 test.

### v26_s14i_student — chạy lại toàn bộ public + bộ khó trên vast.ai A100 (31/10 07:20 UTC, code 06b7571)
- Hai lỗi môi trường trước khi có kết quả: (1) venv kéo **pandas 3.1** → cột tiền ở dạng text, 1160 TypeError, doanh thu gấp 2–3 lần
  vì dedup hỏng → ghim `pandas==2.3.2 numpy==2.2.6` (Dockerfile cũng ghim, 62bebc1); (2) `_zero` trong executor so số numpy với `[]`
  → numpy ≥ 2.2 ném ValueError → mọi đáp án float abstain → sửa (e7ba664, có test). Mất ~25′ máy.
- Check `QualifierMissing` bắt nhầm nhóm 'trà' (name_key 'tra' = "trả nợ") ở 10 câu dev_003 + 3 câu bộ khó → giá trị một từ ngắn
  (< 4 chữ) không tính (06b7571); chạy lại đúng các câu đó, 10/10 public phục hồi (9 trùng 27B). Các lần bắn còn lại đều đúng:
  Số 4 / Số 2 / Size L (size_label), Air Blade / SH Mode (R.model), FeeLines ×4 (dev_008 "mặt hàng trong ≥ N đơn"), MonthOnly
  (khách đăng ký th5/26) — tất cả về đáp án 27B.
- Public: run thô 929 trùng / 30 abstain; ghép với run cũ (revote, run mới trước) = **v26**: trùng v21 **967**/1000, 9 abstain;
  21 câu về 27B (sữa bột số 4/2, Air Blade, voucher, dùng điểm, máy mới, thu máy cũ, dầu láp, bảo hành %, khách trung thành,
  mặt hàng ≥ N đơn ×3, cháy hàng, cùng tháng năm trước, Tết 17 ngày (dev_006)…), 2 rời (Tết 17 ngày dev_003 mẫu lẻ; "bỏ phụ kiện"
  5/6 ra 100 %). Ước LB theo độ trùng ≈ **+0.88** (v25: ước +0.853, thật +0.852).
- Bộ khó chạy lại toàn bộ: **+0.920** (v25 +0.918; 10 câu đổi, đều nhiễu chia phiếu 3–3; control 1.000). 27B −0.049 ± 0.018.
- `submissions/v26_s14i_student.jsonl` + `_description.txt` + `_short.txt` — **bản ≤15B cuối của đợt này**.
- Đang chạy tiếp trên cùng máy: 27B FP8 (Qwen3.8-27B-FP8) toàn bộ public với code 06b7571 → ứng viên v27 tham chiếu.

### 27B trên vast.ai (pub27i, 07:34–09:30 UTC, code 06b7571) — không thay v21
- A100-40GB chỉ chứa 27B-FP8 với context 20.480 token (KV fp8, eager, 8 yêu cầu song song, ~7 câu/phút): **109 câu dev_006**
  (schema nhà thuốc dài) bị 400 vì prompt vượt context → abstain; ghép với các run cũ của v21 (`scripts/revote.py pub27i pub21_t
  pub21_s pub21_r pub20_0 pub20_1`) = `submissions/v27_ref27b_vast.jsonl`: trùng v21 **997**/1000, 1 abstain, chỉ **2 câu đổi**,
  cả hai do hint mới của tôi: (1) dev_013 "vâu chơ" 5,88 tr → 7,16 tr (6/6 cộng cả dòng 'Dùng điểm' vì hint liệt kê
  "vouchers = …, points = …") — **hồi quy**, sửa lại chữ hint: mỗi loại tính riêng, chỉ cộng khi đề nêu cả hai; (2) dev_014
  "trung bình mỗi đơn khách phải trả" 4.353.551 (revenue) → 4.259.801 (order_total, hint "Order-level money", = v26).
- Kết luận: code mới không đổi đáp án 27B ở 887 câu chạy được; **giữ v21 làm tham chiếu**, không nộp v27 (2 câu khác nhau không
  kiểm chứng được mà không dùng LB để dò). 103 câu đầu trùng 100 %.
- Bài học máy 40 GB: 27B-FP8 cần ≥ 32k context cho shop schema dài → cần 80 GB (hoặc 2 GPU) để chạy lại toàn bộ 27B.
- Kiểm tra lại hint voucher đã sửa chữ bằng học sinh (s14j_pub, 7 câu dev_013 mà prompt đổi, vast.ai 10:21 UTC): 7/7 ra **đúng y v26
  và v21** (6/6 phiếu) ⇒ v26 giữ nguyên, hint mới không làm học sinh lệch.

### Điểm LB 31/10 trưa: v26 **+0.883** (ước theo độ trùng +0.88 — khớp lần thứ ba)
- Học sinh 14B: v25 +0.852 → v26 **+0.883** (+0.031 nhờ đợt soi ba; 991 trả lời ⇒ ≈ 937 đúng / 54 sai, precision 0,946). Cách 27B v21 (+0.923) còn 0.040,
  nằm trong 33 câu không trùng (24 khác + 9 abstain). Tiếp theo (theo user): đẩy 27B tham chiếu lên tối đa trước, 14B để sau.

### Đợt 27B trên box vast.ai thứ hai (31/10 10:35 UTC →, A100-40GB, ssh9:23430) — mục tiêu: đẩy tham chiếu 27B lên tối đa
- Dựng lại từ đầu 17′ (venv + pandas 2.3.2 ghim + tải Qwen3.8-27B-FP8 28 GB + upload code/data 292 MB).
- **27B-FP8 chạy được context 32k trên 40 GB**: `--max-model-len 32768 --gpu-memory-utilization 0.90 --max-num-seqs 8
  --max-num-batched-tokens 4096 --kv-cache-dtype fp8 --enforce-eager` (KV ≈ 130k token) ⇒ dev_006 không còn bị 400. Ở 0.97 engine chết
  CUDA OOM sau ~1 phút tải thật (hai lần: bộ khó rồi public), predict.py ghi abstain cho mọi câu còn lại trong vài phút — mất 15′.
- Soi 10 câu bộ khó 27B chưa đúng (h11, nhãn train) trước khi có run mới → 4 sửa generic (c058098, 04321a7, e647858, 0794cea; 222 test):
  1. **Liệt kê hàng theo hạn dùng**: rulebook §9 xếp theo *hạn sớm nhất của mặt hàng*, 27B 5/6 mẫu `sort_values('product_key')`
     (2 câu bộ khó sai; public có 1 câu dev_006 cùng dạng, v21 cũng xếp theo mã) → hint lô/hạn dùng ghi hẳn cách xếp.
  2. **"tinh moi loai do uong"** không dấu = tính *mọi* loại (một số; train 3/3 là số), luật "Several values" đang coi là *mỗi* loại → list
     → chia phiếu abstain. Luật: "tinh (ca|het|tat ca|toan bo)? moi loai" = mọi; "A va B moi loai bnhiu" vẫn là mỗi.
  3. **Telex rơi thành chữ** ("tới heets hnay" = hết hôm nay): 27B đọc 'Heets' là tên sản phẩm (7/8 mẫu chết find_names) → `_CHAT` chuẩn hoá
     + dòng "Chat typing: 'heets' = 'hết'" trong hint (cả cungf/nawm/quys/thangs; public có 2 câu "thangs").
  4. **Cổng chặn 0**: 4 câu bộ khó đáp án thật là 0 ("mấy mặt hàng ế" = 0, tăng giá đổi 0,0 %) — 27B 6/6 ra 0 nhưng bị cổng bỏ (h10, h11:
     0 đồng thuận đúng 4/4, chưa lần nào sai). Public chỉ 1 câu bị (q_9ee4a6de0ca1, abstain duy nhất của v21: kệ điện thoại tháng 1/2026
     bán 0 đồng). Cờ `--zero-unanimous`: giữ 0 khi ≥ min_votes mẫu cùng ra 0 và không mẫu nào ra khác (mặc định tắt).
  Hai câu "tm" = tiền mặt đã được hint 94ddd9c (sau h11) xử lý. Còn lại cần run mới để soi.
- Đang chạy `pub28` (code 0794cea, 6@3 split lone caps zero-unanimous): bộ khó 426 rồi public 1000; dự kiến xong ≈ 14:30 UTC.
- **pub28_hard** (12:02 UTC, 58′): **+0.988** (h11 +0.969: +0.019 ± 0.012; 9 hơn / 2 kém; control 1.000, không mất câu nào). Nhóm:
  `gated zero/empty` +0.896 → **1.000** (cờ zero-unanimous: 4 câu 0 về đúng + 1), `weak majority` +0.636 → 1.000, `hạn dùng / lô`
  +0.600 → 1.000 (xếp theo hạn), type:list +0.812 → 1.000. Còn 3 câu: "mặt hàng **ees**, bán ko dc món nào" (6/6 đếm hàng *bán được*
  = 59; hint ế không bắt "bán ko dc món nào" đảo trật tự, "ees" không được hiểu), "**mấy phần** topping trân châu" (4/6 trả %
  0,56 thay vì 164 phần; train 2/2 câu "mấy/bao nhiêu phần X" là số), "tinh moi loai" vẫn chia phiếu 2-2-… (hint mới chưa đủ).
  → 61eae0a: telex ees/trawm/mawtj, hint "mấy phần X" = số phần, mẫu "bán ko dc món nào" (223 test). Public chỉ 2 câu đổi prompt
  (phần trawm, bao nhiêu phần — v21 đã đúng dạng) → chạy lại nhắm sau public.
- **pub28 public** (12:03–14:17 UTC, 1000 câu, ~7,4 câu/phút) + **pub28c** (13 câu: 11 câu bộ chọn can thiệp + 2 câu đổi hint, 7′) + 2 câu bộ khó
  → bộ khó **+0.998** (chỉ còn "tinh moi loai" chia phiếu). Ghép = `submissions/v28_ref27b_32k.jsonl`: trùng v21 **995**/1000, 999 trả lời.
  4 câu khác v21: (1–2) dev_006 hai list hạn dùng cùng tập, đổi thứ tự theo hạn sớm nhất (rulebook §9) — tin; (3) dev_014 "trung bình mỗi
  đơn khách phải trả" = order_total (hint "Order-level money", như v26/v27) — tin; (4) dev_004 "chở đi bao nhiêu thùng gạch": 4/6 mẫu 39
  (base_unit thật = thùng, run v21 in ra `Base unit: ['thùng']`), bộ chọn chọn 2 mẫu chia 8 → 4 vì tin chữ "thùng 8 viên" trong tên hàng,
  kể cả sau khi thêm vào prompt bộ chọn "sự thật về dữ liệu chỉ lấy từ output/profile" (40df0df) — **nghi sai 1 câu**. Đo bộ chọn trên bộ khó
  theo số phiếu dẫn đầu (5 run 27B): top=3 → can thiệp đúng 14 / abstain 1 (rất lợi); top=4 → can thiệp đúng 3 / sai 2, giữ sai 4 (≈ hoà).
  Public có 3 câu top=4 bị can thiệp (2 câu v21 cũng vậy) ⇒ không đổi luật tuyến (đổi sẽ lật 2 câu không kiểm chứng được để sửa 1).
- **Lone 1/6**: câu duy nhất 27B quyết bằng 1 mẫu (q_9ee4a6de0ca1, 5 mẫu lỗi tìm tên) lấy nhầm "Dây đeo điện thoại" (280.000); học sinh
  có 3 câu 1/6 đều khác 27B, 1 câu 2/6 trùng → lone cần ≥ 2/6 (83d681d); áp offline cho v28 → abstain như v21.
- Kết luận: mã mới đưa bộ khó (train, có nhãn) từ +0.969 lên +0.998 nhưng public 27B gần như không đổi (995/1000) — các lỗi còn lại của
  27B trên public (~38 câu theo LB) là loại không bắt được bằng luật từ train; muốn đi tiếp cần nhãn mới (model lớn hơn qua API, M2) hoặc
  soi tay theo shop. Box còn ~2 h: dành cho học sinh nếu user muốn (tải Qwen3-14B + adapter ≈ 25′, public + bộ khó ≈ 55′).

### Điểm LB 31/10 tối: v28 **+0.927** (v21 +0.923) — tham chiếu 27B mới
- +0.004 = 4 câu đổi đều về đúng? Không chắc từng câu: +0.004 ≈ 2 câu sai→đúng (hoặc 3 đúng, 1 sai→… không: mỗi câu sai→đúng = +0.002,
  đúng→sai = −0.002; +0.004 = {2 lên, 0 xuống} hoặc {3 lên, 1 xuống}). Hai list hạn dùng xếp theo luật §9 gần như chắc là 2 câu lên.
- 999 trả lời ⇒ ≈ 963 đúng / 36 sai (precision 0,964). Phần còn lại không nhìn thấy từ train: cần nhãn mới (M2 API) hoặc soi tay theo shop.
- Từ đây ước độ trùng của học sinh tính theo **v28**.

### Soi tay vòng ba trên public (31/10 tối, không nhãn) + thử M2
- Quét chương trình cuối của 27B (pub28): 9 câu đọc bảng thô `T[...]` (giá trị tồn theo giá vốn danh mục ×3 shop, hoa hồng thợ ×5 dev_012,
  khách thành viên mới) — đều đúng luật rulebook §5 / README; 6 câu chia đơn vị (tăng giá, % — đúng), 6 `str.contains` (phí ship / dùng
  điểm — đúng hint), 1 dò tên mờ (q_9ee4a6de0ca1 đã abstain). Quét kiểu đáp án theo chữ hỏi (bảng/%/ngày/list/ai): 20 cờ, toàn báo động
  giả ("tháng nào" = date YYYY-MM đúng quy ước). ⇒ **không còn lỗi hệ thống nhìn thấy được từ ngoài**; 36 câu sai còn lại cần nhãn.
- M2 thử 10 câu public với deepseek/deepseek-v4-pro-0813: key OpenRouter có nhưng **tài khoản 0 credit** (402, đủ 649 token) → chờ user nạp.
  Kế hoạch khi có tiền: thử 10 câu (1 mẫu) đo chi phí thật, rồi cả 1000 câu public 1 mẫu (ước $10–20, prompt ~10k token/câu), so với v28,
  soi các câu khác nhau → sửa luật tổng quát → chạy lại nhắm bằng 27B.

### M2 — kiểm toán public bằng DeepSeek V4 Pro (31/10 đêm, $2,60, `runs/api_ds4_pub`)
- Thử 10 câu: $0,03 (prompt ~18k token/câu nhưng 97 % trúng cache). Chạy cả 1000 câu, 1 mẫu, min-votes 1 (`scripts/api_eval.py
  --max-usd 25`): 991 lần gọi, **$2,598**, ~45 phút. So với v28 (`scripts/api_diff.py`): **trùng 963**, cùng unanswerable 19, **khác 14**,
  API abstain 4. Đọc 14 câu khác (chương trình cả hai bên):
  - DeepSeek sai / v28 đúng (9): bỏ cổng unanswerable (trả lại "vì gọi nhầm món", huỷ "vì giao trễ", kênh bán — dữ liệu không ghi lý do/kênh),
    "nhập về trừ bán ra" chỉ tính bán, bỏ `~L.fee` khi tính tổng (hint tổng doanh thu gồm phí), đếm khách nợ không khớp H.debt_at,
    đếm IMEI theo cột phone thay vì imeis, một câu đếm dòng thay vì cộng qty_base (q_32b653051a42, 58 vs 59 — chưa quyết được).
  - DeepSeek đúng / v28 sai (2, đều là **bộ chọn can thiệp phiếu 4-2**): q_cf2c969d8471 thùng gạch (4 mẫu 39, bộ chọn chọn 2 mẫu chia 8
    vì tin tên hàng), q_b621b30b4b22 "Th nay khách trả nợ" (4 mẫu this_month 1.368.009, bộ chọn chọn today 177.348 — đọc "th nay" = hôm nay
    dù hint thời gian nói tháng này).
  - Chưa rõ (3): hai câu % lệch 0,04 điểm, một câu tồn.
- Thử đổi luật tuyến bộ chọn "phiếu 4-2 là quyết định" (`others*2 > lead`): đã viết + test, rồi **hoàn tác** vì bằng chứng hoà —
  public có 3 câu 4-2 bị can thiệp: 2 sai ở trên nhưng q_42f82d1abde5 "số đơn ca chiều so ca sáng" bộ chọn ĐÚNG (4 mẫu tính doanh thu,
  bộ chọn lấy 2 mẫu đếm đơn); bộ khó: 4-2 can thiệp đúng 3 / sai 2. Tổng 4 đúng / 4 sai ⇒ đổi luật không có lợi kỳ vọng.
  Hai lần sai đều là bộ chọn **tự suy diễn ngược hint** (hệ số đơn vị từ tên hàng, "th nay"); dòng prompt 40df0df nhắm đúng lỗi này
  nhưng pub28c chưa chạy lại với nó cho 2 câu này ⇒ việc tiếp khi có GPU: chạy lại 7 câu 4-2 của public (≈ 3 phút 27B) và đo.
- Box vast.ai thứ hai hết hạn trước 16:05 UTC (23:05 VN), sớm hơn ước 16:33 — không kịp chạy lại. **v28 vẫn là tham chiếu 27B.**
- Kết luận M2: kiểm toán bằng model lớn hơn tìm được 2 lỗi thật trên 1000 câu với $2,6 (chi phí thấp vì prefix cache), cả hai cùng
  một cơ chế (bộ chọn ở phiếu 4-2). DeepSeek tự nó kém hơn 27B+luật (9 sai / 14 khác) nên không dùng làm "nhãn", chỉ dùng để khoanh câu.

### Box vast.ai thứ ba (31/10 23:18 → ) — v29 27B, rồi học sinh 14B
- A100-PCIE-40GB mới (ssh2:36134). Dựng lại từ đầu 22′ (pip 4′, tải 27B 17′ — chậm lúc đầu vì upload adapter 491 MB cùng lúc).
- **pub29** (11 câu public bộ chọn từng tuyến, prompt 40df0df): thùng gạch **6/6 = 39** (v28 chọn 4 — lỗi thật đã sửa generic);
  "Th nay khách trả nợ" vẫn 177.348 (3-3, bộ chọn chọn hôm nay, nói hint "thang nay → this_month" là parse nhầm).
  ⇒ prompt bộ chọn thêm: hint thời gian không bao giờ là thứ để sửa (5d457a4). **pub29b** (11 câu public + 11 câu bộ khó tuyến):
  "Th nay" vẫn hôm nay (bộ chọn lặp y nguyên lý lẽ); bộ khó 11/11 = 11/11 (không hồi quy, không lợi). Giữ prompt.
- Nhiễu giữa run: q_42f82d1abde5 "so don ca chieu cao hay thap hon ca sang %" pub28c 4 revenue/2 count → bộ chọn chọn count;
  pub29 4 count; pub29b **5 revenue** (không tuyến → sai). Train có 117 câu "số đơn", public 6 câu cùng mẫu, 5 câu kia 6/6 đếm đơn.
  ⇒ hint generic: "số đơn" trong câu so sánh / % vẫn là SỐ đơn (7e1c2cb). **pub29c** (6 câu mẫu đó): 6/6 đếm đơn cả 6 câu.
- `submissions/v29_ref27b_sel.jsonl` = newest-wins pub29c > pub29b > pub29 > pub28c > pub28 (+ lone offline): 999 trả lời / 1 abstain,
  **trùng v28 998/1000**, đổi đúng 1 câu (thùng gạch 4 → 39). Ước LB **+0.929**. Bài học: đòn bẩy API ($2,6) sửa được 1 câu chắc,
  1 câu không sửa được bằng prompt (model tin "th nay" = hôm nay cả khi sinh lẫn khi chọn).
- Sau đó box chạy học sinh 14B (Qwen3-14B + LoRA s14c gộp) với code 7e1c2cb: public + bộ khó → v30 (ước ≈ v26 +0.883 + vài câu).

### Điểm LB 01/11 ~01:00: v29 **+0.929** (ước +0.929 — khớp; v28 +0.927, v21 +0.923)
- 999 trả lời ⇒ ≈ 964 đúng / 35 sai. Ba bản 27B liên tiếp chỉ nhích +0.002 mỗi lần: 35 câu sai còn lại không thấy từ train (+0.998)
  và chỉ lộ 2 câu qua DeepSeek. Đòn bẩy lớn hơn cho điểm CUỐI (phải ≤ 15B) là khoảng cách học sinh ↔ 27B: 0.046 ≈ 23 câu nhìn thấy
  được bằng cách so chương trình hai bên (đã cho +0.03/đợt).

### M2 lần hai — Qwen3.8-2.4T (01/11 00:40–01:20, $6,05, `runs/api_q24t_pub`) + thử luật "đúng hàm thời gian"
- Endpoint từ chối tắt reasoning (400) → `api_eval.py --reasoning low --max-tokens 4000` (ccaab12). $0,007/câu; trần $6 dừng ở
  **836 câu** (148 câu cuối, dev_012–014, abstain vì hết trần). So với v29: **trùng 829/830** câu trả lời, cùng unanswerable 21,
  khác đúng **1 câu**: "Th nay khách trả nợ" = 1.368.009 (tháng này — trùng DeepSeek và hint); câu 27B abstain (Kệ điện thoại) 2.4T trả 300.000.
- Kết luận quan trọng: model lớn gấp ~90 lần, cùng pipeline (bảng chuẩn + hint + luật) cho **cùng đáp án** với 27B ở 829/830 câu ⇒
  ~35 câu sai còn lại của 27B trên public phần lớn KHÔNG phải do model yếu mà do **lớp deterministic / hint / cách hiểu luật** của tôi
  (hoặc nằm trong 164 câu 2.4T chưa chạy). Soi tay theo README shop vẫn là đòn bẩy, nhưng ba vòng chưa thấy; cần góc nhìn khác
  (so với cách chấm: làm tròn, kiểu, alias).
- Thử luật tĩnh "chương trình phải gọi đúng hàm thời gian mà hint nêu" (bắt "th nay" → today): đo offline trên bộ khó có nhãn
  (pub28_hard_all, 1139 mẫu): luật bắt 15 mẫu, **14 đúng / 1 sai** (các câu "đến hết ngày X" dùng H.up_to / H.day hợp lệ) ⇒ luật có hại,
  **bỏ**. "Th nay" để nguyên (không ép tay).

### Học sinh 14B với code mới (s14j + s14k, 01/11 00:30–01:40) → v30 ≈ v26
- s14j (public 1000, 40′): 975 trả lời / 25 abstain, trùng v29 **957** (v26 trùng 27B 967). Soi 25 abstain + 18 khác: lỗi học sinh
  phần lớn **lặp lại các họ đã biết**: đọc file thô (DanhSachTho.xlsx, pos.sqlite) thay bảng chuẩn, `& |` không ngoặc (PrecedenceError
  3–5 mẫu/câu ở dev_013/014), IndexError khi dò tên rỗng, công thức map mã hàng trong hint hạn dùng không chạy được với học sinh
  (P không có product_code; L.set_index trùng khoá), "17 ngày trước Tết" lấy 17 ngày TRONG Tết, bỏ qua hint lãi gộp (coi là trả góp).
- Sửa generic 2 hint (ffa26ca), chạy lại 43 câu lệch (s14k, 8′): 9 câu về trùng 27B (6 từ abstain), 16 vẫn abstain, 14 vẫn khác.
  **v30 = s14k đè s14j**: 985 trả lời / 15 abstain, trùng v29 **967**/1000, trùng v26 974 ⇒ ước LB ≈ **+0.88** (= v26). Không hơn v26.
- Kết luận: khoảng cách học sinh ↔ 27B (~0.046) là **năng lực model** (không theo hint, crash ở thao tác cơ bản), không phải lớp luật.
  Adapter s14c học từ trace 27B t38 (code cũ, prompt cũ, 1749 ví dụ). Đòn bẩy còn lại cho bản ≤15B: **chưng cất lại** với prompt hiện
  tại + trace 27B code mới. Box còn ~3,5 h: dùng để 27B viết trace train với code mới (`t29_train`, ~36 câu/shop × 30 shop ≈ 1000 câu,
  không trùng bộ khó) làm dữ liệu cho SFT ở box kế tiếp (sft ≈ 3,3 h A100 + đo 1 h).
- Bộ khó học sinh code mới (s14j_hard, có nhãn): **+0.932** so s14i (v26) +0.920, Δ +0.012 ± 0.010 (bộ khó +0.027, control 199/200)
  ⇒ v30 ít nhất không kém v26; public ước ≈ +0.88–0.885.

### Box vast.ai thứ tư (01/11 01:45 → 07:15 VN, ssh5:36520, A100-SXM4-40GB) — chưng cất lại học sinh: mạng hỏng + 40 GB không đủ
- Mạng box hỏng: pip đọc pypi timeout (65′ không cài được gì), files.pythonhosted bị bóp còn 17 KB/s, upload laptop→box 30–60 KB/s và
  proxy ssh reset mỗi ~30′ (tar 313 MB đứt 2 lần → chia mảnh 15 MB + scp thử lại, 13 mảnh mất 75′). Lối thoát: HF 8–17 MB/s (tải
  Qwen3-14B 60′), mirror **pypi.tuna.tsinghua.edu.cn** 12 MB/s (pip 8′). ⇒ Bài học: 5′ đầu mỗi box đo curl HF + wheel pypi + scp 15 MB
  hai chiều; dưới 20 MB/s / 300 KB/s thì đổi box ngay (ghi memory).
- Dữ liệu SFT với prompt hiện tại (t38_0/t38_1 + 3 run bộ khó code mới, 1 ví dụ/câu): 377 ví dụ giữ (từ 2.1k có), p50 41k ký tự
  (~13k token), max 60k. Train bf16 + LoRA r32 ở max-len 28000 → **OOM** ở loss (logits fp32 28k×152k = 7,5 GB trên 37 GB đã dùng);
  max-len 16000 (272 ví dụ) vẫn OOM ⇒ s14c trước đây train được vì Colab cấp A100 **80 GB**; card 40 GB không tải 14B bf16 + ví dụ 13k token.
- Sửa generic trong `scripts/sft_train.py` (2f7d395, fb30dd7, test CPU `test_sft_train.py`): `--loss tail` (mặc định; logits chỉ cho
  đoạn code được train — giá trị bằng loss gốc, test bằng Qwen3 tí hon), `--quant 4bit` (QLoRA nf4, base 9 GB; adapter gộp vào base bf16
  bằng merge_lora.py), autocast bf16 quanh forward (QLoRA đẩy norm lên fp32 → sdpa rơi về kernel math, ma trận attention 16k×16k = 36 GB OOM).
  Với ba sửa đó 4-bit + 16k token chạy được trên 40 GB (38 GB dùng, GPU 100%) — s14l: 272 ví dụ, 1 epoch, bắt đầu 22:45 UTC.
- **s14l bộ khó (426, có nhãn, so cặp với s14j = adapter s14c + code mới): +0.857 vs +0.932, Δ −0.075 ± 0.023** (control 200 câu:
  0.950 vs 0.995, 3 câu đúng → sai); đổi 48 câu: 28 đúng → abstain, 10 đúng → sai, 6 sai → đúng. Oracle 0.96 vs 0.99 ⇒ học sinh 4-bit
  272 ví dụ viết ít chương trình đúng hơn (nhiều abstain), dù nhóm "chọn sai mẫu" khá hơn (+0.30/20 câu). **Không dùng s14l**; adapter giữ ở
  `runs/sft_s14l/adapter` (bf16) làm mốc. Kết luận: chưng cất lại cần ĐỦ dữ liệu (≥ 1700 ví dụ, cả ví dụ dài 16–28k) ⇒ box 80 GB bf16 28k
  (~6,8 s/ví dụ, 4 h) hoặc 40 GB `--quant 4bit --max-len 28000` (~20 s/ví dụ ⇒ 2 box). 272 ví dụ ngắn + 4-bit là bước lùi so với s14c.
- Mạng box: tải về laptop ~500 KB/s (adapter 190 MB nén: 6′) trong khi gửi lên chỉ 30–60 KB/s — kéo kết quả về được, đẩy dữ liệu lên là nút thắt.

### Box vast.ai thứ năm (01/11 09:00 → ~15:00 VN, ssh1:35894, A100-PCIE-40GB) — pub31: tham chiếu 27B với code 139850d
- Mạng: HF 43 MB/s, pypi 119 MB/s; ssh proxy 1 luồng 30 KB/s nhưng **5 luồng scp song song** đẩy 184 MB trong 1′ (md5 từng mảnh:
  1 mảnh bị cụt). Dựng xong 10′ (27B tải < 1′, có cache ở host). Server bật trước khi upload xong.
- **pub31** (1000 câu public, 4,5 h, 8 workers): **trùng v29 998/1000**. Hai câu khác: q_20b7bbf203c7 (bảng hoa hồng) chỉ đổi tên cột
  `Thợ/Hoa hồng` → `tho/hoa_hong`, giá trị y hệt — `_table_eq` so theo tên rồi theo vị trí nên chấm như nhau; q_569dcd86abb4 ("trung bình
  mỗi thứ Tư sửa mấy lượt xe", v29 13.5 từ 6/6 mẫu) lần này 3/6 mẫu ra 0.0 vì `d in daily_counts.index` so Timestamp với `date` (gate
  'zero answer' loại), còn 2 phiếu 13.5 / 1 phiếu 10.8 ⇒ lead < 3 ⇒ abstain. Nhiễu lấy mẫu, không phải hồi quy code; luật ghép
  "run mới nhất có trả lời thắng" giữ 13.5.
- **Bộ khó 426 câu (pub31_hard): +1.000** (pub28_hard_all +0.998; 1 câu abstain → đúng, control 200/200). 3 hint mới (ffa26ca) không
  đổi câu nào của 27B trên public (10 câu hạn dùng, 3 câu "17 ngày trước Tết" đã đúng từ trước, 6 câu "số đơn" vẫn đếm đơn).
- Kết luận: tham chiếu 27B **bão hoà ở +0.929** với lớp luật hiện tại — chạy lại không sinh thay đổi; muốn tăng cần tín hiệu mới
  (kiểm toán 164 câu dev_012–014 bằng 2.4T ≈ $1,1, hoặc soi tay). Không có v31 (sẽ trùng v29). Giờ còn lại: 27B viết trace train code
  mới `t31_train` (36 câu/shop, seed 31, không trùng bộ khó) cho lần chưng cất sau.
- Box tắt ~08:10 UTC (15:10 VN, đúng 6 h sau khi thuê). `runs/t31_train`: **366 câu train** có trace 27B code mới (6 mẫu/câu, 36 câu/shop,
  không trùng bộ khó) đã về máy — cộng với t38_0/t38_1 (code cũ) + 3 run bộ khó làm dữ liệu cho lần chưng cất sau trên box 80 GB.

### Ghi log đầy đủ + sao lưu (01/11 16:30–17:20 VN, work/PROMPT_LOGGING.md) — không đổi đáp án của pipeline
- **Adapter s14c** (trọng số v22…v26/v30, bản ≤15B tốt nhất) tìm thấy 3 bản giống nhau (`../_stage_tr/runs/sft_s14c/adapter`,
  `../_stage_s14/adapter`, `../_stage_v/adapter`): adapter_model.safetensors 513.877.864 byte, sha256 `941a344c…edee`,
  adapter_config.json sha256 `b5fa38a9…43ec`. Chép vào `models/adapters/s14c/` (+ train.log, data_counts.txt, SHA256SUMS; git-ignore)
  và ghi `models/adapters/MANIFEST.md` (train 30/10 Colab "G4" ≈95 GiB, Qwen/Qwen3-14B, LoRA r32/α64, 1 epoch, 1749 ví dụ t38_0+t38_1).
- **manifest.json mỗi lượt chạy** (daa7ba6, `datamate/manifest.py`): git commit/branch/dirty + file dirty (trong Docker đọc
  `BUILD_INFO.json` do Dockerfile ghi), argv, biến DATAMATE_* (tên chứa KEY/TOKEN/SECRET chỉ ghi "set"), model (`/v1/models`,
  sha256 adapter nếu `DATAMATE_ADAPTER`), phiên bản python/pandas/numpy/vllm/openai, hostname + GPU, split + số câu + `--ids` +
  sha256 rulebook/questions, giờ bắt đầu/kết thúc UTC+VN, số câu xong, phút; chạy lại nối `resumes`. 4 test (không chứa key).
- **Log đầy đủ** (d7bb882, `--full-log`, bật sẵn trong predict.sh / colab_e2.sh / colab_eval.sh / api_eval.py):
  `<run>/logs/full/<id>.json.gz` = mọi lượt gọi LLM (prompt đầy đủ — lưu MỘT lần mỗi câu, các mẫu tham chiếu qua sha256 — reply,
  seed, temperature, max_tokens, finish_reason, usage) + mọi lần chạy code (stdout/lỗi đầy đủ) + prompt/reply bộ chọn. Log chính
  `logs/q_*.json` giữ nguyên, thêm `prompt_sha256` mỗi mẫu. Ước trên 20 câu public (prompt thật + code/stdout của pub31):
  **19 KB/câu ≈ 19 MB / 1000 câu** (gzip 6) — dưới ngưỡng 300 MB nên không cần cắt gì thêm. Trong Docker: `/result/logs/full/`.
- **Sao lưu** (96c118e, `scripts/backup.py`): tar.gz của runs/ (bỏ __pycache__), submissions/, work/ (bỏ work/cache*), models/adapters/
  → `backup/2026-11-01/` = runs 237,9 MB + submissions 0,8 MB + work 22,6 MB + models_adapters 473,4 MB = **734,7 MB** + SHA256SUMS
  (1′52″). `--incremental` chỉ nén run có chữ ký (số file, byte, mtime) đổi so với `backup/last.json`. Đích đẩy lên: máy không có
  thư mục Google Drive, chưa đăng nhập Hugging Face (`hf auth whoami`: Not logged in), có OneDrive (`~/OneDrive`) — chờ user chọn.
- **Dữ liệu thiếu** (run được nhắc trong research.md nhưng không có bản local, kiểm cả `../_stage_*/runs`): `t29_train` (trace train
  27B code mới trên box vast 3 — mất cùng box; lần chưng cất sau dùng `t31_train` 366 câu + t38_0/t38_1 + 3 run bộ khó, hoặc sinh
  lại ~1000 câu ≈ 4,5 h 27B), `q38f` (27B + 3 sửa, public — đã bị q38g/pub2x thay), `s14b` (chết khi chạy public, adapter mất — s14c
  thay), `e4_coder14b_awq` / `e4_qwen3_14b_awq` (150 câu train, Colab L4 đầu tiên), `e9_rx`, `p5` (public 14B dừng giữa chừng).
  Không cần chạy lại cái nào; chỉ `t29_train` là dữ liệu chưng cất và đã có thay thế.
- `private_check.py` vào git (kèm test `key()` / `expected_scores()`); `.gitignore`: `work/*` với ngoại lệ `*.md`, `*_ids.json`,
  `shop_groups.json` (hardset_v1.jsonl có câu hỏi + đáp án train ⇒ không commit).

### Soi tay 41 câu public kém chắc của pub31 (01/11 17:20–17:50 VN) — v29 đúng cả 11 câu soi được, 1 sửa helper
- Ứng viên: phiếu dẫn đầu ≤ 4/6, qua bộ chọn, hoặc abstain: 41 câu; 25 là "unanswerable" theo lớp luật (đã rà trước), 5 đã soi trong
  các đợt trước, còn **11 câu** soi bằng probe tất định trên bảng chuẩn (`work/cache`, chạy qua executor): hoa hồng T2/2026 dev_012
  (Hà Loan Đạt 933.760.000 > Đàm Lan An 826.089.000, mọi biến thể counts/warranty/paid như nhau), lượt xe thứ Ba T8/2026 = 14 và thứ Tư
  T3/2026 = 13,5, ly size M = 2583 / size L = 1350 (4043 = mọi size), bỉm size M 5/2026 = 153 bịch (7 dòng bán theo thùng đã quy đổi;
  182 = cộng cả bình sữa "size M"), bảo hành/máy bán Q3/2026 = 59/451 = 13,08 % (13,92 % đếm dòng thay vì qty), máy cũ 8/2025 = 59,
  Galaxy A56 06/2026 = 6, Tiffy nhập 6/2025 = 15 hộp × 100 = 1500 viên, doanh thu T4/5/6-2026 dev_003 = goods_total, nợ quá 7 ngày
  tới 9/6/2025 = 704.836 (19 đơn, "hơn 7 ngày" = tuổi > 7; 853.503 nếu tính cả đơn đúng 7 ngày), hết hàng cuối 01/06/2025 = 2
  (mẫu ra 1 đã truyền `H.day(d)[1]` = 02/06). ⇒ Các câu sai còn lại của v29 nằm trong nhóm 6/6 phiếu đồng ý — không tìm được bằng
  độ chắc của model; cần nhãn hoặc model khác (kiểm toán 2.4T 164 câu dev_012–014 ≈ $1,1, chờ duyệt).
- Sửa helper (generic, 1 test): `H.stock_at`/`stock_all` nhận một khoảng thì lấy NGÀY CUỐI (`_balance_day`, như `debt_at`) thay vì
  ngày đầu — `H.up_to("2025-06-01")` trước đây cho tồn kho cuối năm 1900 (= 0). Log hiện tại chưa có mẫu nào gọi như thế
  (5 lần `H.today(AS_OF)` là khoảng một ngày nên không đổi); không đổi đáp án nào của v29.

### M2 lần ba — 2.4T trên 146 câu dev_012–014 còn thiếu (01/11 18:10–18:25 VN, $1,05, `runs/api_q24t_pub2`, user duyệt)
- `api_eval.py --reasoning low --max-tokens 4000`, 149 lượt gọi, $1,0463 (trần $1,5). So với v29 (`api_diff.py`): **trùng 145/146**, khác 1:
  dev_014 q_3a9665052018 "Đơn có thu lại máy cũ 4-2026 chiếm mấy % tổng đơn?" — 2.4T **4,60** = 18/391 (đơn tính, `O.counts`), v29 4,58 = 18/393
  (gộp 2 đơn trả hàng, 6/6 mẫu 27B không lọc counts). Rulebook "Số đơn: chỉ tính đơn không huỷ, không trả" ⇒ **2.4T đúng, v29 sai**
  (máy chấm so % làm tròn 2 chữ số nên 4,58 ≠ 4,60). Gộp hai lượt 2.4T: trùng 27B **974/976** câu trả lời.
- Sửa generic (hint + test): dạng "chiếm … % tổng đơn" / "% trên tổng số đơn" ⇒ tử và mẫu đều là đơn tính (O.counts), trừ "tỉ lệ huỷ"
  (mọi trạng thái, rulebook). Trên public chỉ câu này thuộc dạng đó mà 27B bỏ counts (9 câu "% khách mua ≥ N đơn" đều đã dùng counts);
  train không có câu cùng dạng có nhãn. Câu cần chạy lại ở phiên GPU tới: `work/rerun_32_ids.json` (đáp án 2.4T chỉ để chẩn đoán,
  không ghép vào bản nộp).

### Chưng cất lại học sinh 14B trên Colab G4 — s14m (01/11 18:40 → , `_stage_tr2`, job `dm-s14m`, RTX PRO 6000 96 GB)
- Dữ liệu: t38_0 + t38_1 + t31_train + pub31_hard + pub28_hard_all qua `sft_data.py` với prompt của code hiện tại ⇒ 2372 ví dụ
  (loại 10 shop holdout); LoRA r32/α64, lr 1e-4, bf16, max-len 28000, 1 epoch, loss cuối 0,038 (s14c: 0,055 trên 1749 ví dụ).
- Bộ khó 426 (chấm từ log stream, 11 câu list/table bị cắt không chấm — `score_log.py`), ghép cặp với s14j (học sinh cũ, code mới):
  **hard +0,918 vs +0,877** (n=219, 9 hơn / 3 kém), control +0,995 = +0,995 (1/1), **tất cả +0,954 vs +0,933** (n=415, 10 hơn / 4 kém).
  3 câu kém: 2 số sai (q_4d3555daf049 3 vs 36, q_39b8453cb109 1 vs 25), 1 abstain; 3 câu s14j đúng nay abstain/kém. Chờ public 1000
  + holdout để so với v26/v30 (thước thật: trùng v29 trên public).
- Đồng thời mở job `dm-r27` (`_stage_27b`, Qwen3.8-27B-FP8, code dfea0a6): chạy lại 14 câu public bị đổi bởi hint "chiếm % tổng đơn"
  + gợi ý tên gần (`work/rerun_32_ids.json`) ⇒ ghép thành v32_ref27b (pub31/v29 + câu mới, "run mới hơn thắng").
- Colab lúc 22:10 VN: 896,85 unit, 6 máy đang chạy (40,76 unit/giờ) — 5 máy `zac26-*` KHÔNG thuộc dự án này (thư mục "Zalo AI
  Challenge" khác, GPU 100 %), không đụng.
- Public 1000 của s14m (chấm từ log, 971 câu đọc được): trùng v29 **930**, abstain 25, khác 16; v30 trên cùng 971 câu: trùng 941, abstain 13,
  khác 17 ⇒ trên public học sinh mới KHÔNG hơn v30 (abstain nhiều hơn 12 câu, 3 câu v30 abstain thì s14m trả lời đúng theo v29).
  Bộ khó hơn +0,02 nhưng public không — bộ khó 426 là câu train, học sinh đã thấy prompt cùng kiểu; public là thước thật.
  Ghép theo luật cố định "run mới trả lời thắng, abstain lấy run cũ" (s14m > s14k > s14j) khi file về.
- Job `dm-r27` lần 1: G4 hết trần máy, được A100-40GB ⇒ vLLM OOM lúc cấp KV cache (model 27,9 GiB, còn 9 GiB, xin 13 GiB) vì
  colab_e2.sh không có `--kv-cache-dtype fp8 --enforce-eager` như công thức vast. Mở lại cùng máy (model đã cache) với
  VLLM_ARGS thêm `--kv-cache-dtype fp8 --enforce-eager --gpu-memory-utilization 0.90` (22:37 VN).
- **Kết quả s14m chính thức** (file về 23:04 VN, `runs/s14m_hard|ho|public`, adapter lưu `models/adapters/s14m`, sha256 1fa8eb43…):
  bộ khó 426 (`hard_report.py` ghép cặp với s14j): **+0.951 vs +0.932** (+0.019 ± 0.014, 10 hơn / 5 kém; hard +0.912 vs +0.876,
  control +0.995 = +0.995, control đúng→sai 0). Holdout 10 shop chưa thấy (1182 câu, so với s14c_ho code cũ): **+0.979 vs +0.920**
  (+0.058 ± 0.009, 55 hơn / 3 kém; abstain 5 vs 40, sai 10 vs 27). Public: s14m một mình trùng v29 **957**/1000 (25 abstain, 18 khác);
  ghép s14m > v30 (abstain lấy v30) = **`submissions/v32_s14m_student.jsonl`**: trùng v29 **970**/1000 (v30 967, v26 967 → +0.883),
  10 abstain, 19 khác (1 trong 19 là 4,60 đúng theo luật mới) ⇒ ước LB ≈ +0.885 ± 0.005 — public gần như không nhích dù bộ khó và
  holdout tăng rõ: public có 14 shop dev khác train, phần lớn câu học sinh sai là đọc sai đề/bỏ qua luật shop, không phải lỗi code.
- **v32_ref27b_hints** (`submissions/`, tham chiếu 27B): pub31 + 14 câu `pub32_ids` (job dm-r27 lần 2, A100-40GB, 16,7′): 1000 trả lời /
  0 abstain, trùng v29 998/1000 — đúng 2 câu dự kiến (q_3a9665052018 4,60 6/6; q_9ee4a6de0ca1 300.000 5/6, hint tên gần đã trỏ
  'Giá đỡ điện thoại để bàn'). Ước LB +0.929–0.932. 2.4T không ghép vào bản nộp.

### Soi chương trình học sinh s14m ≠ 27B trên public (01/11 23:10–23:40 VN) → 3 luật generic, job dm-s14n
- 29 câu khác (19 sai khác + 10 abstain). Nhóm lặp: (1) **hoa hồng thợ** 5 câu dev_012: học sinh cộng tiền phiếu, không nhân
  'Hoa hồng (%)' của danh sách thợ (profile có ghi) — train KHÔNG có câu hoa hồng nào nên chưa từng được chưng cất; (2) **'nhập trừ bán'**
  (croissant 121 = chỉ số bán; Biosubtyl abstain) — train có 4 câu cùng dạng, nhãn khớp "N không huỷ − L.counts, đơn vị gốc";
  (3) "bao nheiu ly" lỗi chính tả 'nheiu' không khớp regex luật đếm theo đơn vị → cộng mọi dòng (6616 vs 5868 'ly');
  (4) còn lại là năng lực (bỏ qua hint lợi ròng/voucher, đọc 'lai gop' thành trả góp, "Zalo với sàn" trả 1 số thay vì list, code lỗi
  pd.concat kỳ, 'tền' đọc thành đơn vị) — không sửa bằng luật được.
- Thêm vào `hints.py` (+3 test, 245 xanh): hoa hồng = tiền phiếu tính × % thợ / 100 (bảng = tiền đó mỗi người; 'ai cao nhất' theo tiền);
  'nhập trừ bán' = N (không huỷ) − L.counts theo đơn vị gốc, có thể âm; luật đơn vị nhận 'nheiu/bnhieu'. Câu bị đổi prompt: public 11
  (`work/rerun_33_ids.json`: hoa hồng 5, nhập trừ bán 5, đơn vị 1), train 4 (bộ khó 3, `rerun_33_hard_ids.json`). 27B đã trả lời đúng
  công thức ở các câu này (không chạy lại 27B). Job `dm-s14n` (`_stage_s14m`: code ea9659f + adapter s14m gộp): chạy lại 11 + 3 câu.

### Điểm LB 01/11 ~23:55: v32_ref27b_hints **+0.932** (ước +0.929–0.932), v32_s14m_student **+0.888** (ước +0.885 ± 0.005) — cả hai khớp ước tính; bản ≤15B tốt nhất tới nay (+0.883 → +0.888), tham chiếu 27B +0.929 → +0.932.
- **Kết quả dm-s14n** (23:17–23:31, 13,9′ G4): 11 câu public: 6 câu đổi và đều trùng 27B (ly 5868, hoa hồng 8.421.700, croissant 23,
  thợ hoa hồng cao nhất 'Hà Loan Đạt', 2 bảng hoa hồng cùng số với 27B), 3 câu giữ nguyên (đã trùng), 2 abstain còn abstain
  (Biosubtyl 2/6, bảng hoa hồng th11 1/6). 3 câu bộ khó: −28 / 41 / 10 đúng nhãn (6/6, 6/6, 5/6).
  ⇒ **`submissions/v33_s14m_student.jsonl`** = s14n_pub > s14m_public > v30: 991 trả lời / 9 abstain, trùng v32_ref27b **977**/1000
  (v32 học sinh 971 → LB +0.888) ⇒ ước **+0.893 ± 0.004**. Không chạy lại 27B (đã đúng công thức ở 11 câu).
- Bỏ ý thí nghiệm 12 mẫu cho câu abstain: s14m trên bộ khó chỉ còn 3 abstain + 5 câu phiếu ≤ 3 ⇒ không đo được; public 10 abstain
  lợi tối đa ~+0.003 mà không có thước — không đáng tốn job.
- **Job qua đêm `dm-s14o`** (`_stage_tr3`, code ea9659f, G4, 23:35 VN →): chưng cất lại với **2 chương trình/câu** (PER_Q=2, dữ liệu
  ≈ gấp đôi s14m, cùng 5 teacher run, 1 epoch, prompt hiện tại có 3 luật mới) + eval hard/public/ho. Giả thuyết: nhiều chương trình
  đúng khác nhau cho cùng câu → học sinh bền hơn khi bỏ phiếu (ít 2-2, ít code lỗi). Thước: holdout 1182 + trùng 27B public.
- **Đợt luật thứ hai từ soi lệch học sinh** (02/11 00:10–00:30, commit 9deab95, 249 test): 'A hơn hay kém B bao nhiêu %' = H.pct_change(A, B)
  (train 53 câu cùng dạng: 27B dùng pct_change 53/53, đúng 50, 3 abstain — học sinh chia phiếu 3-3 với "tỉ lệ A/B" ở q_4cb8711073bd);
  tiền nhập theo NCC = tổng N.amount dòng, không cộng purchase_total lặp theo dòng (train 6/6 đúng; học sinh sai q_0878814b6a76);
  xe khách quen/≥ 2 lần = biển số có ≥ 2 phiếu THU TIỀN (R.paid), kỳ nhiều tháng là MỘT khoảng (học sinh pd.concat kỳ → lỗi);
  'tền' (dấu sai) = tiền. Câu bị đổi prompt: public 33 (pct_change 26, NCC 3, xe 3, tền 1), train 59 (bộ khó 8).
  Job `dm-s14p` (A100, học sinh s14m): chạy lại 33 public + 8 bộ khó → nếu ổn ghép **v34_s14m_student**.
- **Kết quả dm-s14p** (01/11 23:45 → 02/11 00:06 VN, A100, 21′; lần 1 lỗi probe upload tạm thời): 33 câu public: **4 sửa đúng** (tền → 57.891.900;
  −86,79 % thay 13,21; NCC003 thay NCC004; xe ≥ 2 lần = 33 thay abstain), 1 câu thành abstain 1/6 (q_dd2362109dd4, luật ghép giữ −9,24 cũ),
  1 vẫn abstain (q_c3158f13ca1c 2/6), 27 câu giữ nguyên. 8 câu bộ khó: 8/8 vẫn đúng. ⇒ **`submissions/v34_s14m_student.jsonl`**
  = s14p_pub > s14n_pub > s14m_public > v30: 993 trả lời / 7 abstain, trùng v32_ref27b **981**/1000 (v33 977, v32 971 → +0.888)
  ⇒ ước **+0.897 ± 0.004** — **NÊN NỘP** (bản ≤15B).
- Còn lại 12 câu khác 27B + 7 abstain: đều là năng lực (bỏ qua hint lợi ròng/voucher/đứt hàng, đọc 'lai gop' thành trả góp, list 2 kênh
  trả 1 số, 'Th nay' nhập nhằng, 'vá ruột', bảo hành/máy bán, tiền bán máy) — hết đòn bẩy luật; chờ s14o.

### Phiên B tối 02/11 — V1 IR đọc từ code, V2 bảng kiểm, V3 bỏ phiếu theo IR (nhánh `v3-B`, worktree `../zac2-v3B`, CPU, chỉ log có sẵn)
- **V1 `datamate/ir.py`** (1eac488): `ast` trên code (không chạy) → {tables, raw_tables, periods (H.* đã thay tên biến cục bộ,
  vd `H.before(H.next_n_days(30, pd.Timestamp('2026-08-02')))`), filters (bảng, cột, op, giá trị, phủ định), aggs (op, bảng, cột),
  group_by, sort, head, unit (qty/qty_base, quy đổi, lọc đơn vị), answer_type}; `ir.key()` gom hai chương trình cùng phép tính
  khác tên biến. `scripts/ir_report.py` trên s14m_ho + s14m_hard + s14m_public: **15 658 / 15 676 chương trình (99,9 %)** có IR,
  18 còn lại là lỗi cú pháp hoặc không đọc bảng nào; không crash. 20 ví dụ soi tay khớp đúng code.
- **V2 `verify.ir_check`** (dea1f66, một bảng `IR_RULES` 7 họ: phủ định, đếm theo đơn vị, đơn vị đóng gói (thùng/hộp…), đếm
  đơn/khách, tiền, kỳ = hàm H của gợi ý thời gian, xếp hạng). Đo bằng `scripts/ir_check_eval.py` trên **9 159 mẫu hợp lệ** có nhãn
  (s14m_ho + s14m_hard; 194 mẫu sai = 2,1 %), sau khi sửa các báo nhầm có nghĩa chung ("tổng cộng **bao** nhiêu" không phải đơn vị
  bao, "mấy đơn **có doanh thu** ≥ X" là điều kiện, "ít nhất 3 đơn" là ngưỡng, "mấy xe 4m3" là đơn vị, "đến hết hôm nay" là điểm
  cuối của kỳ khác):

  | quy tắc | bị cờ | sai | precision | recall | quyết định |
  |---|---|---|---|---|---|
  | phủ định | 14 | 1 | 0,071 | 0,005 | bỏ |
  | đếm theo đơn vị | 23 | 0 | 0,000 | 0,000 | bỏ |
  | đơn vị đóng gói | 33 | 25 | 0,758 | 0,129 | bỏ (sát ngưỡng 0,8) |
  | đếm đơn/khách | 5 | 1 | 0,200 | 0,005 | bỏ |
  | tiền | 57 | 5 | 0,088 | 0,026 | bỏ |
  | kỳ (gợi ý H.*) | 53 | 2 | 0,038 | 0,010 | bỏ |
  | xếp hạng | 5 | 1 | 0,200 | 0,005 | bỏ |

  ⇒ **không quy tắc nào qua** (báo nhầm > 20 %). Lý do: quy tắc nhìn câu hỏi + IR, còn lỗi thật của s14m nằm ở dữ liệu (hộp có
  phải đơn vị gốc không, kênh nào là "tại quầy") — IR không thấy dữ liệu; còn các họ lỗi mà luật nhận ra được thì học sinh đã học
  từ hints (kỳ, đếm, phủ định gần như luôn đúng). "Đơn vị đóng gói" là tín hiệu duy nhất đáng giữ làm đầu vào cho lớp lọc của phiên A
  (recall 13 % các mẫu sai, 4 câu). Cờ `--ir-check` KHÔNG nối vào predict.py (không quy tắc nào để bật); code giữ lại.
- **V3 `scripts/ir_revote.py`** (dea1f66): chỉ đổi câu bị bộ chọn định tuyến (đầu < 3 phiếu hoặc ≥ 2 mẫu khác); IR-vote = phiếu
  trọng số 1, mẫu vi phạm / không có IR 0,5, giữ khi ≥ 3 và hơn hẳn nhóm sau, không thì abstain. So với bộ chọn cũ (log `final`):

  | run | cách | PA | Δ ± SE (bootstrap theo shop) | thắng/thua | đối chứng đúng→sai | abstain |
  |---|---|---|---|---|---|---|
  | holdout 1182 (21 câu định tuyến) | cũ | 0,9788 | — | — | — | 0,4 % |
  | | abstain | 0,9755 | −0,0034 ± 0,0025 | 6/10 | 0 | 1,8 % |
  | | IR-vote (quy tắc giữ = 0) | 0,9738 | −0,0051 ± 0,0025 | 0/4 | 0 | 0,4 % |
  | | IR-vote (cả 7 quy tắc) | 0,9746 | −0,0042 ± 0,0022 | 2/5 | 0 | 0,7 % |
  | bộ khó 426 (14 câu định tuyến) | cũ | 0,9507 | — | — | — | 0,7 % |
  | | abstain | 0,9437 | −0,0070 ± 0,0061 | 4/7 | 0 | 3,3 % |
  | | IR-vote (giữ = 0) | 0,9507 | +0,0000 ± 0,0068 | 3/3 | 0 | 1,2 % |
  | | IR-vote (cả 7) | 0,9484 | −0,0023 ± 0,0063 | 3/4 | 0 | 1,4 % |

  Public: abstain đổi 26/1000 câu, IR-vote 11–12/1000 (chỉ đếm, không chấm). Precision câu unanswerable 1,000 ở mọi cách (không đổi).
  ⇒ **bộ chọn cũ thắng; IR-vote và abstain đều thua cổng** (cần holdout Δ ≥ +0,01). Trần: trên holdout chỉ 21 câu bị định tuyến
  (cũ đúng 10 / abstain 5 / sai 6; 18 câu có ít nhất một nhóm đúng) ⇒ một bộ chọn hoàn hảo cũng chỉ được ≈ +0,014; bộ khó 14 câu,
  12 có nhóm đúng. Trục "chọn lại phiếu chia" gần như hết dư địa với s14m — phần sai còn lại là câu 6/6 đồng ý sai (như public).
- Việc tiếp (sáng 03/11): T1 `perturb_shops.py` (shop giả lạ), T2 điểm theo ngành/họ lỗi, N1 `normalize.py`.

### Phiên B sáng 02/11 (làm sớm phần 03/11) — T1 shop giả lạ, T2 điểm theo ngành / họ lỗi, N1 chuẩn hoá câu (nhánh `v3-B`)
- **T1 `scripts/perturb_shops.py`** (91fe65a, edfcd72, b17ab34): 10 shop holdout × 4 kiểu → `work/la/` (4728 câu, id `<id>__<kiểu>`,
  nhãn giữ nguyên; không commit — là dữ liệu train). Kiểu: `cols` tên cột → từ đồng nghĩa + bỏ dấu (camelCase POS → tiếng Anh:
  `TongThanhToan` → `TotalPayment`), README đổi theo; `fmt` CSV→XLSX, XLSX→CSV (sổ tháng → 1 CSV/tháng, sheet danh sách → 1 CSV/sheet),
  SQLite→XLSX; `order` xáo cột (một thứ tự cho mỗi header) + đổi tên/thứ tự sheet (giữ năm-tháng); `money` tiền ghi chữ ("120k",
  "1tr250", "1.250.000đ", "1,250,000 VND" — đều đọc lại đúng số bằng `parse.to_num`, test) + số lượng kèm đơn vị ("3 thùng").
  `check`: chạy lại chương trình đúng cũ của s14m_ho (8/shop, 80 chương trình) trên bản gốc và bản biến đổi qua loader + semantic +
  executor. Lần 1 `order` đổi 34/80 — **lỗi của script** (mỗi sheet tháng xáo một kiểu ⇒ loader không ghép được tháng ⇒ L chỉ còn 1
  tháng); sửa thành một hoán vị / header ⇒ L của biz_118/128/130 khớp tuyệt đối bản gốc (số dòng, tổng tiền). `fmt` 80/80, `money`
  80/80 giữ nguyên đáp án. `cols`: 72/80, gãy đúng ở **biz_123** (8/8): tên cột POS không còn trong từ điển `roles._BY_NAME` và
  README POS không mô tả từng cột ⇒ `roles.assign` mất order_id/qty/amount ⇒ **L = None** (đường bảng thô). Đây là gãy thật của
  pipeline (C1), nhưng KHÔNG sửa bằng chính bảng từ đồng nghĩa của perturb (dạy theo đề); chờ dm-t1 xem model gãy ở đâu.
- Job **`dm-t1`** (G4, stage `_stage_t1` đặt ở ổ C: vì **ổ D: đầy — 0 GB trống** lúc 08:55): s14m + code v34 (`--min-votes 3
  --select split --lone --caps --zero-unanimous`, như s14m_ho) trên `work/la` → `runs/v3_base_la`, holdout gốc → `v3_base_ho`, bộ khó
  → `v3_base_hard`. Lần 1 (08:58) hỏng ngay (run_t1.sh không được ghi vì `cp` lỗi đầy đĩa), chạy lại 09:15.
- **T2** (9f30cd1): `work/shop_groups.json` thêm mục `train` (ngành 30 shop gán tay từ tên hàng: tạp hoá 101–103,107–109; đồ uống
  104–106,111,112; VLXD 113–118; nhà thuốc 119–124; quán ăn 125–130; 110 không rõ). `hard_report.py` thêm nhóm `industry:*`;
  `private_check.py` L3 in điểm theo ngành và theo họ lỗi (`--labels work/hardset_v1.jsonl`). s14m_hard: tạp hoá +1,000 (79) ·
  VLXD +0,972 (72) · quán ăn +0,967 (60) · đồ uống +0,965 (85) · **nhà thuốc +0,891 (128)** — nhà thuốc là ngành yếu nhất.
- **N1 `datamate/normalize.py`** (b013f9a): viết tắt chat (dthu, bnhiu, hqua, đc, z, trc…), chính tả chat có dấu (nhứt, kòn, ngừi…),
  phím telex sót (`cuwar`→cửa, `thangs`→tháng, `dduwowcj`→được) — telex chỉ nhận khi từ ra có trong từ vựng (rulebook + README +
  danh sách từ thường); chữ hai nghĩa chỉ đánh dấu (`th` tháng/thì, `k` không/nghìn, `củ`, `mô`, `hd`). Thử "đoán từ gần nhất (1 ký
  tự)" rồi **bỏ**: từ vựng nhỏ ⇒ chiếm→chiết, muối→cuối, chẵn→chín, 500đ→000đ trên train. Đo (`scripts/normalize_report.py`):
  train 3000 câu đổi 48,3 %, đánh dấu 2,6 %; public 1000 câu đổi 51,1 %, đánh dấu 5,6 %; đọc tay 55 ví dụ ngẫu nhiên: không thấy
  sửa sai. Cờ `--normalize` (tắt) thêm dòng "Question with chat words spelled out" vào prompt; tắt cờ thì prompt y hệt (test).
  Chưa đo trên GPU (cần một job; tín hiệu `ambiguous` dùng được ngay cho lớp lọc của phiên A).
- **C1 `roles._best_first`** (932cc98): check lần 2 (sau sửa script) `order` 76/80 — 4 câu gãy đều ở biz_123: xáo cột đưa
  `TinhTrangHDDT` (trạng thái hoá đơn điện tử) lên trước `TinhTrang` ⇒ "cột đầu tiên của vai trò thắng" chọn nhầm cột status.
  Sửa: khi một vai trò có nhiều cột, cột chắc nhất đứng đầu (README mô tả > khớp nguyên tên `_BY_NAME` > tên ngắn hơn), không phụ
  thuộc thứ tự cột. Quét 44 shop train + public: chỉ 1 bảng đổi cột được chọn (biz_123 `san_pham`, cột ghi chú), bảng chuẩn L/O/X
  giống hệt trước; biz_123 bản xáo giờ khớp tuyệt đối bản gốc. 310 test pass. C1b (từ điển tên cột tiếng Anh) hoãn: chờ số của dm-t1.
- **dm-t1 xong** (G4, 173′; s14m + code 69f4b6b, cờ v34). Thước: `v3_base_ho` vs `s14m_ho` +0,002 ± 0,003 (3/1) ⇒ chạy lại khớp;
  `v3_base_hard` vs `s14m_hard` +0,014 ± 0,007 (5/0; nhà thuốc +0,047). Shop lạ (`perturb_shops.py report`, PA +1/0/−1, 1182 câu/kiểu):

  | kiểu | PA gốc | PA lạ | Δ ± SE | gốc hơn / lạ hơn | ghi chú |
  |---|---|---|---|---|---|
  | fmt | 0,9805 | 0,9763 | −0,004 ± 0,003 | 9 / 4 | đạt (≤ 0,01) |
  | money | 0,9805 | 0,9763 | −0,004 ± 0,002 | 6 / 1 | đạt |
  | order | 0,9805 | 0,8706 | −0,110 ± 0,099 | 70 / 2 | biz_123 62 câu (lỗi C1, sửa sau khi job chạy); shop khác ≤ 3 câu |
  | cols | 0,9805 | 0,8486 | −0,132 ± 0,130 | 111 / 6 | **chỉ biz_123** (109/118); 9 shop kia 0 câu tệ hơn |

  biz_123 cols: không vai trò cột nào nhận ra ⇒ `semantic.build` không ra L/O/repairs ⇒ 43 câu bị cổng caps gọi "không ghi" (khách,
  nhân viên, lô…) — sai, vì vắng bằng chứng bị coi là bằng chứng vắng — và 73 câu model viết trên bảng thô, đúng 5. Quét 44 shop
  thật: không shop nào "unread" (dev_012 có repairs, biz_110 / dev_009 có orders). ⇒ **C2 `--abstain-unread`** (a1cd478, tắt):
  shop unread thì bỏ trống mọi câu (0 thay vì −1). Chấm lại offline v3_base_la: cols 0,849 → 0,888; trên train/public không đổi
  gì (không shop nào unread). Phần còn thiếu (0,888 vs 0,981) chỉ lấy lại được bằng hiểu tên cột lạ (C1b) — không làm bằng chính
  bảng từ đồng nghĩa của perturb (dạy theo đề), nên để ngỏ.
- Job **`dm-c1`** (12:50): code HEAD (C1 + C2) trên kiểu `order` + biz_123__cols → `v3_c1_la`; N1 `--normalize` trên holdout →
  `v3_n1_ho`, bộ khó → `v3_n1_hard` (so ghép cặp với `v3_base_*`).
- **dm-c1 xong** (G4, 86′; một lần hỏng trước đó do máy Colab không nhận upload trong 120 s — lỗi phía Colab, chạy lại).
  - **C1 xác nhận**: kiểu `order` 0,8706 → **0,9712** (Δ vs gốc −0,009 ± 0,005, đạt ≤ 0,01); biz_123 −1,042 → −0,008.
  - **C2** `--abstain-unread`: biz_123__cols 118/118 bỏ trống (0 thay vì −0,38/câu), như chấm offline.
  - **N1 `--normalize` THUA** (`scripts/ab.py` của phiên A): holdout −0,004 ± 0,005 (5/8), **bộ khó −0,031 ± 0,013 (2/10)**,
    control 0 câu đúng→sai, precision unanswerable 1,00 cả hai. Đọc 12 câu đổi: câu viết lại đúng nghĩa (tm→tiền mặt…), 2 câu đổi
    mà câu không đổi chữ nào (nhiễu); còn lại là dòng prompt thêm vào làm phiếu dao động (4/6 ↔ 6/6) — student chỉ học prompt cũ.
    ⇒ giữ code, cờ tắt; tín hiệu `ambiguous` vẫn dùng được cho lớp lọc.
  - Kiểu `order` còn 6 câu mất ở **cả hai** lần chạy (dm-t1, dm-c1) ⇒ không phải nhiễu. 2 câu biz_117 (% đơn huỷ 2,71 → 2,70, 6/6
    phiếu): 7 đơn có dòng ở hai sheet tháng, `_orders` lấy ts của dòng ĐẦU ⇒ đổi thứ tự sheet thì đơn đổi tháng. **C3** (commit
    sau a1cd478): ts của đơn = dòng sớm nhất; biz_117 bản xáo giờ khớp tuyệt đối bản gốc (2,71); 41 shop thật có dòng: first == min
    ở mọi đơn ⇒ không đổi gì. 4 câu còn lại là đổi phiếu quanh ngưỡng (prompt khác vì thứ tự cột trong profile) — model, không phải
    pipeline.
## Phiên A — nhánh v3-A (02/11 00:40 → ; kế hoạch `work/PROMPT_KE_HOACH_V3.md`, `work/PROMPT_DEM_NAY_A.md`)
Mục tiêu: câu KHÓ (mẫu 0–2 bất đồng / lỗi / bị cổng / từ nhập nhằng / bảng thô) đi nhánh riêng — planner viết lại đề, hoặc harness
có công cụ — rồi so hai nhóm 3 mẫu bằng bảng phiếu. Mọi cờ mặc định TẮT; không logic theo id; không chỉnh theo public.
- **T3 `scripts/ab.py`** (84cbdd7): so ghép cặp hai run, σ bootstrap theo shop, cổng chung V3 (Δ ≥ +0.01 bộ chính, bộ kia ≥ −0.003,
  control đúng→sai = 0, precision unanswerable không giảm, thời gian ≤ 1,5×). s14m vs s14c holdout +0.058 ± 0.009, bộ khó +0.019 ± 0.014.
- **P1 `datamate/plangate.py` + `scripts/gate_report.py`** (76e4c3a): cổng sau mẫu 0–2, không nhãn. Đo offline trên log s14m:
  holdout kích hoạt **64/1182 (5,4 %)**, bắt 2/3 câu sai/abstain cuối; bộ khó 40/426 (9,4 %), recall 0,58; public 13 %. Phần còn lại
  là sai đồng thuận 6/6 — planner không cứu được theo thiết kế 3+3.
- **P2 `datamate/planner.py`** (542077f): 1 lời gọi greedy cùng model, cùng prefix prompt, thay "Write the Python code" bằng yêu cầu
  "Câu hỏi rõ nghĩa" + khung JSON (answerable, period H.*, filters, metric, agg, group_by, unit, answer_type, order/top_k, ambiguities).
  JSON hỏng → đi đường cũ. Prompt mẫu 3–5 = prompt gốc + mục "Diễn giải câu hỏi (hints/rulebook thắng khi mâu thuẫn)".
- **P3 bảng hai nhóm** (`agent.two_group_vote`): hai nhóm đều 3/3 và trùng → trả lời; chỉ một nhóm 3/3 → lấy nhóm đó; hai nhóm 3/3
  khác nhau → abstain (chờ trọng tài IR); còn lại → gộp 6 phiếu như cũ (kể cả selector). Biến thể "pool" chỉ khác ở ca xung đột
  (gộp 6 phiếu hoà 3-3 → nhóm A thắng) nên tính lại offline bằng `mix_runs.py --vote pool`.
- **P4** `predict.py --mix-from <run>` tái dùng mẫu 0–2 từ log run cũ (chỉ planner + 3 mẫu mới tốn GPU) và `scripts/mix_runs.py`
  ghép run nền + run lại một phần thành run đủ để `ab.py` so trên cả bộ (7c8fde5).
- **H1–H3 `datamate/harness.py`** (8ef2658): vòng tác tử ≤ 6 lượt, mỗi lượt đúng một lệnh: ```python = `chay` (namespace bền: các cell
  thành công chạy lại im lặng trước cell mới), `xem(bảng, cột, loc, n)` (dòng mẫu / distinct / value_counts), `doc_luat(chủ đề)`
  (dòng rulebook + README chứa từ đó), `nop(đáp án)` (OK / CẢNH BÁO: cổng deterministic từ chối — phải nop lại y hệt để xác nhận /
  LỖI). Hết lượt hoặc hết ngân sách ký tự mà chưa nop → không đáp án. `--hard-branch planner|harness|both` (both = harness nhận thêm
  khung planner). 274 test xanh.
- **Job `dm-p1`** (01:08 VN, A100 vì G4 hết chỗ; `_stage_p1` = code 7c8fde5 + adapter s14m + log s14m_ho/s14m_hard): planner trên
  64 câu holdout + 40 câu bộ khó bị cổng, mẫu 0–2 tái dùng. **Job `dm-h1`** (01:15 VN, `_stage_h1` = code 8ef2658): harness và both
  trên cùng 104 câu. Đánh giá: `mix_runs.py` → `ab.py` so với s14m_ho / s14m_hard (control = hardset_v1_ids.json:control_ids).
- **Kết quả dm-p1** (01:08 → 01:44 VN, A100, 32,4′; planner trên 64 + 40 câu bị cổng). **Lỗi dàn job**: `kit/colab_run.py` KHÔNG
  đóng gói `runs/` (SKIP_DIRS) nên `--mix-from ../runs/s14m_*` không thấy log ⇒ mẫu 0–2 được sinh LẠI (không tái dùng), cổng
  chạy trên mẫu mới: 19/64 holdout và 15/40 bộ khó KHÔNG kích hoạt nữa (3 mẫu mới đồng thuận) — phần đó chỉ là σ_run. Lần sau để
  log nền ở `work/prior/` (đã chép vào `_stage_p1`, `_stage_h1`).
  Dù vậy, đọc riêng các câu có cổng kích hoạt: holdout 45 câu (planner parse được 39/45): abstain→đúng 2, sai→abstain 1 (ca
  "conflict" q_5c01ed371d11: nhóm A 3/3 sai 8.978.400, nhóm planner 3/3 ĐÚNG 307.821.900 — bảng cho abstain đúng thiết kế),
  nhưng đúng→abstain 2, đúng→sai 2 (q_998a15f3e0f0: khung "per base unit" ⇒ 740 thay 7.400; q_d282b4433107 khung answer_type=number
  cho câu hỏi hai số), abstain→sai 1. Bộ khó 25 câu có cổng: sai→abstain 2, đúng→abstain 2, đúng→sai 3, abstain→sai 1, abstain→đúng 0.
  `ab.py` cả bộ (gồm nhiễu mẫu mới): holdout **−0.0025 ± 0.0041** (bảng) / −0.0034 (pool); bộ khó **−0.0141 ± 0.0099** / −0.0164;
  control đúng→sai 0; thời gian +5–9 %. **Cổng V3: FAIL.**
  Vì sao: ba mẫu nhóm planner cùng đọc MỘT khung ⇒ chúng tương quan, "3/3 đồng thuận" rẻ hơn ba mẫu độc lập; khi khung đọc sai
  (đơn vị, kiểu trả lời) cả nhóm sai cùng nhau và thắng nhóm A đang chia phiếu. Khung đúng thì mẫu gốc thường cũng đã đúng ≥ 2/3.
- **Kết quả dm-h1 phần holdout** (01:15 → 02:05 VN, A100; harness trên 64 câu bị cổng, mẫu 0–2 cũng bị sinh lại vì lỗi runs/):
  học sinh KHÔNG theo giao thức công cụ: 138 lượt harness, 803 lệnh `chay`, 0 `xem`/`doc_luat`, chỉ 2 lượt kết thúc bằng `nop`
  hợp lệ. Kiểu mẫu: lượt 1 viết code đặt ANSWER (đúng), lượt 2 viết `nop({...})` TRONG khối ```python → NameError, lượt 3 đặt lại
  ANSWER, lặp đến hết 6 lượt ⇒ 136/138 không đáp án ⇒ 15 câu đúng→abstain, holdout âm nặng. Dừng máy (phần hard/both vô nghĩa).
  Sửa (f7bb1f3): khối ```python chỉ chứa một lệnh công cụ = lệnh đó; hết lượt chưa nop → ANSWER của cell thành công cuối được nộp
  ngầm qua cùng kiểm tra nop (`implicit_nop`, CẢNH BÁO không xác nhận = không đáp án). Học sinh được chưng cất để viết MỘT chương
  trình — harness với nó thực chất là "code + xem kết quả + sửa", không phải tác tử dùng công cụ; 27B mới có thể dùng xem/doc_luat (H4).
- **Job `dm-h2`** (02:12 VN, `_stage_h2` = code f7bb1f3, log nền ở `work/prior/` để `--mix-from` thấy): harness (h2_*) và planner (p2_*)
  trên cùng 104 câu bị cổng, mẫu 0–2 tái dùng thật — thước sạch cho cả hai nhánh.
- **Kết quả dm-h2** (02:12 → 02:31 VN, A100, 38′; thước SẠCH: mẫu 0–2 tái dùng từ s14m, chỉ nhánh tốn GPU). `ab.py` cả bộ, so với s14m:
  | nhánh | holdout 1182 (bảng / pool) | bộ khó 426 (bảng / pool) | control đúng→sai |
  |---|---|---|---|
  | harness 3+3 (h2) | **−0.0025 ± 0.0033** / −0.0017 | **−0.0117 ± 0.0102** / −0.0117 | 0 |
  | planner 3+3 (p2) | **−0.0034 ± 0.0038** / −0.0042 | **−0.0047 ± 0.0081** / −0.0070 | 0 |
  Cổng V3: cả bốn FAIL (Δ không ≥ +0.01; precision unanswerable 1.00 giữ nguyên; thời gian +3 %).
  Nhưng TỪNG MẪU nhánh tốt hơn mẫu thường rõ (chỉ trên câu bị cổng; đúng / sai / lỗi+cổng):
  holdout: thường 0,62 / 0,24 — planner **0,71 / 0,12** — harness 0,70 / 0,15; bộ khó: thường 0,50 / 0,24 — planner 0,58 / 0,15 — harness 0,56 / 0,26.
  Harness nay dùng `nop` đúng (156 OK, 8 nộp ngầm), phần lớn 2 lượt (code → nop), vẫn 0 lần `xem`/`doc_luat`.
  Luật quyết định offline trên câu bị cổng (điểm = đúng − sai; holdout 64 / bộ khó 40): nền 6 mẫu thường +49 / +29; run 3+3 +46 / +24
  (harness), +45 / +27 (planner); mọi luật thử (bảng, pool, B≥2, B-lone, B≥2∧A≥1) ≤ +46 / +22; 3 mẫu thường một mình +41 / +21,
  3 mẫu planner một mình +38 / +16, 3 mẫu harness một mình +44 / +21. ⇒ Thiết kế 3+3 thua vì nền đã có 6 mẫu + selector + lone;
  3 mẫu nhánh tốt hơn 3 mẫu thường nhưng không thắng 6 mẫu thường. Ca điển hình: q_ab573a9432d1 nhóm A 3/3 đúng tên sản phẩm,
  nhóm harness 3/3 trả SỐ lợi nhuận → "conflict" → abstain (mất 1 câu đúng; trọng tài kiểu trả lời là việc của IR/verify bên B).
- **H5 `--branch-samples 6`** (b7174d4): câu bị cổng lấy 6 mẫu nhánh (mẫu đầu greedy), bỏ phiếu như thường trên 6 mẫu đó (mẫu 0–2
  chỉ để qua cổng). Job `dm-h3` (02:40 VN, `_stage_h3`): p6_* (planner) và h6_* (harness) trên cùng 104 câu. Đây là phép thử cuối của
  nhánh câu khó: nếu 6 mẫu nhánh không hơn 6 mẫu thường thì dừng hướng này.
- **Kết quả dm-h3 phần planner 6 mẫu (H5)** (02:40 → 03:40 VN, A100): holdout **−0.0034 ± 0.0046** (13 câu đổi: sửa đúng 5 =
  2 sai→đúng + 3 abstain→đúng; hỏng 7 = 4 đúng→sai + 3 đúng→abstain; thêm 1 unanswerable sai ⇒ precision unanswerable 0,96);
  bộ khó **−0.0141 ± 0.0124** (sửa 3, hỏng 8; control 0). Cổng V3: FAIL cả hai. Từng mẫu planner trên holdout rất tốt (đúng 0,73 /
  sai 0,09 so với 0,62 / 0,23) nhưng trên bộ khó KHÔNG hơn (0,54 / 0,24 so với 0,56 / 0,21): 6 mẫu cùng khung = sai tương quan,
  đúng→sai 4 câu mỗi bộ đều là khung đọc sai (đơn vị, kiểu trả lời, lọc kê đơn). **Planner cho học sinh: dừng.**
- **Kết quả dm-h3 phần harness 6 mẫu (H5), holdout**: **−0.0085 ± 0.0045** (15 câu đổi: sửa đúng 3, hỏng 10 = 6 đúng→abstain + 4 đúng→sai).
  Từng mẫu harness-6: đúng 0,68 / sai 0,20 — không hơn mẫu thường (0,62 / 0,21) bao nhiêu; 384 lượt: 71 % là "code → nop" 2 lượt,
  vẫn 0 lần `xem`/`doc_luat`, 72 lượt không đọc được lệnh. Cổng V3: FAIL. **Harness cho học sinh: dừng** (chờ h6_hard chỉ để đủ bảng).
- **Kết quả dm-h3 phần harness 6 mẫu, bộ khó** (03:50 VN, job 69′): **−0.0211 ± 0.0112** (11 câu đổi: sửa 2 abstain→đúng + 1 sai→abstain,
  hỏng 4 đúng→sai + 3 đúng→abstain + 1 abstain→sai; control 0). Từng mẫu 0,56 / 0,24 (nền 0,48 / 0,23). Cổng V3: FAIL.
- **Kết luận Phiên A (04:00 VN)**: 6 cấu hình nhánh câu khó × 2 bộ, Δ từ −0.003 đến −0.021, không Δ dương ⇒ dừng planner và harness
  cho học sinh; code giữ sau cờ (mặc định tắt). Lý do cốt lõi: (1) nền 6 mẫu + selector + lone đã tận dụng tốt sự đa dạng của mẫu
  thường; (2) mẫu nhánh tốt hơn từng mẫu nhưng tương quan (cùng khung / cùng vòng lặp) nên đồng thuận của nó rẻ, sai thì sai cả nhóm;
  (3) phần sai còn lại của học sinh là sai đồng thuận 6/6 — cần tri thức (luật/hint) hoặc trọng tài tất định (IR), không cần thêm mẫu.
  Báo cáo: `work/REPORT_2026-11-02.md`. Bản nộp vẫn `v34_s14m_student`. Chờ `dm-s14o` (bước 130/262 lúc 03:39).

### s14o — chưng cất 2 chương trình/câu (job `dm-s14o`, G4, 01/11 23:35 → 02/11 ~10:30 VN)
- Train: 4181 ví dụ (7244 sinh ra, trừ 10 shop holdout), 262 bước, loss cuối 0,015 (trung bình đoạn cuối ~0,08); chậm hơn dự kiến
  (1,5–3′/bước, G4 bị chia sẻ) nên bám lại job với ngân sách 420′ lúc 05:40 để eval không bị cắt ở 09:35.
- **Bộ khó 426** (`ab.py` so với s14m, 08:00 VN): **+0.9648 vs +0.9507 (+0.0141 ± 0.0120, σ_shop 0.0077; 7 hơn / 4 kém)**; sai 6 vs 9,
  abstain bằng nhau; control 200 câu đúng→sai 0; code chạy được 0,968 vs 0,957; thời gian −3 %. **Cổng V3: PASS** trên bộ khó.
  Chờ public (trùng 27B) và holdout 1182 — S1: chỉ thay s14m nếu holdout cũng ≥ nền.
- **Public 1000 của s14o** (08:35 VN; chạy với code ea9659f = CHƯA có đợt luật 2 của 02/11): một mình trùng 27B (v32_ref27b_hints)
  **964**/1000, abstain 20, khác 16 (s14m một mình 958 / 25 / 17). Ghép theo luật cố định "run mới trả lời thắng" lên v34: 979
  (v34 981): 7 câu về phía 27B, 9 câu rời 27B (3 câu bán số hộp 5→3, −121, unanswerable sai…) ⇒ trên public s14o KHÔNG hơn s14m+luật.
  Biến thể chỉ điền 7 abstain của v34: 984 (3 câu trùng 27B 6/6, 6/6, 4/6; 1 câu lone 2/6 khác) — nhưng chọn luật ghép theo độ trùng
  public là chọn theo public, chỉ ghi để tham khảo. Việc đúng: chạy lại 33 + 11 câu bị đổi prompt bằng s14o + code hiện tại
  (`_stage_s14o`, `work/rerun_s14o_pub_ids.json`), rồi ghép đúng luật — chờ holdout trước (S1).
- **Holdout 1182 của s14o** (08:55 VN): **+0.9848 vs s14m +0.9788 (+0.0059 ± 0.0050, σ_shop 0.0044; 9 hơn / 5 kém)**; sai 7 vs 10,
  abstain 4 vs 5, precision unanswerable 1.00 cả hai, thời gian bằng nhau. Cổng V3 với holdout làm bộ chính: Δ < +0.01 (FAIL về độ lớn)
  nhưng với bộ khó làm bộ chính thì PASS (+0.014) và holdout là "bộ kia" ≥ −0.003 ⇒ **S1 đạt: s14o ≥ s14m trên cả hai bộ**, nhận s14o
  làm học sinh mới. Job `dm-s14q` (09:00 VN, `_stage_s14o` = adapter s14o + code HEAD 2fbde40): chạy lại 44 câu public + 11 câu bộ khó
  bị đổi prompt bởi hai đợt luật (`work/rerun_s14o_*_ids.json`) → ghép **v35_s14o_student** = s14q_pub > s14o_public > v34.
- **Kết quả dm-s14q** (09:23 → 09:44 VN, G4, 13,4′; lần 1 lỗi upload tạm thời, lần 2 chết theo watcher khi laptop hết RAM): 44 câu
  public với s14o + code hiện tại: trùng 27B 40, abstain 3, khác 1 (v34 trên cùng 44: 41). 11 câu bộ khó: 11/11 đúng nhãn.
  **`submissions/v35_s14o_student.jsonl`** = s14q_pub > s14o_public > v34: 998 trả lời / 2 abstain, trùng 27B **979**/1000
  (v34 981; 20 câu đổi: 8 về phía 27B, 10 rời) ⇒ ước +0.895 ± 0.005 — **ngang v34 trên public** dù hơn trên bộ khó (+0.014) và
  holdout (+0.006). Hai thước nhãn nói s14o tốt hơn một chút; thước 27B trên public nói hoà. Khuyến nghị: v34 vẫn là bản chính;
  v35 nộp để đo nếu còn lượt (không chọn theo public, chỉ đo).

### Điểm LB 02/11 sáng: học sinh **+0.896** (user báo; v34 ước +0.897, v35 ước +0.895 — chưa rõ bản nào, cả hai khớp ước tính).
  Tham chiếu 27B vẫn +0.932 (v32_ref27b_hints). Khoảng cách học sinh ↔ 27B ≈ 0.036 ≈ 36 câu; 27B ↔ 1.000 ≈ 34 câu sai mà train (+1.000)
  và 2.4T (trùng 829/830) không chỉ ra được ⇒ 27B bão hoà với lớp luật hiện tại; bản nộp cuối phải ≤15B nên việc đáng làm là thu hẹp
  khoảng cách học sinh (36 câu), không phải đẩy 27B.

### dm-v40 (02/11, 14:47 → 18:11 VN, G4 97 GB, 193′): v40 = học sinh s14o + nhánh v40 (v3-A + v3-B: C1, C3, `--abstain-unread`)
  Cờ: v34 + `--abstain-unread`. So với s14o cùng cờ v34 (`ab.py`; shop lạ: `perturb_shops.py report v40_la v40_ho`):

  | bộ | s14o | v40 | Δ ± SE | ghi chú |
  |---|---|---|---|---|
  | bộ khó 426 | +0.9648 | +0.9648 | +0.0000 ± 0.0047 | 2 hơn / 2 kém; control 200 đúng→sai 0; precision unans. 1.00 (36) cả hai; thời gian bằng |
  | holdout 1182 | +0.9848 | +0.9831 | −0.0017 ± 0.0029 | 1 hơn / 2 kém (≥ −0.003); precision 1.00 (26); thời gian 22.2 vs 22.4 s |
  | shop lạ order | 0.8706¹ | 0.9797 | −0.0034 ± 0.0030 so với gốc | C1 + C3 (biz_117 về 0) |
  | shop lạ cols | 0.8486¹ | 0.8883 | | biz_123: bỏ hết thay vì sai hết (C2) |
  | shop lạ fmt / money | 0.9763¹ | 0.9814 / 0.9788 | −0.0017 / −0.0042 so với gốc | |
  | public: trùng 27B (một mình) | 964 | 969 | | abstain 20 → 17 |

  ¹ nền shop lạ là s14m + code cũ (v3_base_la); hiệu ứng code đã đo cùng mô hình ở dm-c1 (order 0.8706 → 0.9712).
  **Cổng chung: PASS** với shop lạ làm bộ chính (order +0.11, cols +0.04 ≫ +0.01), holdout và bộ khó ≥ −0.003, control 0,
  precision không giảm, thời gian 1.0×. Trên shop thật hai bản ngang nhau (đúng như dự kiến: C1–C3 là no-op ở shop chuẩn).
  **`submissions/v36_v40_student.jsonl`** = v40_public > v34 (luật cố định "run mới trả lời thắng", như v35): 998 trả lời / 2 bỏ,
  trùng 27B **981**/1000 (v35 979, v34 981) ⇒ `private_check` ước +0.904 (v35 +0.901, v34 +0.907 cùng công thức; LB thật v34/v35
  ≈ +0.896 ⇒ v36 ≈ +0.897 ± 0.005, hoà trong nhiễu). Khuyến nghị: **v36 làm bản chính cho private** — bằng v34/v35 trên public,
  hơn trên nhãn (s14o) và không sập khi shop private đổi thứ tự dòng / tên cột. Lệnh cuối phải có `--abstain-unread`.

### Điểm LB 02/11 tối: **v36_v40_student +0.900** (user báo; ước +0.897 ± 0.005 theo độ trùng 27B — khớp).
  Học sinh ≤15B tốt nhất tới giờ (v34/v35 ≈ +0.896). Khoảng cách tới tham chiếu 27B (+0.932) còn 0.032 ≈ 32 câu.
### Bảng chữ tiếng Việt `--vilex` (02/11 tối, nhánh `vilex`; work/PROMPT_VILEX.md)
- **Code** (2a07aba, 6741ad2, 7df47de): `datamate/vilex.py` = bản nháp `work/vi_lex/vilex.py`, hành vi giữ nguyên; từ vựng dựng
  lúc chạy từ rulebook + README của split + sổ tay EXTRA + `datamate/vilex_vocab.json` (chữ có dấu và cặp chữ có dấu của câu hỏi
  TRAIN, `scripts/build_vilex_vocab.py`). Chạy lại `eval_train.py` / `make_variants.py` trên module mới: bảng số và
  `train_variants.jsonl` **giống từng byte** `ket_qua_*.txt` (lệch 0). Bật cờ: dưới dòng Question thêm câu viết lại (khi có chữ đổi)
  và các chữ hai nghĩa; gợi ý = gợi ý câu gốc ∪ gợi ý mới của câu viết lại (`hints.hint_union`, không bao giờ mất gợi ý cũ; gợi ý
  chỉ câu gốc bật được log ở `vilex.dropped_candidates`). Tắt cờ: prompt y hệt (test so sha256 50 prompt train chụp trước khi sửa).
  Bảng chữ 0,11 ms/câu, nạp 0,33 s. ViLexNorm / ViDia2Std / visonorm không vào `solution/`.
- **Bộ đo**: `work/vi_lex/split_variants` = 900 câu (150 × 6 kiểu) của 10 shop holdout, seed 0, đáp án = câu gốc. Prompt đổi khi
  bật cờ: holdout 636/1182, bộ khó 249/426 (control 120/200), public 631/1000, biến thể 874/900 (`work/vx_*_ids.json`).
  Rò từ vựng (câu gốc của 10 shop holdout nằm trong từ vựng): bỏ chúng ra thì 37/900 câu biến thể và 26/636 câu holdout viết lại
  khác; số câu khôi phục đúng gần như không đổi ⇒ dùng từ vựng đầy đủ, ghi lại.
- **Job dm-vilex** (G4, 18:37 → 20:19 VN, 103′; học sinh s14o, cờ v34 như s14o_ho / s14o_hard): biến thể tắt / bật cờ (900),
  holdout và bộ khó bật / tắt cờ CHỈ trên câu có prompt đổi, ghép bằng `mix_runs.py` lên s14o_ho / s14o_hard. Bản tắt cờ trên cùng
  tập con là đối chứng cùng code (s14o_* chạy code cũ hơn) — cổng đọc theo cặp sạch "mix on vs mix off".

  | bộ | n | tắt | bật | Δ ± SE | σ_shop | bật hơn / kém | ghi chú |
  |---|---|---|---|---|---|---|---|
  | biến thể: bỏ dấu | 150 | +0.9600 | +1.0000 | +0.040 ± 0.023 | 0.020 | 3 / 0 | gốc +1.000 |
  | biến thể: chat | 150 | +0.9867 | +1.0000 | +0.013 ± 0.013 | 0.012 | 1 / 0 | gốc +0.993 |
  | biến thể: miền Trung | 150 | +0.9267 | +0.9867 | +0.060 ± 0.025 | 0.017 | 6 / 0 | gốc +0.993 |
  | biến thể: miền Nam | 150 | +0.9467 | +1.0000 | +0.053 ± 0.026 | 0.036 | 4 / 0 | gốc +1.000 |
  | biến thể: gõ sót telex | 150 | +0.8667 | +1.0000 | +0.133 ± 0.037 | 0.026 | 13 / 0 | gốc +1.000 |
  | biến thể: bỏ dấu + chat | 150 | +0.9333 | +1.0000 | +0.067 ± 0.028 | 0.029 | 6 / 0 | gốc +0.993 |
  | **biến thể: tất cả** | 900 | +0.9367 | +0.9978 | **+0.061 ± 0.011** | 0.013 | 33 / 0 | gốc +0.997 |
  | holdout 1182 (ghép) | 1182 | +0.9822 | +0.9932 | **+0.011 ± 0.005** | 0.003 | 9 / 2 | sai 8 → 2; vs s14o_ho +0.0085 |
  | bộ khó 426 (ghép) | 426 | +0.9671 | +0.9789 | **+0.012 ± 0.010** | 0.009 | 5 / 2 | control 200: đúng→sai 0; vs s14o_hard +0.014 |

  Precision unanswerable 1.00 ở mọi bộ (36 / 26 / 900-bộ), thời gian 22.4 vs 22.5 s (holdout), 25.2 vs 24.8 s (bộ khó), 23.8 vs
  23.5 s (biến thể) ⇒ ≤ 1.02×. **Độ mong manh** (bước 6, biến thể tắt cờ so với câu gốc trong s14o_ho): −0.060 tất cả; gõ sót
  telex −0.133, bỏ dấu + chat −0.060, miền Trung −0.067, miền Nam −0.053, bỏ dấu −0.040, chat −0.007 ⇒ bật cờ lấy lại gần hết
  (bật − gốc +0.001). Học sinh mong manh nhất với telex và tiếng địa phương; không cần dạy lại khi đã có bảng chữ.
  Holdout: 9 câu thắng, 2 câu viết lại khác nếu bỏ rò từ vựng (q_3fe3…, q_d93c…) ⇒ cận dưới ≈ +0.004, vẫn ≥ −0.003. Thua: "ly size
  M" (2 câu, câu viết lại đúng — nhiễu mẫu?), "tieenf → tiền" (đúng). Cần soi: "lo" → "lô" thay vì "lọ" ở q_4d35… (thắng dù sai chữ).
  **Cổng C: PASS** (biến thể +0.061 ≥ +0.01, kiểu kém nhất chat +0.013 ≥ −0.01; holdout +0.011 và bộ khó +0.012 ≥ −0.003; control 0;
  precision không giảm; thời gian ≤ 1.1×) ⇒ **bật `--vilex` trong `predict.sh`**. Việc tiếp: chạy lại 631 câu public có prompt đổi,
  ghép bản nộp mới theo luật cũ (run mới trả lời thắng), ghi số câu đổi + độ trùng 27B; không chọn theo public.
- **predict.sh** (baa9e05): thêm `--zero-unanimous` và `--abstain-unread` (mọi bản nộp v34–v36 và mọi A/B đều chạy với chúng) cạnh
  `--vilex`; Docker giờ chạy đúng cấu hình đã đo. Tắt một cờ: đặt biến thành một dấu cách (`ZERO_UNANIMOUS=" "`), không phải
  rỗng (`${X:-…}` coi rỗng là chưa đặt — giống `CAPS` sẵn có).
- **dm-vxpub** (20:24 → 20:59 VN, G4, 27.8′): 631 câu public có prompt đổi, s14o + v40 0a4c7e6 + cờ của v36 + `--vilex`.
  **`submissions/v37_vilex_student.jsonl`** = vx_pub_on > v36 (luật "run mới trả lời thắng"): 998 trả lời / 2 bỏ; **9 câu đổi** so
  với v36: 7 về phía 27B (chữ tắt "sp", "bnhiu", "dthu", "th này", "nượt", "rứa", câu không dấu "quan loi that"), 1 rời 27B
  (q_6c4f…, câu không dấu "hsd … toi het"), 1 khác cả hai. Trùng 27B **987**/1000 (v36 981) ⇒ `private_check` +0.913 (v36 +0.904,
  LB thật +0.900) ⇒ v37 ước **≈ +0.909 ± 0.005**. Không chọn theo public: v37 là bản đúng luật sau khi cờ qua cổng trên nhãn.

### Điểm LB 02/11 khuya: **v37_vilex_student +0.912** (user báo; ước +0.909 ± 0.005, công thức độ trùng +0.913 — khớp, lệch −0.001).
  Học sinh ≤15B tốt nhất (v36 +0.900 → v37 +0.912 = +12 câu; `--vilex` +0.012 trên public ≈ đúng mức đo trên holdout +0.011).
  Khoảng cách tới tham chiếu 27B (+0.932): 0.020 ≈ 20 câu. `private_check` (v37, LB thật): lạc quan +0.912 [0.894, 0.930],
  trung tâm +0.899 [0.882, 0.917] (ngành mới kém +0.043: dev_014 +0.810, dev_012 +0.883), bi quan +0.871 [0.854, 0.889].
  Tái lập |ΔPA| 0.002 (≤ 0.03). Docker CHƯA build — rủi ro số 1 (image hỏng ⇒ private = 0). L5 không đo được thời gian từ
  v40_public (log không có mốc giờ); dm-v40 đo được 7336 câu / 193′ trên G4 ⇒ ≈ 26′ / 1000 câu.

## Tiếng Việt ổn định — nhánh `tiengviet` (02/11 khuya → 03/11; work/PROMPT_TIENG_VIET.md, báo cáo work/bao_cao/2026-11-03_tieng_viet_on_dinh.html)
Hướng: không vá theo shop / ngành / câu; đi qua 5 tầng của tiếng Việt (chữ viết, từ ngữ, ngữ pháp, cách nói, nghĩa buôn bán), mỗi
tầng một bộ thử dùng chung mọi ngành, sửa đúng tầng gãy, mỗi cờ qua cổng (không ngành nào tụt) mới bật. Luật chống học thuộc đề:
mọi luật là hiện tượng chung của tiếng Việt có nguồn (từ điển / ngữ pháp / mục rulebook); không đọc câu public khi viết luật.

### Bước 1 — bộ thử độ bền 5 tầng + thước ổn định (e51b141, `scripts/tv_suite.py`, `tests/test_tv_suite.py` 31 test)
- Nguồn: 484 câu train **viết chuẩn** của 10 shop holdout (bảng chữ vilex không sửa / không nghi chữ nào, ≥ 60 % chữ thường có dấu,
  ≥ 4 chữ): VLXD 98 · nhà thuốc 140 · quán ăn 95 · tạp hoá 45 · đồ uống 106. Mỗi hiện tượng lấy đều 20 câu / ngành (ngành thiếu
  thì bù vòng tròn từ ngành khác); câu biến thể = câu gốc qua MỘT luật, đáp án = đáp án câu gốc; luật không chắc thì trả None (bỏ câu).
- 21 hiện tượng (`work/tiengviet/SUITE.md` có bảng n × ngành): tầng 1 bỏ dấu 100 · telex 100 · VNI 100 · kiểu đặt dấu cũ/mới (huỷ/hủy,
  hoà/hòa; không đụng tên riêng, không đụng "của") 58 · i/y (tỉ/tỷ, quý/quí) 56 · Unicode NFD 100 · chen tiếng Anh (revenue, order,
  cancel, best seller, total, check…) 100; tầng 2 miền Trung 100 · miền Nam 100 · miền Bắc 44 · Hán-Việt → thuần Việt (chỉ cặp
  rulebook: doanh thu = tiền bán §1, sản phẩm = hàng §3, công nợ = nợ §4…) 100 · số bằng chữ (ba triệu ba trăm nghìn đồng, ba chục,
  một tá, N triệu rưỡi; không đụng số trong ngày / tháng / tên hàng / size) 95 · tiền lóng (55k, 1tr5, 53 củ, 5 lít / xị, tỏi) 17;
  tầng 3 đảo trật tự (trạng ngữ thời gian đầu ↔ cuối câu, gợi ý thời gian phải y nguyên) 100 · bỏ chủ ngữ 76 · đổi từ hỏi (bao nhiêu /
  mấy / nhiêu; gì / nào) 100 · mốc (trên N = hơn N = quá N; từ N trở lên = ít nhất N — rulebook §2) 18 · so sánh (hơn hay kém X =
  tăng hay giảm so với X — §1) 8; tầng 4 thêm lời rào 100 · bỏ lời rào 100; tầng 5 đồng nghĩa buôn bán có mục rulebook (bán chạy nhất =
  bán được nhiều nhất = hot nhất §3; bán được bao nhiêu tiền = doanh thu §1; tuần rồi = tuần trước §2; bị huỷ = ở trạng thái huỷ §1;
  trả nợ = thu nợ §4; ế = không bán được §5…) 100. **Tổng 1674 câu** (VLXD 350 · nhà thuốc 375 · quán ăn 326 · tạp hoá 252 · đồ uống 369).
  Bỏ: đơn vị Việt (lạng / cân / yến) — rulebook và README không quy đổi, không chắc nghĩa.
- Sửa khi soi ví dụ: "đắt" ↔ "mắc" chỉ khi rõ là giá ("ngày nào bán đắt nhất" = đắt hàng, không phải mắc); "nỏ" (Nghệ) chỉ là phó từ
  phủ định, không thay tiểu từ hỏi "… không?" cuối câu; số trong tên hàng ("Thép phi 6 Hòa Phát") và chữ hoa sau dấu chấm.
- Thước ổn định: `work/tiengviet/stab/` = 299 câu gốc (đều ngành) × (câu gốc + 4 cách nói ghép ngẫu nhiên 1–2 hiện tượng khác tầng,
  tầng chữ viết áp sau cùng) = **1495 câu**; ổn định = % nhóm mà mọi cách nói ra cùng đáp án (không cần nhãn, đo được trên shop lạ).
  Câu gốc chạy lại trong cùng job cho luôn nhiễu lượt chạy so với `vx_ho_on_mix`.
- Báo cáo: `scripts/tv_report.py run <tv_dir> <run> --orig <run gốc>` (PA biến thể vs gốc theo hiện tượng / tầng / ngành / tầng × ngành,
  độ ổn định theo ngành và theo hiện tượng, 10 ví dụ mỗi hiện tượng) và `tv_report.py ab <tv_dir> <A> <B>` (cổng một cờ trên bộ thử:
  Δ theo hiện tượng, ngành kém nhất ≥ −0.01, ổn định hai bên). `tests/test_tv_report.py` 3 test.
- **Job tv1** (G4, 22:40 VN 02/11 →): học sinh s14o, cờ như vx_* (`--min-votes 3 --select split --lone --caps --zero-unanimous
  --vilex`, 6 mẫu, workers 16) trên một split gộp `work/tiengviet/all` (3169 câu = suite 1674 + stab 1495); câu gốc để so = `vx_ho_on_mix`.
  Stage `../_stage_tv` 523 MB (adapter 514 MB). Chú ý: Colab đang có 2 phiên G4 `zac26-*` của dự án khác chạy cùng lúc (20 unit/giờ),
  balance 265 unit lúc phóng.

### Bước 2a — cờ `--vilex2` (tầng 1–2; a425788, mặc định TẮT; `datamate/vilex2.py`, `tests/test_vilex2.py` 36 test)
- Thứ tự: NFC + giải mã VNI trước (vilex cũ không đọc được), rồi bảng chữ cũ, rồi phần còn lại trên kết quả của nó (kiểu đặt dấu /
  i-y quy về chữ có trong từ vựng; tiếng Anh → nghĩa (từ điển; sale hai nghĩa chỉ bị nghi); địa phương thêm coi giúp / lẹ / mướn /
  xài / hư / ổng / bả / tụi; số bằng chữ và tỏi / tỉ đồng / chục / tá → chữ số). Làm phần tiếng Anh TRƯỚC bảng chữ cũ thì "kiểm tra"
  bị bảng cũ đọc lại thành "kiểm trả" (câu không dấu) — soi 80 câu holdout/khó mới thấy; cũng thấy "2025 tỉ lệ" → 2 nghìn tỉ,
  "Enterogermina 2 tỷ/5ml" → tiền ⇒ tỉ/tỷ chỉ khi đứng trước đồng / trở / là / cuối câu, không sau số của ngày / năm; lít / xị
  bỏ (lít = lít thật trong tạp hoá / VLXD; bảng cũ đã đoán sẵn); k / tr / củ / triệu để nguyên vì gợi ý Amounts đã đọc.
- `--vilex` một mình: byte-identical (sha256 normalize() của 3000 câu train, `tests/data/vilex_norm_sha.json`). Cờ tắt: predict.sh
  `${VILEX2:-}` rỗng.
- Prompt đổi khi bật (`scripts/tv_changed_ids.py`, `work/tv_vilex2_*_ids.json`): holdout **59**/1182 (tiếng Anh 44, địa phương 17),
  bộ khó **23**/426, bộ thử **463**/1674 (VNI 192, tiếng Anh 121, unicode 100, số bằng chữ 58, kiểu đặt dấu 57, địa phương 31,
  i/y 23), bộ ổn định **454**/1495. Tiền lóng của bộ thử (55k, 1tr5, 53 củ) đã được gợi ý Amounts đọc từ trước ⇒ không đổi prompt.
- **Job tv2** (A100 vì G4 hết chỗ, 22:55 VN →, `_stage_tv2` 597 MB): `--vilex2` chỉ trên các câu prompt đổi (suite + stab 917 câu trong split gộp;
  holdout + khó 66 câu trong split train rút gọn 15 shop), rồi ghép `mix_runs.py` lên tv_all / vx_ho_on_mix / vx_hard_on_mix.
  Cổng: hiện tượng liên quan Δ ≥ +0.01; holdout & khó Δ ≥ −0.003; không ngành nào tụt > 0.01; control đúng→sai 0; precision
  unanswerable không giảm; thời gian ≤ 1.3×.

### Bước 2b — cờ `--structure` (tầng 3–4; 59fb24d, mặc định TẮT; `datamate/structure.py`, `tests/test_structure.py` 4 test)
- Bộ đọc ngữ pháp câu hỏi, xác định: thêm vài dòng "Question structure" sau dòng Question, KHÔNG viết lại câu. Mỗi dòng là một luật
  chung của tiếng Việt / một mục rulebook: loại đáp án từ từ hỏi (có…không/chưa → boolean; lần lượt / mỗi / từng / top N / những…nào
  → list; ai / …nào → string; ngày nào → date; tháng nào → tháng; % / tỉ lệ / chiếm → percent; bao nhiêu / mấy → number; rulebook
  §9 format); ngưỡng (§2: quá / hơn / trên N không gồm N, từ N trở lên gồm N; từ điển: ít nhất / tối đa / không quá / chưa tới);
  so sánh (§1: chênh lệch / hơn kém / tăng giảm = kỳ hỏi − kỳ so, giảm ra số âm; phần trăm thay đổi / tăng trưởng = tương đối);
  phủ định (không / chưa / chẳng / nỏ + động từ); "hay" = hoặc (giữa hai vế) / thường (trước động từ); rào đón đầu / cuối câu vô
  nghĩa. Lỗi soi được khi thử trên bộ thử (không đọc public): "… không ạ?" chưa nhận là có/không vì "ạ" đứng sau "không" ⇒ bỏ
  đuôi rào trước khi xét; "từ 50 phần trở lên" sót ngưỡng vì bảng đơn vị cứng ⇒ số + tối đa một từ đơn vị bất kỳ.
- Trên split gộp suite + stab: 2612/3169 câu có ≥ 1 dòng (loại đáp án 2522: number 1409 · percent 698 · list 228 · string 117 ·
  date 52 · boolean 18; rào đón 1057; "hay" 176; so sánh 223; ngưỡng 103; phủ định 22). Cờ tắt: prompt byte-identical (test).
- Đo (job tv3, chờ máy trống; `_stage_tv3` 752 MB, `work/tv3_all_ids.json`, `work/tv3_train_ids.json`): vì cờ đổi prompt của
  gần như mọi câu, chạy suite tầng 3–4 (502 câu: đảo trật tự / từ hỏi / thêm rào / bớt rào / bỏ chủ ngữ / mốc / so sánh) +
  stab 100 câu gốc × 5 (498) + holdout 1182 + khó 226 + control 200 — 2372 câu ≈ 2 h G4. Cùng cổng như 2a.

### Kết quả bước 1 — job tv1 (G4, 22:40 → 00:00 VN 03/11, 3169 câu, `runs/tv_all`; `work/tiengviet/tv1_report.{txt,json}`)
Độ bền = PA câu biến thể − PA câu gốc (cùng học sinh s14o, cùng cờ vx; gốc chạy lại trong job: nhiễu 0/300 câu khác).

| hiện tượng (tầng) | n | gốc | biến thể | Δ ± SE | gốc đúng → biến thể sai |
|---|---|---|---|---|---|
| **vni** (1) | 100 | 1.000 | 0.790 | **−0.210 ± 0.059** | 12 |
| **sobangchu** (2) | 96 | 0.979 | 0.813 | **−0.167 ± 0.051** | 13 |
| **english** (2) | 100 | 1.000 | 0.950 | −0.050 ± 0.026 | 4 |
| bac (2) | 45 | 1.000 | 0.956 | −0.044 ± 0.031 | 2 |
| nam (2) | 100 | 1.000 | 0.980 | −0.020 ± 0.020 | 1 |
| nfd (1) | 100 | 1.000 | 0.990 | −0.010 ± 0.010 | 1 |
| bodau, telex, daucu, iy (1); trung, hanviet, tienlong (2); daotrattu, tuhoi, bochungu, moc, sosanh (3); themrao, borao (4); dongnghia (5) | 1133 | ≥ 0.99 | ≥ 0.99 | 0.000 (moc +0.06, trung +0.01: nhiễu) | 0 |

- Theo tầng: **1: −0.044 ± 0.011 · 2: −0.042 ± 0.012** · 3: +0.003 · 4: 0 · 5: 0. Theo ngành: nhà thuốc −0.045 (tầng 2 −0.125: số
  bằng chữ trong tên thuốc), quán ăn −0.028, đồ uống −0.024, VLXD −0.017, tạp hoá −0.016. Tất cả 1674: −0.027 ± 0.005.
- Độ ổn định (300 câu gốc × 5 cách nói): **0.927** ổn định (= ổn định và đúng hết); nhà thuốc 0.844 (VNI + số bằng chữ), quán ăn 0.969,
  đồ uống 0.952, VLXD 0.938, tạp hoá 0.933. Cách nói trùng đáp án gốc thấp nhất: sobangchu 0.83, bac 0.91, vni 0.91, borao 0.94.
- Soi lỗi (bộ thử, không đọc public): VNI — mô hình đọc "d9a6u2 năm" / "thang1 tru7o7c1" sai mốc thời gian (ra số khác hẳn hoặc
  bỏ). Số bằng chữ — **12/14 lỗi là số trong TÊN HÀNG** ("hộp hai mươi gói", "mười vỉ x mười viên" → không tìm thấy hàng → abstain /
  unanswerable); ngoài tên hàng chỉ 2/69 sai ("năm khách nào" đọc thành năm = year; "một trăm hai mươi ngày"). Tiếng Anh — "cancel"
  4/4 lỗi (abstain hoặc 0), các từ khác đúng. Bắc — "thế", "cốc" → abstain 2. Nam — "Coi giúp … hộp 31 viên" ra 1 thay vì 25.
- **Kết luận**: tầng gãy là **1 (VNI) và 2 (số bằng chữ, tiếng Anh)** — đúng phạm vi `--vilex2` (giải mã VNI, số chữ → số, từ điển
  tiếng Anh có cancel → huỷ) đang đo ở tv2. Tầng 3–5 đã 0.99–1.00 ⇒ `--structure` (2b) không thể đạt +0.01 trên hiện tượng liên
  quan ⇒ **huỷ job tv3**, giữ cờ ở trạng thái tắt, không tốn 2 h G4. `--paraphrase-vote` / `--fewshot` cũng không có tầng gãy để
  nhắm ⇒ không làm. Bước 3 (dạy lại s14r) chỉ khi sau `--vilex2` còn hiện tượng gãy > 0.03.
- Ghi chú bộ thử: biến thể số-bằng-chữ đổi cả số đóng gói trong tên hàng (12/27 câu nhà thuốc) — người dùng thật hiếm gõ "hộp hai
  mươi gói", nhưng giữ nguyên để so trước/sau; báo cáo tách riêng "trong / ngoài tên hàng".

### Kết quả bước 2a — `--vilex2` (job tv2 A100 22:55 → 00:06; tv2b G4 00:15 → 00:33, 29 câu; `work/tiengviet/tv2_gate.txt`, `tv2b_gate.txt`)
Đo lần 1 (a425788): bộ thử **+0.017 ± 0.005** (VNI +0.16, tiếng Anh +0.05, số chữ +0.06; ổn định 0.927 → 0.957; không ngành
nào tụt) nhưng holdout **−0.002** (2 câu đúng→sai, 0 câu ngược lại) và bộ khó **−0.009** (1 câu) ⇒ chưa qua cổng (holdout / khó
≥ −0.003). Soi 7 câu đúng→sai (holdout, khó, bộ thử): 3 câu cùng một cơ chế — vilex2 viết lại từ trong **rào đón vô nghĩa**
("check giùm" → "kiểm tra giùm", "coi giùm" → "xem giùm") làm học sinh tách phiếu → abstain; 4 câu còn lại là nhiễu phiếu (câu
VNI giải mã đúng vẫn abstain). Luật chung rút ra (eaf1609): **từ nằm trong rào đón đầu / cuối câu không bao giờ được viết lại**
(rào đón không mang nghĩa, viết lại chỉ thêm nhiễu; dùng mẫu rào của `structure.py`); giải mã VNI chấp nhận kiểu đặt dấu khác
("huy3" → hủy → huỷ của từ vựng). Số câu prompt đổi: holdout 59 → 16, khó 23 → 4, bộ thử + ổn định 917 → 836; chạy lại đúng
29 câu prompt còn khác (tv2b), phần còn lại ghép từ tv2 (`scripts/filter_run.py` + `mix_runs.py`).

Đo lần 2 (eaf1609, `runs/tv2b_all_mix`, `tv2b_ho_mix`, `tv2b_hard_mix`):

| thước | A (vilex) | B (vilex2) | Δ ± SE | đúng→sai / sai→đúng |
|---|---|---|---|---|
| bộ thử 1674 | 0.970 | 0.989 | **+0.019 ± 0.005** | 1 / 21 |
| · vni 100 | 0.790 | 1.000 | +0.210 ± 0.059 | 0 / 12 |
| · sobangchu 96 | 0.813 | 0.885 | +0.073 ± 0.034 | 0 / 5 |
| · english 100 | 0.950 | 1.000 | +0.050 ± 0.026 | 0 / 4 |
| · nfd 100 | 0.990 | 0.980 | −0.010 ± 0.010 | 1 / 0 (nhiễu) |
| ngành kém nhất: tạp hoá | | | +0.016 | |
| ổn định 300×5 | 0.927 | **0.967** | | |
| holdout 1182 | 0.9932 | 0.9932 | **0.000** | 0 / 0 |
| bộ khó 226 | 0.9602 | 0.9602 | **0.000** | 0 / 0 |
| control 200 đúng→sai | | | 0 | |
| precision unanswerable | 1.00 (26) | 1.00 (26) | | |
| thời gian / câu (bộ thử) | 19.3 s | 22.5 s | 1.17× | |

Cổng PROMPT_TIENG_VIET: hiện tượng liên quan ≥ +0.01 ✓ · holdout & khó ≥ −0.003 ✓ (0.000) · không ngành tụt ✓ · control 0 ✓ ·
precision ✓ · thời gian ≤ 1.3× ✓ ⇒ **đạt** (`ab.py` in GATE FAIL vì nó dùng ngưỡng mặc định +0.01 của nó, không phải tiêu chí này).
Còn gãy: sobangchu 0.885 — 9 câu sai, 8 câu là **một từ số đứng ngay trước loại từ trong tên thuốc** ("hộp mười vỉ x tám viên")
mà luật ≥ 2 từ số không bắt; 1 câu "năm khách nào" (năm = 5 / năm = year, cố ý không đụng). Luật chung thêm (648e117): một từ số
(hai/ba/bốn/sáu/bảy/tám/mười; bỏ một = mạo từ, năm = year, tư/chín/lăm/mốt) ngay trước loại từ / đơn vị → chữ số. Prompt đổi
thêm: bộ thử 66, holdout 1 (biz_130), khó 0 ⇒ job tv2c chạy lại 67 câu.

### Kết quả cuối bước 2 — `--vilex2` BẬT mặc định (648e117 + predict.sh; job tv2c G4 00:39 → 01:06, 67 câu; `work/tiengviet/tv2c_gate.txt`)

| thước | vilex (A) | vilex2 (B) | Δ ± SE | đúng→sai / sai→đúng |
|---|---|---|---|---|
| bộ thử 1674 | 0.970 | **0.993** | **+0.023 ± 0.005** | 1 / 27 |
| · vni 100 | 0.790 | 1.000 | +0.210 ± 0.059 | 0 / 12 |
| · sobangchu 96 | 0.813 | 0.958 | +0.146 ± 0.044 | 0 / 11 |
| · english 100 | 0.950 | 1.000 | +0.050 ± 0.026 | 0 / 4 |
| · nfd 100 | 0.990 | 0.980 | −0.010 ± 0.010 | 1 / 0 (nhiễu phiếu) |
| · 17 hiện tượng còn lại | ≥ 0.956 | = A | 0 | 0 / 0 |
| tầng 1 / 2 | 0.956 / 0.952 | 0.997 / 0.983 | +0.041 / +0.031 | |
| ngành: VLXD / nhà thuốc / quán ăn / tạp hoá / đồ uống | | 1.000 / 0.979 / 1.000 / 1.000 / 0.992 | +0.017 / +0.037 / +0.028 / +0.016 / +0.016 | kém nhất +0.016 |
| ổn định 300 × 5 | 0.927 | **0.980** | | |
| holdout 1182 | 0.9932 | 0.9932 | 0.000 | 0 / 0 |
| bộ khó 226 / control 200 | 0.9602 | 0.9602 | 0.000 / đúng→sai 0 | 0 / 0 |
| precision unanswerable | 1.00 (26) | 1.00 (26) | | |
| thời gian / câu bộ thử · holdout | 19.3 s · 22.4 s | 22.2 s · 22.5 s | 1.15× · 1.00× | |

Mọi tiêu chí cổng đạt ⇒ predict.sh: `${VILEX2:---vilex2}` (tắt: `VILEX2=" "`). Còn gãy sau bước 2 so với câu gốc: sobangchu
−0.02 (2 câu: "năm khách nào", "hộp ba mươi mốt viên" → abstain), bac −0.044 ± 0.031 (2/45 câu: "thế", "cốc" → abstain; Δ < 2σ),
nam −0.02 (1 câu) — không hiện tượng nào gãy > 0.03 ngoài nhiễu ⇒ **không làm bước 3 (dạy lại s14r, 6 h G4)**.
- Public (chỉ đếm, không đọc câu): `--vilex2` đổi prompt **1/1000** câu public (tiếng Anh) ⇒ bản nộp public với vilex2 ≈ v37
  (khác ≤ 1 câu) ⇒ **không chạy lại public**, v37_vilex_student vẫn là bản nộp; giá trị của cờ nằm ở private / câu gõ lạ
  (VNI, số bằng chữ, tiếng Anh), nơi public gần như không có mẫu. Docker cuối chạy predict.sh nên đã mang cờ.
- Tổng Colab nhánh này: tv1 80′ G4 + tv2 71′ A100 + tv2b 18′ G4 + tv2c 27′ G4 ≈ 3.3 h (tv2 lần đầu hỏng khi upload, không tốn
  máy; tv2b lần 1 hỏng vì ổ C còn 0.5 GB — kit đóng zip trong %TEMP%; chạy với TMP/TEMP=D:\Claude	mp).
- Commit nhánh `tiengviet`: e51b141 (bộ thử) · ed67c56 (tv_report) · a425788 (vilex2) · e9409f7 · 59fb24d (structure, tắt) ·
  79ff67d · b6e8f03 (kết quả bước 1) · eaf1609 (luật rào đón, VNI) · bb17908 (filter_run) · 648e117 (luật loại từ) · eaa1203.

## Đêm 03/11 — soi phần dư có nhãn + lệch với 27B trên public (nhánh `tiengviet`, sau khi `--vilex2` bật)
User: "không cần merge, cứ làm cho tốt tới sáng". Không còn tầng tiếng Việt nào gãy ⇒ chuyển sang phần dư:
- **Có nhãn** (holdout 1182 + khó 226 + control 200, `runs/tv2c_*_mix`): 7 câu sai / bỏ, không có họ chung lớn:
  tuổi nợ 0–7 / 8–15 / >15 ×2 (biz_123: 4/6 mẫu vỡ cú pháp ở dòng ANSWER vì thiếu một `]`, số mẫu còn lại trả bảng thay vì
  list), hạn dùng trong 120 ngày (6 mẫu ra 6 thứ tự khác nhau), "số bill hôm qua" (đọc thành doanh thu), "so ly size m …
  tinh moi loai" ×2 (bảng chữ đoán "moi" = mỗi ⇒ bảng; nhãn = mọi ⇒ tổng), "điện thoại và zalo mỗi loại" (list đúng số, sai
  thứ tự 4/6 mẫu), thép Pomina D10 (4/6 mẫu NaN khi tự tính giá nhập; 2 mẫu dùng helper đúng).
- **Lệch với 27B trên public** (v37 vs v32_ref27b: 16 câu, 3 câu chỉ khác tên cột bảng): từ baa9e05 (v37) tới nay
  hints / prompt / helpers KHÔNG đổi ⇒ gợi ý đã có sẵn (điện thoại = máy mới + máy cũ, trung bình theo thứ, hạn trả = due_date,
  khách đổi ý = huỷ) mà học sinh không nghe ⇒ lỗi mô hình, chỉ chữa được bằng dạy lại. Còn lại vài chỗ thiếu luật chung.
- **6 luật chung** (6282580, 448 test): executor vá đúng một dấu đóng ngoặc sai (`fix_brackets`, chỉ chỗ Python báo);
  vilex2: "bill" = đơn hàng; "moi" không dấu KHÔNG đoán (mỗi / mọi / mới ⇒ đánh dấu mơ hồ, mô hình tự chọn theo "là bao
  nhiêu"); cặp chữ không dấu mà cả hai không phải từ có nghĩa và chỉ có một cách đọc trong từ vựng ("tung ben" → từng bên,
  kể cả trong câu đã có dấu); hints: bảng thứ trong tuần (thứ 3 = Tuesday = weekday 1 — học sinh từng lấy weekday 2),
  "đứt hàng / cháy hàng" kích hoạt gợi ý tồn kho §5 (= tồn 0). Từ vựng chuẩn thêm "từng bên / từng loại / từng kênh".
- Tái thực thi offline (`reexecute.py`, không LLM): vá ngoặc cho thêm 2 ứng viên ở câu tuổi nợ nhưng vẫn là bảng ⇒ không
  đổi đáp án; không câu nào đổi. Prompt đổi (khoá = viết lại + mơ hồ + gợi ý, so với mã của từng run gốc): holdout 5, khó 6
  (7 câu, 3 shop), public **6**/1000 (so với mã v37), bộ thử 0 ⇒ **job n1** (G4, 01:5x VN): 6 câu public (cờ của predict.sh,
  có --abstain-unread) + 6 câu train (cờ của vx) trong một job ~25′.
- **Kết quả job n1** (G4 ~25′, `runs/n1_*`): **TRƯỢT cổng**. Holdout +0.9932 → +0.9907 (−0.0025 ± 0.0019, 2 đúng→sai),
  bộ khó +0.9795 → +0.9750 (−0.0045 ± 0.0045, 1 đúng→sai), cả ba câu đều do luật "moi" mơ hồ: "so ly size M … tinh moi loai"
  trước đoán "mỗi" + gợi ý sẵn có "tính mọi loại = tổng" ⇒ số đúng; nay đánh dấu mơ hồ ⇒ mô hình trả bảng (3/6 phiếu).
  Public (6 câu đổi): q_b01bee67cde2 19 → **1** (= 27B, vá ngoặc + gợi ý), q_569dcd86abb4 bỏ → 14 (27B 13.5),
  q_8ce765944937 114 → bỏ (3 mẫu 14/15/14, 27B 14 — gợi ý thứ-trong-tuần kéo đúng hướng nhưng thiếu phiếu),
  q_4d20e306e0bc 1 → 79 (RỜI 27B: "cháy hàng" = bán chạy, không phải hết hàng, nhưng kích gợi ý tồn kho),
  q_917d6af4418e tên máy → bỏ ("check jùm" bị viết thành "kiểm tra jùm": hedge thiếu cách viết Nam "jùm/zùm/dum"),
  q_aea7033d3c8c vẫn bỏ (6/6 mẫu một số cho "từng bên" ⇒ cổng "one value for several" chặn đúng; 27B trả list 2 số).
- **Sửa (5138ca6, 448 test)**: gỡ hẳn cơ chế "moi" mơ hồ (đoán cũ "mỗi" giữ nguyên — gợi ý đã lo nghĩa "mọi"); gỡ "chay hang"
  khỏi regex tồn kho §5 (giữ "dut hang"); hedge mở đầu nhận `jùm|zùm|gium|dum|jum|zum` và "e/a/c/mn ơi". Khoá prompt
  sau sửa: holdout 0, khó 0, bộ thử 0 + ổn định 0 câu khác tv2c/v37 ⇒ **Δ = 0 theo cấu trúc**, không cần Colab; public 4 câu
  khác v37, cả 4 trùng hệt prompt của n1 ⇒ lấy lại đáp án n1.
- **`submissions/v38_n2_rules.jsonl`** = v37 + 4 câu (q_b01 → 1, q_569 → 14, q_8ce → bỏ, q_aea bỏ): 998 trả lời / 2 bỏ,
  trùng 27B **988**/1000 (v37 987) ⇒ ước ≈ +0.913 ± 0.005 (v37 ước +0.909, LB thật +0.912). Chưa nộp (user chưa bảo).
- Bài học: một luật "đánh dấu mơ hồ" chỉ tốt khi mô hình không có gợi ý nào khác; ở đây nó ghi đè gợi ý đã đúng.
  Luật từ vựng cho chữ đa nghĩa theo ngữ cảnh ("cháy hàng") phải thử trên câu có nhãn trước, không suy từ từ điển.
### Điểm LB 03/11 sáng: **v38_n2_rules +0.914** (user nộp; ước +0.913 ± 0.005 — khớp; v37 +0.912 ⇒ +0.002 = ~2 câu, đúng 4 câu đổi).
Khoảng cách tới 27B (+0.932) còn 0.018 ≈ 18 câu, toàn lỗi mô hình (gợi ý đã có, học sinh không nghe).

## Đêm 03/11 (tiếp) — dùng nốt unit: re-vote 12 mẫu + chưng cất on-policy (user: "unit cứ dùng nốt, Docker để sau")
- **Job rv12** (G4, 02:5x VN, ~25′): 62 câu public mà v38 bỏ (2) hoặc phiếu thắng ≤ 3/6 (30) hoặc ≤ 4 mẫu hợp lệ (30) —
  chọn theo phiếu của chính mô hình, không nhìn 27B — chạy lại 12 mẫu, cờ predict.sh. Ghép: run mới thắng (nhiều mẫu hơn).
- **Job s14r** (G4, 03:0x VN, ngân sách 500′, một job): (1) s14o + mã hiện tại trả lời 1818 câu train của 20 shop ngoài holdout
  (`runs/stu_train`, --vilex2); (2) `sft_data --vilex2 --primary-first`: mỗi câu lấy 1 chương trình ĐÚNG của chính học sinh,
  câu nào nó không có chương trình đúng thì lấy ≤ 2 của thầy (t38_0, t38_1, t31_train) — prompt huấn luyện = prompt predict.sh
  gửi (có dòng viết lại vilex/vilex2), trước đây học sinh học prompt không có dòng này; (3) LoRA r32, 1 epoch từ Qwen3-14B gốc;
  (4) eval ho 1182 + khó 426 + public 1000 cùng cờ. Giả thuyết: học sinh bỏ gợi ý vì học prompt lệch với lúc chạy; học chương
  trình của chính nó dưới prompt thật + thầy ở chỗ nó sai sẽ giảm lỗi "không nghe gợi ý". Cổng: holdout ≥ tv2c_ho_mix +0.9932
  − 0.003, khó ≥ +0.9795 − 0.003, public trùng 27B ≥ 988.
- **Kết quả rv12** (G4 24,6′; lần 1 hỏng vì torch trên máy không nạp được sau `pip -U vllm`, chờ 30′ vô ích — đã sửa colab_e2 fail-fast,
  ba531fd): 62 câu, **5 đổi, 0 về phía 27B, 3 rời** (3 câu đúng → "unanswerable 4–5/12 mẫu" hoặc bỏ; q_25af 12.74 → 36.36, 27B 13.08).
  Trùng 27B 988 → 985 ⇒ **bỏ**, không có v39. Bài học: ngưỡng "unanswerable"/bỏ được chỉnh cho 6 mẫu; 12 mẫu làm phiếu
  thiểu số "không trả lời được" vượt ngưỡng ở câu khó. Thêm mẫu không phải đòn bẩy; cần mô hình tốt hơn (s14r).
- **Job s14r** (03:05 → 07:5x VN, G4): học sinh s14o + mã hiện tại trên 1818 câu train của 20 shop: **+0.9961** (1811 đúng, 5 bỏ; đã
  bão hoà — nó học từ chính các shop này). Dữ liệu: 4042 ví dụ (1769 của chính học sinh, phần còn lại của thầy ở ~50 câu nó không
  có chương trình đúng + 10 shop holdout), còn **1814** sau khi bỏ holdout; LoRA r32, 1 epoch, 114 bước, loss 0,49 → 0,03 (~1,5–3′/bước).
  Adapter `runs/sft_s14r/adapter` (491 MB). Eval trong job HỎNG: vLLM 0.33 không nạp được model do sft_train gộp (1 shard;
  `merge_lora.py` 8 shard thì nạp được) ⇒ fetch adapter + stu_train, tắt máy (tránh 2 × 30′ chờ vô ích), chạy eval riêng
  **job s14r_ev** (08:0x VN, ngân sách 160′): merge_lora → ho 1182 / khó 426 / public 1000, cờ predict.sh.
- **Kết quả s14r_ev — holdout: TRƯỢT.** `ab.py tv2c_ho_mix s14r_ho`: **+0.9788 vs +0.9932 (−0.0144 ± 0.0048; 2 hơn / 13 kém)**,
  sai 2 → 8, bỏ 0,3 % → 0,8 %, code chạy 0,978 → 0,967. Tắt máy ngay (bỏ eval khó + public), unit còn **87,6**.
  12 câu đúng → sai/bỏ rải 5 shop (biz_123 ×4, biz_120 ×3): mẫu 6 phiếu phân tán hơn (nhập bình quân: 2/6 đúng + 3 số khác
  → bỏ), và 4 câu phiếu đa số 4/6 đúng nhưng bộ chọn split vẫn lấy nhóm thiểu số / bỏ (q_4d35 36×4 → 3, q_fb50 62.25×4 → 159.07,
  q_b1fe ngày đúng ×4 → bỏ) — học sinh mới chọn kém hơn.
- **Chẩn đoán**: lỗi thiết kế của tôi — train lại **từ Qwen3-14B gốc** với 1814 ví dụ (s14o có 4181, 2 chương trình/câu), nên
  model yếu hơn s14o dù prompt khớp; không chứng minh được giả thuyết "lệch prompt". Cách đúng nếu làm tiếp: fine-tune TIẾP
  từ s14o (STUDENT=/tmp/student đã gộp, lr thấp) với dữ liệu on-policy, ~3 h G4 + eval 1,5 h ≈ 50 unit — kỳ vọng nhỏ
  (holdout s14o đã +0.993 với prompt vilex2), nên tôi KHÔNG chạy mà giữ unit cho kiểm tra Docker (bắt buộc, hạn 16/11).
- Tổng đêm: rv12 7 + 4 unit (bỏ), s14r ~55 unit (trượt), s14r_ev ~12 unit. Bản nộp vẫn **v38_n2_rules (+0.914 LB)**.

## Xưởng tiệm giả — nhánh `xuong` (03/11/2026 chiều → ; `work/PROMPT_XUONG_v3.md`)

### P1 nền — ĐẠT (03/11 ~19:30 VN; `tools/xuong/reports/2026-11-03_alignment_v2.json`)
- Nền P1 có sẵn từ db3ffdf (ir/ledger/oracle/compiler/validator/align_train, 36 test) nhưng cổng trượt: ánh xạ AST chỉ nhận
  546/1818 câu, biz_110 (sổ chỉ có tổng đơn) sai 35 câu do records cũ; chạy lại code HEAD: 546/546 đúng.
- Viết lại bộ ánh xạ thành `mapper.py` (duyệt AST ký hiệu: Frame/Mask/Column/Measure/Grouped; không eval, không nhìn nhãn, mọi
  câu lệnh phải được tiêu thụ). Thêm vào IR/oracle/compiler theo rulebook: `cancel_rate`, `cancelled_count` (§1), xếp hạng theo
  ngày (§1, ra `date`), lọc `product_name`, `count_where` theo khách/mặt hàng với mốc dưới dương, lãi gộp từ `qty×cost` (§5),
  nợ/thu nợ/tiền nhập/lãi ròng qua `H.debt_at/debt_flows/purchase_spend/expenses`.
- **Kết quả**: 1818 câu train (20 shop ngoài holdout) → **1355 ánh xạ (74,5 %)**, compiler đúng nhãn **1355/1355** trên 22 họ;
  13 họ ≥ 20 câu đều 100 %; 9 họ < 20 câu nhận qua `FAMILY_TESTS` (126 test pytest xanh, JUnit mới hơn mã). 463 câu chưa hỗ trợ
  (nợ theo khách/tuổi nợ 25+, hàng ế, bảng thô T 32, giá bán, "mỗi bên" nhiều ý, kê đơn, size, 69 câu không có chương trình thầy đúng).
- Oracle trên train: chỉ biz_101 chuyển được bằng bộ chuyển độc lập (một CSV phẳng) → 29/29 đúng nhãn (revenue, order_count,
  argmax/day, argmax product). 19 shop còn lại không chuyển độc lập được → oracle kiểm bằng thuộc tính (tests/xuong/test_oracle,
  test_families: huỷ/trả một phần/tách dòng/đổi đơn vị/xáo dòng/ngoài kỳ/trả nợ/biên kỳ/trên-từ/ngày-nhất/ca/ngưỡng).
- Chuẩn bị P2/P3 song song: `sampler.py` (IR từ từ vựng sổ + câu unanswerable §7), `splits.py` (kế hoạch chia trước khi sinh;
  sealed = toàn bộ tiệm của nghề niêm phong, kiểu sổ + skeleton niêm phong CHỈ xuất hiện ở đó; khử trùng, trần skeleton, báo đa dạng),
  `pilot.py` (driver), `render_vi.py` + `lexicon_vi.py` + `surface_vi.py` (agent: 9 họ bề mặt, ~330 cách nói có nguồn, 56 test).

### P2 pilot — 2.000 câu, 5 nghề × 4 kiểu sổ × 2 tiệm × 50 (03/11 tối; `work/xuong/pilot_p2*`, `tools/xuong/reports/2026-11-03_pilot.md`)
- Agent A giao `shops.py` (22 nghề, 8 đã có trong train / 14 mới; sổ ghi gì là thật theo nghề) + `projections.py` (8 kiểu sổ lộn xộn
  theo §8, README sinh từ cùng đặc tả cột) + 65 test; round-trip 160 IR cơ bản qua loader thật: 137 KHỚP, 15 LỆCH_LOADER (sổ chỉ
  đơn → validator cũ đòi bảng L), 0 lệch compiler. Tôi thêm audit theo đơn cho sổ không có dòng hàng, audit bảng phụ (E/N/P),
  chạy chương trình theo lô trong MỘT tiến trình con tái dùng nguyên văn `executor._CHILD` (`batch_exec.py`: 24 chương trình 0,5 s
  thay 9,2 s, kết quả y hệt), vector hoá audit (10 s/mẫu → ~0,1 s).
- **Lần 1 (code trước sửa)**: 2000 mẫu → **1964 KHỚP (98,2 %)**, 32 LỆCH_COMPILER, 4 LỖI_CHẠY. Soi từng nhóm bằng `mismatches.py`:
  1. 13 câu nợ ở Quán ăn/sqlite: bảng P khớp sổ 100 % (4391 khoản) nhưng `H.debt_flows` đếm cả đơn GrabFood trả sau 1–4 ngày —
     `helpers._NOT_DEBT` chỉ nhận cod/sàn/shopee/lazada/tiktok, không biết "GrabFood" ⇒ khe của solution đóng băng (§4 nói sàn không
     phải khách nợ). Oracle đúng rulebook. → thêm `audit_debt_recognition`: tiệm có đơn COD/sàn mà tên kênh solution không nhận ⇒
     câu nợ xếp LỆCH_LOADER (khe semantic), không vào kho.
  2. 12 câu nợ ở sổ chỉ-đơn: oracle "không ghi thu tiền" nhưng loader dựng P từ cột "Da tra/Chưa trả" (số dư cuối kỳ, không ngày)
     rồi trả lời dòng nợ theo ngày. → bỏ hai cột số dư khỏi kiểu sổ này (kiểu `orders_plus_payments_split` đã có sổ thu tiền có ngày).
  3. 7 câu huỷ lọc theo kênh ở tiệm MỘT kênh (Tạp hoá "Tại cửa hàng", Nhà thuốc "Tại quầy"): tiệm không ghi cột kênh nhưng sampler lấy
     giá trị kênh từ sự kiện và oracle không bắt lọc trên trường không ghi. → oracle: lọc/nhóm theo trường không ghi ⇒ unanswerable
     (§7) cho mọi metric; `vocabulary()` chỉ đưa giá trị của trường có trong `recorded`; pilot/corpus lấy từ vựng theo *view* của từng kiểu sổ.
  4. 4 LỖI_CHẠY = bộ chặn QualifierMissing của executor: câu có "ghi nợ thêm" / "mang về nhiều tiền nhất" trùng tên giá trị
     "Ghi nợ" (hình thức TT) / "Mang về" (kênh) → executor đòi lọc. Đúng là rủi ro thật của hệ đang chạy; để nguyên, loại khỏi kho.
  Ngoài pilot: smoke corpus bắt một lỗi chiếu sổ: header "Khoản chi" bị loader gán vai "số tiền chi" ⇒ bảng E rỗng, lãi ròng = lãi gộp
  (oracle −6,9 tr vs 10,6 tr). → đổi header "Hạng mục"; test hồi quy bằng `roles.assign` thật.
- Test sau sửa: **195 passed** (tests/xuong). Chạy lại pilot cùng tham số để xác nhận (dưới).
- Sửa thêm trước khi chạy lại (phát hiện khi oracle đã nghiêm): `customer_count` ở tiệm KHÔNG ghi khách — bảng chuẩn vẫn có cột
  `customer_key` toàn rỗng nên chương trình trả 0, oracle nói unanswerable (§7). Trước đó hai bên cùng ra 0 ⇒ "KHỚP" nhưng dạy học
  sinh trả lời 0 cho thứ sổ không ghi. → `need()` trong chương trình sinh: cột định danh/lọc (khách, kênh, hình thức TT, nhân viên,
  nhóm khách) có mặt nhưng chưa từng được điền ⇒ MissingData. Chạy lại cổng P1 (align v3) để chắc compiler mới vẫn đúng nhãn train.
- **Cổng P1 kiểm lại với compiler mới (align v3, `reports/2026-11-03_alignment_v3.json`)**: 1818 câu → 1355 ánh xạ, **1355/1355 đúng
  nhãn**, gate pass (195 test, JUnit mới hơn mã). `need()` nghiêm hơn không đổi kết quả nào trên sổ train thật.
- **Pilot lần 2 (sau mọi sửa, cùng tham số, seed 1) — P2 ĐẠT**: 2000 mẫu → **1987 KHỚP (99,35 %)**, 13 LỆCH_LOADER, 0 LỆCH_COMPILER,
  0 LỆCH_ORACLE, 0 LỖI_CHẠY ⇒ 100 % KHỚP hoặc phân loại rõ (cổng ≥ 95 %). 13 LỆCH_LOADER đều ở Quán ăn × sqlite, câu nợ
  (thu nợ 5, nợ thêm 4, còn nợ 4), chẩn đoán chung: 435 đơn GrabFood mà `_NOT_DEBT` của solution không nhận là đơn sàn (§4) —
  khe thật của solution đóng băng, ghi lại, không sửa (v38 giữ nguyên); mẫu này không vào kho. Bản đồ LỆCH_LOADER theo kiểu sổ:
  excel 0, csv_pos_lines 0, csv_orders_only 0, sqlite 13. Đa dạng: 1374 IR, 848 skeleton, 1850 khuôn bề mặt khác nhau / 2000.
  Các LỖI_CHẠY QualifierMissing ở lần 1 không còn vì từ vựng lọc giờ theo view của sổ (không đổi bộ chặn).

### P3 kho đầy đủ (03/11 tối; `tools/xuong/corpus.py`, `work/xuong/corpus*`)
- Kế hoạch chia (seed 0, lập TRƯỚC khi sinh câu): sealed_syn = toàn bộ tiệm của "Gas, nước bình" + "Giao hàng", kiểu sổ niêm phong
  `lines_plus_catalog_plus_purchases` và 211 skeleton niêm phong chỉ xuất hiện ở đó; dev_unseen_occupation = "Thời trang online" +
  "Vật liệu xây dựng"; dev_unseen_projection = `handwritten_copy`; dev_unseen_surface = họ "south"; dev_unseen_composition = 211 skeleton.
- **Lần 1** (22 nghề × 2 tiệm × 8 kiểu × 40, 6 tiến trình, 29 phút): 12480 mẫu → 12398 KHỚP (99,3 %), 19 LỆCH_LOADER (đều khe GrabFood
  §4 như P2), 63 LỆCH_COMPILER → khử trùng/trần còn 10731 (train_syn 5452), **rò 0**. Skeleton train_syn chưa bão hoà (5000 → 1898,
  5452 → 2001). Báo cáo lưu `work/xuong/corpus_run1/`.
- 63 LỆCH_COMPILER cùng một gốc, không phải compiler: sổ chép tay của tiệm CÓ mã khách chỉ ghi tên; projection khai "không ghi khách" nên
  oracle trả unanswerable, còn loader (đúng §3: "shop không có mã khách: xác định khách theo tên ghi trên đơn") đếm/xếp hạng theo tên.
  Đáp án đúng của SỔ ĐÓ là theo tên. → projection khai `customers_by_name`, checker đổi khoá khách của sổ sự kiện sang `name_id(tên)`
  cho cả oracle lẫn audit (hai mã cùng tên = một khách ở sổ này). Test hồi quy qua loader thật (196 test xanh).
- **Lần 2**: 3 tiệm/nghề, 10 tiến trình, cùng kế hoạch — kết quả dưới.
- **Lần 2** (3 tiệm/nghề, 10 tiến trình, 44 phút): 18720 mẫu → 18692 KHỚP (99,85 %), 24 LỆCH_LOADER (khe GrabFood), 4 LỆCH_COMPILER; khử
  trùng/trần còn 15942 (train_syn 8123), rò 0. Lỗi sổ chép tay (63) biến mất. 4 LỆCH_COMPILER cùng một gốc là ĐỊNH NGHĨA PHẠM VI DỮ LIỆU:
  sổ khai "Dữ liệu có từ … đến hết …" rộng hơn ngày đơn đầu/cuối, oracle theo khai báo, chương trình (và thầy trên train) theo ngày có
  đơn ⇒ "hôm qua" không có đơn: oracle 0, chương trình "ngoài dữ liệu"; bình quân mỗi ngày chia 31 vs 30 ngày; tiền nhập kiểm phạm vi
  theo sổ nhập (hết sớm hơn sổ bán). Train README chỉ ghi "Dữ liệu có đến hết X" và solution không đọc dòng đó. → định nghĩa thống nhất
  "khoảng ngày có dữ liệu của shop" (rulebook §7) = ngày đơn đầu → ngày đơn cuối (shops.py đặt coverage như thế, README ghi đúng thế);
  chương trình tiền nhập kiểm phạm vi theo sổ bán. 200 test xanh; chạy lại cổng P1 (align v4) và kho lần 3.
- Bão hoà skeleton (lần 2, train_syn): 500 → 390, 2000 → 1082, 4000 → 1682, 6000 → 2146, 8123 → 2567: tỉ lệ skeleton mới / mẫu giảm
  từ 78 % (500 mẫu đầu) xuống ~16 % (500 mẫu cuối) nhưng chưa về 0 (không gian tổ hợp lọc × kỳ × dạng rất lớn). Không sinh thêm: kho
  train_syn đã gấp ~3 lần số mẫu mới mà lịch học P4 dùng hết (300 bước × 16 × 50 % mới ≈ 2400), nên thêm mẫu không đổi được gì.
- **Cổng P1 sau sửa phạm vi (align v4, `reports/2026-11-03_alignment_v4.json`)**: 1355/1355 đúng nhãn (tiền nhập 15/15), gate pass, 200 test.
- **Lần 3 — P3 ĐẠT** (cùng kế hoạch, 10 tiến trình, 54 phút; `tools/xuong/reports/2026-11-03_corpus.md`, `work/xuong/corpus/report.json`):
  18720 mẫu → **18696 KHỚP (99,87 %)**, 24 LỆCH_LOADER (đều câu nợ ở tiệm có GrabFood, khe `_NOT_DEBT` §4), **0 LỆCH_COMPILER,
  0 LỆCH_ORACLE, 0 LỖI_CHẠY**. Khử trùng: 1752 IR trùng trên cùng tiệm, 180 câu trùng sau chuẩn hoá, 819 vượt trần 80/skeleton ⇒
  **15945 mẫu, rò 0** (kiểm theo kế hoạch: nghề/kiểu sổ/skeleton niêm phong không xuất hiện ngoài sealed_syn, dev đúng trục).

  | tập | n | IR | skeleton | khuôn bề mặt | tiệm | nghề | kiểu sổ |
  |---|---|---|---|---|---|---|---|
  | train_syn | 8120 | 5174 | 2568 | 7031 | 54 | 18 | 6 |
  | dev_unseen_composition | 1590 | 726 | 140 | 1206 | 54 | 18 | 6 |
  | dev_unseen_projection | 2100 | 1442 | 828 | 1949 | 54 | 18 | 1 |
  | dev_unseen_occupation | 1410 | 1124 | 684 | 1353 | 6 | 2 | 7 |
  | dev_unseen_surface | 1090 | 829 | 618 | 895 | 54 | 18 | 6 |
  | sealed_syn | 1635 | 1311 | 878 | 1575 | 6 | 2 | 8 |

  98 % skeleton của train_syn không có trong 1355 câu train đã ánh xạ (tổ hợp mới so với train).
- Phát hiện khi soi kho: **26 % câu train_syn là unanswerable** (sampler chọn metric theo sổ đầy đủ, nhiều kiểu sổ không ghi nhân viên /
  thu tiền / nhóm khách), trong khi nhãn train chỉ **2,3 %** (70/3000) và dữ liệu cũ 2,2 %. Kho giữ nguyên (eval đo cả hai loại);
  khi xuất dữ liệu học, `sft_export --max-unanswerable-share 0.08`: giữ mọi câu trả lời được + một tập con ngẫu nhiên (seed 0) câu
  unanswerable tới 8 % ⇒ sau trộn 50/50 với dữ liệu cũ còn ~5 %. Cổng P5 "precision unanswerable không thấp hơn" canh việc bỏ câu.

### P4 chuẩn bị — dữ liệu học đúng PHONG CÁCH học sinh (03/11 khuya)
- Soi dữ liệu xuất lần đầu: prompt khớp y hệt dữ liệu cũ (cùng system prompt, `agent.messages` + vilex2), NHƯNG câu trả lời là chương
  trình phòng thủ của compiler (`rounded`/`need`/`coverage`/`MissingData`, try/except): **trung vị 37 dòng**, trong khi chương trình thầy
  trong dữ liệu cũ **trung vị 7 dòng**, 0 % có `def`, ~0 % try/except. Đề P1 đòi "chương trình theo phong cách học sinh"; trộn 50 % kiểu dài
  sẽ kéo học sinh sang lối viết dài (chậm hơn — cổng thời gian ≤ 1,3× — và hay bỏ câu hơn). Sửa trước khi tốn GPU.
- `tools/xuong/student.py`: cùng IR → chương trình ngắn đúng lối thầy (`p = H.month(..)`, một mask `L.counts & H.in_period(..) & (..)`,
  một phép gộp, `int(round(..))`; tiền trung bình `int(x + 0.5)` = làm tròn lên nửa đồng §3). Câu unanswerable = một `if` kiểm đúng thứ
  sổ thiếu (bảng None, cột rỗng, kỳ ngoài dữ liệu — cả kỳ so sánh) suy từ lý do §7 của oracle. Chương trình dài GIỮ vai trò kiểm chứng
  độc lập; chương trình ngắn là câu trả lời đem dạy và cũng phải KHỚP.
- `student_pass.py`: **train thật 1355/1355 đúng nhãn**; kho: lần 1 15150/15945 — 3 lỗi hệ thống của bản ngắn: thứ tự điều kiện (`'cost' not in L`
  trước `L is None`), so `o.status == 'cancelled'` trên khung đã lọc (bộ chặn LiteralMismatch của executor), thiếu kiểm kỳ so sánh. Đồng thời
  lộ ra: chương trình dài qua bộ chặn QualifierMissing **do tình cờ** (thân `need()` có chữ `channel`/`payment_method`/`customer_group`) —
  câu "mang về nhiều tiền nhất" (trùng kênh "Mang về"), "ghi nợ thêm" (trùng "Ghi nợ") bị hệ thật chặn y như bản ngắn. Sau sửa:
  **15895 KHỚP (99,7 %), 49 BỊ_CHẶN** bởi bộ chặn executor (loại khỏi dữ liệu học), **1 LỆCH** (tỉ lệ huỷ 3,125 %: `round` cho 3,12, rulebook
  làm tròn lên 3,13 — thói quen sẵn có của thầy, mẫu bị loại). 223 test (23 test mới qua loader thật).
- Dữ liệu học: `sft_syn.jsonl` 6496 ví dụ (5977 trả lời được + 519 unanswerable = 8 %), dev_comp 1157, dev_occ 1097, dev cũ 200 (10 shop
  holdout); cũ `sft_old.jsonl` 5788 (công thức s14o, prompt vilex2). Chương trình tổng hợp: trung vị 7 dòng, tối đa 14.

### P4 preflight trên Colab G4 (03/11 22:01 → 22:33, job `s14x-pre`, 1 bước)
- Kiểm bước 0 trên 200 ví dụ cũ: loss có adapter s14o **0,0702** vs tắt adapter **0,7040** (×10) ⇒ adapter nạp đúng base Qwen3-14B.
- Dev bước 0: cũ **0,052** · tổ hợp mới **1,371** · nghề chưa thấy **1,362** (60 ví dụ mỗi tập) — s14o chưa quen lối viết/tình huống tổng hợp.
- Dữ liệu dùng: cũ 3560 (bỏ 2228 ví dụ của 10 shop holdout), mới 6496; ~200k token/bước (accum 16), **96 s/bước**, VRAM đỉnh **44 GB**/95.
- Dev sau bước 1 y hệt bước 0: đúng như mong đợi — lịch warmup cho lr = 0 ở lần cập nhật đầu (lr in ra là giá trị SAU `sched.step`).
- Chi phí: G4 ~10 unit/giờ. Kế hoạch: smoke 100 bước (~2,7 h) + 200 câu holdout; full 300 bước (~8 h) nếu smoke ổn.
- Song song: `s14o-base` = s14o với ĐÚNG cờ v38 (`--vilex2 --abstain-unread`) trên hard 426 · ho 1182 · sealed 1635 · tv 1674 — thước so P5
  (các run s14o cũ không có hai cờ này nên không dùng làm A).

### P4 smoke — DỪNG ở bước 25 vì dev dữ liệu cũ xấu đi rõ (03/11 22:43 → 23:55, job `s14x-smoke`)
- Cấu hình: lr 3e-5 (cosine, warmup 10), accum 16, ~210k token/bước, 102 s/bước, VRAM đỉnh 48,8 GB; tỉ lệ cũ thực tế **52,3 %** (209/400 lượt).
- Loss train: 0,89 (b1) → 0,54 (b5) → 0,41 (b15) → **0,23 (b25)**.
- Dev (60 ví dụ / tập):

  | bước | cũ (10 shop holdout, chương trình thầy) | tổ hợp mới | nghề chưa thấy |
  |---|---|---|---|
  | 0 | 0,0517 | 1,371 | 1,362 |
  | 25 | **0,1088 (×2,1)** | 0,350 | 0,373 |

- Bộ chặn `--max-old-drift 0.25` dừng job (0,1088 > 1,25 × 0,0517). Adapter bước 25 đã lưu (`_stage_x/runs/sft_s14x_smoke/adapter`,
  sha256 bdc51a15…), KHÔNG merge, KHÔNG eval hành vi. Đề P4: "NaN / OOM / dev tụt rõ → dừng, báo, không tự quét cấu hình" ⇒ dừng P4 ở đây,
  không tự đổi lr / tỉ lệ trộn.
- Đọc: dữ liệu tổng hợp học rất nhanh (loss dev tổng hợp giảm ×4 sau 400 ví dụ) nhưng kéo xác suất của chính lối viết thầy xuống gấp đôi —
  dấu hiệu quên / trôi phong cách. Loss là thước gián tiếp: CHƯA đo được độ chính xác thật có giảm không (cần eval 200 câu holdout của
  adapter bước 25 so với s14o trên cùng id — chưa chạy).
- Sự cố máy: 23:5x Claude Code tắt hai tiến trình theo dõi Colab vì laptop thiếu RAM (còn 4,5/23,7 GB). Đã kéo kết quả smoke về tay
  (`colab_run.py fetch`) và tắt máy smoke. Máy `s14o-base` vẫn chạy trên Colab (đang ở bộ tv ~987/1674), chưa kéo kết quả.

### P4 — đo hành vi adapter bước 25 + tìm gốc (04/11 01:19 → 02:30; user: "tiềm năng thì cứ chạy tiếp", "cứ hoàn thiện kế hoạch")
- Máy `s14o-base` lần 1 bị Colab thu hồi trước khi kéo kết quả (tiến trình theo dõi đã bị tắt vì laptop thiếu RAM) ⇒ mất ~1,5 h / ~15 unit;
  chạy lại `s14o-base2` (thứ tự ho → hard → tv → sealed).
- Adapter bước 25 (cùng cờ v38) trên 200 câu holdout (`work/xuong_smoke_ids.json`), so `runs/s14o_ho` (s14o, cờ cũ — chỉ để định hướng):
  PA **0,935 vs 0,980** (Δ −0,045 ± 0,027, σ_shop 0,034; B> 2, A> 9), bỏ trống 5/200, mẫu chạy được code **87,6 % vs 97,8 %**, 35 s vs 23 s/câu.
  ⇒ dev tụt THẬT, không chỉ ở loss. Không dùng adapter này.
- Lỗi chính của adapter bước 25: 36 mẫu không ra khối code (lặp dòng tới hết độ dài), 28 `AttributeError` (`L[m].revenue` — cột `revenue`
  chỉ có ở bảng O), 11 FeeLines.
- Gốc: dữ liệu tổng hợp lệch PHONG CÁCH thầy dù cùng prompt: 100 % chương trình tổng hợp mở bằng dòng chú thích `# revenue of counted
  lines; total` (thầy 8 %; 92 % thầy mở bằng `p = H....`), dict ANSWER nháy đơn (thầy nháy kép). Loss bước 0 trên dev tổng hợp 1,37 (vs 0,05
  dữ liệu cũ) là học một lối viết mới ⇒ kéo lối cũ trôi (dev cũ ×2) và chữ "revenue" trong dòng đầu mồi `L.revenue`.
- Sửa ở `tools/xuong/student.py` (không đụng solution/): bỏ dòng chú thích đầu, ANSWER nháy kép như thầy. Kiểm lại: train thật
  **1355/1355** đúng nhãn; 225 test xanh; chạy lại kho rồi xuất lại `sft_syn`.
- Kho chạy lại với chương trình kiểu mới: **15895 KHỚP, 49 BỊ_CHẶN, 1 LỆCH** (y như trước). Xuất lại: sft_syn 6496 (100 % mở bằng `p = `,
  0 % chú thích, 100 % ANSWER nháy kép), dev_comp 1157, dev_occ 1097; bản cũ giữ ở `work/xuong/sft_v1/`.
- Smoke 2 (`s14x-smoke2`, 04/11 ~02:40): dữ liệu mới + lr **1,5e-5** + tỉ lệ cũ **0,6** (đổi cấu hình theo lời user cho chạy tiếp), 100 bước,
  bộ chặn trôi dev cũ giữ 1,25×, rồi 200 câu holdout.

### P4 smoke 2 — vẫn dừng ở bước 25; đo hành vi ⇒ hướng chưa có triển vọng (04/11 02:10 → 03:55)
- Dev bước 0 với dữ liệu đúng lối thầy: tổng hợp **0,79 / 0,81** (trước 1,37 / 1,36) ⇒ sửa phong cách có tác dụng; dev cũ 0,0517.
- Bước 25 (lr 1,5e-5, tỉ lệ cũ thực tế 60,5 %): dev cũ **0,0746 (×1,44)**, tổng hợp 0,352 / 0,360 ⇒ bộ chặn 1,25× dừng job.
- Mốc s14o đúng cờ v38 (`s14o-base2`, 123′): ho **0,9898** (1182) · hard **0,9812** (426) · tv **0,9946** (1674) · sealed_syn **0,7609** (1635).
  Trên 200 câu holdout kiểm nhanh: 1,000.
- Adapter bước 25 smoke 2 trên 200 câu đó: PA **0,955** (Δ −0,045 ± 0,020, σ_shop 0,028; B> 0, A> 5), chạy được code 96,2 % (smoke 1: 87,6 %),
  26 s/câu. 5 câu thua đều là loại KHÔNG có trong kho tổng hợp: tồn kho đổi đơn vị (`stock_at` + `unit_factor` → model đếm LOT), giá nhập
  bình quân (`avg_purchase_price` → `unit_price.mean()` trên N), số hộp khi hộp là đơn vị cơ bản (chia 30), trả bảng thay số, mask L dùng cho O.
  ⇒ quên kỹ năng ngoài vùng phủ của xưởng ngay từ 400 ví dụ; chạy lâu hơn chỉ quên thêm. Cổng holdout đòi Δ ≥ −0,003 ⇒ không chạy full.
- `p5_gates.py`: thêm bộ đọc log riêng (`ab.load_run` chỉ đọc `q_*.json`, id tổng hợp không có tiền tố đó).
- Để báo cáo trả lời "xưởng có giúp ở chỗ nó nên giúp không", chạy bộ P5 đủ 4 tập cho ứng viên tốt nhất (`s14x2-p5`, ADAPTER smoke 2 bước 25).
- s14o trên sealed_syn (0,761) là bản đồ chỗ yếu khi gặp sổ/nghề lạ (PA theo nhóm, +1 đúng / 0 bỏ / −1 sai):
  - kiểu sổ: csv_pos_lines 0,69 · csv_orders_only 0,70 · lines+catalog+purchases 0,71 · excel theo tháng 0,73 · sqlite 0,81 · chép tay 0,81 ·
    sàn TMĐT 0,81 · đơn + thu tiền tách 0,83;
  - họ: qty_in_unit **0,36** · customer_count 0,71 · revenue 0,72 (sai nhiều nhất khi có lọc hình thức thanh toán / ca / "không kể") ·
    cancel_rate 0,72 · … · debt_at 1,00; câu trả lời được 0,714 vs không trả lời được 0,918;
  - bề mặt: miền Trung 0,69 · rào đón 0,70 · miền Bắc 0,70 · miền Nam 0,72 · chat 0,77 · chuẩn 0,81 · không dấu 0,84.
- Khuyết điểm bộ sinh câu (P2): 21/1635 câu sealed dùng "T7 / t3" cho THÁNG (`month_no_year`), trùng nghĩa "thứ 7 / thứ 3" ⇒ mơ hồ cả với người;
  s14o PA 0,10 trên nhóm này vs 0,77 phần còn lại. Cần bỏ cách nói đó khỏi `surface_vi` (chưa sửa: kho đã niêm phong, sửa là đổi tập sealed).

### P5 — cổng cho ứng viên tốt nhất (smoke 2, bước 25) vs s14o cùng cờ v38: KHÔNG ĐẠT ⇒ giữ v38 (04/11 04:09 → 06:35, job `s14x2-p5`)
`python -m tools.xuong.p5_gates --a-tag s14o_base --b-tag s14x2_s25 --out tools/xuong/reports/2026-11-04_p5_s14x2_s25.json`

| tập | n | s14o | s14x | Δ ± SE | σ_shop | B>/A> | cổng | kết quả |
|---|---|---|---|---|---|---|---|---|
| ho | 1182 | 0,9898 | 0,9780 | −0,0118 ± 0,0051 | 0,0056 | 3/12 | ≥ −0,003, ngành ≥ −0,01 | không đạt (VLXD −0,025, nhà thuốc −0,020) |
| hard | 426 | 0,9812 | 0,9554 | −0,0258 ± 0,0112 | 0,0091 | 2/9 | như trên + control 0 | không đạt (control mất 0; nhà thuốc −0,047) |
| tv | 1674 | 0,9946 | 0,9809 | −0,0137 ± 0,0044 | 0,0076 | 3/22 | ≥ +0,01 | không đạt (tiền lóng −0,24, mốc gồm/không −0,17, số bằng chữ −0,06, Hán-Việt −0,05); prec unanswerable 1,00 → 0,94 |
| sealed | 1635 | 0,7609 | 0,7670 | +0,0061 ± 0,0096 | 0,0084 | 64/63 | ≥ +0,02 | không đạt, chưa kết luận (|Δ| < 2σ_shop) |

- Thời gian/câu +12–27 % (dưới trần 1,3×). sealed theo họ: số khách +0,11, qty_in_unit +0,06, tỉ lệ huỷ +0,04 nhưng thu nợ −0,17, lãi ròng −0,13.
- Quyết định: **giữ v38**, không chạy lại public, không đổi bản nộp; solution/ không đổi. Báo cáo: `work/bao_cao/2026-11-04_xuong_ket_qua.html`.
- Unit Colab đã dùng cho P4/P5: ~1000 → 890 (preflight, 2 smoke, 2 eval adapter, 2 lần mốc s14o — lần 1 mất, P5 ứng viên).

## v44 — sửa code theo loại lỗi, model giữ s14o (04/11/2026; nhánh `xuong`; `work/KE_HOACH_V44.md`; báo cáo `work/bao_cao/2026-11-04_v44_sua_code.html`)

### Bước 1 — 7 sửa chung, mỗi sửa một commit + test hồi quy (pytest solution 463 passed, tests/xuong 236 passed, P1 ĐẠT 1355/1355)
- 0597999 loader: nhãn cuối sổ so trên chữ bỏ dấu ("Tong cong", "Cong"); nhãn không dấu chỉ tính khi dòng thưa (khách "Tong Nam Huong"
  ở dev_008 giữ nguyên); thêm dòng thưa có số tiền = tổng các dòng trên. Public: chỉ dev_004 mất 18 dòng (doanh thu L 38,2 tỉ → 19,5 tỉ).
- 7cc33e7 + 4ce29c0: bỏ `_group_from_names`; năng lực `product_group` (cột nhóm / loại / danh mục, kể cả "Loại" của shop điện thoại);
  "mỗi nhóm" trỏ về các nhóm đã kể trong câu không phải nhóm hàng.
- 5c3b288 gợi ý NCC chỉ "chính"; "uy tín / đáng tin cậy / tin cậy / có tâm" ⇒ phẩm chất cá nhân (§7).
- d145611 `_JOB_CANON` nhớt láp nhận "nhớt/dầu hộp số", "dầu láp"; status `job_spellings` liệt kê cách viết lạ (chỉ báo).
- c58b6b0 `_NOT_DEBT` + grabfood, shopeefood, baemin, befood, gofood, now.
- 27d1270 mục 6: `_ID_COL`, `_DATE_COL`, cột ghi chú (loader), `_CURRENCY`, `_VI_MONTH` (parse), tiêu đề README "## Cột trong" và
  cột bảng đơn (roles) đọc cả chữ không dấu. Không đổi gì trên train / tv / sealed.
- 22b852e (bước 5) `H.imeis(bảng)` đọc cột imei — trước đó đi qua TÊN CỘT nên "máy bán ∩ máy bảo hành" = số cột chung (3).

### Bước 2 — cổng (Colab G4, `tools/xuong/reports/2026-11-04_v44_gates.json`)
| tập | n | s14o_base | s14o_v44 | Δ ± SE | B>/A> | cổng |
|---|---|---|---|---|---|---|
| ho | 1182 | 0,9898 | 0,9898 | 0 | 0/0 | ĐẠT |
| hard | 426 | 0,9812 | 0,9836 | +0,0023 ± 0,0062 | 2/2, control 0 | ĐẠT |
| tv | 1674 | 0,9946 | 0,9946 | 0 ± 0,0008 | 1/1 | ĐẠT (`--min-delta tv=-0.003`) |
| sealed | 1635 | 0,7609 | 0,7590 | −0,0018 ± 0,0039 (σ_shop 0,0032) | 16/19 | trượt chữ ("không giảm"), nhiễu |
- Prec unanswerable 1,00 / 1,00 / 1,00 / 0,89 → 0,89 (401 → 399); thời gian 22,4 → 22,3 s.
- Khoá prompt (sha câu đầu): sealed 1635/1635 trùng hệt mà 36 câu đổi ⇒ nhiễu vLLM; ho/hard/tv 641 prompt đổi (5 shop train mất
  nhóm đoán) ⇒ 0 câu đổi đáp án. Không sửa nào gây Δ âm ⇒ không bỏ sửa nào.

### Bước 3 — public (runs/v44pub_public: code 27d1270, G4 18:39 → 19:09; runs/v44imei_public: 5 câu imeis, 22b852e)
- `submissions/v44_code_student.jsonl`: 986 trả lời / 14 bỏ; **52 câu khác v38**: 24 dòng "Tong cong" dev_004 (doanh thu,
  bình quân đơn, so tháng, ngày cao nhất, ca chiều/sáng, % khách ≥ N đơn), 6 nhóm hàng → unanswerable (dev_002 ×3, dev_004 ×3),
  2 NCC uy tín → unanswerable, 1 nhớt láp 20 → 26, 2 bảo hành dev_014 3 → 5 (6/6), 17 nhiễu.
- Nhiễu có hai nguồn: lấy mẫu (10 câu prompt trùng hệt run gốc của v38, vd bảng hoa hồng dev_012 1/6 phiếu) và **numpy Colab
  2.1.3 → 2.4.6** (run v38 02/11 vs mọi run từ 03/11): `value_counts` xếp giá trị hoà khác thứ tự ⇒ "e.g." trong `loader.profile`
  khác ⇒ prompt khác dù code + dữ liệu y nguyên. Cổng không bị ảnh hưởng (base và v44 cùng 2.4.6). Dockerfile không ghim numpy.
- Trùng 27B (v32_ref27b) 942 (v38 985): phần tụt nằm ở dev_004, nơi 27B cũng cộng dòng tổng ⇒ phép ước LB theo độ trùng hỏng
  lần này. Không chọn câu theo public.

### Bước 5 — chẩn đoán 11 câu kế hoạch §3 (đọc log, không dùng cột "→ đúng" lấy từ v43)
- imeis(bảng) — bug helper ⇒ sửa (22b852e). Các loại còn lại KHÔNG có câu nào trong train/holdout/tv/sealed ⇒ chưa sửa:
  hạn trả "trong tháng M" lọc theo O.ts thay vì due_date (dev_004); "máy" chỉ lấy máy mới (dev_014; gợi ý đã ghi đúng);
  trung bình mỗi thứ X `round()` về nguyên (§9: 2 số lẻ) + chia số ngày có phiếu (dev_012); "hay đổi ý" lọc O.counts rồi tìm
  đơn huỷ ⇒ rỗng (dev_008); "từng bên" 6/6 mẫu một số (dev_013, cổng chặn đúng). dev_006 lô HSD chưa soi.
- Lỗi phụ: gợi ý hạn trả bắn nhầm "trung bình một ngày thanh toán bằng …" (1 câu sealed).

### Docker — chưa làm (user: "docker tính sau"; base giữ vllm/vllm-openai:v0.10.1.1; hạn 16/11)
- Trước khi build: xếp giá trị hoà trong `loader.profile` theo giá trị (bỏ phụ thuộc numpy) rồi đo lại cổng, hoặc ít nhất ghim numpy.

### v44b — ghép theo luật cũ (user: "ghép đi")
- `submissions/v44b_code_fill.jsonl` = v44 + 11 câu v44 bỏ trống lấy từ v38 (nguồn đã soi: không imeis(bảng); nhóm dev_001/dev_013 là cột
  thật). Loại q_25af2ef67065 (12.74 chọn giữa mẫu dính bug imeis). 997 trả lời / 3 bỏ, 41 câu khác v38.
- Ước LB theo từng nhóm câu đổi (không theo độ trùng 27B): v38 +0.914 + dev_004 dòng tổng +0.040..+0.048 + imeis +0.004
  + 9 câu luật ±0.018 + nhiễu ≈ −0.008 ⇒ **≈ +0.95** (+0.92 → +0.97). Xấu nhất (nếu đáp án tính cả dòng tổng) ≈ +0.86.

## 05/11 — tổng kết + sửa "Ghi nợ là hình thức thanh toán" (chưa commit, chưa qua cổng GPU)
- Báo cáo: `work/bao_cao/2026-11-05_tong_ket_private.html` (đường đi 0.883 → 0.977, v44 vs v44b, ước private, khoảng trống).
- LB: v44 **+0.966** (986 trả lời ⇒ 976 đúng / 10 sai), v44b **+0.977** (997 ⇒ 987 / 10; 11 câu ghép từ v38 đúng cả 11).
  v44b không tái lập được trong Docker (ghép hai lượt chạy) ⇒ bản tương đương private là v44.
- Độ tin theo phiếu (log v44): holdout 6/6 1100/1100 đúng, 4/6 17 đúng / 4 sai; sealed 6/6 849 / **54 sai**, chặn trước LLM 317 / **43 sai**.
- 42/43 câu chặn sai ở sealed: năng lực "debt" bắn vì "thanh toán bằng **Ghi nợ**" (giá trị cột thanh toán, shop không có sổ nợ).
  Sửa `unrecorded.missing_capability`: bỏ qua cụm `_PAY_DEBT` và giá trị thanh toán ≥ 2 chữ có "nợ" của chính shop (đọc từ dòng
  payment_method của thẻ dữ liệu) trước khi khớp mẫu nợ. 3 test mới trong tests/test_card.py (10/10 xanh).
- Kiểm offline (code cũ vs mới trên caps dựng lại từ dữ liệu): public 14 shop / 1000 câu **0 đổi**, train 30 shop / 3000 câu **0 đổi**
  (shop thật có "Ghi nợ" — dev_003, biz_106/109/124 — đều có sổ nợ nên nhánh không chạy). Sealed: 39 câu thoát chặn (38 đang sai).
  Cần job GPU đo sealed trước khi bật trong Docker.

## Xưởng v2 — bước 1: sổ oái oăm + kiểm loader không LLM (05/11 chiều; `work/KE_HOACH_XUONG_V2.md`)
User chốt ~400 unit, RFT on-policy. Bước 1 chạy CPU trên VM (openpyxl thay calamine — kết quả cần chạy lại trên Windows trước commit).
- `tools/xuong/quirks.py`: 13 biến dạng giữ nguyên thông tin (dòng tổng, cộng ngày, header lặp, dòng tiêu đề, ngày lẫn kiểu, tiền chữ,
  tên cột EN/viết tắt, dòng ghi chú, dòng trống, hoa/thường tên hàng, cột index, file/sheet thừa, README mỏng).
  `tools/xuong/stress.py`: nghề × kiểu sổ × một biến dạng → loader thật → audit sổ cái (ProjectionChecker); lỗi mới so với sổ sạch = bug.
- Ba lỗi BỘ SINH (không phải loader) đã sửa trước khi tính: name_case / index_col phá quy ước "dòng trùng hệt = lỗi xuất" (§8);
  date_mix bỏ giây ⇒ đổi thời điểm đơn.
- Khoá an toàn `semhash`: băm bảng thô + bảng chuẩn + caps của 44 shop thật (30 train + 14 public) trước/sau mỗi sửa.
- Sửa loader (3 sửa, 6 test mới trong tests/test_loader_quirks.py, chưa commit):
  1. `_csv_rows`: CSV có dòng tiêu đề trên header (số cột lệch) — pandas báo lỗi ở mọi encoding ⇒ `UnboundLocalError`, mất cả shop.
  2. `_header_row`: đếm ô CHỮ (không số / ngày) — CSV cho mọi ô là chuỗi, cột index không tên làm header thua dòng dữ liệu đầu.
  3. `_drop_footer_rows`: nhãn không dấu "Cong ngay …" lấp đúng 1/2 ô (le 0.5); dòng chỉ một ô chữ tự do (ghi chú / hết trang) không là bản ghi.
  4. `parse._YMD/_DMY`: "2025-11-01T08:33:12" mất giờ (chuỗi bị lower() nên 'T' thành 't').
  semhash: 44/44 bảng chuẩn y hệt; khác duy nhất bảng thô dev_013 (21 dòng "Ghi chú: số liệu ghi tay" ở cột 5 nay bị loại — đúng).
- Kết quả quét (2 nghề × 7 kiểu, `work/xuong/stress_v2/`): ĐẠT hết total_rows, repeated_header, title_rows, note_rows, blank_rows,
  name_case, extra_files, index_col, date_mix. CÒN LỖI: readme_thin 0/10 (loader dựa README để nhận vai trò cột ⇒ không ra bảng),
  subtotal_rows 3/11 (ngày một đơn / sổ phụ thu tiền, chi phí), header_rename 8/11 (Status/Date tiếng Anh ở Excel, sổ nhập),
  money_text 2/11 (sổ chép tay).

### Xưởng v2 bước 1 (tiếp, 05/11 tối) — hết lỗi loader trên 2 nghề × 7 kiểu sổ × 13 biến dạng
- Thêm 3 lỗi BỘ SINH đã sửa: money_text đọc "52.000" thành 52; header_rename đổi tên khác nhau từng sheet tháng (sổ thật dùng một
  bộ tên cho cả file); readme_thin làm rơi bảng quy đổi đơn vị.
- Sửa loader / roles (test: tests/test_loader_quirks.py 11/11):
  5. `roles._BY_NAME` + ~60 tên cột thường gặp khi README không mô tả (Số đơn, Tiền, Status, Giờ, Tên khách hàng, Phí giao, Tổng bill,
     Đơn vị cơ bản, Xử lý, tên kiểu Shopee…); `_by_values`: "Thanh toán"/"TT" = hình thức nếu là chữ, = tiền đã trả nếu là số.
     KHÔNG gán "Thời gian tạo"/"Ngày tạo": khoá an toàn bắt hồi quy — biz_106/109 mất time_of_day (16 câu ca sáng/chiều có nhãn).
  6. `_drop_footer_rows`: dòng chỉ có ô tiền / số lượng là dòng cộng (có nhãn hay không); nhãn không dấu mà ngoài nó chỉ có ô cộng
     được (sổ 3 cột: ngày, khoản, tiền) cũng là dòng cộng — khách "Tong Nam Huong" luôn kèm mã / ngày / hàng nên giữ.
- Khoá an toàn cuối (fix7 vs base): 44 shop, khác đúng 2: dev_013 bảng thô (21 dòng ghi chú, bảng chuẩn y hệt) và biz_124 (bảng
  dòng thêm base_unit, tồn kho thêm mã). biz_124 kiểm bằng cách chạy lại 118 câu × 6 chương trình của học sinh (stu_train) trên bảng mới:
  2 câu đổi, cả 2 tốt hơn (thêm phiếu đúng 389; một câu bỏ → đúng nhãn). Public: 0 thay đổi bảng chuẩn.
- Quét: 182/182 ca đạt (2 nghề × 7 kiểu × 13 biến dạng). Chưa: quét 22 nghề, sqlite, CHẠY LẠI TRÊN WINDOWS (calamine) trước commit.

### Xưởng v2 — chuẩn bị chạy Colab (05/11 tối; kế hoạch chạy `work/KE_HOACH_XUONG_V2_COLAB.md`, user tự chạy bằng colab CLI)
- `corpus.py --v2 --seed 2`: 1–2 biến dạng `quirks.py` trên ~70 % sổ; kế hoạch chia v2: không nghề nào của train/public thật (và
  sealed v1 đã soi) được làm sealed ⇒ sealed_v2 = Hoa quà, Phòng khám thú y, Tiệm vàng + kiểu sổ csv_orders_only + 2 biến dạng chỉ ở
  sealed (plan.json là nguồn đúng). Bỏ cách nói "T7 / th 7" cho tháng không năm (lexicon_vi). Thử 1 shard nhỏ: 15/15 KHỚP.
- `harvest.py`: chương trình ĐÚNG ở lượt đầu của mỗi mẫu, prompt dựng lại từ log đầy đủ và phải khớp prompt_sha256 (on-policy
  nguyên văn); câu 0/n ⇒ ids cho thầy. Thử trên log sealed v1 (chỉ kiểm, không dùng học): 698 ví dụ, 163 câu 0/6, 0 lỗi dựng prompt.
  Đã gặt `work/xuong/sft_rft_train_self.jsonl` = 1767 chương trình đúng của chính s14o trên 20 shop train thật (neo chống quên).
- `colab_teacher.sh` (27B FP8 trên ids 0/6), `colab_s14x.sh` nhận OLD/NEW/DEV + eval `trainsyn`, `stage_colab.py` mang harvest +
  ids, `p5_gates.py --corpus` (sealed / devocc / devcomp của kho v2), `semhash.py` (khoá an toàn chạy được trên Windows).

### Xưởng v2 — bước 0–2 trên Windows (05/11 đêm)
- Bước 0: test solution 477 → 478 (thêm "Bán qua"), tests/xuong 236 xanh (test provenance chừa `month_no_year` 1 cách nói — bỏ T7/th 7).
  Khoá an toàn calamine: 44 shop, đúng 2 khác biệt dự kiến (biz_124 base_unit, dev_013 dòng ghi chú); bản mới Windows = fix7 máy ảo (0 khác).
  semhash.py ghi file cp1252 trên Windows ⇒ chết ở shop 15; sửa utf-8. Commit b1f5e21.
- Bước 1: kho v2 seed 2 (5 tiến trình, ~45′; lần 10 tiến trình trước bị tắt vì RAM laptop). 18840 câu: KHỚP 18836 (99,98 %),
  LỆCH_LOADER 3, LỖI_CHẠY 1 (nghề sealed, không mở). Giữ 16283; rò 0; train_syn 7912 · dev_comp 1408 · dev_proj 1979 · dev_occ 1449 ·
  dev_surf 1109 · sealed 2426.
  3 LỆCH_LOADER cùng gốc: xuong_gia_cong_s220000 README mỏng, cột "Bán qua" (kênh) không có trong roles._BY_NAME ⇒ mất kênh.
  Sửa (+1 test), khoá an toàn 44 shop 0 khác ⇒ commit 9672bab. KHÔNG sinh lại kho: chỉ 3 câu đó bị loại khỏi tập (không KHỚP),
  đáp án oracle không phụ thuộc loader.
- Bước 2 (job A v2-harvest2, G4, 23:32): stage gọn `_stage_v2a` (675 MB nén: adapter s14o + solution + train + 3 split; không có
  sealed / sft cũ). Hai lần hỏng đầu (~3 unit): lệnh kế hoạch gọi `bash tools/xuong/...` nhưng colab_run chạy ở thư mục CHA của stage
  ⇒ phải là `bash {comp}/tools/xuong/...` (đã sửa trong KE_HOACH_XUONG_V2_COLAB.md).
- Job A (v2-harvest2, G4, 23:32 → 03:16, ~40 unit): học sinh s14o, cờ predict.sh, 6 mẫu. Tiến trình theo dõi trên laptop bị Claude Code
  tắt (RAM) lúc ~02:00 — job Colab vẫn chạy; theo dõi tay bằng rexec (đọc stdout.log + exit_code), `colab_run fetch`, rồi `stop`.
  Điểm (penalized, oracle xưởng): train_syn **+0.795** (7912, sai 604) · devocc **+0.796** (1449, sai 116) · devcomp **+0.886** (1408, sai 63).
  Biến dạng sổ KHÔNG kéo điểm (sổ sạch +0.780; blank_rows +0.744 thấp nhất, các loại khác +0.79..+0.83) ⇒ kênh code đã xong phần đọc.
  Lỗi theo họ (train_syn): qty_in_unit +0.54 (devocc +0.16!) · customer_count +0.68 · order_count +0.72 · gross_profit +0.73.
  qty_in_unit: "Số ly bán ra" — oracle cộng chỉ dòng có đơn vị "ly", học sinh cộng mọi dòng (quy ước, không phải lỗi đọc). Không sửa
  bằng hint lúc này: đổi prompt ⇒ dữ liệu gặt hết on-policy. Ứng viên kênh code vòng sau (kiểm quy ước với train thật trước).
- Gặt học sinh (bước 3): train_syn 3865 ví dụ (khó 1..5/6: 2706, dễ giữ 1159), 0/6 = 928 câu, 0 lỗi dựng prompt.
  devocc 1645 · devcomp 1436 ví dụ (easy-share 1).
- Job B (v2-teacher, 27B FP8, G4, 02:28 → 03:24, ~10 unit): thầy đúng 546/928 câu học sinh 0/6 (đáp án cuối); gặt 1022 ví dụ
  (560 câu có ≥1 mẫu lượt đầu đúng), 368 câu cả thầy 0/6 — mẫu soi: nhiều câu mơ hồ / quy ước oracle ("món Donut bán được bao nhiêu"
  = doanh thu; "trung bình mỗi khách" hai model cùng số khác oracle). Không vào tập học (không có chương trình đúng).
- Dữ liệu RFT: NEW sft_rft_v2 = 4887 (3865 học sinh + 1022 thầy) · OLD sft_old_v2 = 7555 (sft_old 5788 + 1767 tự gặt train thật).
- Job C (v2-smoke) phóng 03:25: smoke 50 bước, lr 1e-5, old-share 0.7, eval hosmall.

### Xưởng v2 06/11: job D/E (bước 6), Colab thu hồi máy 2 lần
- Job E (mốc s14o, cùng code): xong 08:16, `runs/v2base_{ho,hard,tv,sealed}`. Mốc khớp các lần đo cũ (ho 0.989, tv 0.993; Δ so với s14o_v44 trong nhiễu). sealed **chưa mở**.
- Job D lần 1 (05:49): 13:15 refresh token colab-cli bị từ chối ("Reauthentication is needed", ~17h sau lần đăng nhập 20:23 ngày 05/11). Watcher chỉ ghi "poll lỗi" ⇒ máy bị thu hồi, mất adapter + mọi kết quả chấm (~90 unit).
- Job D lần 2 (15:03, đăng nhập lại 15:02): train 150 bước xong 20:22; dev loss old 0.0511 (s14o 0.0517) · occ 0.0279 (0.0295) · comp 0.0442 (0.0467). Adapter kéo về ngay: `runs/sft_v2rft`.
  ho 0.9890 → 0.9873 (Δ −0.0017 ± 0.0027, ĐẠT) · hard 0.9789 → 0.9765 (Δ −0.0023 ± 0.0070, ĐẠT, control mất 0).
  ~21:40 Claude Code tắt watcher vì RAM laptop cạn ⇒ máy bị thu hồi trước 23:20; mất tv/sealed/devocc/devcomp (~77 unit cả lần 2).
- Còn 210.9 unit. Việc tiếp: job chỉ chấm (MODE=baseline ADAPTER=models/adapters/v2rft/adapter, đã đặt trong `_stage_v2d`) cho tv sealed devocc devcomp ~25 unit, rồi cổng `p5_gates` 6 bộ. Bản nộp không đổi (v44b LB +0.977; v44 +0.966 tái lập được trong Docker).
- Báo cáo: `work/bao_cao/2026-11-06_xuong_v2_tong_ket.html`.

### Xưởng v2 bước 7 — cổng 07/11 04:20: **KHÔNG ĐẠT ⇒ giữ s14o** (sealed_v2 đã mở, không đo lại)
Job chỉ chấm (MODE=baseline ADAPTER=models/adapters/v2rft/adapter, ~23 unit; còn 187.45). `tools/xuong/reports/v2_gates.json`:
| bộ | s14o | v2rft | Δ ± SE | σ_shop | cổng |
|---|---|---|---|---|---|
| ho 1182 | .9890 | .9873 | −.0017 ± .0027 | .0016 | ĐẠT |
| hard 426 | .9789 | .9765 | −.0023 ± .0070 | .0023 | ĐẠT (control 0) |
| tv 1674 | .9928 | .9892 | −.0036 ± .0029 | .0031 | KHÔNG (Δ < −.003; unans prec 15/15 → 15/18) |
| devocc 1449 | .7964 | .8282 | +.0317 ± .0084 | .0082 | ĐẠT |
| devcomp 1408 | .8864 | .8984 | +.0121 ± .0069 | .0072 | ĐẠT |
| sealed 2426 | .8108 | .8467 | **+.0359 ± .0066** | .0055 | KHÔNG (unans prec .9917 → .9903, 5→6 sai) |
- RFT dạy được lập luận trên shop tổng hợp (sealed customer_count +.12, net_profit +.12, gross_profit +.08), nhưng shop thật đã bão hoà (ho Δ ≈ 0).
- Lỗi tv: 3 câu nhà thuốc có tên hàng viết bằng chữ ("hộp năm vỉ x mười viên", "2 tỉ/5ml") ⇒ model mới nói unanswerable (3–4/6 mẫu), s14o trả lời đúng.
  Nguyên nhân khả dĩ: kho tổng hợp ~25% câu unanswerable (thật ~2%) ⇒ RFT đẩy model về "không trả lời được" khi không khớp tên.
- Vòng sau (nếu làm): cân tỉ lệ unanswerable trong dữ liệu RFT về gần shop thật; thêm tên hàng viết chữ vào kho. Ưu tiên bây giờ: Docker với s14o + v44.

## Docker — build trên Colab không cần Docker daemon (11/11; `docker/build_image.sh`, session `stage-docker-img1`)
- Base `vllm/vllm-openai:v0.10.1.1` (BTC gợi ý; v0.33.0 đòi CUDA 13 / driver ≥ 580, rules chỉ hứa CUDA ≥ 12.8). Layout `/code`
  theo guideline; lệnh BTC `docker run ... --network none --entrypoint bash ... /code/predict.sh`.
- Ba lỗi im lặng đã gỡ: (1) vLLM 0.10.1.1 trên Blackwell, backend FlashAttention mặc định và FlashInfer sinh lặp chữ khi tải cao
  (675/1173 lượt chạm trần 1500 token); 8 prompt hỏng chạy greedy: FlashInfer 7/8 hỏng, Triton 0/8, nhanh 6× ⇒
  `VLLM_ATTENTION_BACKEND=TRITON_ATTN_VLLM_V1` trong predict.sh (a65b356). (2) transformers 5 ghi `rope_parameters` thay
  `rope_theta` + `extra_special_tokens` dạng list ⇒ transformers 4 trong image dùng rope 10000 / vỡ tokenizer ⇒ build_image chép
  config/tokenizer gốc Qwen3-14B. (3) registry cục bộ không được để data cạnh file binary `registry` (440c8b9).
- Chạy thử offline (chroot, proxy chết, /data read-only) trên 1000 câu public: 1000/1000, exit 0, ~22′ trên 1 RTX PRO 6000
  (+2′ nạp model); **981/1000 giống v44** (+0.966), 0 lượt chạm trần độ dài. Kết quả `runs/dock1_public/submission.jsonl`.
- Image: 31 layer, 34.2 GB nén, entry `bash` cmd `/code/predict.sh`. Còn chờ user: tên đội (tag) + tài khoản Drive.
- Xuất 11/11: `zaic2026_datamate_shiba.tar.gz` 34,502,901,844 byte (tar chưa nén 50.5 GB ≤ 100 GB), md5
  `d396d6ab6f149390400b62bb6e489fe2`, tag trong manifest `zaic2026_datamate_shiba:final`. Chép lên Drive của thành viên đội
  bằng rclone (token do user dán trong console, đã xoá khỏi VM), md5 trên Drive khớp, link công khai đã gửi user để điền form.
  VM `stage-docker-img1` đã tắt (còn 397.96 unit). Vòng private (20–23/11): build lại rootfs (STEPS="tools merge base deps")
  rồi chạy predict.sh trong chroot như bước test.
- 12/11: lần nộp đầu **hỏng trên hệ thống BTC**: "exit code 126: /bin/bash: /bin/bash: cannot execute binary file". Họ chạy
  `docker run IMAGE /bin/bash ...` (không phải `--entrypoint bash` như guideline chép lại) ⇒ ENTRYPOINT ["bash"] thành
  `bash /bin/bash`. Sửa: ENTRYPOINT `/code/entry.sh` (ea184fa), kiểm 3 dạng shell lúc build. Bản dựng thử img2: public
  1000/1000, 985/1000 giống v44 (`runs/dock2_public`); VM img2 bị thu hồi trước khi chép ⇒ dựng lại img3 (cùng commit, bỏ test):
  `zaic2026_datamate_shiba.tar.gz` md5 `6c185ca177694649ca467462ca9590b0`, entry `/code/entry.sh`, Drive thư mục `v2_entrypoint`,
  md5 trên Drive khớp, link công khai gửi user cho lần nộp thứ 2. Còn 69.29 unit (giảm 328 từ 397.96, chưa rõ vì sao).
- 12/11 chiều: lần nộp 2 bị Drive chặn ("Quota exceeded": quota tải của tài khoản Drive cũ đã dùng cho lần tải tối 11/11);
  trang BTC: 1 lượt nộp/ngày, kết quả chỉ để tham khảo. Chép server-side sang Drive mới không ra file; VM img3/img4 bị thu hồi
  khi watcher chết (laptop hết RAM). Cách bền: token đưa vào VM TRƯỚC, một job làm build → export → upload (`up.sh upload`).
  img5: `zaic2026_datamate_shiba.tar.gz` md5 `e8ba2674cb1bd93e8bb2cd5a87f3b0c6`, Drive mới, md5 trên Drive khớp; nộp sáng 13/11.
- 13/11: lần nộp 3 (img5) **hỏng trên máy BTC (2× RTX 5090)**: `[predict] ... tp=2` → "vLLM did not start", đuôi log chỉ có
  "RuntimeError: Engine core initialization failed. See root cause above"; predict.sh chỉ in 50 dòng cuối nên mất nguyên nhân gốc.
  Chưa từng chạy được TP=2 (Colab 1 card). Nghi: NCCL 2.26.2 của base với cặp 5090 (diễn đàn vLLM khuyên ≥ 2.26.5/2.27.3) hoặc
  custom all-reduce cần P2P. Sửa (0d6ac5b, 4c356cc): predict.sh thử lần lượt `tp` (bf16 TP=2, NCCL 2.27.3 preload từ
  /code/nccl, tắt custom all-reduce) → `tp_eager` (NCCL gốc, enforce-eager) → `fp8` (quantization fp8, GPU 0, ~16 GB, không
  NCCL); mỗi cách hỏng in 30 dòng lỗi đầu; thử 1 request trước khi dùng; server chết/treo 30′ giữa chừng ⇒ cách kế tiếp hỏi
  lại câu dở. docker/mock/all.sh kiểm thang bằng vLLM giả. img6: test TP=2 trên 1 card (2 cách đầu phải hỏng) ⇒ fp8 với
  FP8_UTIL=0.29 (≈ ngân sách 0.9 × 32 GB) trên 1000 câu, so với v44; upload thư mục Drive `v3_fallback`.
  img6 test (Colab RTX PRO 6000, TP=2 ép trên 1 card, FP8_UTIL=0.29): tp + tp_eager hỏng (vLLM tự chọn Ray vì đếm thiếu GPU,
  Ray vỡ ở gethostbyname("localhost") trong chroot ⇒ 4e029f7 ép `--distributed-executor-backend mp`, file thay vào rootfs
  trước bước image) → fp8 sẵn sàng sau 110 s, 1000/1000 trong 21′, **982/1000 giống v44** (bf16 dock2: 985), abstain 11 (v44 14).
  img6 xuất: `zaic2026_datamate_shiba.tar.gz` md5 `e2438760924354afce41e130eb8accd4` (tar chưa nén 50.9 GB, 31 layer, 34.6 GB nén),
  code 4e029f7, Drive mới thư mục con `v3_fallback`, md5 trên Drive khớp, link công khai
  https://drive.google.com/open?id=1EmeDhdJIJcz15HTagETdtelzDwUiYFSw — nộp 14/11 sau 10h (quota Drive 24 h). Job 57′, ~10.5 unit,
  còn 40.45 unit; VM tự tắt, token đã xoá.
- 13/11 trưa: nộp img6 bị Drive mới chặn ("Quota exceeded", 4 lần) — tài khoản đó đã bị BTC tải sáng 13/11. Dựng lại cùng code
  4e029f7 (img7, không test; mock PASS) và chép vào Drive CŨ (lần tải thành công cuối 11/11 tối), thư mục con `v4_olddrive`:
  `zaic2026_datamate_shiba.tar.gz` md5 `c157c9bb42ab35a1aa04207ae5e2b35b` (tar chưa nén 50,914,047,488 byte = img6), md5 trên
  Drive khớp, link https://drive.google.com/open?id=1u4DNdmf06jcW-hVKhb5wyA0NLH5_ux_k. Lần đầu job hỏng vì mạng laptop đứt
  khi gửi gói (kit tắt VM, mất token) ⇒ bỏ public_test khỏi gói khi không test. Còn 32.15 unit.
  Bài học: mỗi tài khoản Drive chỉ chịu ~1 lượt BTC tải / 24 h ⇒ luân phiên 2 tài khoản.
- 13/11 chiều: tab "Test Solution" của portal (chạy thử, 1 lượt/ngày, đề `private_test_smoke`, máy BTC 2× RTX 5090,
  `docker run --network none --cap-drop ALL --tmpfs /tmp ... /bin/bash /code/predict.sh`): **cả hai bản đều "Test passed"** —
  md5 e2438760… (Drive mới) xong 15:53, 44′; md5 c157c9bb… (Drive cũ) xong 16:18, 59′ (sau một lần `docker run -d` quá 300 s
  và một lần Drive HTTP 502, đều phía BTC/Google). "This version is not submitted yet": bài nộp chính thức là form "Solution
  Submission" ngày 16/11 (rules.md dòng 173), Test Solution chỉ là chạy thử. Portal không cho xem log ⇒ chưa biết cách chạy nào.

## Private (20/11): chạy image đóng băng trên private_test (500 câu, 14 shop)
- Dựng lại rootfs từ commit 4e029f7 (predict.sh md5 7e29cecc = image nộp c157c9bb), Colab G4, chroot offline như bước test.
  bf16 TP1: 500/500, 11′; fp8 (FP8_UTIL 0.29 ≈ 1 card 32 GB): 500/500. **Giống nhau 486/500**, 14 câu khác đều là một bên
  abstain ⇒ |ΔPA| ≤ 0.028 dù máy BTC chọn tp hay fp8. Nộp bản bf16: `submissions/private_datamate.jsonl` (md5 a11b9c10…).
- **446/500 abstain**: 12/14 shop private là NGÀNH MỚI (chấm công nhân sự, sổ điểm học sinh, phòng trọ, salon tóc, cho thuê áo
  cưới, khách lưu trú, vựa…); `semantic.build` không nhận ra bảng bán hàng/sửa chữa ⇒ `--abstain-unread` (đặt sau public: đoán
  trên bảng thô chỉ đúng 5/73 ở shop đổi tên cột) bỏ toàn bộ 408 câu của chúng; pvt_020 còn lỗi semantic TypeError. Chỉ pvt_006,
  pvt_012 đọc được. Abstain = 0 điểm (không âm) ⇒ PA private thấp nhưng không âm vì 408 câu đó.
- Bài học: luật abstain theo "nhận ra bảng bán hàng" khớp public (mọi shop đều bán hàng) nhưng gãy khi private đổi ngành; thước
  holdout10 cũng chỉ gồm shop bán hàng nên không bắt được. Không sửa được: solution đã đóng băng (Rule 8).
- **Private LB DataMate = −0.088** (c − w ≈ −44 trên 54 câu trả lời ⇒ ~5 đúng / ~49 sai). Nguyên nhân thấy được ở pvt_006 (nhà thuốc,
  pos.sqlite snake_case không dấu): `card.build` báo `expiry/lot/time_of_day = False` dù có `han_dung`, `so_lo`, `thoi_gian_ban`
  ⇒ 13 câu lô/HSD/ca trả `unanswerable` tự tin ⇒ −1 mỗi câu. Phần số còn lại phần lớn sai (nghi hai nguồn bán: BangKeHoaDon.xlsx
  + pos.sqlite, cột lạ). Không nộp lại bản khác: điểm cuối là BTC chạy lại image (≈ −0.088), lệch > 0.03 ⇒ rủi ro loại.
- Bài học: (1) thước giữ riêng phải có ngành lạ + tên cột lạ; (2) "unanswerable" do code khẳng định chỉ được bật khi chắc chắn
  (không thấy cột ≠ không có dữ liệu) — ở shop lạ nên abstain thay vì unanswerable; (3) chỉ trả lời khi bảng chuẩn dựng chắc.

## Nộp lại image (21/11, form Solution còn 1 lượt): cổng "rulebook bị viết lại"
- Rulebook private mất **98%** dòng luật của rulebook đã biết (train↔public chỉ 7%): đơn trả hàng giờ VẪN tính doanh thu, tuần
  Chủ nhật–thứ Bảy, "N ngày gần nhất" kết thúc hôm qua, "tính đến X" = hết ngày trước X, 12 bộ luật ngành mới. Lớp tất định +
  LoRA làm theo luật cũ ⇒ ở 2 shop đọc được, cả câu 6/6 phiếu cũng sai (~5/54 đúng). Không có nhãn luật mới để kiểm sửa ⇒ user
  chọn "sàn an toàn": `--abstain-rule-mismatch 0.5` (c58faaa, README a755b10) abstain toàn split khi removed_share ≥ 0.5.
  Train/public 0% (tắt), private 98% (bật). pytest 480 passed.
- img8 (Colab G4, a755b10): test chroot offline trên private 500/500 abstain, exit 0, vLLM bf16 lên được; tar chưa nén
  50,914,047,488 byte, md5 `8d1fdcac09f99353557062fa59e34354`. Chờ token Drive 1,5 h không có ⇒ tắt máy (10 unit/h, build lại
  ~35′ ≈ 6 unit); còn 149.64 unit. File nộp `submissions/private_datamate_v2.jsonl` (500 abstain, khớp test img8 từng dòng).
  Điểm kỳ vọng sau khi BTC chạy lại: 0.000 (thay −0.088).
- 22/11 dựng lại img8 (cùng code a755b10, Colab G4, 48′): test chroot offline trên private exit 0, 500 câu, mọi dòng thấy
  được trong log đều abstain; tar chưa nén 50,914,047,488 byte; `zaic2026_datamate_shiba.tar.gz` md5
  `2930ff854cf002a397e30db9df1929f6` (34,825,247,649 byte), Drive "moi" thư mục con `v5_rulegate`, md5 trên Drive khớp, link
  https://drive.google.com/open?id=1uiEDhG4jzv7q54baL2HdErcQgc_CVOn6 — điền vào form Solution (lượt cuối) cùng
  `submissions/private_datamate_v2.jsonl`. Trước đó xoá vĩnh viễn img5 (e8ba2674…, hỏng trên máy BTC, không phải bản nộp)
  khỏi Drive "moi" để có chỗ; bản nộp chính thức img7 c157c9bb ở Drive cũ, LifeMate 3e5b545f giữ nguyên. VM đã tắt.

## Private v2 (28/11): BTC phát lại private_test_v2 (500 câu, 17 shop), chạy image đã nộp
- Máy local đã dọn (`kit/`, `_stage_docker`, adapter s14o không còn) ⇒ chạy **đúng file image đã nộp**: tải
  `zaic2026_datamate_shiba.tar.gz` từ Drive (id 1uiEDhG4…) về Colab A100-40GB, **md5 2930ff85… khớp**, BUILD_INFO commit
  a755b10 (xuong, dirty false). Bung rootfs từ docker-archive (áp 31 layer theo manifest, xử lý whiteout), chạy như lệnh BTC
  (chroot, `/data` read-only, proxy chết, entry.sh + predict.sh, env của image). Script: D:/Claude/tmp/pv2/remote_run.sh.
- Rulebook v2 lệch **43%** so với public (v1: 98%) ⇒ cổng `--abstain-rule-mismatch 0.5` KHÔNG bật. Phần lớn dòng "mất" là
  viết lại cùng nghĩa (tuần T2–CN, N ngày gần nhất gồm hôm nay…), thêm 7 ngành mới (tiệm bánh, shop online, tiệm hoa, sổ chi
  tiêu, trường học, chấm công, nhà trọ).
- Kết quả bf16 TP1 (vLLM lên sau 235 s, xong sau 80 s): **487 abstain / 13 unanswerable / 0 câu có giá trị**.
  - 340 câu: 13/17 shop không nhận ra bảng bán hàng ⇒ `--abstain-unread`.
  - 147 câu (toàn bộ câu của pvt_005/006/011/012 còn lại): prompt **31–40k token > max-model-len 32768** (rulebook v2 dài 417
    dòng + khối luật mới) ⇒ vLLM trả 400 ⇒ abstain.
  - 13 unanswerable từ luật tất định trước LLM: 9 câu lô/HSD ở pvt_006 (cùng lỗi card snake_case của v1 ⇒ gần như chắc sai),
    1 câu nợ pvt_005 (shop có SoCongNo.xlsx ⇒ nghi sai), 3 câu giới tính/địa chỉ khách (có thể đúng).
  - Ước PA ≈ −0.01 … −0.026. Không có đáp án nào do LLM sinh ⇒ BTC chạy tp/tp_eager/fp8 cũng ra y hệt (|ΔPA| = 0); fp8 không
    chạy lại (FP8_UTIL 0.29 chỉ hợp card 96 GB, trên 40 GB vLLM không lên — không ảnh hưởng vì bf16 đã xong).
- File nộp: `submissions/private_v2_datamate.jsonl` (md5 83027acf…), log `runs/private_v2_img8_bf16/`. 5.6 unit, còn 129.85.
- Bài học thêm: trần context 32768 cố định trong predict.sh + prompt nhồi nguyên rulebook ⇒ rulebook dài hơn là gãy toàn bộ;
  prompt phải cắt rulebook theo phần liên quan hoặc kiểm độ dài trước khi gọi LLM.
