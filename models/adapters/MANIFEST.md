# Adapters kept in this folder (weights are git-ignored; this manifest is the record)

## s14c — LoRA adapter of the ≤15B student (v22 … v26, v30)

| Field | Value |
|---|---|
| Path | `models/adapters/s14c/` (adapter_model.safetensors, adapter_config.json, README.md, train.log, data_counts.txt, SHA256SUMS) |
| Source | Colab job `dm-s14c` (session `stage-tr-dm-s14c`), fetched to `../_stage_tr/runs/sft_s14c/adapter/`; identical copies in `../_stage_s14/adapter/` and `../_stage_v/adapter/` |
| Trained | 2026-10-30, Colab GPU "G4" (≈95 GiB VRAM), job 10:56–16:03 VN (305 min incl. hard/ho/public evals) |
| Base model | `Qwen/Qwen3-14B` (HF Hub, revision not pinned at train time = main as of 2026-10-30) |
| Method | `scripts/sft_train.py` via `scripts/colab_sft.sh`: LoRA r=32, alpha=64, dropout 0, targets q/k/v/o/gate/up/down, lr 1e-4, accum 16, 1 epoch (110 steps), max-len 28000, seed 0, peft 0.21.2 |
| Training data | `scripts/sft_data.py` on train split with teacher runs `t38_0` + `t38_1` (27B, old prompts), `--per-question 1`; 1749 examples after excluding the 10 held-out shops (biz_104,108,111,117,118,120,121,123,128,130); per-shop counts in `data_counts.txt` |
| Final loss | 0.0547 (step 110) |
| Size | adapter_model.safetensors 513,877,864 bytes (128,450,560 trainable params; merged model 14,768,307,200 params ≤ 15B) |
| sha256 adapter_model.safetensors | `941a344c6a279b4765f400e47681828226f26eb5e556d8c42e97d520d020edee` |
| sha256 adapter_config.json | `b5fa38a9574643ccf61204d25779b7709b1e80d7663405d21bbfbcb8b1cb43ec` |
| Submissions using it | v22_s14d_student, v23_s14e_student, v24, v25, **v26_s14i_student (+0.883 LB, best ≤15B)**, v30 (not submitted) |
| Runs using it | s14c_hard/ho/public, s14d…s14k (code changes only, same weights) |

Verify: `cd models/adapters/s14c && sha256sum -c SHA256SUMS`.

## s14l — QLoRA re-distillation attempt (NOT used by any submission)

`runs/sft_s14l/adapter/` (256,977,064 bytes, sha256 `28ece41b…`), trained 2026-11-01 on vast box 4 (A100-40GB, 4-bit, 272 short
examples, max-len 16000). Hard set +0.857 vs s14c-based s14j +0.932 → kept only as a baseline for the next distillation.

## s14m — LoRA adapter of the re-distilled ≤15B student (v32_s14m_student)

| Field | Value |
|---|---|
| Path | `models/adapters/s14m/` (adapter_model.safetensors, adapter_config.json, README.md, train.log, data_counts.txt, SHA256SUMS) |
| Source | Colab job `dm-s14m` (session `stage-tr2-dm-s14m`), fetched to `../_stage_tr2/runs/sft_s14m/adapter/`, copied to `runs/sft_s14m/adapter/` |
| Trained | 2026-11-01, Colab GPU "G4" (NVIDIA RTX PRO 6000 Blackwell, 96 GiB), job 17:13–23:04 VN (350 min incl. hard/public/holdout evals) |
| Base model | `Qwen/Qwen3-14B` (HF Hub, main as of 2026-11-01) |
| Method | `scripts/sft_train.py` via `scripts/colab_sft.sh`: LoRA r=32, alpha=64, dropout 0, targets q/k/v/o/gate/up/down, lr 1e-4, accum 16, bf16, 1 epoch (149 steps), max-len 28000, seed 0 |
| Training data | `scripts/sft_data.py` with the prompts of the current code (dfea0a6 hints/helpers) on teacher runs `t38_0` + `t38_1` + `t31_train` (27B on train) + `pub31_hard` + `pub28_hard_all` (27B on the hard set); 2372 examples after excluding the 10 held-out shops (biz_104,108,111,117,118,120,121,123,128,130); per-shop counts in `data_counts.txt` |
| Final loss | 0.0382 (step 149) |
| Size | adapter_model.safetensors 513,877,864 bytes (same shape as s14c; merged model 14,768,307,200 params ≤ 15B) |
| sha256 adapter_model.safetensors | `1fa8eb439fbb5bc4d263fb6bb70880f57b7dfa6a31fc5d68ef0e3c69040fcb74` |
| sha256 adapter_config.json | `5c804ca0faa332ffbabd1c5e208a2089a0ef6ef44df422f4c299b134c9be749c` |
| Evaluation | hard set 426: +0.951 (s14c-based s14j +0.932, +0.019 ± 0.014, control 0 lost); holdout 10 shops 1182: +0.979 (s14c_ho +0.920); public: 957/1000 as the 27B reference v29 alone, 970 composed over v30 |
| Submissions using it | v32_s14m_student |
| Runs using it | s14m_hard, s14m_ho, s14m_public |

