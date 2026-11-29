#!/bin/bash
cd /home/user/projects/tqa-f/research/h6-fibretr
PAIRS="eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,eurnok,gbpaud,gbpcad,gbpchf,gbpjpy,usdnok,usdzar,usdrub,eurrub,usdmxn,usddkk,eurdkk,usdsek,eursek,cnyrub,tryrub,usdcny,eurcny,usdtry,eurtry,usdsgd,usdils"
export PYTHONPATH=/home/user/projects/tqa-f:/home/user/projects/tqa-f/research/h6-fibretr
( PRES_YEAR=2026 PRES_PAIRS=$PAIRS python3 grid_mtm_fullgo.py 0.001,0.002,0.003,0.005 2>&1 ) > grid40_2026.log &
( PRES_YEAR=2025 PRES_PAIRS=$PAIRS python3 grid_mtm_fullgo.py 0.001,0.002,0.003,0.005 2>&1 ) > grid40_2025.log &
wait
echo "===== 2026 ====="; grep YEAR grid40_2026.log
echo "===== 2025 ====="; grep YEAR grid40_2025.log
