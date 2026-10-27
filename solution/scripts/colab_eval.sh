#!/usr/bin/env bash
# Evaluate one or more models on a train sample on a Colab GPU with vLLM.
#   bash solution/scripts/colab_eval.sh <tag> <per_biz> <model> [<model> ...]
# Results: runs/<tag>_<model-short>/{submission.jsonl,logs/,score.txt}
set -u
TAG=$1; PER_BIZ=$2; shift 2
cd "$(dirname "$0")/../.."
pip install -q vllm python-calamine openai >/dev/null 2>&1
for MODEL in "$@"; do
  SHORT=$(basename "$MODEL")
  echo "[eval] serving $MODEL"
  python -m vllm.entrypoints.openai.api_server --model "$MODEL" --max-model-len 32768 --port 8000 \
      --gpu-memory-utilization 0.90 --seed 0 --enable-prefix-caching > "/tmp/vllm_$SHORT.log" 2>&1 &
  PID=$!
  for i in $(seq 1 180); do curl -sf localhost:8000/v1/models >/dev/null && break; sleep 5; done
  curl -sf localhost:8000/v1/models >/dev/null || { echo "[eval] server failed"; tail -40 "/tmp/vllm_$SHORT.log"; kill $PID; continue; }
  OUT=runs/${TAG}_${SHORT}
  (cd solution && DATAMATE_LLM_URL=http://localhost:8000/v1 DATAMATE_MODEL="$MODEL" DATAMATE_NO_THINK=1 \
      python predict.py --split ../train/train --out ../$OUT --cache /tmp/dm_cache --per-biz "$PER_BIZ" --seed 7 \
      && python -m datamate.score ../train/train/answers.jsonl ../$OUT/submission.jsonl --only-submitted \
      --questions ../train/train/questions.jsonl | tee ../$OUT/score.txt)
  kill $PID; wait $PID 2>/dev/null; sleep 5
done
