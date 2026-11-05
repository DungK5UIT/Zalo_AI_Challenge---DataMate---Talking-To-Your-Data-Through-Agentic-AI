# Kế hoạch Xưởng v2 — "lò luyện" cho private (05/11/2026)

User: "đề BTC chạm trần rồi; dựng xưởng riêng, vét hết case lạ / oái oăm để nâng tiếp solution". Chốt: **~400 unit Colab**,
**RFT on-policy** (học sinh tự giải, oracle chấm, chỉ học chương trình ĐÚNG của chính nó; thầy 27B cho câu nó bó tay).
Hạn cứng: Docker 16/11 (chừa ~80 unit). Public KHÔNG dùng để quyết định gì nữa (đã cạn, xem báo cáo 05/11).

## 0. Vì sao lần trước (s14x) hỏng — và v2 tránh thế nào
| Gốc lỗi s14x | v2 |
|---|---|
| Chương trình học do compiler viết ⇒ lệch phong cách (dev cũ ×1,4–2) | Học **chương trình của chính s14o** (lấy mẫu 6, giữ mẫu oracle chấm đúng) ⇒ cùng phân phối, gần như không trôi |
| Xưởng phủ hẹp ⇒ quên kỹ năng ngoài vùng (tồn kho đổi đơn vị, giá nhập BQ…) | Trộn **≥ 70 % dữ liệu cũ** (4181 ví dụ s14o + 1769 chương trình đúng của học sinh trên train thật) |
| lr 3e-5 / 1,5e-5, từ đầu học lối mới | lr ≤ 1e-5, LoRA tiếp từ s14o, ít bước; bộ chặn trôi dev cũ 1,25× giữ nguyên |
| sealed bị soi nhiều lần ⇒ hết kín | **sealed_v2 lập TRƯỚC khi sinh**, chỉ mở 1 lần cuối; sealed v1 hạ xuống dev |

## 1. Hai kênh sửa, một vòng lặp
```
sinh tiệm + sổ oái oăm ──► kiểm loader (không LLM) ──► lỗi đọc dữ liệu ⇒ KÊNH CODE (loader/semantic/hint, luật chung + test)
        │
        └──► học sinh thi 6 mẫu ──► oracle chấm ──► (a) bản đồ lỗi theo họ / kiểu sổ / loại oái oăm
                                                  (b) chương trình đúng của chính nó  ⇒ KÊNH MODEL (RFT)
                                                  (c) câu 0/6 ⇒ thầy 27B (cùng prompt) ⇒ chỉ giữ chương trình đúng
```
Kênh code làm trước (rẻ, không quên); kênh model chỉ học lỗi lập luận còn lại.

## 2. Danh mục "oái oăm" (mỗi loại: biến đổi giữ nguyên thông tin, có test round-trip qua loader thật)
Dữ liệu: Q1 dòng tổng (có dấu / không dấu / không nhãn / cộng theo ngày) · Q2 header lặp giữa bảng · Q3 dòng tiêu đề trên header ·
Q4 ngày lẫn kiểu (dd/mm/yyyy, yyyy-mm-dd, dd-mm-yy) · Q5 tiền dạng chữ (1.250.000đ, 1,25tr, 125k, 1tr250) · Q6 tên cột tiếng Anh /
viết tắt · Q7 dòng ghi chú chen giữa · Q8 dòng trống · Q9 tên hàng lệch hoa/thường/khoảng trắng · Q10 cột index không tên ·
Q11 sheet / file thừa không liên quan · Q12 README mỏng (chỉ 1–2 câu) · Q13 "Ghi nợ" là hình thức thanh toán, không có sổ nợ.
Ngôn ngữ: 9 họ bề mặt sẵn có + bộ tiếng Việt 21 hiện tượng. Bỏ cách nói "T7 / t3" cho tháng (mơ hồ).
Nghĩa: lọc phủ định (trừ / không tính / không kể), nhiều bộ lọc, mốc, so sánh kỳ, top-k, unanswerable bẫy (hỏi cột không ghi).

## 3. Chia tập v2 (lập trước khi sinh, seed cố định)
- **sealed_v2** (kín, mở 1 lần): 3 nghề chưa từng dùng làm học (chọn ngẫu nhiên từ 22 nghề, loại 2 nghề sealed v1) + 2 loại oái oăm kín
  + 15 % skeleton kín. Không ai đọc lỗi trên tập này trước bước cổng cuối.
- dev_v2: 2 nghề + 1 loại oái oăm (soi lỗi thoải mái). sealed v1 cũ → dev.
- train_syn_v2: phần còn lại. Rò = 0 (kiểm như P3).

## 4. Ngân sách ~400 unit (G4 ≈ 10 unit/giờ)
| Bước | GPU | Unit |
|---|---|---|
| Học sinh thi train_syn_v2 ~8k câu × 6 mẫu (+ dev_v2) | ~5 h | 50 |
| Thầy 27B trên câu học sinh 0/6 (~1–1,5k câu) | ~4 h (A100) | 60 |
| RFT train (≈ 6–8k ví dụ, ~150 bước) | ~5 h | 50 |
| Cổng: ho 1182 · hard 426 · tv 1674 · dev_v2 · sealed_v2 | ~4 h | 40 |
| Vòng 2 (nếu vòng 1 đạt mà còn lỗi rõ) | | ~120 |
| Dự phòng hỏng máy | | ~80 |

## 5. Cổng bật model mới (tất cả phải đạt)
holdout 1182 Δ ≥ −0,003 · hard 426 Δ ≥ −0,003, control mất 0 · tv 1674 Δ ≥ −0,003 · **sealed_v2 Δ ≥ +0,02 và > 2σ_shop** ·
precision unanswerable không giảm · thời gian ≤ 1,3× · ngành / kiểu sổ kém nhất ≥ −0,01.

## 6. Lịch (trước Docker 16/11)
05–06/11 CPU: lớp oái oăm + kiểm loader, sửa kênh code, chia tập, sinh kho v2 · 07/11 GPU: thi + gặt · 08/11 thầy + xuất dữ liệu ·
09/11 train + cổng · 10–11/11 vòng 2 hoặc chốt · 12–15/11 Docker (image từ v44 dựng song song ngay khi có máy).

## 7. Luật chống học thuộc
Không đọc câu / đáp án public khi viết luật. Mọi luật code là hiện tượng chung có test. Quyết định chỉ dựa trên tập có nhãn của
mình (train thật, xưởng). sealed_v2 mở đúng một lần; nếu trượt ⇒ giữ s14o, không "chỉnh rồi đo lại" trên cùng tập.
