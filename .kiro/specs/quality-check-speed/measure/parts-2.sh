#!/bin/bash
# ミューテーションテストの「固定の手間」をはかる: 小さな関数 1 つだけを範囲にして 1 回ずつ走らせる。
W=/workspace/.worktrees/agent-web-developer/quality-check-speed
L=/tmp/qcs/exp
stamp(){ while IFS= read -r line; do printf '%s %s\n' "$(date +%H:%M:%S)" "$line"; done; }
t(){ local name=$1; shift; local s=$(date +%s%N); "$@" 2>&1 | tr '\r' '\n' | stamp > $L/$name.log; local rc=${PIPESTATUS[0]}; local e=$(date +%s%N); echo "$name rc=$rc sec=$(( (e - s) / 1000000000 )) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> $L/times.txt; }
cd $W/app/backend
rm -rf ../backend-mutants
t mutmut-one uv run mutmut run "app.usage.x_label_of__mutmut_*"
t mutmut-one-again uv run mutmut run "app.usage.x_label_of__mutmut_*"
cd $W/app/plugins/kiro/backend
rm -rf ../backend-mutants
PYTHONPATH=../../../backend t mutmut-kiro-one uv run --project ../../../backend mutmut run "kiro_spec.quality.scope.x_select__mutmut_*"
cd $W/app/frontend
t stryker-one npx stryker run --concurrency 8 --mutate "src/lib/sidebar-width.ts:1-40" --reporters json
echo done2 >> $L/times.txt
