#!/usr/bin/env bash
# Organizers' entry point. Reads the test split from /data and writes /result/submission.jsonl plus /result/logs/.
# Organizers' command (Docker guideline): docker run --rm --gpus '"device=0,1"' --network none --shm-size=16g \
#     --entrypoint bash -v <split>:/data:ro -v <out>:/result zaic2026_datamate_<team>:final /code/predict.sh
# Runs fully offline: the model weights are inside the image at $MODEL_DIR. Every setting lives here, not in the image
# config, so `bash /code/predict.sh` behaves the same whatever entrypoint the container was started with.
set -u
CODE=${CODE:-/code}
DATA=${DATA:-/data}; RESULT=${RESULT:-/result}
MODEL_DIR=${MODEL_DIR:-$CODE/models/llm}
TP=${TP:-$(nvidia-smi -L 2>/dev/null | wc -l)}; [ "$TP" -ge 1 ] || TP=1
mkdir -p "$RESULT/logs"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
export NCCL_P2P_DISABLE=${NCCL_P2P_DISABLE:-1}        # RTX 5090 pairs have no peer-to-peer link
# vLLM 0.10.1.1 on Blackwell (sm_120): the default FlashAttention backend and FlashInfer degenerate under load (58 % of
# generations ran to the token cap repeating text, 2026-11-11 Colab RTX PRO 6000); the Triton backend answers correctly
export VLLM_ATTENTION_BACKEND=${VLLM_ATTENTION_BACKEND:-TRITON_ATTN_VLLM_V1}
export PYTHONPATH="$CODE/pydeps${PYTHONPATH:+:$PYTHONPATH}"   # python-calamine, pandas, openpyxl pinned at build time
echo "[predict] $(date -u +%FT%TZ) data=$DATA result=$RESULT model=$MODEL_DIR tp=$TP" | tee "$RESULT/logs/_predict.log"
cat "$CODE/BUILD_INFO.json" >> "$RESULT/logs/_predict.log" 2>/dev/null

python3 -m vllm.entrypoints.openai.api_server --model "$MODEL_DIR" --served-model-name datamate \
    --tensor-parallel-size "$TP" --max-model-len 32768 --gpu-memory-utilization 0.90 --seed 0 \
    --enable-prefix-caching --host 127.0.0.1 --port 8000 > "$RESULT/logs/_vllm.log" 2>&1 &
VLLM=$!
for i in $(seq 1 360); do
  curl -sf 127.0.0.1:8000/v1/models >/dev/null && break
  kill -0 $VLLM 2>/dev/null || break          # a dead server fails fast instead of waiting 30 minutes
  sleep 5
done
curl -sf 127.0.0.1:8000/v1/models >/dev/null || { echo "[predict] vLLM did not start"; tail -50 "$RESULT/logs/_vllm.log"; exit 1; }
echo "[predict] $(date -u +%FT%TZ) vLLM ready" | tee -a "$RESULT/logs/_predict.log"

cd "$CODE/solution"
DATAMATE_LLM_URL=http://127.0.0.1:8000/v1 DATAMATE_MODEL=datamate DATAMATE_NO_THINK=${DATAMATE_NO_THINK:-1} \
    python3 predict.py --split "$DATA" --out "$RESULT" --cache /tmp/datamate_cache \
    --samples "${SAMPLES:-6}" --min-votes "${MIN_VOTES:-3}" --workers "${WORKERS:-32}" --early-stop \
    --select "${SELECT:-split}" --lone ${CAPS:---caps} ${FULL_LOG:---full-log} ${VILEX:---vilex} ${VILEX2:---vilex2} ${STRUCTURE:-} \
    ${ZERO_UNANIMOUS:---zero-unanimous} ${ABSTAIN_UNREAD:---abstain-unread}
STATUS=$?
echo "[predict] $(date -u +%FT%TZ) done, exit $STATUS, $(wc -l < "$RESULT/submission.jsonl" 2>/dev/null) answers" | tee -a "$RESULT/logs/_predict.log"
kill $VLLM; wait $VLLM 2>/dev/null
exit $STATUS
