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

## §8. Trạng thái để resume (2026-10-27 ~21:40, tạm dừng theo yêu cầu user)
Đang chạy trên Colab (driver `kit/colab_run.py` chạy nền trên laptop — laptop sleep/mất mạng ⇒ driver chết,
máy Colab vẫn chạy nhưng KHÔNG kéo được kết quả về; khi đó `colab stop -s <tên>` cho khỏi tốn CU rồi chạy lại):
- `stage-datamate-dm-e4` (L4): model 2 Qwen3-14B-AWQ trên 150 câu train → `runs/e4_Qwen3-14B/`
  (+ log từng câu của model 1 ở `runs/e4_Qwen2.5-Coder-14B-Instruct/`). Log: `work/colab_e4.log`.
- `stage-pub-dm-pub1` (L4): 1000 câu public, Coder-14B-AWQ, 3 mẫu → `runs/p1_Qwen2.5-Coder-14B-Instruct_public/`
  (driver chạy từ `_stage_pub`, kết quả về `../_stage_pub/runs/`). Log: `work/colab_pub1.log`. Ước xong ~01:00.

Bước tiếp:
1. So model 1 vs 2 (vote_sweep.txt), chọn model + min_votes.
2. Đọc log các câu percent/list sai. Nghi: prompt mẫu dạy "bỏ đơn huỷ/trả" nên model bỏ luôn ở mẫu số tỉ lệ huỷ
   (rulebook: mẫu số = mọi đơn, mọi trạng thái); top-k phải theo số lượng đơn vị cơ bản, bỏ "Phí phục vụ", hoà → mã tăng.
3. Public xong: `python scripts/rebuild_submission.py <run_public> --min-votes 3 --out ../submissions/v1.jsonl`
   → báo user file nộp (KHÔNG tự nộp).
4. Docker (`Dockerfile`, `predict.sh` ở gốc repo, chưa commit, chưa build thử).
Ghi chú: 3 máy A100 `zac26-*` (không thuộc phiên này) giữ hết hạn mức A100 ⇒ chỉ xin được L4.
