#!/bin/bash
# 計測の部品ごとの時間をはかる(1 回ずつ)。出力は /tmp/qcs/exp/*.log
W=/workspace/.worktrees/agent-web-developer/quality-check-speed
L=/tmp/qcs/exp
stamp(){ while IFS= read -r line; do printf '%s %s\n' "$(date +%H:%M:%S)" "$line"; done; }
t(){ local name=$1; shift; local s=$(date +%s%N); "$@" > $L/$name.log 2>&1; local rc=$?; local e=$(date +%s%N); echo "$name rc=$rc sec=$(( (e - s) / 1000000000 )) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> $L/times.txt; }
: > $L/times.txt
cd $W/app/backend
t be-plain uv run pytest -q -p no:cacheprovider
t be-cov uv run pytest -q -p no:cacheprovider --cov=app --cov=../plugins/kiro/backend/kiro_spec --cov-report=json:/tmp/qcs/exp/coverage.json
COVERAGE_CORE=sysmon t be-cov-sysmon uv run pytest -q -p no:cacheprovider --cov=app --cov=../plugins/kiro/backend/kiro_spec --cov-report=json:/tmp/qcs/exp/coverage-sysmon.json
cd $W/app/frontend
t fe-plain npx vitest run
t fe-cov npx vitest run --coverage --coverage.reportsDirectory=/tmp/qcs/exp/fe-cov
echo done >> $L/times.txt