Verify: `cd models/adapters/s14m && sha256sum -c SHA256SUMS`.

## s14o — LoRA adapter, re-distillation with 2 teacher programs per question (candidate to replace s14m)

| Field | Value |
|---|---|
| Path | `models/adapters/s14o/` (adapter_model.safetensors, adapter_config.json, README.md, train.log, data_counts.txt, SHA256SUMS) |
| Source | Colab job `dm-s14o` (session `stage-tr3-dm-s14o`), fetched to `../_stage_tr3/runs/sft_s14o/adapter/`, copied to `runs/sft_s14o/adapter/` |
| Trained | 2026-11-01 23:35 → 2026-11-02 ~07:40 VN, Colab GPU "G4" (NVIDIA RTX PRO 6000 Blackwell, 96 GiB, shared/slow that night); evals until ~10:30 |
| Base model | `Qwen/Qwen3-14B` (HF Hub, main as of 2026-11-01) |
| Method | `scripts/sft_train.py` via `scripts/colab_sft.sh` (code ea9659f): LoRA r=32, alpha=64, dropout 0, targets q/k/v/o/gate/up/down, lr 1e-4, accum 16, bf16, 1 epoch (262 steps), max-len 28000, seed 0 |
| Training data | `scripts/sft_data.py --per-question 2` with the prompts of the current code (ea9659f hints incl. the first generic hint batch) on teacher runs `t38_0` + `t38_1` + `t31_train` + `pub31_hard` + `pub28_hard_all`; 7244 examples from 4048 questions, 4181 after excluding the 10 held-out shops (biz_104,108,111,117,118,120,121,123,128,130); per-shop counts in `data_counts.txt` |
| Final loss | 0.0149 at step 262 (0.074–0.090 over steps 170–260) |
| Size | adapter_model.safetensors 513,877,864 bytes (same shape as s14m; merged model 14,768,307,200 params ≤ 15B) |
| sha256 adapter_model.safetensors | `9765604222f821ae480d4222b8f4a633441d4a878069c9e0238f0c7ffb194c05` |
| sha256 adapter_config.json | `a64280cfcc01e0a45768cd53dd0b3c0b81cd4f054e63dff5eebbcaf93775fcec` |
| Evaluation | hard set 426 (`scripts/ab.py` vs s14m): +0.9648 vs +0.9507 (+0.0141 ± 0.0120, 7 wins / 4 losses, control 0 lost, gate PASS); holdout 10 shops 1182: +0.9848 vs +0.9788 (+0.0059 ± 0.0050, 9 wins / 5 losses); public: 964/1000 as the 27B reference v32_ref27b_hints alone (s14m 958) — S1 met, adopted as the student |
| Submissions using it | none yet |
| Runs using it | s14o_hard, s14o_public, s14o_ho, s14q_pub / s14q_hard (rerun of the hint-batch questions with the current code) |

Verify: `cd models/adapters/s14o && sha256sum -c SHA256SUMS`.
