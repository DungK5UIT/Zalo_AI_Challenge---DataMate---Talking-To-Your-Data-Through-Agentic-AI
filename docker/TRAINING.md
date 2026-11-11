# Training the student adapter `s14o`

All scripts are in `/code/solution/scripts/`. Training ran on one Colab RTX PRO 6000 (96 GB). It took about 8 hours,
from 2026-11-01 23:35 to 2026-11-02 07:40 (Vietnam time).

| Folder | Content |
|---|---|
| `teacher_runs/` | Qwen3.8-27B-FP8 runs on the training split, one log per question with its programs: `t38_0`, `t38_1`, `t31_train`, `pub31_hard`, `pub28_hard_all` (the last two are the 426-question hard subset of train) |
| `adapter_s14o/` | the trained LoRA (`adapter_model.safetensors`, `adapter_config.json`), `train.log`, `data_counts.txt`, `SHA256SUMS` |

## Recipe

```
cd /code/solution
pip install peft                       # the only package training adds to the image
# 1. chat examples from the teacher's correct programs (2 per question), prompts built by the inference code
python scripts/sft_data.py <train split> ../training_code/teacher_runs/t38_0 ../training_code/teacher_runs/t38_1 \
    ../training_code/teacher_runs/t31_train ../training_code/teacher_runs/pub31_hard \
    ../training_code/teacher_runs/pub28_hard_all --per-question 2 --out /tmp/sft.jsonl --cache /tmp/dm_cache
# 2. LoRA on Qwen3-14B (held-out shops excluded)
python scripts/sft_train.py --data /tmp/sft.jsonl --model Qwen/Qwen3-14B --out /tmp/student \
    --exclude biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130 \
    --adapter-out /tmp/adapter --epochs 1
# 3. merge into plain weights for vLLM (prints the parameter count, checks the 15B cap)
python scripts/merge_lora.py --base Qwen/Qwen3-14B --adapter /tmp/adapter --out /code/models/llm
```

`scripts/colab_sft.sh` is the exact wrapper used on Colab. Apart from `--epochs 1`, the defaults of `sft_train.py`
are the settings used:
- LoRA r=32, alpha=64, dropout 0
- targets: q, k, v, o, gate, up, down projections
- lr 1e-4, gradient accumulation 16, 1 epoch (262 steps)
- max length 28000, bf16, seed 0

The data had 7244 examples. Removing the held-out shops left 4181, with per-shop counts in `adapter_s14o/data_counts.txt`.

The prompts depend on the inference code. Rebuilding with today's code therefore gives prompts slightly different from
the ones used at commit ea9659f. The shipped weights are the adapter in `adapter_s14o/` (sha256 in `SHA256SUMS`).
