# Xưởng tiệm giả — công cụ phát triển (ngoài `solution/`)

Sinh tiệm + câu hỏi tiếng Việt + đáp án kiểm chứng được, theo `work/PROMPT_XUONG_v3.md`. Mọi kết luận dựa trên báo cáo chạy thật
trong `reports/` và `work/xuong/`; không suy ra từ việc mã đã tồn tại. v38 và `solution/` giữ nguyên.

Chạy từ thư mục gốc dự án (`PYTHONIOENCODING=utf-8`):

```powershell
python -m pytest tests/xuong -q -p no:cacheprovider --junitxml=work/xuong/p1_tests.xml   # bằng chứng kiểm thuộc tính
python -m tools.xuong.align_train --out work/xuong/p1_alignment_v2                         # ánh xạ train → IR, chạy compiler trên sổ train thật
python -m tools.xuong.align_train --out work/xuong/p1_alignment_v2 --regate                # tính lại cổng với JUnit mới
python -m tools.xuong.train_import work/xuong/p1_alignment_v2                              # oracle trên sổ train chuyển độc lập (biz_101)
python -m tools.xuong.pilot --occupations 5 --kinds 4 --per-projection 50 --out work/xuong/pilot   # P2
python -m tools.xuong.corpus --shops-per-occupation 2 --per-projection 40 --out work/xuong/corpus --shard 0/6   # P3, 6 tiến trình song song
python -m tools.xuong.corpus --shops-per-occupation 2 --per-projection 40 --out work/xuong/corpus --merge        # rồi gộp: khử trùng, chia tập, báo
python -m tools.xuong.student_pass train work/xuong/p1_alignment_v4 --out work/xuong/student_train.json      # P4: chương trình kiểu học sinh đúng nhãn train?
python -m tools.xuong.student_pass corpus work/xuong/corpus                                                   # P4: chạy lại trên kho -> samples_student.jsonl
python -m tools.xuong.sft_export work/xuong/corpus --split train_syn --out work/xuong/sft_syn.jsonl           # P4 dữ liệu (prompt đúng lúc chạy)
python tools/xuong/stage_colab.py ../_stage_x                                                                  # gói gọn để upload Colab
```

