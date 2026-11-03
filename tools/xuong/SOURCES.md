# Nguồn của Xưởng

Chỉ dùng trong phát triển. Không có dữ liệu public/private test trong mã, mẫu câu hay lựa chọn mẫu của xưởng.

| Nguồn | Cách dùng hiện tại | Quyền / giới hạn |
|---|---|---|
| `rules.md`, luật 2, 4, 6 | Ràng buộc mô hình, không ghi đáp án theo id, nguồn dữ liệu | Tài liệu cuộc thi; dữ liệu train được phép dùng theo luật 6. Không phân phối lại dữ liệu gốc. |
| `train/train/rulebook.md`, toàn bộ §1–10 | Định nghĩa IR, oracle, phép thử | Tài liệu train được cung cấp. Không coi code hiện có là nguồn định nghĩa nghiệp vụ. |
| `train/train/questions.jsonl`, `answers.jsonl`, `data/` | Đối chiếu compiler; thử chuyển CSV độc lập để đối chiếu oracle | Chỉ 20 shop ngoài danh sách 10 shop niêm phong. Câu chưa hỗ trợ vẫn nằm trong mẫu số coverage. |
| `runs/t38_0`, `runs/t38_1`, `runs/t31_train` | Chương trình thầy trên train có đáp án khớp nhãn | Nguồn thầy 27B được mô tả trong `research.md`. Mỗi bản ánh xạ lưu SHA256 log và code, seed; chỉ mở log của id train ngoài holdout. Không dùng các run public. |
| `tests/xuong/fixtures.py` | Sổ ví dụ nhỏ tự viết, đáp án tính tay | Tự sinh trong dự án; không lấy từ câu test cuộc thi. |
| `solution/datamate/`, `solution/predict.py` | Compiler chạy với đúng loader, semantic, executor và scorer đang dùng | Tái sử dụng code dự án ở phía hệ thống được kiểm tra. Oracle và bộ chuyển CSV không dùng chúng để tính đáp án. |

Chưa dùng nguồn dữ liệu bên ngoài. Chưa dùng ViLexNorm hoặc ViDia2Std; nếu bổ sung, chỉ dùng để đo theo giới hạn giấy phép nghiên cứu. Chưa tạo từ vựng/câu mẫu P2; khi bổ sung phải ghi nguồn từng cách nói.

`work/vi_lex/make_variants.py` có tác dụng phụ đọc câu và ghi tệp ngay khi import. Không import script này vào xưởng. P2 cần tách/tái hiện các phép biến đổi bề mặt với nguồn rõ ràng trước khi dùng.

## Nguồn P2 — câu tiếng Việt

Từ vựng và khuôn câu của `tools/xuong/lexicon_vi.py`, `render_vi.py`, `surface_vi.py`. Mỗi cách nói là một `Phrase(text, source)`;
`lexicon_vi.all_phrases()` liệt kê toàn bộ và test `test_provenance_every_phrase_has_source` bắt buộc nguồn hợp lệ.

| Bảng | Nguồn (`source`) | Ghi chú |
|---|---|---|
| Tên số đo (`METRIC_NP`, `METRIC_VQ`), từ đơn vị, ngưỡng "trên / từ … trở lên / dưới" (`THRESHOLD`), kỳ (`PERIOD`: "N ngày gần nhất", "tính đến hết ngày", "tháng này", "so với tháng trước", Tết / trước Tết, tuần, quý…), tiêu chí xếp hạng ("bán chạy nhất", "mua nhiều tiền nhất", "bán giỏi nhất", "lời nhất"), tên lọc ("nhóm hàng", "hình thức thanh toán", "ca sáng", "hoạt chất") | `rulebook §1 §2 §3 §4 §5 §6 §9 §10` | Lấy đúng chữ `train/train/rulebook.md` dùng để định nghĩa; họ `standard` chỉ dùng cách nói có nguồn rulebook khi ô nghĩa có |
| Cách nói đời thường ("tiền bán ra", "lời thật", "nhập hàng hết bao nhiêu", "khách trả bớt", "số bill", "T6/2025", "Q2 2026", "ngày gần đây", "đầu năm tới giờ", "top k", "chiếm bao nhiêu %", "hơn / kém"), viết tắt chat (`CHAT_ABBR`: ko, đc, bnhiu, hnay, hqua, th, dthu, sp, sl, nv, ck, tm, kh, đh, hđ…), địa phương Trung / Nam (`DIALECT`: ni, nớ, mô, răng, rứa, chi, mần, bựa ni, bữa nay, hông, nhiêu, vô, hen), tiền đời thường (k, tr, củ, ngàn, 1tr2), gõ sót telex (tieenf, thangs, dduwowcj), từ "phiếu / lượt" theo nghề | `handbook` | `work/bao_cao/2026-11-02_so_tay_nghe_ban_nhap1.html`, các bảng "Nói về thời gian", "Nói về tiền", "Đếm cái gì", "Nhất, top, trung bình", "Tiếng Việt đời thường" (soạn từ kiến thức buôn bán chung, không từ đề) |
| Số đếm tiền ("270.000 đồng", "270 nghìn", "1,2 triệu"), ngày ("mùng 5 tháng 4 năm 2025"), "năm 2025", từ Bắc (thế, nhỉ, lãi ↔ lời, đắt ↔ mắc, hôm ↔ bữa), đuôi câu hè / ta / nè | `dictionary` | Tiếng Việt phổ thông, không gắn với câu hỏi nào của đề |
| Khuôn ghép câu (`*_FRAMES`), lời rào ("Cho hỏi", "Xem giúp", "E hỏi", "Chủ shop muốn biết", "Nhờ bạn đếm…"), đuôi "ạ / với / vậy", các cách nói bổ sung cho ô chưa có ≥ 3 cách (vd "từ N trở xuống", "không quá N", "đúng N", "khách mua nhiều đơn nhất", "trung bình mỗi khách") | `own` | Tự viết cho module này |

