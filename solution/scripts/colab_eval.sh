#!/usr/bin/env bash
# Evaluate one or more models on a train sample on a Colab GPU with vLLM.
#   bash solution/scripts/colab_eval.sh <tag> <per_biz> <model> [<model> ...]
# Env: SAMPLES (code samples per question, default 1), WORKERS (parallel questions, default 8),
#      EVAL_SEED picks the train sample (default 7), TRAIN=0 skips the train sample, THINK=1 lets Qwen3 reason first (8000 output tokens),
#      PUBLIC=1 also answers the public test (SHARD=i/n: only part i of n) (needs public_test/public_test next to train/).
# Results: runs/<tag>_<model-short>/{submission.jsonl,logs/,score.txt[,vote_sweep.txt]}
#          runs/<tag>_<model-short>_public/{submission.jsonl,logs/}
set -u
TAG=$1; PER_BIZ=$2; shift 2
SAMPLES=${SAMPLES:-1}; WORKERS=${WORKERS:-8}; PUBLIC=${PUBLIC:-0}; TRAIN=${TRAIN:-1}
cd "$(dirname "$0")/../.."
pip install -q vllm python-calamine openai >/dev/null 2>&1
# A 14B model in bf16 (~28 GB) does not fit a 24 GB L4. FP8 (15.4 GB) leaves only 1.7 GB of KV cache there,
# so small GPUs serve Qwen's official 4-bit AWQ checkpoint (~9.5 GB) instead. Final runs use bf16.
GPU_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
SMALL=0; [ "${GPU_MB:-0}" -lt 40000 ] && SMALL=1
echo "[eval] GPU memory ${GPU_MB} MiB, small=$SMALL"
for MODEL in "$@"; do
  SHORT=$(basename "$MODEL")
  SERVE=$MODEL; [ "$SMALL" = 1 ] && SERVE="$MODEL-AWQ"
  echo "[eval] serving $SERVE"
  # Longest prompt (rulebook + README + profile) is ~37k characters, about 14k tokens; 24k leaves room for a repair.
  python -m vllm.entrypoints.openai.api_server --model "$SERVE" --served-model-name "$MODEL" \
      --max-model-len $([ "${THINK:-0}" = "1" ] && echo 32768 || echo 24576) --port 8000 --gpu-memory-utilization 0.92 --seed 0 --enable-prefix-caching \
      > "/tmp/vllm_$SHORT.log" 2>&1 &
  PID=$!
  for i in $(seq 1 180); do curl -sf localhost:8000/v1/models >/dev/null && break; sleep 5; done
  curl -sf localhost:8000/v1/models >/dev/null || {
    echo "[eval] server failed"; grep -iE "[a-z]+error:|memory|kv cache" "/tmp/vllm_$SHORT.log" | tail -15
    kill $PID; continue; }
  export DATAMATE_LLM_URL=http://localhost:8000/v1 DATAMATE_MODEL="$MODEL"
  if [ "${THINK:-0}" = "1" ]; then export DATAMATE_MAX_TOKENS=8000; else export DATAMATE_NO_THINK=1; fi
  OUT=runs/${TAG}_${SHORT}
  [ "$TRAIN" = "1" ] && (cd solution && python predict.py --split ../train/train --out ../$OUT --cache /tmp/dm_cache --per-biz "$PER_BIZ" \
      --seed "${EVAL_SEED:-7}" --samples "$SAMPLES" --workers "$WORKERS" \
      && python -m datamate.score ../train/train/answers.jsonl ../$OUT/submission.jsonl --only-submitted \
      --questions ../train/train/questions.jsonl | tee ../$OUT/score.txt \
      && python scripts/vote_sweep.py ../train/train/answers.jsonl ../$OUT | tee ../$OUT/vote_sweep.txt)
  if [ "$PUBLIC" = "1" ]; then
    (cd solution && python predict.py --split ../public_test/public_test --out ../${OUT}_public${SHARD:+_${SHARD%/*}} \
        --cache /tmp/dm_cache --samples "$SAMPLES" --workers "$WORKERS" ${SHARD:+--shard $SHARD})
  fi
  kill $PID; wait $PID 2>/dev/null; sleep 5
done
