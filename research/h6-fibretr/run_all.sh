#!/bin/bash
# 13 пар, максимум 4 конкурентных воркера (не вызвать OOM). Каждый пишет ptrades/<pair>.json
cd /home/user/projects/tqa-f/research/h6-fibretr
mkdir -p ptrades
PAIRS=(audusd audjpy eurgbp eurjpy eurusd gbpjpy gbpusd usdcad usdchf usdjpy nzdusd euraud xauusd)
: > worker_all.log
i=0
for P in "${PAIRS[@]}"; do
  python3 -u ampl_worker.py "$P" "ptrades/$P.json" >> worker_all.log 2>&1 &
  i=$((i+1))
  if (( i % 4 == 0 )); then wait; fi
done
wait
echo "ALL_DONE $(date +%T)" >> worker_all.log
echo "== results:"
ls -la ptrades/
tail -15 worker_all.log