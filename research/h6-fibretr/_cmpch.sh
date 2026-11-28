#!/bin/bash
cd /home/user/projects/tqa-f/research/h6-fibretr
CH="eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy"
export PYTHONPATH=/home/user/projects/tqa-f:/home/user/projects/tqa-f/research/h6-fibretr
( PRES_YEAR=2026 PRES_PAIRS=$CH python3 grid_mtm_fullgo.py 0.002,0.003,0.005 2>&1 ) > gridch_2026.log &
( PRES_YEAR=2025 PRES_PAIRS=$CH python3 grid_mtm_fullgo.py 0.002,0.003,0.005 2>&1 ) > gridch_2025.log &
( PRES_PAIRS=$CH python3 fibretr_mtm_sweep2.py 0.002,0.003,0.005 70 4 5 both 14 2026 2>&1 ) > fibch_2026.log &
( PRES_PAIRS=$CH python3 fibretr_mtm_sweep2.py 0.002,0.003,0.005 70 4 5 both 14 2025 2>&1 ) > fibch_2025.log &
wait
echo "===== GRID 2026 ====="; grep -E 'YEAR' gridch_2026.log
echo "===== GRID 2025 ====="; grep -E 'YEAR' gridch_2025.log
echo "===== FIBO 2026 (champions) ====="; grep RISK fibch_2026.log
echo "===== FIBO 2025 (champions) ====="; grep RISK fibch_2025.log
