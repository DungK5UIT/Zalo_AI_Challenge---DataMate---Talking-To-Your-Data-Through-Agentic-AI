#!/usr/bin/env bash
# P4 on a Colab GPU: continue-train s14o -> s14x on old + synthetic examples, then evaluate with the submission
# configuration on the requested splits (same flags as colab_sft.sh: --vilex2 --abstain-unread).
#   MODE=preflight|smoke|full OUT_TAG=s14x_smoke EVAL="hard ho sealed" bash tools/xuong/colab_s14x.sh
#   MODE=baseline [ADAPTER=models/adapters/<x>/adapter]: no training, merge that adapter (default s14o) and evaluate it
# Xưởng v2 (RFT): OLD / NEW / DEV override the training files (e.g. NEW=work/xuong/sft_rft_v2.jsonl); EVAL=trainsyn makes the
# student sit work/xuong/corpus/splits/train_syn with full logs for tools/xuong/harvest.py
# Inputs staged under the competition dir: work/xuong/sft_old.jsonl, work/xuong/sft_syn.jsonl, work/xuong/sft_dev_*.jsonl,
# models/adapters/s14o/adapter, work/xuong/corpus/splits/<name> (synthetic DataMate-style split dirs).
# SFT_ARGS: extra sft_continue.py arguments (steps/lr/old-share). EVAL_ARGS: predict.py flags (default as colab_sft.sh).
set -u
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
pip install -q -U vllm transformers peft python-calamine openai >/dev/null 2>&1
pip uninstall -y -q torchao >/dev/null 2>&1
HOLDOUT=${HOLDOUT:-biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130}
MODE=${MODE:-smoke}
OUT_TAG=${OUT_TAG:-s14x_$MODE}
RUN="runs/sft_${OUT_TAG}"
mkdir -p "$RUN"
case $MODE in
  preflight) extra="--preflight --steps 1" ;;
  smoke) extra="--steps ${STEPS:-100} --eval-every 25" ;;
  full) extra="--steps ${STEPS:-300} --eval-every 50" ;;
  baseline) extra="" ;;   # no training: merge ADAPTER (default s14o: the P5 comparator) and evaluate it on the same splits
esac
[ "$MODE" = baseline ] && python solution/scripts/merge_lora.py --base "${STUDENT:-Qwen/Qwen3-14B}" \
    --adapter "${ADAPTER:-models/adapters/s14o/adapter}" --out /tmp/student 2>&1 | tee "$RUN/train.log"
[ "$MODE" = baseline ] || python -u tools/xuong/sft_continue.py --base "${STUDENT:-Qwen/Qwen3-14B}" --adapter models/adapters/s14o/adapter \
    --old ${OLD:-work/xuong/sft_old.jsonl} --new ${NEW:-work/xuong/sft_syn.jsonl} \
    --dev ${DEV:-work/xuong/sft_dev_old.jsonl work/xuong/sft_dev_comp.jsonl work/xuong/sft_dev_occ.jsonl} \
    --exclude "$HOLDOUT" --out "$RUN/adapter" --merged /tmp/student --manifest "$RUN/manifest.json" \
    $extra ${SFT_ARGS:-} 2>&1 | tee "$RUN/train.log" | grep --line-buffered -vE "it/s|s/it" || true
[ "$MODE" = preflight ] && exit 0
[ -f /tmp/student/config.json ] || { echo "[s14x] training failed or stopped"; exit 1; }
python solution/scripts/merge_lora.py --count /tmp/student | tee "$RUN/param_count.txt"
cd "$ROOT"
python - "$HOLDOUT" <<'EOF'
import json, os, shutil, sys
keep = set(sys.argv[1].split(","))
os.makedirs("train_ho/data", exist_ok=True)
for f in ("calendar.csv", "rulebook.md"):
    shutil.copy(os.path.join("train/train", f), "train_ho")
with open("train/train/questions.jsonl", encoding="utf-8") as f, open("train_ho/questions.jsonl", "w", encoding="utf-8") as g:
    g.writelines(l for l in f if json.loads(l)["business_id"] in keep)
for b in keep:
    if not os.path.exists(os.path.join("train_ho/data", b)):
        shutil.copytree(os.path.join("train/train/data", b), os.path.join("train_ho/data", b))
EOF
for e in ${EVAL:-hard ho sealed}; do
  extra=""
  case $e in
    hard) split=../train/train; extra="--ids ../work/hardset_v1_ids.json" ;;
    ho) split=../train_ho ;;
    sealed) split=../work/xuong/corpus/splits/sealed_syn ;;
    tv) split=../work/tiengviet/suite ;;                                     # Vietnamese robustness suite (P5 gate)
    hosmall) split=../train_ho; extra="--ids ../work/xuong_smoke_ids.json" ;;  # 200 holdout questions: smoke sanity
    trainsyn) split=../work/xuong/corpus/splits/train_syn ;;                 # Xưởng v2 harvest: the student sits the train set
    devocc) split=../work/xuong/corpus/splits/dev_unseen_occupation ;;
    devproj) split=../work/xuong/corpus/splits/dev_unseen_projection ;;
    devcomp) split=../work/xuong/corpus/splits/dev_unseen_composition ;;
    devsurf) split=../work/xuong/corpus/splits/dev_unseen_surface ;;
    public) split=../public_test/public_test ;;
    *) echo "[s14x] unknown eval $e"; continue ;;
  esac
  MODEL=/tmp/student GEN_SPLIT=$split GEN_OUT="../runs/${OUT_TAG}_$e" \
      GEN_ARGS="--min-votes 3 --select split --lone --caps --zero-unanimous ${EVAL_ARGS---vilex2 --abstain-unread} $extra" bash solution/scripts/colab_e2.sh
done
