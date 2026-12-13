#!/bin/bash
# Перепрогон свипа на ИСПРАВЛЕННОМ эталоне (ts = UTC, без сдвига 8ч)
cd /home/user/projects/tqa-f/research/h6-fibretr || exit 1
PY=/home/user/venvs/tqa/main/bin/python3
run() { # $1=K $2=STOPX
  echo "== K=$1 STOPX=${2:-0} $(date +%H:%M)"
  PRES_YEAR=2026 SLIP=0.0001 REINV=1.0 CAP=20 PRIO=fibo MAXLEV=$1 STOPX="$2" \
    timeout 1800 $PY portfolio_backtest.py 0.003 0.0015 2>&1 | grep -E 'PORTFOLIO' \
    | sed "s/^/K=$1 STOPX=${2:-0} /"
}
for k in 0 20 15 12 10; do run $k ""; done
for k in 20 15 12; do run $k 1; done
echo "== DONE $(date +%H:%M)"
