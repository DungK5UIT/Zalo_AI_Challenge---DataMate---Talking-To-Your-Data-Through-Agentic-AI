# Nhiệm vụ cho Claude Code — DataMate, đợt cải tiến 30/10 → 04/11/2026

Bạn tiếp tục dự án DataMate (Zalo AI Challenge 2026) trong thư mục này. Làm tuần tự các mục bên dưới, tự chạy, tự đo, tự commit. Chỉ dừng lại hỏi khi thiếu thứ chỉ người dùng có (API key, hướng dẫn Docker của BTC, đăng nhập Colab). Trả lời người dùng bằng tiếng Việt; commit message tiếng Anh như lịch sử git.

## 0. Đọc trước khi làm
- `research.md` (đặc biệt §7 nhật ký nộp, §9 và các mục 29/10), `README.md`, `rules.md`, `agent_research_report.md`.
- `work/hardset_v1.jsonl` và `work/hardset_v1_ids.json`: 226 câu khó (câu không đúng của 27B trên train và của 14B trên 10 shop holdout, có nhãn nhóm lỗi và loại câu) + 200 câu đối chứng (seed 2026).
- Code chính: `solution/datamate/{agent,executor,semantic,helpers,hints,unrecorded,prompt,loader}.py`, `solution/predict.py`, `predict.sh`.
- GPU: chạy trên Colab như các run trước (xem lệnh `kit/colab_run.py` và `solution/scripts/colab_eval.sh`, `colab_e2.sh` trong research.md). Máy local yếu RAM: không chạy model local, chia shard khi chạy lại log.

## 1. Trạng thái hiện tại (không làm lại)
- Bản hợp lệ tốt nhất: v14 = Qwen3-14B + LoRA chưng cất từ Qwen3.8-27B, public **+0.669** (906 trả lời). Tham chiếu >15B: v15 = 27B + 5 sửa đọc dữ liệu, public **+0.797**. s14b (chưng cất lại với code mới) lưu adapter ở `_stage_tr/runs/sft_s14b/adapter` nếu đã xong.
- Chấm lại từ log: 27B trên train +0.955 (104 câu không đúng); 14B chưng cất trên holdout +0.912 (78); 14B gốc +0.838 (132). oracle_hit@6: 97.0% / 94.8% / 92.1%.
- Nhóm lỗi còn lại (27B train | 14B chưng cất): kết quả 0/rỗng bị cổng chặn 24 | 18; unanswerable bị bỏ sót 29 | 11; sai dù ≥4/6 đồng ý 17 | 13; có mẫu đúng nhưng không được chọn 13 | 16; code lỗi cả loạt 14 | 4; trả lời câu unanswerable 6 | 5.
- Loại câu lỗi nhiều: tồn kho "hộp chẵn / viên lẻ" (49), đơn vị kg/ly/phần ra 0 (18), ca sáng/chiều ra 0 (16), giá nhập bình quân (14), khách hàng khi shop không có mã khách (11), hiệu ứng tăng giá — bảng giá PR thiếu product_key (9).
- Bài học từ lời giải hạng 1 KDD Cup 2026 Data Agents (cùng dạng bài): họ thử planner riêng, pre-agent, judge rồi BỎ; bản thắng là một agent, công cụ hẹp, code khung sẵn, profile bảng tính sẵn (distinct vs rows, min/max, non-null), tự kiểm sau khi chạy (shape, non-null, vài dòng đầu), và vài dòng chú thích "chốt cách tính" trong code.

## 2. Luật không bao giờ vi phạm
1. Rule 6: không dùng câu hỏi/dữ liệu public hay private để train, làm hint, làm bảng tra, hay chọn ngưỡng theo từng câu. Đáp án public của bất kỳ model nào (kể cả API) không bao giờ thành dữ liệu train.
2. Rule 4: không logic nào gắn với id câu hay business_id. Mọi sửa phải tổng quát và kiểm trên train trước.
3. Bản cuối ≤ 15B tham số, chạy offline, tất định (lượt sửa ở temperature 0, seed cố định).
4. Không dùng output của Claude/GPT/Gemini làm dữ liệu train (vi phạm điều khoản của họ). Thầy để chưng cất chỉ dùng DeepSeek / Qwen / GLM / gpt-oss.

