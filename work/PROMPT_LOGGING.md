# Nhiệm vụ cho Claude Code — ghi log đầy đủ + sao lưu (DataMate, 01/11/2026)

Làm trong thư mục dự án "Zalo - Ai - Challenge  - 2" (nhánh `e2-selector`). Trả lời người dùng bằng tiếng Việt, commit message tiếng
Anh như lịch sử git. Làm tuần tự, mỗi mục một commit nhỏ, pytest phải pass hết. Chỉ dừng hỏi khi cần thứ chỉ người dùng có
(tài khoản Drive/HF, vị trí adapter). Không đổi đáp án của pipeline: mọi thay đổi ở đây chỉ là GHI THÊM, không đổi logic trả lời.

## Bối cảnh (đã kiểm 01/11)
- Log từng câu (`runs/<run>/logs/q_*.json`) đã có: câu hỏi, shop, mọi mẫu (seed, code, stdout 1000 ký tự cuối, lỗi 3000 ký tự cuối,
  đáp án), lượt sửa, lượt verify + chẩn đoán, phiếu, bộ chọn (routed + groups), final, elapsed_s. Đạt yêu cầu log của BTC.
- Thiếu: (1) không có manifest mỗi lượt chạy (commit, model/adapter, cờ, phiên bản, máy, giờ); (2) prompt không lưu; (3) câu trả lời
  thô của LLM chỉ lưu khi không có code (cắt 1200 ký tự), lý lẽ bộ chọn không lưu; (4) stdout/lỗi bị cắt; (5) `runs/`, `submissions/`,
  `work/` nằm trong .gitignore, không có bản sao lưu; (6) adapter **s14c** (trọng số của v26, bản ≤15B tốt nhất, phải vào Docker)
  không nằm trong thư mục này — có thể ở `../_stage_tr/` hoặc Drive; `runs/t29_train` (trace 27B code mới trên box vast 3) không có.
- File mới chưa commit: `solution/scripts/private_check.py`, `work/PRIVATE_CHECK.md`, `work/shop_groups.json`, `work/holdout10_ids.json`.

## Việc cần làm, theo thứ tự

### 1. Tìm và bảo vệ adapter s14c (làm TRƯỚC TIÊN)
- Tìm `sft_s14c` / adapter s14c trên máy (thư mục cha `ai-foundation`, `_stage_*`, Drive đã đồng bộ). Báo đường dẫn, kích thước, sha256
  của `adapter_model.safetensors` + `adapter_config.json`.
- Chép một bản vào `models/adapters/s14c/` trong dự án (đã bị .gitignore — đúng, không commit trọng số) và ghi `models/adapters/
  MANIFEST.md` (tên, nguồn, ngày train, dữ liệu train, sha256, model gốc Qwen/Qwen3-14B + revision nếu biết, bản nộp dùng nó).
- Không tìm thấy ⇒ dừng mục này, báo người dùng ngay (đây là rủi ro mất bản nộp), rồi làm tiếp các mục sau.

### 2. Manifest mỗi lượt chạy — `runs/<run>/manifest.json`
`predict.py` (và `scripts/api_eval.py`) ghi lúc bắt đầu và cập nhật lúc kết thúc:
- `git_commit`, `git_branch`, `git_dirty` (có file đã sửa chưa commit) + danh sách file dirty; dùng `git` qua subprocess, không có git
  (trong Docker) thì đọc file `BUILD_INFO.json` do Dockerfile ghi lúc build (thêm bước đó vào Dockerfile).
- toàn bộ đối số dòng lệnh và các biến môi trường DATAMATE_* (KHÔNG ghi giá trị của biến chứa KEY/TOKEN/SECRET — chỉ ghi "set").
- model: tên server trả về (`/v1/models`), đường dẫn model nếu có, sha256 của adapter nếu dùng; với API: endpoint + model id.
- phiên bản python, pandas, numpy, vllm (nếu import được), openai; hostname, GPU (`nvidia-smi -L` nếu có).
- split, số câu, `--ids`, sha256 của `rulebook.md` và `questions.jsonl`; giờ bắt đầu/kết thúc (UTC + VN), số câu xong, tổng phút.
- Test: manifest không chứa giá trị key; chạy lại (resume) thì nối thêm một mục `resumes` thay vì ghi đè.

