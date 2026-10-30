# Luật rulebook đã cứng hoá trong lớp Python

Liệt kê mọi luật của `rulebook.md` mà code tự quyết, không chờ LLM. Nguồn so: `train/train/rulebook.md` và
`public_test/public_test/rulebook.md`. Code: `solution/datamate/`.

Toàn văn rulebook của split vẫn được gửi cho LLM (`prompt.system_prompt(rulebook)`), nên luật nào cũng tới được
model. "Cứng hoá" ở đây nghĩa là code xử lý luật đó một cách tất định. Có ba mức, ghi ở đầu cột "Nơi cứng hoá":

- **[tính]**: code tự tính hoặc tự quyết: bảng chuẩn L/O/X/N/P/D/G/PR/R (`semantic.py`), hàm `H.*`
  (`helpers.py`), cổng chặn/chuẩn hoá đáp án (`agent.py`), bộ chặn không trả lời được (`unrecorded.py`), loader.
- **[gợi ý]**: regex trên câu hỏi chèn một công thức hoặc lời gọi `H.*` vào prompt (`hints.py`, `entities.py`).
  LLM vẫn là bên viết code.
- **[prompt]**: viết lại luật trong `prompt.SYSTEM` (text cố định, không phụ thuộc câu hỏi).

Cột cuối so câu chữ rulebook của hai split: **cả hai** = giống hệt; **cả hai, public thêm** = public có thêm
một câu (trích ngắn); **chỉ public** / **chỉ train** = dòng luật chỉ có ở một split.

Khác biệt giữa hai rulebook (theo `diff`): §1 (+1 câu, +1 dòng), §2 (+1 cụm, +1 dòng), §3 (+7 dòng), §5 (public
+1 dòng, **bỏ 3 dòng của train**), §6 (+1 dòng Cà phê, VLXD +2 câu, +3 ngành: Mẹ và bé, Sửa xe, Cửa hàng điện
thoại), §8 (+1 dòng). Mở đầu, §4, §7, §9, §10 giống hệt nhau.

## §1. Đơn hàng và doanh thu

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Đơn tính doanh thu = không huỷ, không trả; trả một phần là trả cả đơn; đơn đang giao vẫn tính | §1 Đơn tính vào doanh thu | [tính] `semantic.build`: `f["counts"] = ~status.isin(["cancelled","returned"])`; trạng thái xấu nhất của đơn áp cho mọi dòng (`rank = {"cancelled":3,"returned":2,"shipping":1,"done":0}`); `semantic.status_of` → `'shipping'` (regex `dang\|cho giao\|chua giao\|ship\|van chuyen\|xu ly\|gui`) vẫn `counts`; `helpers.is_sale` | cả hai |
| Đơn trả lấy theo trạng thái ghi trên đơn, kể cả phiếu trả ghi sau hôm nay / sau kỳ | Mở đầu + §1 Đơn thuộc kỳ nào | [tính] `semantic._returned_orders`: `returned_qty > 0` trong bảng lô, bảng tên khớp `tra_?hang$` (cột `mahoadon`/`madon`); **không lọc theo ngày phiếu trả** | cả hai, public thêm: «Đơn trả hàng sau kỳ, kể cả trả sau hôm nay, vẫn bị loại khỏi doanh thu kỳ đặt» (train có ý này ở đoạn mở đầu) |
| Đơn thuộc kỳ theo ngày đặt, không theo ngày giao / ngày thu tiền | §1 Đơn thuộc kỳ nào | [tính] `semantic._timestamp`: `L.ts`/`O.ts` = cột `datetime`/`date` của sổ bán (+ cột `time` khi giờ = 00:00); giao hàng và thanh toán có `ts` riêng ở D, P | cả hai |
| Đơn trả không phải đơn huỷ | §1 Đơn bị huỷ | [tính] `helpers.order_status`: xét `_CANCELLED` trước `_RETURNED`, hai giá trị riêng; `status_of` | cả hai |
| Doanh thu một đơn = tổng thành tiền dòng (đã trừ giảm dòng); không trừ giảm cả đơn, không VAT, không phí giao | §1 Doanh thu một đơn | [tính] `semantic._orders`: `revenue=("amount","sum")`; `build`: `amount = qty*unit_price - line_discount` khi thiếu; `roles._BY_DESC`: `thanh tien sau giam` → `amount`, `giam gia cua ca don` → `order_discount`, `phi giao` → `shipping` (cột riêng); `semantic._orders_only`: `revenue = goods_total` | cả hai |
| Số đơn chỉ đếm đơn tính doanh thu; TB một đơn = doanh thu / số đơn tính, không chia số dòng | §1 Số đơn | [prompt] bước 2; [gợi ý] `hints._TOPICS` "Average per order" (regex `trung bi(nh\|n\|h)\|binh quan\|tb\|bq … moi\|1\|mot (don\|dh\|o do\|hoa don\|bill)`), mục `dh\|o do\|(may\|bao nhieu…) (don\|dh)` | cả hai |
| Tỉ lệ huỷ = đơn huỷ / mọi đơn đặt trong kỳ (mọi trạng thái), 2 chữ số | §1 Tỉ lệ đơn huỷ | [prompt] bước 2 "Cancellation rate: H.pct(cancelled orders, ALL orders…)"; [gợi ý] `hints._TOPICS` `\bhuy\b` ("never combine a cancelled filter with O.counts"); [tính] `helpers.pct` làm tròn 2 | cả hai |
| % thay đổi so với kỳ trước; giảm ra số âm; 2 chữ số | §1 Phần trăm thay đổi | [tính] `helpers.pct_change` = `round((new-old)/old*100, 2)`; `helpers.before` / `prev_period` (kỳ liền trước cùng độ dài) | cả hai |
| Doanh thu theo hình thức thanh toán ghi trên đơn | §1 Doanh thu theo hình thức thanh toán | [gợi ý] `hints._TOPICS` "Payment method" (regex `(tra\|thanh toan\|tt) (bang\|qua)\|chuyen khoan\|tien mat\|…`): lọc `O.payment_method`, chỉ đơn tính. Phần "COD là hình thức riêng, ghi nợ không tính vào tiền mặt" chưa có code | cả hai |

