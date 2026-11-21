#!/usr/bin/env bash
# Organizers' entry point. Reads the test split from /data and writes /result/submission.jsonl plus /result/logs/.
# Organizers' command (Docker guideline): docker run --rm --gpus '"device=0,1"' --network none --shm-size=16g \
#     --entrypoint bash -v <split>:/data:ro -v <out>:/result zaic2026_datamate_<team>:final /code/predict.sh
# Runs fully offline: the model weights are inside the image at $MODEL_DIR. Every setting lives here, not in the image
# config, so `bash /code/predict.sh` behaves the same whatever entrypoint the container was started with.
#
# The vLLM server is started with the first setting of a ladder that comes up and answers a test request:
#   tp        bf16 weights split over all GPUs, NCCL 2.27.3 (/code/nccl) instead of the base image's 2.26.2, no custom
#             all-reduce (it needs GPU peer-to-peer, which RTX 5090 pairs lack)
#   tp_eager  bf16 over all GPUs, the base image's NCCL, no CUDA graphs and no torch.compile
#   (both tp settings use vLLM's own worker processes: left to choose, vLLM picks Ray when it counts fewer GPUs than
#   the tensor-parallel size, and Ray failed in the 2026-11-13 Colab test on socket.gethostbyname("localhost"))
#   bf16      bf16 on one GPU (machines with one large GPU)
#   fp8       weights quantized to FP8 when loaded, on GPU 0 alone: 16 GB, so it fits one 32 GB card, and no NCCL at all
# A server that stops during the run, or gives no new answer for 30 minutes, is replaced by the next setting, which
# answers the questions left.
# The 2026-11-13 run on the organizers' 2 x RTX 5090 failed with tp=2 (bf16, base NCCL, custom all-reduce on); its
# log tail did not show the cause, so every failed setting now prints its first error lines.
set -u +m                                       # no job control: setsid below keeps the server's pid
CODE=${CODE:-/code}
DATA=${DATA:-/data}; RESULT=${RESULT:-/result}
MODEL_DIR=${MODEL_DIR:-$CODE/models/llm}
NGPU=$(nvidia-smi -L 2>/dev/null | wc -l)
TP=${TP:-$NGPU}; [ "$TP" -ge 1 ] || TP=1
if [ -z "${ATTEMPTS:-}" ]; then
  if [ "$TP" -ge 2 ]; then ATTEMPTS="tp tp_eager fp8"; else ATTEMPTS="bf16 fp8"; fi
fi
STARTUP_LIMIT=${STARTUP_LIMIT:-900}             # seconds for one setting to load the weights and answer a test request
NEW_NCCL=$CODE/nccl/nvidia/nccl/lib/libnccl.so.2
mkdir -p "$RESULT/logs"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
# --network none leaves only the loopback interface: point NCCL, gloo and vLLM at it instead of letting them search
export NCCL_P2P_DISABLE=${NCCL_P2P_DISABLE:-1} NCCL_IB_DISABLE=1 NCCL_SOCKET_IFNAME=${NCCL_SOCKET_IFNAME:-lo} \
    GLOO_SOCKET_IFNAME=${GLOO_SOCKET_IFNAME:-lo} VLLM_HOST_IP=127.0.0.1 NCCL_DEBUG=${NCCL_DEBUG:-WARN}
# vLLM 0.10.1.1 on Blackwell (sm_120): the default FlashAttention backend and FlashInfer degenerate under load (58 % of
# generations ran to the token cap repeating text, 2026-11-11 Colab RTX PRO 6000); the Triton backend answers correctly
export VLLM_ATTENTION_BACKEND=${VLLM_ATTENTION_BACKEND:-TRITON_ATTN_VLLM_V1}
export PYTHONPATH="$CODE/pydeps${PYTHONPATH:+:$PYTHONPATH}"   # python-calamine, pandas, openpyxl pinned at build time

log() { echo "[predict] $(date -u +%FT%TZ) $*" | tee -a "$RESULT/logs/_predict.log"; }
log "data=$DATA result=$RESULT model=$MODEL_DIR gpus=$NGPU tp=$TP settings: $ATTEMPTS"
cat "$CODE/BUILD_INFO.json" >> "$RESULT/logs/_predict.log" 2>/dev/null
nvidia-smi --query-gpu=index,name,memory.used,memory.total,driver_version --format=csv,noheader 2>&1 \
    | sed 's/^/[gpu] /' | tee -a "$RESULT/logs/_predict.log"

