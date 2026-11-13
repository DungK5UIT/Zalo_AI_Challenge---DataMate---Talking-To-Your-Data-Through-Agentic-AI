#!/bin/bash
# predict.sh ladder test with a mock vLLM: run.sh <case> <MOCK_OK> [extra env...]
M=$(cd "$(dirname "$0")" && pwd)
chmod +x "$M/bin/python3" "$M/bin/nvidia-smi"
case_=$1; ok=$2; shift 2
W=/tmp/pmock_$case_; rm -rf "$W"; mkdir -p "$W/code/solution" "$W/code/nccl/nvidia/nccl/lib" "$W/result"
touch "$W/code/nccl/nvidia/nccl/lib/libnccl.so.2"
echo "===== case $case_ (works: $ok) $*"
env PATH="$M/bin:$PATH" MOCK_DIR="$M" MOCK_OK="$ok" CODE="$W/code" DATA=/tmp RESULT="$W/result" STARTUP_LIMIT=10 "$@" \
    bash "$PREDICT" ; echo "exit=$? answers=$(wc -l < "$W/result/submission.jsonl" 2>/dev/null)"
pgrep -f "mock_vllm_server.py|sleep 1000" && echo "LEFTOVER SERVER"; pkill -f mock_vllm_server.py; pkill -f "sleep 1000"; true