## §2. Thời gian

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Hôm nay = `as_of_date`; bản ghi sau hôm nay coi như chưa xảy ra | Mở đầu (Hôm nay) | [prompt] bước 4 "records after today (AS_OF) have not happened"; [tính] `helpers.debt_at` chỉ lấy đơn `ts < end`, `helpers.installments_at` chỉ lấy hợp đồng `G.ts < end` | cả hai |
| Ngày X, hôm nay, hôm qua = chỉ trong ngày đó | §2 Ngày X, hôm nay, hôm qua | [tính] `helpers.day`, `today`, `yesterday`; [gợi ý] `hints.time_hints`: `hom nay\|hnay\|bua nay\|ngay hom nay`, `hom qua\|hqua\|bua qua\|ngay hom qua`, `dd/mm/yyyy` → `H.day` | cả hai |
| Đến hết ngày X = tình trạng cuối ngày, tính từ đầu dữ liệu | §2 Đến hết ngày X | [tính] `helpers.up_to` (từ 1900-01-01), `helpers._balance_day`; [gợi ý] `time_hints`: ngày đứng sau `(den\|toi) het( ngay)?` hoặc `tinh den( het)?( ngay)?` → `H.up_to` | cả hai, public thêm «chưa giao…» vào ví dụ (không có code riêng cho "chưa giao") |
| Từ X đến Y gồm cả hai đầu | §2 Từ X đến Y | [tính] `helpers.days`; [gợi ý] `time_hints`: `tu (ngay)? d/m/y (den\|toi\|-) (het)? d/m/y`; "từ 02/2025 tới 04/2025" → liệt kê mọi tháng của khoảng | cả hai |
| N ngày gần nhất = N ngày liền nhau, kể cả hôm nay | §2 N ngày gần nhất | [tính] `helpers.last_n_days`; [gợi ý] `(\d+) ngay (gan day\|gan nhat\|qua\|vua qua\|cuoi)` | cả hai |
| Quá / hơn / trên / dưới N không gồm N | §2 Quá N, hơn N… | [prompt] chỉ cho tuổi nợ: "đơn quá N ngày = age > N" (mô tả `H.debt_at`) | cả hai |
| Tuần bắt đầu thứ Hai; tuần này = T2 đến hết hôm nay; tuần trước = cả T2–CN liền trước | §2 Tuần | [tính] `helpers.this_week`, `last_week`; [gợi ý] `tuan nay`, `tuan (truoc\|roi)`; chat `trc` → `truoc` (`hints._CHAT`) | cả hai |
| Tháng M/Y = cả tháng | §2 Tháng M/Y | [tính] `helpers.month`; [gợi ý] `(thang\|th\|t) M (/\|-\|.\|nam) Y`, `thang M YYYY`, `M/YYYY`, `M-YYYY`; năm 2 chữ số → 20YY (`hints._year`) | cả hai |
| Tháng này = ngày 1 đến hết hôm nay | §2 Tháng này | [tính] `helpers.this_month`; [gợi ý] `thang nay\|thang hien tai`, `(tu)? dau thang\|mung 1 … (den\|toi) (het)? hom nay` | cả hai |
| So với tháng trước: cùng số ngày của tháng trước, tháng thiếu ngày thì đến cuối tháng | §2 Tháng này | [tính] `helpers.prev_month_same_days` (`min(a.day, last.day)`); [gợi ý] khi câu có `cung ky thang (truoc\|roi)`, `cung (so)? ngay (dau)? (cua)? thang truoc`, hoặc câu có cả "tháng này" và "tháng trước" (hints.time_hints đổi `H.last_month` thành `H.prev_month_same_days`, sửa 30/10) | cả hai |
| Từ đầu năm = 01/01 đến hết hôm nay | §2 Từ đầu năm | [tính] `helpers.year_to_date`; [gợi ý] `tu dau nam\|dau nam (toi\|den) nay\|tu 1/1 nam nay` | cả hai |
| Tháng M không ghi năm: năm nay nếu không sau hôm nay, nếu sau thì năm trước | §2 Tháng M, quý Q không ghi năm | [tính] `helpers.month_no_year` (so ngày 1 của tháng với `as_of`); [gợi ý] `thang\s*M` không theo sau `/ - . số` | cả hai |
| Quý theo dương lịch, 3 tháng từ tháng 1; quý không ghi năm như tháng | §2 Tháng M, quý Q không ghi năm | [tính] `helpers.quarter`; [gợi ý] `quy Q (/\|-\|nam) Y`, chat `q1` → `quy 1`; quý không năm chỉ có câu gợi ý, không có helper | cả hai |
| Tết năm Y = 23 tháng Chạp (năm âm Y−1) đến hết mùng 10 Giêng, tra `calendar.csv`; "trước Tết" = cùng số ngày ngay trước | §2 Tết | [tính] `helpers.tet` (bỏ tháng nhuận `lunar_leap`), `helpers.before`; [gợi ý] `dip tet\|mua tet\|tet` | cả hai |
| Ca sáng 06:00–13:59, ca chiều 14:00–21:59, theo giờ tạo đơn | §2 Ca sáng, ca chiều | [tính] `helpers.shift_mask` (`hour.between(6,13)` / `(14,21)`); [gợi ý] `\bca (sang\|chieu)\b`. "Mốc là ca sáng" chưa có code | cả hai |
| Trung bình mỗi ngày thứ X = chia số ngày thứ X trong kỳ, kể cả ngày không có đơn | §2 Trung bình mỗi ngày thứ X | [gợi ý] `hints._TOPICS` `(moi\|cac\|1\|mot) (ngay)? thu (hai…bay\|[2-7])\|chu nhat` | chỉ public |

## §3. Xếp hạng

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Bán chạy theo số lượng quy về đơn vị cơ bản, bỏ đơn huỷ/trả, mọi mặt hàng xếp chung | §3 Bán chạy | [tính] `L.qty_base` (`semantic._factors`), `L.counts`; [prompt] ví dụ "best seller" (`groupby product_key … qty_base`, hoà theo `product_key` tăng dần) | cả hai |
| Bán được bao nhiêu <đơn vị> = cộng qty_base của hàng có đơn vị cơ bản là đơn vị đó | §3 Bán được bao nhiêu <đơn vị> | [gợi ý] `hints._TOPICS` "Counting in a unit word" (regex `(may\|bao nhieu\|bn\|…) (ly\|lon\|chai\|hop\|goi\|bich\|…)`) | cả hai |
| Hàng lời nhất theo tổng lãi gộp | §3 Hàng lời nhất | [gợi ý] `hints._TOPICS` "Profit" (`\bloi nhat\|(lai\|loi) (cao\|nhieu) nhat\|…`) | cả hai |
| Xác định khách: có mã thì mỗi mã một khách; không có mã thì theo tên, hai tên chỉ khác cách viết là một khách | §3 Xác định khách | [tính] `semantic.customer_key`: `customer_id` (đã strip), không có thì `name_key(...).replace(" ","")` (bỏ hoa/thường, dấu câu, khoảng trắng **và dấu thanh**); `semantic._canonical_names` (tên hiển thị = cách viết dùng nhiều nhất); [prompt] bước 3. Rủi ro: bỏ dấu thanh có thể gộp hai tên "khác chữ" ("Lan" / "Lân") | cả hai |
| Khách lẻ / vãng lai không phải khách: không đếm, không xếp hạng | §3 Xác định khách | [tính] `semantic._WALK_IN` = `^(khach\s*)?(le\|vang\s*lai)$\|^kl$\|^none$\|^nan$\|^$` → `customer_key = None`; `agent.suspicious` "walk-in customer" (`agent._WALK_IN`) gạt đáp án là "Khách lẻ" | cả hai |
| Giá trị trung bình một đơn làm tròn về đồng (nửa đồng làm tròn lên) | §3 Giá trị trung bình một đơn | [gợi ý] chỉ công thức ("Average per order"); [prompt] "money: integer VND". Phần "nửa đồng làm tròn lên" chưa có code: `agent._clean_num` để số lẻ ở 2 chữ số với type number | cả hai |
| Khách trung thành nhất = nhiều ngày có mua nhất | §3 Khách trung thành nhất | [gợi ý] `hints._TOPICS` `trung thanh nhat` (số ngày khác nhau có đơn tính) | chỉ public |
| Khách sộp nhất = TB một đơn cao nhất, chỉ khách có từ 3 đơn | §3 Khách sộp nhất | [gợi ý] `khach sop\|sop nhat` | chỉ public |
| Khách hay đổi ý nhất = nhiều đơn huỷ nhất | §3 Khách hay đổi ý nhất | [gợi ý] `doi y nhat` | chỉ public |
| Mặt hàng được ưa chuộng nhất = có mặt trong nhiều đơn nhất | §3 Mặt hàng được ưa chuộng nhất | [gợi ý] `ua chuong nhat` (số đơn tính khác nhau) | chỉ public |
| Nhân viên, thợ chăm chỉ nhất = nhiều ngày làm việc nhất, kể cả phiếu bảo hành | §3 Nhân viên, thợ chăm chỉ nhất | [gợi ý] `cham chi nhat` | chỉ public |
| Ngày đắt khách nhất = ngày nhiều đơn nhất | §3 Ngày đắt khách nhất | [gợi ý] `dat khach nhat` (đơn tính) | chỉ public |
| Giờ cao điểm = khung một giờ tròn nhiều đơn nhất; trả giờ bắt đầu, type number | §3 Giờ cao điểm | [gợi ý] `cao diem\|khung gio\|gio nao` | chỉ public |

## §4. Công nợ

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Đơn tính vào nợ: không huỷ; đơn trả hàng vẫn tính nếu còn nợ | §4 Đơn được tính vào nợ | [tính] `helpers._debt_orders` (`status != "cancelled"`) | cả hai |
| Đơn COD, đơn bán qua sàn TMĐT không phải khách nợ | §4 Đơn COD, đơn bán qua sàn | [tính] `helpers._NOT_DEBT` = `\bcod\b\|giao hang thu tien\|thu ho\|san\|shopee\|lazada\|tiktok\|tmdt\|marketplace` trên `payment_method` / `channel` (lưu ý: `san` không có `\b`) | cả hai |
| Nợ một đơn tại ngày X = tổng đơn (sau giảm cả đơn, gồm phí giao) trừ các khoản trả đến hết X; còn nợ = cộng các đơn nợ > 0 | §4 Nợ một đơn tại ngày X | [tính] `helpers.debt_at` (`owed = order_total - paid`, giữ `owed > 0.5`, chỉ đơn đặt đến hết X); `order_total` lấy từ mô tả cột `tong tien don\|phai tra cho ca don\|can tra cho ca don` (`roles._BY_DESC`) | cả hai |
| Tuổi nợ tính từ ngày đặt; đặt hôm nay = 0 ngày, hôm qua = 1 | §4 Tuổi nợ | [tính] `helpers.debt_at`: `age = (end - DAY - ts.normalize()).days` | cả hai |
| Nợ theo khách xác định như §3; đơn khách lẻ vẫn vào tổng nợ, không có dòng riêng | §4 Nợ theo khách | [tính] `debt_at` giữ dòng `customer_key = None`; [prompt] "debtors = customer_key (drop None)"; [gợi ý] mục debt "never pre-filter O and P" | cả hai |
| Nợ thêm = phần chưa trả trong ngày mua của đơn đặt trong kỳ; trả nợ = khoản trả sau ngày mua có ngày trả trong kỳ, mọi đơn ghi nợ (kể cả kỳ trước, đơn trả); trả cùng ngày mua là trả lúc mua | §4 Nợ thêm, trả nợ, thu nợ | [tính] `helpers.debt_flows` (`same_day`, `new_debt`, `repaid`); [gợi ý] `hints._TOPICS` debt (`cong no\|con no\|ghi no\|tra no\|thu no\|mua chiu\|…`) | cả hai |
| Khoản khách trả (đầu vào của mọi phép tính nợ) | §4 (dữ liệu đầu vào) | [tính] `semantic._payments` (bảng tên `thanh ?toan\|phieu ?thu\|so ?quy\|payment`, cột mã đơn khớp > 50%); `semantic._payments_from_notes` (ghi chú `_NOTE_DEBT` / `_NOTE_SETTLED`, ví dụ "ghi nợ 280k, đã trả đủ"); `semantic._credit_books` | cả hai (cách đọc theo README, xem "Không thấy trong rulebook") |

## §5. Kho, nhập hàng, giá vốn

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Tiền nhập trong kỳ = tổng phiếu có ngày phiếu trong kỳ, bỏ phiếu huỷ; phiếu "nhập đầu kỳ" tính như mọi phiếu | §5 Tiền nhập hàng trong kỳ | [tính] `helpers.purchase_spend` (`purchase_total` tính một lần mỗi `purchase_id`, không có thì cộng `amount` dòng); `semantic._purchases` (`cancelled` từ status hoặc ghi chú; không có ngoại lệ cho nhập đầu kỳ); [gợi ý] mục Purchases | cả hai |
| Nhà cung cấp chính = nhiều phiếu nhập nhất (bỏ phiếu huỷ), khác NCC nhập nhiều tiền nhất | §5 Nhà cung cấp chính | [gợi ý] `(nha cung cap\|ncc) (chinh\|uy tin\|dang tin cay\|tin cay)` | chỉ public |
| Giá nhập bình quân trong tháng = bình quân theo số lượng nhập, theo đơn vị nhập, bỏ phiếu huỷ | §5 Giá nhập bình quân (train) | [tính] `helpers.avg_purchase_price` (`int(round(amount.sum()/qty))`); [prompt] mô tả N; [gợi ý] mục Purchases | **chỉ train** (public bỏ dòng này) |
| Giá trị hàng tồn = tồn hết hôm nay × giá vốn một đơn vị cơ bản trong danh mục; chỉ hàng còn tồn | §5 Giá trị hàng tồn kho | [gợi ý] `(ton\|du\|con lai).{0,30}gia von\|gia von.{0,30}(ton\|du)`; [tính] `semantic._join_catalogs` đưa `cat_cost` vào L | cả hai |
| Giá bán X ngày D = đơn giá dòng cho một đơn vị cơ bản, trước chiết khấu dòng, gồm cả đơn huỷ/trả | §5 Giá bán X ngày D (train) | [gợi ý] "Price on day D" (`\bgia\b(?! von).{0,40}\bngay\b\|…`), bị bỏ khi đã khớp mục tăng giá (`hints.topic_hints`) | **chỉ train** (public bỏ dòng này) |
| Hiệu ứng tăng giá: ngày D = lần đầu lên giá mới (theo bảng giá); so N ngày kể từ D với N ngày ngay trước, bỏ đơn huỷ/trả | §5 Hiệu ứng tăng giá | [tính] `semantic._prices` (bảng PR), `helpers.next_n_days`, `before`, `pct_change`; [gợi ý] `\bdoi gia\|\btang gia\|\blen gia`, time hint `(\d+) ngay (ke tu\|tu)` | cả hai |
| Lãi gộp = doanh thu − Σ số lượng × giá vốn ghi trên dòng bán (đơn vị bán); không tự tính lại từ phiếu nhập | §5 Lãi gộp | [gợi ý] "Profit" (qty theo đơn vị dòng, không dùng qty_base); [tính] `unrecorded._KINDS` "the cost of goods sold": câu lãi gộp mà shop không có cột `giavon\|^cost\|costprice` → unanswerable | cả hai |
| Lãi ròng tháng = lãi gộp − mọi khoản trong sổ chi phí tháng đó | §5 Lãi ròng một tháng | [gợi ý] "Profit" (`\blai rong\|loi nhuan\|…`) | cả hai |

## §6. Theo ngành

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Size M/L = món có tên kết thúc bằng `(M)` / `(L)` | §6 Cà phê, Size M, size L | [prompt] bước 5 ("size M" = names ending "(M)", `regex=False`); [gợi ý] mục size (khi không có `size_label`) | cả hai |
| Topping ghi chung ô với món là mặt hàng riêng; tiền, số lượng topping không tính vào món | §6 Cà phê, Topping ghi chung ô | [tính] `semantic._split_toppings`, `_TOPPING` = `\s\+\s*(?:(\d+)\s+)?([^+()]+?)\s*\(([\d.,]{4,})\s*(?:đ\|d\|vnđ\|vnd)?\)`; topping thành dòng "Topping X" (khớp dòng topping có sẵn), tiền topping trừ khỏi dòng món | chỉ public |
| Thuốc kê đơn = ghi kê đơn trong danh mục; còn lại không kê đơn | §6 Nhà thuốc, Thuốc kê đơn | [tính] `semantic._join_drugs` (`prescription` ∈ {1, true, co, có, x, yes}; không có trong danh mục → False); [gợi ý] `ke don`. "Tỉ lệ kê đơn theo doanh thu" chưa có code | cả hai |
| Doanh thu theo hoạt chất: hoạt chất ghi đúng như vậy; thuốc phối hợp là loại riêng | §6 Nhà thuốc, Doanh thu theo hoạt chất | [tính] `semantic._join_drugs` giữ `active_ingredient` nguyên văn; [gợi ý] `hoat chat` (so bằng); [prompt] mô tả L | cả hai |
| Hết hạn trong N ngày tới (từ D đến hết D+N), tiền vốn theo giá nhập của chính lô; lô gần hết hạn = lô còn tồn chưa quá hạn, hạn sớm nhất | §6 Nhà thuốc (2 dòng) | [gợi ý] "Lots / expiry" (`het han\|can date\|han dung(?! hom\| ngay hom)\|\bhsd\b`); time hint `(\d+) ngay (toi\|sap toi\|nua)` | cả hai |
| Số đợt giao trong tháng X = số đợt có ngày giao trong tháng; mỗi đợt của mỗi đơn là một đợt, kể cả đơn sau đó trả | §6 VLXD, Giao nhiều đợt | [tính] `semantic._deliveries` (D; không có số đợt thì mỗi đơn-ngày là một đợt); [gợi ý] `giao hang\|dot giao\|luot giao\|chuyen giao\|lan giao` (đếm `(order_id, round)` khác nhau); [prompt] "runs of orders later returned count too" | cả hai, public thêm: «tính đến hết hôm nay… Đợt đã chở vẫn tính dù đơn sau đó trả hàng» |
| Voucher, dùng điểm, phí ship: trả số dương, theo ngày hoá đơn, chỉ hoá đơn không huỷ/trả | §6 Mẹ và bé | [tính] `semantic.build`: dòng `qty.isna() & product_name.notna()` tách sang X; [gợi ý] `voucher\|dung diem\|diem thanh vien\|tru diem\|phi ship\|phi giao\|tien ship` | chỉ public |
| Số sữa / size bỉm theo cột Số / Size của danh mục (trống thì không xếp), % chia tổng bịch bỉm tã | §6 Mẹ và bé, Số sữa, size bỉm | [tính] `semantic._join_catalogs` → cột `size_label` (vai trò `size` từ `roles`: `^so cua sua\|^size\b`, `sosize`, `size`); [gợi ý] mục size (`\bsize\b\|sua (bot )?so \d\|\bso \d\b`) | chỉ public |
| Khách thành viên mới trong tháng = có Ngày đăng ký trong tháng, kể cả chưa mua | §6 Mẹ và bé | [gợi ý] `thanh vien moi\|dang ky moi\|khach moi dang ky` | chỉ public |
| Mỗi dòng sổ sửa xe là một lượt xe (một phiếu), kể cả phiếu bảo hành | §6 Sửa xe, Lượt xe, phiếu | [tính] `semantic._repairs` (R, một dòng mỗi phiếu); [prompt] "slip / visit counts include warranty slips" | chỉ public |
| Tiền TB một phiếu chia số phiếu có thu tiền; xe khách quen chỉ đếm phiếu có thu tiền | §6 Sửa xe (2 dòng) | [tính] `R.paid = amount > 0` (công thức do LLM viết) | chỉ public |
| Tên dòng xe chỉ khác hoa/thường hoặc ghi tắt là cùng một dòng | §6 Sửa xe, Dòng xe | [tính] `semantic._model_groups` (khoá bỏ dấu, bỏ khoảng trắng, `α` → alpha; dạng tắt = tiền tố / hậu tố / chữ cái đầu) | chỉ public |
| Số chiếc xe = số biển số khác nhau; xe xác định theo biển số | §6 Sửa xe, Dòng xe / Khách quen | [tính] `semantic._repairs` regex biển số `([0-9]{2}[A-Za-z]{1,2}[0-9]?[-. ]?[0-9.]{4,7})$` → `plate` viết hoa, bỏ ký tự lạ; [prompt] "xe counted by distinct plate" | chỉ public |
| Phiếu bảo hành; tỉ lệ bảo hành = phiếu bảo hành / phiếu có thu tiền, gồm xe sửa từ kỳ trước | §6 Sửa xe, Bảo hành | [tính] `R.warranty` = ghi chú chứa `bao hanh` (không có cột ghi chú thì `amount == 0`); [gợi ý] `bao hanh` | chỉ public |
| Dòng máy = phần tên trước `…GB`, không có thì cả tên; hãng = chữ đầu, iPhone là Apple | §6 Điện thoại, Dòng máy, hãng | [tính] `semantic._phone_lines`, `_CAPACITY` = `\s+\d+\s*(?:GB\|TB)\b.*$` → `model_line`, `maker`; [gợi ý] hai mục "Phones" | chỉ public |
| Máy khách mang tới đổi không phải máy bán | §6 Điện thoại, Dòng máy, hãng | [tính] `semantic._expand_abbr` (sheet ghi tắt → `product_type` máy mới / máy cũ / phụ kiện); [gợi ý] "Phones customers trade in are not phones sold" | chỉ public |
| Trả góp là ghi nợ: góp mỗi kỳ là trả nợ; kỳ có hạn trước ngày hỏi mà chưa góp đủ là quá hạn, đúng ngày hỏi chưa quá hạn | §6 Điện thoại, Trả góp | [tính] `semantic._credit_books` (sổ góp có `soky/gopthang/dagop/ngaygop`, sổ nợ có `no/datra/ngaytra`, nối với đơn qua STT / ghi chú); `helpers.installments_at` (`overdue = due < end - DAY & unpaid > 0.5`); `debt_at` / `debt_flows` gồm cả đơn góp; [gợi ý] `tra gop\|\bgop\b\|ky gop\|tien gop` | chỉ public |
| Khách phải trả = tiền đơn sau bớt, sau trừ máy cũ, gồm cả phần còn nợ | §6 Điện thoại, Thu máy cũ | [tính] `semantic._credit_books`: `order_total = paid` (cột "Khách trả" của sổ bán). Phần "tiền thu máy cũ không trừ vào doanh thu" chưa có code | chỉ public |
| Tỉ lệ bảo hành điện thoại của quý = lượt bảo hành có ngày nhận trong quý / số máy bán trong quý | §6 Điện thoại, Bảo hành | [gợi ý] `bao hanh` (máy bán = `product_type` máy mới + máy cũ, `counts`) | chỉ public |