Cách làm: câu train (`train/train/questions.jsonl`) chỉ được xem 15 câu lấy ngẫu nhiên để nắm giọng văn (ngắn, hay bỏ dấu, hay dùng
"xem giúp", "bnhiu", "ta/z"); không chép câu nào vào khuôn. **Không đọc** bất kỳ tệp nào trong `public_test/` hay tệp chứa câu public.
`surface_vi.telex_encode` là phép ngược của `solution/datamate/vilex.py::telex_decode` (chỉ import vilex trong test, để kiểm vòng
tròn; `render_vi` không import `solution/`); `work/vi_lex/make_variants.py` không được import, chỉ đọc để lấy ý.

Chưa render được tự nhiên (không ép): `output_shape = list_respectively` ("lần lượt", "từng bên" — IR chưa có nhiều phần, để hook
`_render_multi` raise NotImplementedError); `prev_month_same_days` làm kỳ chính (chỉ tự nhiên khi là kỳ so sánh "so với tháng trước");
`qty_base` tổng toàn shop không lọc theo mặt hàng / đơn vị (phải ghi "quy về đơn vị cơ bản", câu nặng); `count_where` với metric
`order_count` (đếm đơn theo số đơn của một đơn — vô nghĩa, không có trong lexicon).

## Nguồn P2 (`shops.py`, `projections.py`)

| Nguồn | Dùng cho | Giới hạn |
|---|---|---|
| `work/bao_cao/2026-11-02_so_tay_nghe_ban_nhap1.html`, mục "Theo ngành" (22 thẻ nghề) | Danh sách nghề (`OCCUPATIONS`, tên tiếng Việt đúng như sổ tay, cờ `seen_in_train`), sổ sách từng nghề thường ghi gì (giá vốn, phiếu nhập, sổ chi, khách có mã / chỉ tên, nhân viên, ca), thói quen bán chịu, mùa vụ (Tết, 8/3, 20/10, tựa trường, Trung thu), đơn vị lạ (chỉ/lượng, thiên, ram, lố, kiện) | Sổ tay là bản nháp tự soạn từ kiến thức buôn bán chung; không chứa câu hỏi hay đáp án của đề public. Tên mặt hàng, giá tham khảo và hệ số quy đổi là kiến thức phổ thông về hàng tiêu dùng Việt Nam, tự viết. |
| `train/train/rulebook.md` §1, §4, §5, §8, §10 | Luật sinh sự kiện: đơn trả một phần vẫn là đơn trả; tổng đơn gồm phí giao; giá vốn trên dòng bán = bình quân gia quyền lô tại lúc bán; phiếu nhập nhiều dòng chung header; ô trống dòng sau trong nhóm, dòng trùng của cùng đơn, ngày không năm theo tên sheet; đơn vị không có dòng quy đổi là đơn vị cơ bản | Chỉ dùng định nghĩa; không dùng code của `solution/` làm nguồn nghiệp vụ. |
| `train/train/data/biz_101, 102, 105, 107, 110, 111, 112, 116, 123` (README + vài dòng đầu file) | PHONG CÁCH README (`## File`, `## Cột trong`, `## Quy ước`, danh sách `- X: 1 thùng = 24 lon`), cách đặt tên cột đồng nghĩa / không dấu / tiếng Anh (`Tien hang`, `TongTien`, `Mã bill`, `Số KH`, `Xử lý`, `T.Tiền`, `TriGia`, `SLQuyDoi`), bố cục sheet tháng có dòng tiêu đề, bảng SQLite nhiều bảng | Chỉ nhìn cấu trúc; không chép dữ liệu, tên khách hay số liệu của shop train. Không mở `public_test/`. |
| `solution/datamate/{loader,roles,semantic,parse,helpers}.py` | Kiểm tra (không phải nguồn định nghĩa) rằng cột/README của kiểu sổ đọc được bằng loader thật; `name_id()` của sổ chỉ ghi tên được đối chiếu bằng test với `helpers.name_key` | Code `solution/` bị đóng băng, không sửa. |

Tên người (họ, tên đệm, tên gọi, biệt danh "Cô Ba", "Chị Hoa") và tên nhà cung cấp là danh sách tự viết, không lấy từ dữ liệu nào.
