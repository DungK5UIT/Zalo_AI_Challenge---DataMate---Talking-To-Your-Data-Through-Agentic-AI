#!/usr/bin/env bash
# Download the LLM weights once on the build machine; the Docker image copies them in (no network at run time).
#   bash solution/scripts/download_model.sh [Qwen/Qwen3-14B] [models/llm]
set -eu
MODEL=${1:-Qwen/Qwen3-14B}; DEST=${2:-models/llm}
pip install -q "huggingface_hub>=0.23"
huggingface-cli download "$MODEL" --local-dir "$DEST" --exclude "*.pth" "original/*"
echo "weights of $MODEL in $DEST"
