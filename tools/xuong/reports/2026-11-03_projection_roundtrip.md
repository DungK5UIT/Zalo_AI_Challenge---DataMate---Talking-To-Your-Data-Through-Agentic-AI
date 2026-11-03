# Vòng lặp chiếu sổ P2 — 2026-11-03

5 nghề × 8 kiểu sổ × 4 IR (revenue, order_count, qty_base, customer_count; Period month giữa dữ liệu; tiệm nhỏ 3 tháng, seed 1..5). Trạng thái do `validator.validate` gán; `BỎ` = kiểu sổ không ghi trường IR cần (unanswerable trên sổ đó, không chạy); `BỎ_SỔ` = sổ sự kiện không ghi trường đó.

## Theo kiểu sổ

| Kiểu sổ | KHỚP | LỆCH_LOADER | LỆCH_COMPILER | LỆCH_ORACLE | LỖI_CHẠY | BỎ | BỎ_SỔ | đáp án trùng oracle (trong số đã chạy) |
|---|---|---|---|---|---|---|---|---|
| `excel_monthly_sheets` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |
| `csv_pos_lines` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |
| `csv_orders_only` | 0 | 15 | 0 | 0 | 0 | 5 | 0 | 15/15 |
| `sqlite_multi_table` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |
| `handwritten_copy` | 17 | 0 | 0 | 0 | 0 | 3 | 0 | 17/17 |
| `marketplace_export` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |
| `orders_plus_payments_split` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |
| `lines_plus_catalog_plus_purchases` | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 20/20 |

Tổng: KHỚP 137, LỆCH_LOADER 15, LỆCH_COMPILER 0, LỆCH_ORACLE 0, LỖI_CHẠY 0, BỎ 8, BỎ_SỔ 0 / 160 mẫu.

## Theo kiểu sổ × IR

| Kiểu sổ | IR | KHỚP | LỆCH_LOADER | LỆCH_COMPILER | LỆCH_ORACLE | LỖI_CHẠY | BỎ | BỎ_SỔ |
|---|---|---|---|---|---|---|---|---|
| `excel_monthly_sheets` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `excel_monthly_sheets` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `excel_monthly_sheets` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `excel_monthly_sheets` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `csv_pos_lines` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `csv_pos_lines` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `csv_pos_lines` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `csv_pos_lines` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `csv_orders_only` | revenue | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| `csv_orders_only` | order_count | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| `csv_orders_only` | qty_base | 0 | 0 | 0 | 0 | 0 | 5 | 0 |
| `csv_orders_only` | customer_count | 0 | 5 | 0 | 0 | 0 | 0 | 0 |
| `sqlite_multi_table` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `sqlite_multi_table` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `sqlite_multi_table` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `sqlite_multi_table` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `handwritten_copy` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `handwritten_copy` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `handwritten_copy` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `handwritten_copy` | customer_count | 2 | 0 | 0 | 0 | 0 | 3 | 0 |
| `marketplace_export` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `marketplace_export` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `marketplace_export` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `marketplace_export` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `orders_plus_payments_split` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `orders_plus_payments_split` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `orders_plus_payments_split` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `orders_plus_payments_split` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lines_plus_catalog_plus_purchases` | revenue | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lines_plus_catalog_plus_purchases` | order_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lines_plus_catalog_plus_purchases` | qty_base | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `lines_plus_catalog_plus_purchases` | customer_count | 5 | 0 | 0 | 0 | 0 | 0 | 0 |

## Lệch / lỗi — chẩn đoán

- `csv_orders_only` — LỆCH_LOADER (15: Tạp hoá/revenue, Tạp hoá/order_count, Tạp hoá/customer_count, Quán ăn/revenue, Quán ăn/order_count, Quán ăn/customer_count…): standard sales fields missing

## Trường bị kiểu sổ bỏ (BỎ)

- `csv_orders_only` Tạp hoá/qty_base: projection drops product
- `handwritten_copy` Tạp hoá/customer_count: projection drops customer
- `csv_orders_only` Quán ăn/qty_base: projection drops product
- `csv_orders_only` Nhà thuốc/qty_base: projection drops product
- `handwritten_copy` Nhà thuốc/customer_count: projection drops customer
- `csv_orders_only` Thời trang online/qty_base: projection drops product
- `csv_orders_only` Văn phòng phẩm/qty_base: projection drops product
- `handwritten_copy` Văn phòng phẩm/customer_count: projection drops customer

## Ghi chú đọc bảng

- Mã tạo bảng: `python -m tools.xuong.projection_roundtrip` (sinh tiệm bằng `shops.generate_shop`, chiếu bằng `projections.project`, kiểm bằng `validator.validate` qua loader/semantic/executor THẬT). Thời gian chạy ~10 phút trên laptop.
- `csv_orders_only` — 15 LỆCH_LOADER đều là `standard sales fields missing`: sổ chỉ có bảng đơn (như biz_110), semantic dựng được O nhưng không có L, và `validator.audit_sales` yêu cầu L nên không bao giờ cấp nhãn KHỚP cho kiểu sổ này. Đáp án chương trình (fallback O) vẫn trùng oracle 15/15. Đây là giới hạn của validator (không audit được bảng O), không phải loader đọc sai. Chủ validator quyết định có mở audit theo O hay không.
- `BỎ` (8): kiểu sổ không ghi trường IR cần, ledger giữ nguyên — `csv_orders_only` không có dòng hàng (qty_base), `handwritten_copy` của tiệm có mã khách chỉ chép tên (identity theo §3 là mã, không khôi phục được). Caller gắn unanswerable cho IR đó trên sổ đó.
- Bản đồ chỗ yếu loader tìm được trong khi dựng (đã sửa ở phía chiếu vì là lỗi của sổ, không phải của loader):
  - `marketplace_export` ghi giờ đặt tới phút (`YYYY-MM-DD HH:MM`) → audit "order date differs" vì sổ sự kiện có giây; sửa: ghi đủ giây.
  - Tên khách chứa từ trong bảng thay thế vùng miền của `helpers.name_key` ("Ngô" → "bắp") làm `customer_key` lệch với mã khách của sổ chỉ ghi tên (đáp án count vẫn đúng); sửa: bỏ họ "Ngô" khỏi danh sách tên và test `name_id == name_key` cho mọi tên sinh.
  - Theo phản hồi pilot: `csv_pos_lines` không có cột đơn vị cơ bản → L thiếu `base_unit` dù `recorded_fields` ghi có; sửa: xuất kèm `DanhMucHang.csv`. `marketplace_export`, `orders_plus_payments_split` không có danh mục → bỏ `base_unit` khỏi `recorded_fields` (loader chỉ suy được qua `unit` + README quy đổi cho hàng có đơn vị lớn). `csv_orders_only` có cột đã trả/còn nợ nhưng không có ngày trả → bỏ `payments` khỏi `recorded_fields` (debt_added/debt_repaid không trả lời được).
- Chưa đo trong bảng này: gross_profit, debt_*, purchase_spend, net_profit (validator chưa audit bảng phụ), các kỳ ngoài `month`, lọc kênh/nhóm, topk. Đó là việc của pilot P2.
