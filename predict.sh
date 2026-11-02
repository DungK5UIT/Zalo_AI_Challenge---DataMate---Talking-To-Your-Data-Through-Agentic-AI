#!/usr/bin/env bash
# Organizers' entry point: reads the test split from /data, writes /result/submission.jsonl and /result/logs/.
# Fully offline: the model weights are inside the image at $MODEL_DIR.
set -u
DATA=${DATA:-/data}; RESULT=${RESULT:-/result}
MODEL_DIR=${MODEL_DIR:-/models/llm}
TP=${TP:-$(nvidia-smi -L 2>/dev/null | wc -l)}; [ "$TP" -ge 1 ] || TP=1
mkdir -p "$RESULT/logs"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1

python3 -m vllm.entrypoints.openai.api_server --model "$MODEL_DIR" --served-model-name datamate \
    --tensor-parallel-size "$TP" --max-model-len 32768 --gpu-memory-utilization 0.90 --seed 0 \
    --enable-prefix-caching --port 8000 > "$RESULT/logs/_vllm.log" 2>&1 &
VLLM=$!
for i in $(seq 1 360); do curl -sf localhost:8000/v1/models >/dev/null && break; sleep 5; done
curl -sf localhost:8000/v1/models >/dev/null || { echo "vLLM did not start"; tail -50 "$RESULT/logs/_vllm.log"; exit 1; }

cd /app/solution
DATAMATE_LLM_URL=http://localhost:8000/v1 DATAMATE_MODEL=datamate DATAMATE_NO_THINK=${DATAMATE_NO_THINK:-1} \
    python3 predict.py --split "$DATA" --out "$RESULT" --cache /tmp/datamate_cache \
    --samples "${SAMPLES:-6}" --min-votes "${MIN_VOTES:-3}" --workers "${WORKERS:-32}" --early-stop \
    --select "${SELECT:-split}" --lone ${CAPS:---caps} ${FULL_LOG:---full-log} ${VILEX:---vilex} ${VILEX2:---vilex2} ${STRUCTURE:-} \
    ${ZERO_UNANIMOUS:---zero-unanimous} ${ABSTAIN_UNREAD:---abstain-unread}
STATUS=$?
kill $VLLM; wait $VLLM 2>/dev/null
exit $STATUS
