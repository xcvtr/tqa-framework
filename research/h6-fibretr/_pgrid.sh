#!/bin/bash
cd /home/user/projects/tqa-f/research/h6-fibretr
PAIRS="eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy"
export PYTHONPATH=/home/user/projects/tqa-f:/home/user/projects/tqa-f/research/h6-fibretr
for Y in 2026 2025; do for R in 0.003 0.005 0.007 0.009; do
  ( PRES_YEAR=$Y PRES_PAIRS=$PAIRS python3 grid_mtm_fullgo.py $R 2>&1 | grep YEAR > grid_${Y}_${R}.txt ) &
done; done
wait
echo "ALL_DONE"
for f in grid_*_*.txt; do cat "$f"; done