## 2b. Quy tắc dùng API key trả tiền (bắt buộc)
- Key chỉ được đọc từ biến môi trường `DATAMATE_API_KEY` (endpoint ở `DATAMATE_API_URL`, tên model ở `DATAMATE_API_MODEL`). KHÔNG dùng tên `ANTHROPIC_API_KEY`, không tự đặt biến đó. Không in key ra màn hình, log, file hay commit; không tự tạo file `.env` chứa key.
- Mọi lần gọi API trả tiền chỉ đi qua `solution/scripts/api_eval.py`, có `--max-usd` (mặc định 2) và dừng ngay khi chạm trần. Log số token và chi phí ước tính sau mỗi câu vào `runs/<run>/cost.jsonl`.
- TRƯỚC MỖI lần chạy trả tiền: báo cho người dùng model, số câu, số mẫu mỗi câu, ước tính chi phí, rồi chờ người dùng đồng ý. Lần đầu luôn chạy thử 10 câu với 1 mẫu.
- Với model API: 1 mẫu mỗi câu ở bậc C1, bật prompt caching nếu endpoint hỗ trợ, không gửi tham số riêng của vLLM (`chat_template_kwargs`, `seed` nếu bị từ chối).
- Output của model Claude/GPT/Gemini chỉ dùng để chẩn đoán; không ghi vào bất kỳ thư mục dữ liệu train/SFT nào.
- Nhà cung cấp mặc định: OpenRouter (`DATAMATE_API_URL=https://openrouter.ai/api/v1`). Model theo thứ tự ưu tiên: `qwen/qwen3.8-27b` (kiểm harness, rẻ nhất), `qwen/qwen3.5-397b-a17b`, `qwen/qwen3.8-2.4t-a95b` (trần), và `deepseek/deepseek-v4-pro-0813` làm ý kiến thứ hai khác họ model. Không dùng biến thể `:free`.
- Tắt chế độ suy nghĩ khi gọi qua OpenRouter (`reasoning: {"enabled": false}` hoặc `effort` thấp nhất mà model cho phép) trừ khi người dùng yêu cầu; nếu không, token đầu ra và chi phí tăng gấp nhiều lần. Đặt `max_tokens` ≤ 1500.
- Gửi `provider: {"sort": "price"}` hoặc chọn provider có cache rẻ; tận dụng prompt caching bằng cách giữ phần đầu prompt (system + rulebook + profile shop) giống hệt nhau giữa các câu của cùng shop và chạy theo từng shop.
- Đồng thời tối đa 8 request; gặp 429 hoặc lỗi 5xx thì chờ lùi dần (1, 2, 4, 8 giây) rồi thử lại tối đa 4 lần. Trước mỗi lần chạy, gọi `GET https://openrouter.ai/api/v1/key` để in `limit_remaining`/`usage` (không in key) và dừng nếu số dư nhỏ hơn ước tính chi phí.
- Dữ liệu trong `cost.jsonl` lấy từ trường `usage` trong response của OpenRouter (có `cost`), không tự ước lượng nếu đã có số thật.

## 3. Quy tắc đo
- So ghép cặp trên cùng câu; chỉ nhận thay đổi khi Δ PA > 2σ VÀ bộ đối chứng không có câu đúng thành sai.
- Báo đủ: PA, đúng/bỏ/sai, coverage, precision, oracle_hit@k, theo nhóm lỗi và loại câu. Câu thiếu output tính là abstain (không chỉ so phần giao).
- Thay đổi làm TĂNG số câu trả lời phải kiểm cả ước lượng public (độ trùng với `submissions/v15_ref27b_fixes.jsonl`), không chỉ holdout — bài học v11.
- Không đổi mặc định `predict.sh` nếu chưa có bằng chứng. Mỗi tính năng mới có cờ bật/tắt.
- Sau mỗi mục: thêm test (pytest phải pass hết), commit nhỏ, ghi một dòng kết quả vào bảng trong `research.md`.

## 4. Việc cần làm, theo thứ tự

### P0 — sửa nhỏ, tất định (làm trước tiên)
1. **Công cụ đo**: `solution/scripts/eval_subset.py` chạy pipeline trên `--ids work/hardset_v1_ids.json --set hard|control|both` (dùng lại predict.py), và một script báo cáo theo nhóm lỗi/loại câu lấy nhãn từ `hardset_v1.jsonl`. Sửa `compare_runs.py` để so trên toàn bộ manifest.
2. **`vote_key` cho bảng**: chuẩn hoá theo tên cột và hoán vị giá trị theo cột (hiện chỉ sắp tên cột). Test: `[x,y]/[1,2]` ≡ `[y,x]/[2,1]`, khác `[y,x]/[1,2]`.
3. **`_safe()` trong semantic.py**: ghi lý do (`absent` vs `error: <exception>`) vào trạng thái shop thay vì trả None im lặng. `unrecorded.py` chỉ trả unanswerable khi `absent`.
4. **Kiểm tra rulebook diff**: tạo `docs/baked_rules.md` liệt kê mọi luật đã cứng hoá trong semantic/helpers/hints/unrecorded, mỗi luật gắn mục rulebook (§1…§10). Lúc chạy, so rulebook của split với bản train/public đã biết theo từng mục; mục khác thì ghi `logs/_rulebook_diff.json` và đưa đoạn luật mới vào prompt dưới tiêu đề riêng; cờ `ABSTAIN_ON_RULE_DIFF` (mặc định tắt). Test bằng rulebook giả sửa một dòng §1.
5. **Docker an toàn (song song)**: script merge LoRA vào trọng số (`solution/scripts/merge_lora.py`), cập nhật Dockerfile/predict.sh cho model đã merge, đếm tham số. Nếu chưa có hướng dẫn Docker chính thức của BTC thì hỏi người dùng; không chặn các mục sau.

