# Xưởng tiệm giả — nền P1

Đây là công cụ phát triển ngoài `solution/`. Chưa có kho dữ liệu đủ điều kiện huấn luyện, chưa sinh pilot 2.000 câu, chưa huấn luyện s14x. Mọi kết luận P1 phải dựa trên báo cáo chạy thật; không suy ra từ việc mã đã tồn tại.

Chạy từ thư mục gốc dự án, với Python có pandas, numpy, pytest, openpyxl, python-calamine và các dependency hiện tại của `solution/`:

```powershell
New-Item -ItemType Directory -Path work/xuong -Force
python -m pytest tests/xuong -q -p no:cacheprovider
python -m tools.xuong.align_train
python -m tools.xuong.train_import
```

`align_train` luôn đọc split train, loại 10 shop holdout trước khi mở log thầy. Kết quả nằm ở `work/xuong/p1_alignment/`: `summary.json` và `records.jsonl`. Chạy bộ chuyển độc lập sau alignment để có `oracle_summary.json` và `oracle_records.jsonl`. Các tệp dữ liệu/cache đều nằm trong `work/` bị Git bỏ qua.

| Mô-đun | Hành vi đã cài |
|---|---|
| `ir.py`, `periods.py`, `forbidden.py` | Dataclass/JSON, hash nghĩa và hash khung, thời gian §2, bộ chặn tổ hợp chưa hỗ trợ. Hash nghĩa không chứa shop, seed hay câu hỏi. |
| `ledger.py`, `invariants.py` | Sự kiện bán, dòng bán, huỷ, trả một phần/toàn bộ, thu tiền/trả nợ, nhập/điều chỉnh kho và chi phí; kiểm id, đơn vị, số tiền, header phiếu nhập. |
| `oracle.py` | Tính bằng Decimal trên sổ sạch, độc lập với DataMate. Huỷ/trả loại cả đơn khỏi doanh thu kể cả sự kiện sau as-of; giá vốn lấy trên dòng; công nợ giữ đơn trả và loại COD/sàn. |
| `compiler.py` | Chương trình có chú thích nghĩa tiếng Anh, chạy trên bảng chuẩn và `H.*`. Có fallback từ dòng bán sang bảng đơn khi sổ chỉ có tổng đơn. |
| `validator.py` | `prepare_business` thật → executor tiến trình con → scorer thật. Audit hàng bán trước khi cho nhãn KHỚP, kể cả trường hợp tổng tiền tình cờ bằng nhau. Cache theo nội dung sổ và mã DataMate. |
| `align_train.py` | Đọc AST thuộc cú pháp giới hạn của chương trình thầy đúng nhãn; không chạy `eval` lên code thầy. Compiler mới chạy trên sổ train thật. Cú pháp khác ghi unsupported. |
| `train_import.py` | Chuyển một số shop một CSV phẳng, mô tả cột rõ, bằng thư viện chuẩn; kiểm quy đổi với README. Không dùng semantic làm sổ sạch. |

IR biểu diễn cả các dạng đang chặn. `forbidden.check(ir)` là nguồn xác định phạm vi thực thi: không có cơ chế lặng lẽ bỏ qua trường IR chưa dùng. P1 hỗ trợ các tổng bán hàng, một số xếp hạng/chênh lệch/tỉ trọng/trung bình và ngưỡng theo đơn. Oracle có thêm tổng nhập, nợ, lãi ròng; validator chưa chứng nhận các mẫu này vì chưa audit độc lập các bảng phụ.

`KHỚP` chỉ có nghĩa là mẫu đã qua các kiểm tra đang cài. Chưa có API xuất kho SFT, nên không thể coi kết quả alignment là dữ liệu luyện đã được duyệt. Sai khác oracle với nhãn ngoài được ghi `LỆCH_ORACLE` để xem lại định nghĩa; nhãn không bị sửa. Sai khác hàng bán được ghi `LỆCH_LOADER`; lỗi thực thi ghi `LỖI_CHẠY`; lệch đáp án sau audit hàng bán ghi `LỆCH_COMPILER` kèm yêu cầu xem lại bảng chưa audit.

Giới hạn cần hoàn tất trước P2:

- Alignment hiện chỉ nhận tổng/count đơn giản với điều kiện AND và kỳ chuẩn. Coverage không phải tỷ lệ đúng; mọi unsupported vẫn được báo riêng.
- Cổng alignment tính tỷ lệ đúng trên câu đã ánh xạ theo từng họ; họ dưới 20 câu chưa có bằng chứng kiểm thuộc tính được gắn vào báo cáo thì cổng không qua. Chưa có ngưỡng coverage tối thiểu được tự đặt.
- Chưa có cohort nghề, mean theo lần xuất hiện thứ trong tuần, bảng/list nhiều ý, audit bảng phụ, hay metric tồn có hợp đồng số dư đầu kỳ đầy đủ. `stock()` chỉ là phép cân đối để kiểm thuộc tính. `weighted_cost()` tính theo lượng lô đã nhập, chưa mô hình hoá hao hụt/lô đã dùng; không được dùng làm quy tắc sinh lớn cho lô phức tạp.
- Bộ chuyển train chỉ xử lý một CSV có schema được mô tả rõ; các sổ khác báo nguyên nhân không chuyển được. Không dùng nhãn để sửa dữ liệu nguồn.
- Chưa có P2–P5: sinh nghề/kiểu sổ/bề mặt, chia trước khi sinh, kho SFT theo prompt thật, tiếp tục adapter, đánh giá các tập niêm phong và quyết định bản nộp.

Nguồn và giới hạn sử dụng nằm trong [SOURCES.md](SOURCES.md). v38 và mã trong `solution/` được giữ nguyên.
