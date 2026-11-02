#!/usr/bin/env bash
# Distillation on a Colab GPU: build fine-tuning data from a teacher's runs on the training split, LoRA-tune the
# student, then run the merged student on the held-out shops and on the public test with colab_e2.sh.
#   TEACHER="../teacher/t38_0 ../teacher/t38_1" STUDENT=Qwen/Qwen3-14B OUT_TAG=s14 bash solution/scripts/colab_sft.sh
# HOLDOUT: shops kept out of training and answered after it (the 10 pre-registered held-out shops by default).
# SFT_ARGS: extra sft_train.py arguments. EVAL: "hard ho public" (default) or any subset; the evals use the
# submission configuration (6 samples @ 3 votes, split-vote selector, lone, caps, zero-unanimous) plus EVAL_ARGS
# (default: the --vilex2 --abstain-unread of predict.sh).  SFT_DATA: a ready-made data file (built locally with
# sft_data.py) used instead of building one from TEACHER.  SFT_DATA_ARGS: extra sft_data.py arguments.
set -u
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
pip install -q -U vllm transformers peft python-calamine openai >/dev/null 2>&1
pip uninstall -y -q torchao >/dev/null 2>&1  # peft refuses the old torchao Colab ships; LoRA does not need it
HOLDOUT=${HOLDOUT:-biz_104,biz_108,biz_111,biz_117,biz_118,biz_120,biz_121,biz_123,biz_128,biz_130}
cd solution
if [ -n "${SFT_DATA:-}" ]; then
  cp "$SFT_DATA" /tmp/sft.jsonl || { echo "[sft] data file missing"; exit 1; }
else
  python scripts/sft_data.py ../train/train ${TEACHER} --out /tmp/sft.jsonl --cache /tmp/dm_cache \
      --per-question "${PER_Q:-1}" ${SFT_DATA_ARGS:-} || { echo "[sft] data failed"; exit 1; }
fi
mkdir -p "../runs/sft_${OUT_TAG}"
python -c "import json,collections as C;c=C.Counter(json.loads(l)['business_id'] for l in open('/tmp/sft.jsonl',encoding='utf-8'));print(dict(c))" \
    > "../runs/sft_${OUT_TAG}/data_counts.txt"
python -u scripts/sft_train.py --data /tmp/sft.jsonl --model "$STUDENT" --out /tmp/student --exclude "$HOLDOUT" \
    --adapter-out "../runs/sft_${OUT_TAG}/adapter" ${SFT_ARGS:-} 2>&1 | tee "../runs/sft_${OUT_TAG}/train.log" \
    | grep --line-buffered -vE "it/s|s/it" || true
[ -f /tmp/student/config.json ] || { echo "[sft] training failed"; exit 1; }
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
for e in ${EVAL:-hard ho public}; do
  extra=""
  case $e in
    hard) split=../train/train; extra="--ids ../work/hardset_v1_ids.json" ;;  # hard + control set (426 questions)
    ho) split=../train_ho ;;
    public) split=../public_test/public_test ;;
  esac
  MODEL=/tmp/student GEN_SPLIT=$split GEN_OUT="../runs/${OUT_TAG}_$e" \
      GEN_ARGS="--min-votes 3 --select split --lone --caps --zero-unanimous ${EVAL_ARGS---vilex2 --abstain-unread} $extra" bash solution/scripts/colab_e2.sh
done
