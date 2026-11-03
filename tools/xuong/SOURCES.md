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
