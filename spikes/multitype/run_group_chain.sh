#!/bin/bash
cd /home/minmin/work/POC_graphsearch
P=.venv/bin/python
S=spikes/multitype/typed_group.py
L=out/spike/multitype
for T in ORG LOC; do
  $P $S eval $T base   > $L/log_eval_${T}_base.txt 2>&1
  $P $S eval $T person > $L/log_eval_${T}_person.txt 2>&1
  $P $S train $T       > $L/log_train_${T}.txt 2>&1
  $P $S eval $T typed  > $L/log_eval_${T}_typed.txt 2>&1
done
echo chain-done > $L/chain_done.txt