## §7. Không trả lời được

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Shop không ghi loại thông tin câu hỏi cần thì không trả lời được | §7 gạch 2 | [tính] `unrecorded.missing` với `_KINDS` (giới tính khách, địa chỉ khách, giá vốn hàng bán, chất lượng sản phẩm, phẩm chất cá nhân, lời khuyên y tế) + `unrecorded.recorded` (cột có ≥ 5% ô); `agent.answer` trả unanswerable trước khi gọi LLM | cả hai |
| Kỳ nằm hoàn toàn ngoài khoảng ngày có dữ liệu thì không trả lời được, không phải 0 | §7 gạch 2 | [tính] `unrecorded.out_of_range` (`data_ranges` của lines/orders/repairs, hoặc purchases khi câu về nhập hàng; chỉ các lời gọi `H.*` từ `time_hints` khớp `_CALL`) | cả hai |
| Kỳ chỉ một phần trong dữ liệu thì tính trên phần có dữ liệu | §7 gạch 3 | [tính] `out_of_range` chỉ chặn khi `e <= first or s >= last` | cả hai |
| Thông tin file không ghi thì không suy ra từ cột khác; không lấy từ hiểu biết bên ngoài | §7 đoạn đầu + gạch 1 | [tính] `unrecorded._KINDS` (lãi gộp không dựng lại từ phiếu nhập; lời khuyên liều dùng / bà bầu); [prompt] bước 8 ("instead of guessing from names") | cả hai |
| Không có dữ liệu khác với bằng 0 | §7 gạch 2 | [prompt] bước 8 ("Never replace a missing value by 0"); [tính] `agent.suspicious` gạt "zero answer", "zero list", "empty list", "empty table" thành abstain (cổng thống kê, không phải unanswerable) | cả hai |
| `reason` không bắt buộc; nếu có phải là chuỗi | §7 đoạn cuối | [tính] `agent.normalise`: chỉ giữ `reason` khi là `str` (cắt 300 ký tự) | cả hai |