VLLM=
stop_vllm() {                                   # the server and its workers share one process group (setsid)
  [ -n "$VLLM" ] || return 0
  kill -TERM -- "-$VLLM" 2>/dev/null
  for _ in $(seq 1 30); do kill -0 "$VLLM" 2>/dev/null || break; sleep 1; done
  kill -KILL -- "-$VLLM" 2>/dev/null; wait "$VLLM" 2>/dev/null
  VLLM=; sleep 5                                # let the driver release the GPU memory
}
why() {                                         # the first error lines of a failed setting's log, where the cause is
  log "setting $1 failed: $2. First error lines of logs/_vllm_$1.log:"
  grep -E 'Error|ERROR|error:|Exception|NCCL WARN|CUDA|out of memory' "$RESULT/logs/_vllm_$1.log" \
      | grep -vE 'File "|\^\^\^' | head -30 | cut -c1-400 | tee -a "$RESULT/logs/_predict.log"
}
serve() {                                       # serve <setting> VAR=value... -- <vLLM flags>
  local name=$1 envs=() t=0; shift
  while [ "$1" != "--" ]; do envs+=("$1"); shift; done; shift
  log "starting vLLM, setting $name: ${envs[*]} $*"
  setsid env "${envs[@]}" python3 -m vllm.entrypoints.openai.api_server --model "$MODEL_DIR" \
      --served-model-name datamate --max-model-len 32768 --seed 0 --enable-prefix-caching \
      --host 127.0.0.1 --port 8000 "$@" > "$RESULT/logs/_vllm_$name.log" 2>&1 &
  VLLM=$!
  until curl -sf 127.0.0.1:8000/v1/models >/dev/null; do
    kill -0 "$VLLM" 2>/dev/null || { why "$name" "the server exited"; VLLM=; return 1; }
    [ "$t" -lt "$STARTUP_LIMIT" ] || { why "$name" "not ready after ${STARTUP_LIMIT}s"; stop_vllm; return 1; }
    sleep 5; t=$((t + 5))
  done
  # one short request: a server that is up but hangs or crashes on its first forward pass is no use
  curl -sf -m 300 127.0.0.1:8000/v1/chat/completions -H 'Content-Type: application/json' \
      -d '{"model":"datamate","messages":[{"role":"user","content":"1+1=?"}],"max_tokens":8,"temperature":0}' \
      >/dev/null || { why "$name" "the test request failed"; stop_vllm; return 1; }
  log "vLLM ready, setting $name, after ${t}s"
}
start() {
  case $1 in
    tp)       local pre=(NCCL_DEBUG="$NCCL_DEBUG")
              [ -e "$NEW_NCCL" ] && pre=(LD_PRELOAD="$NEW_NCCL" VLLM_NCCL_SO_PATH="$NEW_NCCL")
              serve tp "${pre[@]}" -- --tensor-parallel-size "$TP" --distributed-executor-backend mp \
                  --disable-custom-all-reduce --gpu-memory-utilization 0.90 ;;
    tp_eager) serve tp_eager NCCL_DEBUG="$NCCL_DEBUG" -- --tensor-parallel-size "$TP" \
                  --distributed-executor-backend mp --disable-custom-all-reduce --enforce-eager \
                  --gpu-memory-utilization 0.90 ;;
    bf16)     serve bf16 CUDA_VISIBLE_DEVICES=0 -- --tensor-parallel-size 1 --gpu-memory-utilization 0.90 ;;
    fp8)      serve fp8 CUDA_VISIBLE_DEVICES=0 -- --tensor-parallel-size 1 --quantization fp8 \
                  --gpu-memory-utilization "${FP8_UTIL:-0.90}" ;;
    *)        log "unknown setting $1"; return 1 ;;
  esac
}
answer() {
  (cd "$CODE/solution" && DATAMATE_LLM_URL=http://127.0.0.1:8000/v1 DATAMATE_MODEL=datamate \
    DATAMATE_NO_THINK=${DATAMATE_NO_THINK:-1} python3 predict.py --split "$DATA" --out "$RESULT" \
    --cache /tmp/datamate_cache --samples "${SAMPLES:-6}" --min-votes "${MIN_VOTES:-3}" --workers "${WORKERS:-32}" \
    --early-stop --select "${SELECT:-split}" --lone ${CAPS:---caps} ${FULL_LOG:---full-log} ${VILEX:---vilex} \
    ${VILEX2:---vilex2} ${STRUCTURE:-} ${ZERO_UNANIMOUS:---zero-unanimous} ${ABSTAIN_UNREAD:---abstain-unread} \
    --abstain-rule-mismatch "${RULE_MISMATCH:-0.5}")
}
watchdog() {          # a server that stops answering (a collective that never returns) is killed; the ladder moves on
  local last=-1 n idle=0 poll=${IDLE_POLL:-60}
  while sleep "$poll"; do
    n=$(wc -l < "$RESULT/submission.jsonl" 2>/dev/null || echo 0)
    if [ "$n" != "$last" ]; then last=$n; idle=0; else idle=$((idle + poll)); fi
    if [ "$idle" -ge "${IDLE_LIMIT:-1800}" ]; then
      log "no new answer for ${idle}s: stopping the server"; kill -KILL -- "-$1" 2>/dev/null; return
    fi
  done
}
forget_errors() {     # answers written as abstain because the server was gone: removed, so the next setting asks again
  python3 - "$RESULT" <<'EOF'
import json, os, sys
out = sys.argv[1]
path, keep, n = os.path.join(out, "submission.jsonl"), [], 0
for line in open(path, encoding="utf-8"):
    try:
        rec = json.loads(line)
        with open(os.path.join(out, "logs", rec["id"] + ".json"), encoding="utf-8") as f:
            failed = "error" in json.load(f)
    except (OSError, ValueError, KeyError):
        failed = False
    if failed:
        n += 1
    else:
        keep.append(line)
with open(path, "w", encoding="utf-8") as f:
    f.writelines(keep)
print(f"[predict] {n} answers lost to the stopped server will be asked again", flush=True)
EOF
}

STATUS=1; USED=; DIED=
for a in $ATTEMPTS; do
  start "$a" || continue
  [ -n "$DIED" ] && forget_errors
  USED="$USED $a"
  watchdog "$VLLM" & WD=$!
  answer; STATUS=$?
  kill "$WD" 2>/dev/null; wait "$WD" 2>/dev/null
  kill -0 "$VLLM" 2>/dev/null && { stop_vllm; DIED=; break; }
  why "$a" "the server stopped during the run"; VLLM=; DIED=1; STATUS=1
done
[ -n "$USED" ] || log "no vLLM setting started"
log "done, exit $STATUS, settings used:${USED:- none}, $(wc -l < "$RESULT/submission.jsonl" 2>/dev/null) answers"
exit $STATUS
