#!/usr/bin/env bash
# Chấm tập fresh_questions.yaml (giữ kín) MỘT vòng: code đóng băng theo FROZEN.sha256, không sửa gì giữa các lần.
# Lần 1: rules + auto + llm + pick cho cả 4 selector; lần 2-3: llm + pick lặp lại để đo dao động của LLM.
set -u
cd "$(dirname "$0")/../../../../.."
D=eval/graph/bench/realb/fresh2-once
PY="env PYTHONUTF8=1 .venv/bin/python"
Q=eval/graph/bench/realb/fresh_questions.yaml
for rep in 1 2 3; do
  for sel in fixed semantic vir2 graph_vir2; do
    modes=llm,pick; [ $rep = 1 ] && modes=rules,auto,llm,pick
    out=$D/r$rep/$sel
    echo "=== r$rep $sel start $(date +%T)" >> $D/run.log
    $PY -m src.graph nlbench --ontology eval/graph/realb --questions $Q --split fresh --modes $modes --selector $sel --save $out \
      > $out.stdout 2> >(tr '\r' '\n' | grep -v '^[a-z]*: [0-9]*/' > $out.err)
    echo "=== r$rep $sel exit $? $(date +%T)" >> $D/run.log
  done
done
echo ALLDONE >> $D/run.log