## §8. Cách ghi trong file

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Các tên cùng chỉ một thứ là một thứ; file có mã thì theo mã | §8 Tên gọi, nhãn | [tính] `helpers.name_key` (hoa/thường, khoảng trắng, dấu câu, dấu thanh, từ địa phương); `semantic._canonical_names` (`product_key` = `product_code`, không có thì `name_key`); `semantic._CODES` (strip mã); `semantic._aliases` (cột "Tên gọi khác"); `semantic._expand_abbr` (sheet ghi tắt); `helpers.find_names`; `entities.find` | cả hai |
| Ô trống ở các dòng sau của một đơn = ô ở dòng đầu (khách, ghi chú, trạng thái) | §8 Ô để trống | [tính] `semantic._fill_orders` (`order_id.ffill()`, rồi điền cột cấp đơn bằng `first` của đơn); dùng cả cho phiếu nhập (`_purchases`) | cả hai |
| Sổ không có cột trạng thái: trạng thái ở cột Ghi chú; ghi chú không nhắc = hoàn thành | §8 Sổ không có cột trạng thái | [tính] `semantic.build`: `st.fillna(note → status_of(...) nếu cancelled/returned/shipping)`, rồi `fillna("done")`; `_purchases`: ghi chú → `cancelled` | chỉ public |
| Mỗi đơn có đúng một trong bốn trạng thái: hoàn thành, huỷ, trả hàng, đang giao | §8 Trạng thái đơn | [tính] `semantic.status_of` → `done/cancelled/returned/shipping`; `helpers._CANCELLED` = `\bhuy\b\|cancel\|khong giao duoc\|giao (that bai\|khong thanh cong)\|that bai\|tu choi\|failed`, `_RETURNED` = `tra hang\|hang tra\|tra lai\|khach tra\|doi tra\|hoan tra\|hoan hang\|hoan tien\|return\|refund` | cả hai |
| Hai dòng của cùng một đơn giống nhau ở mọi ô = lỗi xuất file, tính một lần; khác đơn thì tính cả hai | §8 Hai dòng của cùng một đơn | [tính] `semantic.build`: `drop_duplicates()` **sau** `_fill_orders`, gồm cả cột không có vai trò (trừ `__raw`, `_sheet`, `_file`) | cả hai |
| Bảng không ghi theo đơn: mỗi dòng là một lần ghi, dòng giống nhau vẫn tính cả hai | §8 Bảng không ghi theo đơn | [tính] `semantic.build`: không có mã đơn thì `order_id = "L%d"` cho từng dòng, không khử trùng; [prompt] "Raw rows are NOT de-duplicated" | cả hai |
| Ngày không ghi năm = năm của sheet chứa dòng | §8 Ngày không ghi năm | [tính] `loader._read_excel` / `_read_csv`: `_YEAR_IN_NAME = (20\d\d)` trên tên sheet (không có thì tên file) → `parse.to_date(default_year=...)` | cả hai |

## §9. Đáp án và chấm điểm

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Mỗi type có một format; sai format là sai | §9 đoạn 2 | [tính] `agent.TYPES`, `agent.normalise` (sai kiểu → None → sửa lần nữa / abstain) | cả hai |
| number: JSON number, không đơn vị; tiền là số nguyên VND | §9 bảng, number | [tính] `agent._clean_num` (bool bị loại; số nguyên → int; còn lại `round(v, 2)`); [prompt] "money: integer VND". Làm tròn tiền về đồng không ép trong code | cả hai |
| percent: số phần trăm, 2 chữ số thập phân | §9 bảng, percent + Làm tròn | [tính] `normalise`: `round(float(v), 2)`; `agent.suspicious` "share outside 0-100" (câu tỉ trọng `_SHARE` không có `_CHANGE`) | cả hai |
| date `"YYYY-MM-DD"`; câu theo tháng `"YYYY-MM"` | §9 bảng, date | [tính] `agent._as_date` (`7/2025`, `tháng 07/2025`, `July 2025`, `15/08/2026`); `normalise` đổi string dạng ngày/tháng thành date; `agent.month_answer` ("Tháng 3" → `YYYY-03`, năm lấy từ tháng nêu trong câu); [gợi ý] `\bthang (nao\|mo)\b` | cả hai |
| boolean `true`/`false` | §9 bảng, boolean | [tính] `normalise` (chỉ nhận `bool`); [gợi ý] mục "Yes / no question" | cả hai |
| list: mảng có thứ tự; câu nhiều số thì ghi list theo thứ tự câu hỏi | §9 đoạn 2 + bảng, list | [tính] `normalise`; `agent.suspicious` "one value for several" (`_SEVERAL` = `lan luot\|moi ben\|tung ben\|moi kenh\|tung kenh\|tung thang`); [gợi ý] cùng regex trong `_TOPICS` | cả hai |
| table: `{"columns", "rows"}`, cột so theo tên, thứ tự dòng không ảnh hưởng | §9 bảng, table + Bảng | [tính] `normalise` (mỗi dòng đúng số cột); `agent.vote_key` (cột xếp theo tên, dòng là tập) | cả hai |
| Chuỗi: không phân biệt hoa thường, khoảng trắng, dấu câu; tên khách kèm số điện thoại cũng được nhận | §9 Chuỗi | [tính] `agent.vote_key` (`score.norm_str` + `_PHONE_TAIL` = `\s+(?:84\|0)(?:\s?\d){8,10}$`); `entities._PHONE` bỏ đuôi SĐT khi khớp tên | cả hai |
| Tên lấy nguyên từ dữ liệu | §9 đoạn 2 + bảng, string | [tính] `semantic._canonical_names` (một cách viết hiển thị cho mỗi hàng / khách); [prompt] bước 5 | cả hai |
| Bằng nhau thì xếp theo mã tăng dần (không có mã thì theo tên); top-k là k đối tượng khác nhau | §9 Bằng nhau + Danh sách | [prompt] bước 5 ("Ranking ties: the smaller product_code (else name) first", "A top-k list has k DIFFERENT names"), các ví dụ `sort_values([measure, key], ascending=[False, True])` | cả hai |
| Đúng +1, sai −1, bỏ trống 0 | §9 đoạn 1 | [tính] `agent.answer` (bỏ phiếu, `min_votes`, abstain khi không đủ phiếu), `agent.suspicious` (chính sách, không phải luật tính đáp án) | cả hai |

## §10. Từ ngữ

| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá (file:function / regex / constant) | Train / Public / cả hai |
|---|---|---|---|
| Đơn vị cơ bản / đơn vị lớn; hệ số đọc ở bảng quy đổi hoặc README; đơn vị không có dòng quy đổi là đơn vị cơ bản, hệ số 1 | §10 Đơn vị cơ bản, đơn vị lớn | [tính] `semantic._factors` (README `^\s*- (.+?): 1 (.+?) = ([\d.,]+) (.+)$`, bảng có `factor` + `big_unit`; mặc định `1.0`); `build` điền `base_unit = unit` khi `qty_base == qty`; `_join_catalogs` (danh mục chỉ có một cột đơn vị → đơn vị cơ bản) | cả hai |
| Từ địa phương của món: lợn→heo, rán→chiên, ngao→nghêu, đậu phụ→đậu hũ, phô mát→phô mai, vừng→mè, lạc→đậu phộng, dứa→thơm, ngô→bắp, hoa quả→trái cây, cá tràu/quả→cá lóc, cốc sạc→củ sạc, găng tay→bao tay, tất chân→bao chân | không có câu trong §10 (gần nhất §8 Tên gọi) | [tính] `helpers._REGIONAL`, `_REGIONAL_PLAIN` trong `helpers.name_key` | không có trong rulebook nào |
| Viết tắt thời gian kiểu chat: `ni`=nay, `trc`=trước, `tới/đến chừ`=tới nay, `Q1`=quý 1, `th/thg`=tháng, `thangs`, `cungf`, tháng viết bằng chữ (tháng một…mười hai), "tháng sáu" ≠ "tháng sau" | không có câu | [tính] `hints._CHAT`, `hints._MONTH_WORDS`, `hints._normalise` (dùng cho cả gợi ý và `unrecorded.out_of_range`) | không có trong rulebook nào |
| Tiền kiểu chat: củ / tr / triệu = triệu, k / nghìn / ngàn = nghìn, "1tr5", "9.500.000đ"; ô tiền trong file "5tr520", "90k", "3 m3" là mét | không có câu (§9 chỉ nói format đáp án) | [gợi ý] `hints.money_amounts` (`_MONEY`, `_SCALE`); [tính] `parse.to_num` (`_TR`, `_K`, `_METRE`, `_THOUSANDS`) | không có trong rulebook nào |
| Viết tắt trong câu hỏi: hnay, hqua, dthu, bnhiu/bn/nhiu, dc/đc, sp, ko/k, đh/dh/o đờ = đơn hàng, củ, mô = nào, mí = mấy, vay/z = vậy | không có câu | [prompt] đoạn "Questions are typed like chat messages"; [gợi ý] `\bdh\b\|\bo do\b\|…` | không có trong rulebook nào |
| "cả tháng / cả tuần" là cả kỳ, không phải ca | không có câu | [gợi ý] `\b(ca) (thang\|tuan\|nam\|quy)\b` | không có trong rulebook nào |
| "trả bằng / thanh toán bằng X" là hình thức thanh toán, không phải trả hàng | không có câu | [gợi ý] mục "Payment method" | không có trong rulebook nào |

## Chưa cứng hoá

Các luật dưới đây chỉ có trong rulebook gửi cho LLM. Không có code tính, gợi ý hay câu prompt riêng nào.

- §1 Bán được bao nhiêu tiền, thu về bao nhiêu tiền = doanh thu, không phải tiền khách trả.
- §1 Doanh thu theo nhóm khách: đơn vãng lai không thuộc nhóm nào (kể cả nhóm `lẻ`); tỉ trọng nhóm chia cho doanh thu cả shop, tính cả đơn vãng lai.
- §1 Hình thức thanh toán: COD là hình thức riêng, không tính vào tiền mặt; đơn ghi nợ không tính vào tiền mặt hay chuyển khoản.
- §1 Chênh lệch, hơn/kém = kỳ hỏi − kỳ so (ra số âm khi ít hơn).
- §1 Khách đã mua trong kỳ = khách có ít nhất một đơn tính trong kỳ (chỉ ngầm qua `customer_key` + `counts`).
- §1 (chỉ public) Báo cáo tiền mặt theo ca: chỉ tiền mặt, theo giờ thu tiền, gồm tiền trả nợ; doanh thu, số đơn không lấy từ báo cáo ca.
- §2 Quá / hơn / trên / dưới N không gồm N; từ N trở lên thì gồm N (chỉ có câu prompt cho tuổi nợ).
- §2 (public thêm) "chưa giao…" là số còn lại tính đến hết ngày.
- §2 So ca chiều với ca sáng: mốc là ca sáng.
- §3 Phí phục vụ không phải mặt hàng (không xếp hạng, không đếm) nhưng vẫn tính vào doanh thu và mẫu số tỉ trọng nhóm hàng.
- §3 Nhóm hàng: đúng tên nhóm câu hỏi nêu, không gộp nhóm gần tên.
- §3 Nhân viên bán giỏi nhất theo doanh thu, không theo số đơn.
- §3 Giá trị TB một đơn: nửa đồng làm tròn lên (code chỉ có `round()` của Python, làm tròn kiểu banker, trong `avg_purchase_price`; `_clean_num` giữ 2 chữ số).
- §4 Hoàn tiền trả hàng không trừ vào trả nợ / thu nợ (P không lọc khoản này).
- §5 Nhà cung cấp nhập nhiều nhất = nhà cung cấp có tiền nhập cao nhất.
- §5 Nhập trừ bán: phần bán là số lượng của đơn tính doanh thu, quy về cùng đơn vị với phần nhập.
- §5 Mặt hàng hết hàng cuối ngày (chỉ hàng mua về để bán; hết giữa ngày nhưng nhập thêm trước cuối ngày thì không tính).
- §5 Mặt hàng ế (đã từng bán trước kỳ, trong kỳ không có đơn tính nào).
- §5 Giá vốn bình quân gia quyền theo lô tại thời điểm bán (không FIFO, không giá nhập cuối).
- §5 (chỉ train) Tồn theo đơn vị lớn = list `[số đơn vị lớn nguyên, số đơn vị cơ bản lẻ]`; hàng nhiều cấp thì phần lẻ vẫn tính bằng đơn vị cơ bản.
- §6 Cà phê: "không phân biệt hoa thường" của `(M)` / `(L)` (prompt chỉ nói "names ending (M)").
- §6 Nhà thuốc: tỉ lệ kê đơn tính theo doanh thu.
- §6 (chỉ public) VLXD: "tính đến hết hôm nay" (D không bị cắt ở `as_of`).
- §6 (chỉ public) Sửa xe, ô Làm gì: `Nhớt` ghi trơn = nhớt máy (không phải nhớt láp); `ruột` ghi trơn = thay ruột mới (không phải vá); sửa điện không gồm thay bóng đèn, ắc quy; phiếu bảo hành không tính là lượt làm việc đó.
- §6 (chỉ public) Sửa xe: thợ làm nhiều nhất theo số lượt xe, kể cả phiếu bảo hành (chỉ có câu chung trong prompt về số phiếu).
- §6 (chỉ public) Sửa xe: xe khách quen = xe có từ 2 phiếu có thu tiền trong kỳ; câu "xe nào" trả lời bằng biển số.
- §6 (chỉ public) Điện thoại: tiền thu máy cũ không trừ vào doanh thu; tổng khách phải trả, tiền thu máy cũ của kỳ chỉ tính đơn không huỷ, không trả.
- §6 (chỉ public) Điện thoại, Trả góp: tiền góp không tính vào doanh thu; tiền trả trước không phải tiền góp.
- §9 Danh sách "liệt kê": có số đo thì giảm dần rồi theo mã; liệt kê theo hạn dùng thì hạn sớm nhất trước rồi theo mã; chỉ lọc thì theo mã tăng dần.
- §9 Làm tròn: tiền ra số lẻ làm tròn về đồng; số trung bình khác làm tròn 2 chữ số (code không ép cho type number).