| Mô-đun | Vai trò |
|---|---|
| `ir.py`, `periods.py`, `forbidden.py` | IR dataclass/JSON, `ir_hash` (nghĩa) và `skeleton_hash` (bỏ giá trị), thời gian §2, ranh giới thực thi. `forbidden.check(ir)` là nguồn duy nhất quyết định dạng nào được sinh/tính. |
| `ledger.py`, `invariants.py` | Sổ sự kiện sạch (bán, dòng, huỷ, trả một phần/toàn bộ, thu tiền, trả nợ, nhập, điều chỉnh, chi phí) + kiểm cấu trúc. |
| `oracle.py` | Đáp án theo rulebook, Decimal, không import `datamate`. Mỗi hàm ghi mục rulebook. |
| `compiler.py` | IR → chương trình phong cách học sinh (chú thích nghĩa + code trên L/O/P/N/E và `H.*`); fallback bảng đơn khi sổ chỉ có tổng đơn. |
| `mapper.py` | Chương trình thầy (27B, đúng nhãn) → IR bằng duyệt AST ký hiệu, ngữ pháp đóng; không eval, không nhìn nhãn khi ánh xạ; mọi câu lệnh phải được tiêu thụ. |
| `align_train.py` | Chạy compiler trên sổ train thật, so nhãn; cổng ≥ 99 % cho từng họ ≥ 20 câu; họ < 20 câu chỉ nhận qua `FAMILY_TESTS` (JUnit mới hơn mọi nguồn). |
| `train_import.py` | Bộ chuyển CSV độc lập (thư viện chuẩn) cho shop một file CSV có mô tả cột rõ → oracle đối chiếu nhãn. |
| `validator.py` | `prepare_business` thật → executor tiến trình con → `score.is_correct`; audit đa tập hàng bán, cột, trạng thái đơn trước khi gắn KHỚP. |
| `sampler.py`, `splits.py`, `pilot.py` | P2/P3: lấy mẫu IR từ từ vựng của sổ, kế hoạch chia tập trước khi sinh, khử trùng/trần skeleton/báo đa dạng, driver pilot. |
| `shops.py`, `projections.py` | P2: sinh tiệm theo nghề và chiếu ra sổ lộn xộn (≥ 8 kiểu) + README. |
| `lexicon_vi.py`, `surface_vi.py`, `render_vi.py` | P2: IR → câu tiếng Việt, 9 họ bề mặt, mỗi cách nói ghi nguồn. |
| `batch_exec.py` | Chạy nhiều chương trình của một sổ trong MỘT tiến trình con, tái dùng nguyên văn `executor._CHILD` (đầu nạp một lần, đuôi mỗi job); lỗi/timeout → rơi về `executor.run` từng job. |
| `corpus.py` | P3: kế hoạch chia tập → sinh mọi nghề × kiểu sổ (có `--shard i/N` + `--merge`) → chỉ giữ KHỚP → khử trùng/trần → thư mục split kiểu DataMate cho từng tập (predict/ab chạy được). |
| `student.py`, `student_pass.py` | P4: IR → chương trình NGẮN kiểu thầy (≈ 7 dòng: chú thích nghĩa, `p = ...`, mask, giá trị, làm tròn; câu không trả lời được có `if <thiếu dữ liệu>: ANSWER = unanswerable`). Chỉ giữ chương trình chạy qua executor thật và khớp đáp án (`KHỚP`); bị kiểm tra runtime chặn → `BỊ_CHẶN`, bỏ. |
| `p5_gates.py` | P5: so s14x với s14o trên ho / hard / tv / sealed bằng `ab.py`, áp cổng riêng từng tập (Δ, ngành, control, độ chính xác "không trả lời được", thời gian ≤ 1,3×) + bảng theo ngành / họ / kiểu sổ / bề mặt. |
| `mismatches.py` | Gom mẫu không KHỚP theo trạng thái × họ × kiểu sổ để soi. |
| `sft_export.py` | P4: mẫu KHỚP → ví dụ chat với ĐÚNG prompt học sinh thấy (`agent.messages` + `vilex2`). |
| `sft_continue.py`, `colab_s14x.sh`, `stage_colab.py` | P4: học tiếp từ adapter s14o (kiểm loss bước 0, optimizer mới, trộn cũ/mới, dừng khi dev cũ trôi, manifest); kịch bản Colab preflight/smoke/full/baseline + eval; gói thư mục gọn. |

## Trạng thái P1 (03/11/2026) — `reports/2026-11-03_alignment_v2.json`

- 1818 câu train của 20 shop ngoài holdout; **1355 ánh xạ được (74,5 %)**, 463 chưa hỗ trợ (bảng nợ theo khách, hàng ế, bảng thô `T`,
  giá bán, hỏi nhiều ý "mỗi bên", kê đơn…). Chưa hỗ trợ vẫn nằm trong mẫu số coverage.
- Compiler đúng nhãn **1355/1355** trên mọi họ (22 họ). Họ ≥ 20 câu: revenue 509, order_count 116, pct_change 101, qty_base 100,
  avg_order_value 95, cancel_rate 74, argmax/day 69, cancelled_count 64, share_percent 51, topk product 32, topk customer 31,
  debt_repaid 26, argmax product 20. Họ < 20 câu nhận qua kiểm thuộc tính (`tests/xuong`, 126 test xanh, JUnit mới hơn mã).
- Oracle trên train: chỉ biz_101 chuyển được độc lập (một CSV phẳng) → 29/29 đúng nhãn trên 4 họ. Các shop khác không chuyển được
  (nhiều file / cột không mô tả rõ) → oracle được kiểm bằng thuộc tính.

Giới hạn còn lại: chưa có IR nhiều ý (list_respectively), bảng, giá bán, hàng ế, nợ theo khách/tuổi nợ, cohort nghề, mean theo lần
xuất hiện thứ trong tuần, tồn kho (`stock_at` bị chặn). `KHỚP` chỉ có nghĩa đã qua các kiểm tra đang cài.
Nguồn và giới hạn sử dụng: [SOURCES.md](SOURCES.md).
