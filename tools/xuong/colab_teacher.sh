#!/usr/bin/env bash
# Xưởng v2 job B: the 27B teacher (FP8) sits the train_syn questions no student sample got right
# (work/xuong/rft_zero_ids.json from tools/xuong/harvest.py), same prompt and flags as predict.sh, full logs.
#   bash tools/xuong/colab_teacher.sh            # TEACHER=<hf id> / SPLIT / IDS / OUT override
set -u
cd "$(dirname "$0")/../.."
export MODEL=${TEACHER:-Qwen/Qwen3.8-27B-FP8}
export VLLM_ARGS='--limit-mm-per-prompt {"image":0,"video":0}'
export GEN_SPLIT=${SPLIT:-../work/xuong/corpus/splits/train_syn}
export GEN_OUT=${OUT:-../runs/v2t_trainsyn}
export GEN_ARGS="--min-votes 3 --select split --lone --caps --zero-unanimous --vilex2 --abstain-unread --ids ${IDS:-../work/xuong/rft_zero_ids.json}"
bash solution/scripts/colab_e2.sh
