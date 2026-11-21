# DataMate solution image (Zalo AI Challenge 2026)

An agent that answers Vietnamese questions about a small shop's CSV / Excel / SQLite data, or declines when the data
cannot answer. A deterministic loader cleans every shop's files into standard tables. A fine-tuned 14B model then writes
pandas code for each question. The code runs in a sandbox, 6 samples are voted on, and a weak vote gives `abstain`.

The rules the loader and the model follow are those of the development rulebooks (`solution/datamate/rulebooks/`).
`predict.sh` compares the split's `rulebook.md` with them: when at least half of the known rule lines are gone
(`--abstain-rule-mismatch 0.5`; train vs public: 7 %), the split follows rules this solution was not built for, and every
question is answered `abstain` instead of a guess under the old rules. `logs/_predict.log` prints the share.

## Models (Rule 2)

| Model | Parameters | Licence | Released |
|---|---|---|---|
| [Qwen/Qwen3-14B](https://huggingface.co/Qwen/Qwen3-14B) + our LoRA adapter `s14o` merged into its weights | **14,768,307,200 (14.77B) in total** | Apache-2.0 | 2025-04-29 |

No other model (embedding, reranker, classifier) is used. The merged weights live at `/code/models/llm` in bf16.

## Run (organizers' command)

```
docker run --rm --gpus '"device=0,1"' --network none --shm-size=16g --entrypoint bash \
    -v <split>:/data:ro -v <out>:/result zaic2026_datamate_<team>:final /code/predict.sh
```

- Without `--entrypoint`, the image's entrypoint `/code/entry.sh` gives the same run: `docker run ... IMAGE`,
  `IMAGE /code/predict.sh` and `IMAGE bash /code/predict.sh` all answer the split; `docker run -it IMAGE /bin/bash`
  opens a shell.
- `<split>` uses the public-test layout: `questions.jsonl`, `rulebook.md`, `calendar.csv`, `data/<business_id>/`.
- `/code/predict.sh` starts vLLM and answers every question. The server uses the first setting that starts and
  answers a test request:
  1. `tp`: bf16, tensor parallel over all GPUs, NCCL 2.27.3 from `/code/nccl`, no custom all-reduce.
  2. `tp_eager`: the same with the base image's NCCL, no CUDA graphs.
  3. `fp8`: weights quantized to FP8 at load time, on GPU 0 alone (16 GB). No inter-GPU communication at all.

  The setting used and the first error lines of every failed one are printed and kept in `/result/logs/_predict.log`.
  If the server stops during the run, the questions it left unanswered are asked again with the next setting.
- Each answer is appended to `/result/submission.jsonl` as soon as its shop's question is done. If the run is stopped
  early, the answers already written stay valid.
- Logs go to `/result/logs/`:
  - `<id>.json` for each question: final answer, elapsed time, every sample's generated code and its execution output.
  - `full/<id>.json.gz`: complete prompts and replies.
  - `_vllm.log` and `_predict.log`.
- Fully offline. `/data` is only read. Temporary files go to `/tmp`.
- The public test (1000 questions) takes about 30 minutes on one RTX PRO 6000. The 6-hour limit leaves a wide margin.

## Layout

| Path | Content |
|---|---|
| `/code/predict.sh` | entry point (all runtime settings live in it) |
| `/code/solution/` | inference code: `predict.py`, package `datamate/` (loader, prompts, sandbox, voting), `scripts/` (incl. training) |
| `/code/models/llm/` | merged Qwen3-14B + s14o weights |
| `/code/pydeps/` | pinned Python packages added to the vLLM base image (python-calamine, pandas 2.3.2, openpyxl) |
| `/code/nccl/` | NCCL 2.27.3 (`nvidia-nccl-cu12`), preloaded by the `tp` setting in place of the base image's 2.26.2 |
| `/code/training_code/` | how the adapter was trained: recipe, teacher runs, the adapter itself |
| `/code/BUILD_INFO.json` | git commit of the code in this image |

Base image: `vllm/vllm-openai:v0.10.1.1`, the one the guideline suggests. It is built for CUDA 12.8, so it runs on the
reference machine's driver.

## Training (how `s14o` was made)

The recipe is in `/code/training_code/README.md`. In short:
1. The teacher was Qwen3.8-27B (FP8). It was used **only offline, at training time**, and never at inference. It
   answered the training split. Its correct programs were kept (`teacher_runs/`).
2. `solution/scripts/sft_data.py` turned them into 7244 chat examples (2 per question). This left 4181 examples after
   the 10 held-out shops were removed.
3. `solution/scripts/sft_train.py` trained a LoRA on Qwen3-14B: r=32, alpha=64, all attention + MLP projections,
   lr 1e-4, 1 epoch, bf16.
4. `solution/scripts/merge_lora.py` merged it into the base weights.

Only the provided training data was used. Public and private test data were not used for training.
