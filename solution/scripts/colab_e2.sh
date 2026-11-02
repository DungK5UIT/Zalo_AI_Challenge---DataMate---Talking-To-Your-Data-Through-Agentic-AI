#!/usr/bin/env bash
# Experiment E2 on a Colab GPU: serve Qwen3-14B as colab_eval.sh does, optionally generate a run, then re-decide
# runs with the answer selector twice (r1, r2: the determinism check).
#   GEN_SPLIT=../train_ho GEN_OUT=../runs/e2ho SHARD=0/2 \
#   SELECT="../train_ho|../runs/e2ho_0|6|3|../runs/e2sel_ho_0" bash solution/scripts/colab_e2.sh
# GEN_ARGS: extra predict.py arguments (e.g. "--min-votes 3 --select split --lone").
# MODEL: Hugging Face id to serve (default Qwen/Qwen3-14B); VLLM_ARGS: extra vLLM server arguments.
# THINK=1: let the model reason before answering (DATAMATE_MAX_TOKENS sets the budget); SAMPLES: default 6.
# SELECT: space-separated "split|run,run|samples|min_votes|out[|contexts.json]" items (paths relative to solution/).
set -u
cd "$(dirname "$0")/../.."
pip install -q -U vllm transformers python-calamine openai >/dev/null 2>&1
pip list 2>/dev/null | grep -iE "^(vllm|torch|transformers) " | tr "
" " "; echo
MODEL=${MODEL:-Qwen/Qwen3-14B}
python -m vllm.entrypoints.openai.api_server --model "$MODEL" --served-model-name "$MODEL" \
    --max-model-len 32768 --port 8000 --gpu-memory-utilization 0.92 --seed 0 --enable-prefix-caching ${VLLM_ARGS:-} \
    > /tmp/vllm_e2.log 2>&1 &
PID=$!
for i in $(seq 1 360); do curl -sf localhost:8000/v1/models >/dev/null && break; kill -0 $PID 2>/dev/null || break; sleep 5; done   # a dead server fails fast
curl -sf localhost:8000/v1/models >/dev/null || { echo "[e2] server failed"; pip list 2>/dev/null | grep -iE "^(vllm|torch|transformers) "
    grep -iE "error|exception|unsupported|out of memory" /tmp/vllm_e2.log | grep -v "^ *File" | head -40; tail -40 /tmp/vllm_e2.log; exit 1; }
export DATAMATE_LLM_URL=http://localhost:8000/v1 DATAMATE_MODEL="$MODEL"
[ "${THINK:-0}" = 1 ] || export DATAMATE_NO_THINK=1
cd solution
if [ -n "${GEN_SPLIT:-}" ]; then
  python predict.py --split "$GEN_SPLIT" --out "$GEN_OUT" --cache /tmp/dm_cache --samples "${SAMPLES:-6}" --workers 16 \
      --full-log ${GEN_ARGS:-} ${SHARD:+--shard $SHARD} || echo "[e2] generation exit $?"
fi
for spec in ${SELECT:-}; do
  IFS='|' read -r split runs samples mv out ctx <<< "$spec"
  for r in 1 2; do
    echo "[e2] select $out r$r"
    python scripts/select_eval.py --split "$split" --runs ${runs//,/ } --samples "$samples" --min-votes "$mv" \
        --out "${out}_r$r" --cache /tmp/dm_cache --workers 16 ${ctx:+--contexts "$ctx"} || echo "[e2] select exit $?"
  done
done
kill $PID; wait $PID 2>/dev/null