### E1.1 — Verify dựa trên kết quả chạy + 1 lượt sửa (ưu tiên số 1)
- Cờ bật khi mẫu bị cổng chặn (0, rỗng, NaN, inf, âm cho tồn/số lượng, tỉ lệ ngoài khoảng hợp lý) hoặc code lỗi.
- Tạo `diagnose()` tất định trả bảng chẩn đoán ngắn (≤ 40 dòng): tên hàng/khách trong câu → số dòng khớp và 5 tên gần nhất (`H.find_names`); kỳ đã giải → số dòng L/O trong kỳ và khoảng ngày có dữ liệu; phân bố giờ của O.ts (cho câu ca); base_unit/quy đổi của hàng khớp; cột của bảng code đã dùng; số dòng còn lại sau từng điều kiện lọc nếu tách được.
- Một lượt sửa ở temperature 0 (prompt: code cũ + kết quả + chẩn đoán). Kết quả sửa THAY mẫu cũ, không thêm phiếu.
- Đo: 27B (Qwen3.8-27B FP8) và 14B chưng cất trên hard + control. Nếu giữ được thì chạy holdout 1.182 câu.

### E1.2 — Data card theo shop (memory)
- `solution/datamate/card.py`: profile tất định mỗi bảng (số dòng; mỗi cột: distinct, non-null, min/max, 5 giá trị hay gặp; khoảng ngày; gợi ý cấp dòng: distinct mã đơn so với số dòng) + **danh sách năng lực** (shop có ghi: tồn kho, giờ/ca, mã khách, phương thức thanh toán, kênh bán, hạn dùng/lô, giá vốn, nhà cung cấp, trả hàng). Cache theo hash dữ liệu; ≤ 1.500 token trong prompt.
- `unrecorded.py` dùng danh sách năng lực. Đo trên 70 câu unanswerable train (hiện bắt 35/70) và số báo nhầm trên 2.930 câu còn lại (phải giữ 0).
- Sau đó mới thử biến thể (b): LLM soi file thô 4–8 lượt rồi viết card, kiểm bằng assertion chạy được.

### E1.4 — Chú thích "chốt cách tính" trong code
- Prompt yêu cầu 4–5 dòng chú thích trước code: cấp tính (dòng/đơn/khách), kỳ, điều kiện lọc, đơn vị, kiểu đáp án. A/B với prompt hiện tại trên hard + control. Không làm planner riêng.

### M2 — Đo trần bằng model API (khi người dùng đã đặt API key)
- `solution/scripts/api_eval.py`: chạy pipeline qua endpoint OpenAI-compatible theo mục 2b (`DATAMATE_API_URL`, `DATAMATE_API_KEY`, `DATAMATE_API_MODEL`), có trần chi phí `--max-usd` và log token/chi phí.
- Bậc C1 (cùng pipeline, đổi model) trên hard + control với DeepSeek-V4-Pro và một model khác hãng. Sau đó C2 (thêm card + verify + vòng tối đa 8 lượt có công cụ `explore` chỉ đọc) và C3 (C2 nhưng chỉ có file thô + rulebook, không có lớp semantic).
- Với mỗi nhóm câu model lớn đúng mà 27B sai: tìm nguyên nhân tổng quát, sửa ở lớp tất định hoặc helper, kiểm lại trên train (oracle doanh thu giữ 151/155, đối chứng không có câu sai mới).

## 5. Không làm
Planner/subagent/LLM tự phê bình hay LLM giám khảo; RL/GRPO; bật thinking; chỉnh prompt khi không nhắm một nhóm lỗi cụ thể; nới ngưỡng phiếu dựa trên holdout; sửa file dữ liệu train/public; nộp leaderboard (người dùng tự nộp — chỉ chuẩn bị `submissions/vXX.jsonl` kèm `_description.txt` và `_short.txt`).

## 6. Khi kết thúc đợt
Viết `work/REPORT_<ngày>.md`: mục nào đã xong, số đo trước/sau (bảng), thay đổi nào được giữ, file submission đề xuất (nếu có) kèm ước lượng public, việc tiếp theo. Cập nhật phần "Tiến độ" trong README.md cho đúng thực tế.
