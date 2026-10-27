#!/usr/bin/env bash
# Evaluate one or more models on a train sample on a Colab GPU with vLLM.
#   bash solution/scripts/colab_eval.sh <tag> <per_biz> <model> [<model> ...]
# Env: SAMPLES (code samples per question, default 1), WORKERS (parallel questions, default 8),
#      PUBLIC=1 also answers the whole public test (needs public_test/public_test next to train/).
# Results: runs/<tag>_<model-short>/{submission.jsonl,logs/,score.txt[,vote_sweep.txt]}
#          runs/<tag>_<model-short>_public/{submission.jsonl,logs/}
set -u
TAG=$1; PER_BIZ=$2; shift 2
SAMPLES=${SAMPLES:-1}; WORKERS=${WORKERS:-8}; PUBLIC=${PUBLIC:-0}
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
  export DATAMATE_LLM_URL=http://localhost:8000/v1 DATAMATE_MODEL="$MODEL" DATAMATE_NO_THINK=1
  OUT=runs/${TAG}_${SHORT}
  (cd solution && python predict.py --split ../train/train --out ../$OUT --cache /tmp/dm_cache --per-biz "$PER_BIZ" \
      --seed 7 --samples "$SAMPLES" --workers "$WORKERS" \
      && python -m datamate.score ../train/train/answers.jsonl ../$OUT/submission.jsonl --only-submitted \
      --questions ../train/train/questions.jsonl | tee ../$OUT/score.txt \
      && python scripts/vote_sweep.py ../train/train/answers.jsonl ../$OUT | tee ../$OUT/vote_sweep.txt)
  if [ "$PUBLIC" = "1" ]; then
    (cd solution && python predict.py --split ../public_test/public_test --out ../${OUT}_public \
        --cache /tmp/dm_cache --samples "$SAMPLES" --workers "$WORKERS")
  fi
  kill $PID; wait $PID 2>/dev/null; sleep 5
done
