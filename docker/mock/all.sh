#!/bin/bash
# predict.sh ladder against a mock vLLM, on the Colab VM before the build; exit 1 stops the job before any GPU work
M=$(cd "$(dirname "$0")" && pwd); export PREDICT=${PREDICT:-$M/../../predict.sh}; L=/tmp/mock_all.log; : > $L
bash "$M/run.sh" tp tp >> $L 2>&1
bash "$M/run.sh" eager enforce-eager >> $L 2>&1
bash "$M/run.sh" fp8 quantization >> $L 2>&1
bash "$M/run.sh" none nothing >> $L 2>&1
bash "$M/run.sh" hang tp MOCK_HANG=1 >> $L 2>&1
bash "$M/run.sh" die quantization MOCK_DIE=1 ATTEMPTS="fp8 fp8" >> $L 2>&1
bash "$M/run.sh" stall quantization MOCK_STALL=1 IDLE_POLL=2 IDLE_LIMIT=6 ATTEMPTS="fp8 fp8" >> $L 2>&1
grep -v '^\[gpu\]' $L | cut -c1-220
want=("settings used: tp, 4 answers" "settings used: tp_eager, 4 answers" "settings used: fp8, 4 answers"
      "settings used: none" "not ready after 10s" "2 answers lost to the stopped server" "settings used: fp8 fp8, 4 answers" "no new answer for")
ok=1; for w in "${want[@]}"; do grep -q "$w" $L || { echo "MOCK missing: $w"; ok=0; }; done
grep -q "LEFTOVER" $L && { echo "MOCK: a server outlived its run"; ok=0; }
[ "$(grep -c '^exit=0 answers=4' $L)" = 5 ] || { echo "MOCK: expected 5 successful runs"; ok=0; }
[ $ok = 1 ] && echo MOCK_PASS || { echo MOCK_FAIL; exit 1; }
