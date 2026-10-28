#!/usr/bin/env bash
# Smoke test of the organizers' entry point (predict.sh) on a Colab GPU, as close to the Docker run as Colab allows:
# weights in a local directory, HF offline, /data-like split, /result-like output. Not a Docker test.
#   SMOKE_SPLIT=../smoke_split bash solution/scripts/colab_smoke.sh
set -u
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
pip install -q vllm python-calamine openai >/dev/null 2>&1
python -c "from huggingface_hub import snapshot_download as d; d('Qwen/Qwen3-14B', local_dir='/content/models/llm')" \
    >/dev/null 2>&1 || { echo "[smoke] download failed"; exit 1; }
mkdir -p "$ROOT/runs/smoke"
T0=$(date +%s)
# predict.sh runs `cd /app/solution`: point it at this checkout
sed "s#cd /app/solution#cd $ROOT/solution#" "$ROOT/predict.sh" > /tmp/predict_smoke.sh
DATA="$ROOT/${SMOKE_SPLIT#../}" RESULT="$ROOT/runs/smoke" MODEL_DIR=/content/models/llm bash /tmp/predict_smoke.sh
echo "[smoke] predict.sh exit $? after $(( $(date +%s) - T0 ))s"
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv
