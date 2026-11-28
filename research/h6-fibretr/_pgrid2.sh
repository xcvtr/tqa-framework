#!/bin/bash
cd /home/user/projects/tqa-f/research/h6-fibretr
PAIRS="eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy"
export PYTHONPATH=/home/user/projects/tqa-f:/home/user/projects/tqa-f/research/h6-fibretr
( PRES_YEAR=2026 PRES_PAIRS=$PAIRS python3 grid_mtm_fullgo.py 0.003,0.005,0.007,0.009 2>&1 ) > grid_2026.log &
( PRES_YEAR=2025 PRES_PAIRS=$PAIRS python3 grid_mtm_fullgo.py 0.003,0.005,0.007,0.009 2>&1 ) > grid_2025.log &
wait
echo "===== 2026 ====="; grep YEAR grid_2026.log
echo "===== 2025 ====="; grep YEAR grid_2025.log
