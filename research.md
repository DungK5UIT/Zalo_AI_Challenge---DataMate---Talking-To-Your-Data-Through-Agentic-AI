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
| **v1_qwen3_3s_2v** (submissions/) | cùng cấu hình e5 + cổng unanswerable: train @2 +0.253 (150 câu, SE ≈ 0.06) | chưa nộp | public 1000 câu = p2 (code 69bfc92, Qwen3-14B-AWQ, L4, 2 shard, 3 mẫu) dựng lại @2 phiếu: 541 trả lời / 459 abstain |

## §8. Trạng thái để resume (2026-10-28 ~01:40, chạy qua đêm)
Colab (driver `kit/colab_run.py` nền trên laptop; kết quả kéo về `../_stage_*/runs/` rồi chuyển sang `runs/`):
- `stage-pub-dm-p2a` / `stage-pub-dm-p2b` (L4): public test 2 shard, code 69bfc92 (= e5), Qwen3-14B-AWQ, 3 mẫu
  → `../_stage_pub/runs/p2_Qwen3-14B_public_{0,1}/`. Log `work/colab_p2{a,b}.log`. Ước xong ~02:45.
  Dựng bản nộp: `python scripts/rebuild_submission.py <shard> --min-votes 2` cho từng shard rồi nối → `submissions/v1.jsonl`.
- `stage-datamate-dm-e7` (L4): 150 câu train, code b2ac281 (mọi sửa tới giờ) → so ghép cặp với e5.
Thí nghiệm kế: e8 = THINK=1 (Qwen3 suy nghĩ, 8000 token) trên cùng 150 câu.
