#!/bin/bash
cd /home/user/projects/tqa-f/research/h6-fibretr || exit 1
run() { echo "== K=$1 MODE=$2"; PRES_YEAR=2026 SLIP=0.0001 REINV=1.0 CAP=20 PRIO=fibo MAXLEV=$1 STOPMODE=$2 timeout 1800 /home/user/venvs/tqa/main/bin/python3 portfolio_backtest.py 0.003 0.0015 2>&1 | tail -2; }
for k in 20 12 10; do run $k touch; done
for k in 20 12; do run $k x; done