## Không thấy trong rulebook

Code tự quyết những điều dưới đây nhưng không có câu rulebook nào (train lẫn public) nói như vậy. Nếu rulebook
private nói khác, đây là chỗ dễ sai nhất.

- `semantic.build`: số lượng âm trên một đơn → cả đơn là đơn trả (rulebook chỉ nói "đơn có trả hàng, kể cả chỉ trả một phần").
- `helpers._CANCELLED`: "không giao được", "giao thất bại", "từ chối" = huỷ; `_RETURNED`: "hoàn tiền", "đổi trả" = trả hàng.
- `semantic.status_of`: "chờ giao", "chưa giao", "xử lý", "gửi", "vận chuyển" = đang giao.
- `roles.assign`: "các dòng cùng **STT** là một đơn" trong README → cột STT là mã đơn (quy ước README, không phải rulebook).
- `semantic._payments_from_notes`: nợ ghi trong ghi chú đơn; ghi chú "đã trả đủ" → coi như trả vào ngày cuối dữ liệu (quy ước README).
- `semantic._credit_books`: hạn kỳ góp thứ k = ngày góp của tháng thứ k sau tháng mua; tiền góp trả vào kỳ sớm nhất trước (`installments_at`); "Khách trả" của sổ bán là tổng khách phải trả.
- `semantic._deliveries`: không có số đợt thì mỗi (đơn, ngày giao) là một đợt.
- `semantic._repairs`: không có cột ghi chú thì phiếu `amount == 0` là phiếu bảo hành; tên thợ gọi tắt ("a Tùng", "chị Lan") đổi sang họ tên đầy đủ trong danh sách nhân viên.
- `semantic._phone_lines`: dung lượng `…TB` cũng cắt như `…GB` (rulebook chỉ nói `…GB`); gợi ý "Phones": phụ kiện không bao giờ là máy.
- `semantic.customer_key` / `helpers.name_key`: bỏ cả dấu thanh và khoảng trắng khi so tên khách (rulebook: "khác chữ … là hai khách"), và áp cả bảng từ địa phương lên tên khách.
- `helpers._REGIONAL` / `_REGIONAL_PLAIN`: bảng từ địa phương Bắc–Nam của món ăn và hàng hoá.
- `hints._CHAT`, `_MONTH_WORDS`, "tháng sáu" → tháng 6: chính tả chat của từ chỉ thời gian.
- `hints.money_amounts`, `parse.to_num`: củ / tr / k / nghìn; "3 m3" là mét, không phải triệu.
- `prompt.SYSTEM`: bảng viết tắt chat (hnay, dthu, đh, mô, mí, vay/z…).
- `hints.time_hints`: "tháng trước" / "cùng kỳ năm trước" đứng cạnh một tháng đã nêu thì tính theo tháng đó, không theo hôm nay; "cùng kỳ năm trước" = cùng tháng năm trước; "năm ngoái / năm trước" = cả năm trước (`H.year(AS_OF.year - 1)`); "năm nay" = từ đầu năm đến hôm nay; "năm YYYY" = cả năm; "tháng trước" (đứng một mình) = cả tháng trước.
- `hints._TOPICS` "Counting days": đếm "mấy ngày" thì ngày không bán được tính 0.
- `hints._TOPICS`: "cả tháng / cả tuần" không phải ca; "trả bằng X" là hình thức thanh toán; "nhà cung cấp uy tín / tin cậy" = nhà cung cấp chính.
- `loader._drop_footer_rows`, `_drop_repeated_headers`: dòng "Tổng ngày / Tổng tháng / Cộng / Ghi chú:" và dòng tiêu đề lặp lại bị bỏ, không phải bản ghi.
- `loader`: ngày không ghi năm, sheet không có năm trong tên → lấy năm trong tên file.
- `agent.suspicious`: đáp án 0, list rỗng / toàn 0, bảng rỗng, phần trăm tỉ trọng ngoài 0–100, một giá trị cho câu hỏi nhiều giá trị, một phiếu "unanswerable" lẻ → abstain (thống kê từ train, không phải luật).
- `agent.month_answer`: đáp án "Tháng M" → `YYYY-MM` với năm của tháng nêu trong câu (rulebook chỉ định format, không nói cách suy năm).

## Bổ sung 30/10 (sau khi lập bảng)
| Luật (tóm tắt 1 dòng) | Mục rulebook | Nơi cứng hoá | Train / Public / cả hai |
|---|---|---|---|
| Tồn hết ngày D: báo cáo tồn (= tồn cuối ngày cuối có dữ liệu, README) − nhập sau D + bán sau D; thẻ kho: số dư dòng cuối tới D; không có báo cáo: nhập − bán (theo lô nếu bán theo lô, trừ hàng trả về lô) | §5 Giá trị hàng tồn kho, Mặt hàng hết hàng; README mỗi shop | [tính] `semantic._stock`, `_lot_ledger`, `helpers.stock_at` | cả hai |
| Tồn theo đơn vị lớn = `[số đơn vị lớn nguyên, phần lẻ theo đơn vị cơ bản]` | §5 Tồn theo đơn vị lớn | [tính] `helpers.split_units`, `helpers.unit_factor`, `semantic._conversions` (bảng quy đổi, README, tên hàng "hộp 3 vỉ x 10 viên") | train (public bỏ dòng này, giữ cách tính) |
| Giờ đặt lấy từ cột thời điểm tạo khi cột ngày không có giờ | §8 (ca theo giờ đặt) | [tính] `semantic._time_of_day` | cả hai |
| "Tháng này so với tháng trước" = cùng số ngày, kể cả khi không có chữ "cùng kỳ" | §2 Tháng này | [gợi ý] `hints.time_hints` | cả hai |
| Câu cần năng lực shop không ghi (giờ, mã khách, nhóm khách, kênh, thanh toán, NV, hạn dùng, lô, tồn, nhập, NCC, nợ, trả góp, lý do) ⇒ unanswerable | §7 | [tính] `card.capabilities`, `unrecorded.missing_capability` (cờ `--caps`) | cả hai |