### 3. Log đầy đủ nhưng không làm nặng log chính
- Thêm file nén riêng `runs/<run>/full/<id>.json.gz` (cờ `--full-log`, BẬT mặc định trong predict.sh và các script eval): mọi lượt gọi
  LLM gồm messages gửi đi (prompt đầy đủ), reply đầy đủ, seed, temperature, max_tokens, finish_reason, usage token; stdout/lỗi
  đầy đủ của mỗi lần chạy code; với bộ chọn: prompt + reply đầy đủ (lý lẽ chọn).
- Log chính `logs/q_*.json` giữ nguyên định dạng (công cụ cũ như hard_report, revote, private_check phải chạy như trước); thêm trường
  `prompt_sha256` cho mỗi mẫu để đối chiếu với file full.
- Ước dung lượng trên 20 câu và báo (MB / 1000 câu). Nếu > 300 MB / 1000 câu thì chỉ lưu prompt một lần mỗi câu (các mẫu cùng prompt).
- Trong Docker: `/result/logs/` vẫn có log chính; file full ghi vào `/result/logs/full/` (BTC đọc log để giải thích lệch Rule 8).

### 4. Sao lưu
- Script `solution/scripts/backup.py`: nén `runs/` (bỏ `__pycache__`), `submissions/`, `work/`, `models/adapters/` thành các file
  `backup/<ngày>/*.tar.zst` (hoặc .tar.gz nếu thiếu zstd) + `backup/<ngày>/SHA256SUMS`; chế độ `--incremental` chỉ nén run mới/đổi
  từ lần trước (đọc `backup/last.json`).
- Đích đẩy lên: hỏi người dùng chọn Google Drive (thư mục đồng bộ trên máy) hay repo Hugging Face **riêng tư** (`huggingface-cli upload`
  với token người dùng đã đăng nhập). Không bao giờ đẩy dữ liệu cuộc thi (train/public) lên chỗ công khai.
- Chạy một lần đầy đủ, báo dung lượng và đường dẫn.

### 5. Các lượt chạy còn thiếu
- Kiểm `runs/` so với các tên lượt chạy nhắc trong research.md; liệt kê lượt nào không có bản local (ví dụ `t29_train`). Không cần chạy
  lại — chỉ ghi vào research.md mục "Dữ liệu thiếu" để lần chưng cất sau biết phải sinh lại.

### 6. Dọn và commit
- Commit `solution/scripts/private_check.py` (kèm một test nhỏ cho hàm `key()` và `expected_scores()`), và cập nhật README mục Tiến độ:
  có manifest, log đầy đủ, script sao lưu, `private_check.py`.
- `work/` đang bị .gitignore: các file `work/*.md` và `work/*_ids.json` là tài liệu/định nghĩa bộ đo, nên đưa vào git bằng ngoại lệ
  trong .gitignore (`!work/*.md`, `!work/*_ids.json`, `!work/shop_groups.json`, `!work/hardset_v1.jsonl`) — trừ khi chứa dữ liệu cuộc thi
  không được phân phối lại (hardset_v1.jsonl có câu hỏi + đáp án train ⇒ KHÔNG commit file đó, chỉ commit `*_ids.json`).
- `_stage_v/` là thư mục tạm: hỏi người dùng trước khi xoá; không commit.

## Kết thúc
Báo ngắn: adapter s14c ở đâu + sha256, ví dụ một `manifest.json`, dung lượng log full / 1000 câu, đường dẫn bản sao lưu, danh sách
lượt chạy thiếu, các commit đã tạo.
