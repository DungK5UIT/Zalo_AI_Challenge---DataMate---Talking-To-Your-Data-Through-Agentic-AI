# Kiểm điểm PRIVATE thử — DataMate

Mượn từ AI-Engineer-OS (§0.25 "Giữ điểm PRIVATE", P2/P6/P7, `tools/delta_ruler.py --test-n`, bảng Public → Private trong
SCORECARD.md): public chỉ là một lát; bản thắng public mà không thắng thước trung thực thì private hay tụt (Cross-View #1 → #4,
Bench #1 → #2, PEP #4 → #10). E[private] = điểm trên thước KHÔNG rò (đã hiệu chỉnh lệch thước→LB) + thưởng độ bền.

DataMate khác Shipd ở chỗ private có **shop mới, ngành mới** và điểm cuối là **BTC chạy lại Docker** (|ΔPA| ≤ 0.03, ≤ 6 giờ
trên 2×RTX 5090). Mọi shop public đã được rà tay ⇒ public LB là mức lạc quan.

## 1. Chạy ngay (không cần GPU, đọc log có sẵn)

```bash
cd solution
python scripts/private_check.py \
  --public ../submissions/v26_s14i_student.jsonl --lb 0.883 \
  --ref ../submissions/v29_ref27b_sel.jsonl --ref-lb 0.929 \
  --labeled ../runs/s14j_hard \
  --rerun ../runs/s14i_hard ../runs/s14j_hard \
  --timing ../runs/s14j
```
Đổi `--public` sang bản muốn ước (không có `--lb` thì ước theo độ trùng với `--ref`). Các tham số giả định có thể chỉnh:
`--n-private 1000 --k-private 14 --new-share 0.3 --audit-gain 0.093 --speed 1.0 --load-min 15`.

## 2. Thước trung thực có nhãn + tái lập thật (cần GPU, chạy ĐÚNG cấu hình predict.sh)

10 shop giữ riêng khỏi dữ liệu chưng cất, 1182 câu: `work/holdout10_ids.json`. Chạy HAI lần cùng image/cấu hình:

```bash
cd solution
ARGS="--samples 6 --min-votes 3 --workers 32 --early-stop --select split --lone --caps"
python predict.py --split ../train/train --out ../runs/priv_ho_a --ids ../work/holdout10_ids.json $ARGS
python predict.py --split ../train/train --out ../runs/priv_ho_b --ids ../work/holdout10_ids.json $ARGS
python scripts/private_check.py --labeled ../runs/priv_ho_a --rerun ../runs/priv_ho_a ../runs/priv_ho_b --timing ../runs/priv_ho_a
```
Tốt nhất là chạy bằng chính Docker image (`docker run --gpus all --network none -v <split>:/data:ro -v <out>:/result datamate`)
với một split giả lập chỉ chứa 10 shop đó — vừa thử image, vừa đo Rule 7 và Rule 8 trên đúng thứ BTC chạy.

## 3. Ngày 20/11 (private ra) — trước khi tải lên

1. Chạy image đóng băng trên private, đọc `result/logs/_rulebook_diff.json`: rulebook private khác bản đã biết ở mục nào.
2. `python scripts/private_check.py --timing <run> --rulebook-runs <run>` để xem thời gian thật / số câu.
3. Nếu còn thời gian: chạy lần hai, `--rerun A B` ⇒ biết trước |ΔPA| của lượt BTC chạy lại.

## 4. Kết quả lần chạy đầu (01/11, v26 học sinh 14B)

- L1 public: ước theo độ trùng +0.886, LB thật +0.883.
- L2 theo shop: ngành cũ +0.904 · ngành MỚI +0.819 (khoảng cách 0.086); yếu nhất dev_012 sửa xe +0.715, dev_014 điện thoại +0.784.
- L3 có nhãn: đối chứng +0.995 (shop trong chưng cất 1.000 / giữ riêng 0.988); bộ chọn đúng 6/12 khi được gọi.
- L4 tái lập: hai lượt khác code đổi 15/426 câu, |ΔPA| 0.019 (cận trên) — cần đo lại bằng hai lượt cùng image.
- L5 thời gian: 37.7 phút / 1000 câu trên một A100-40GB ⇒ ~53 phút cho 1000 câu private (ngân sách 288 phút).
- **Private ước: lạc quan +0.883 · trung tâm +0.857 [+0.824, +0.891] · bi quan +0.829.**
