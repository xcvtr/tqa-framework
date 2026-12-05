#!/usr/bin/env bash
# Кандидат «лучшая»: риск x2 + DD-тормоз -> доход выше, DD в лимите 20%.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
BASE="PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 TRAILK=0.5 TRAILACT=1.0 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3"
for Y in 2022 2023 2024 2025 2026; do
  env $BASE PRES_YEAR=$Y python3 research/h6-fibretr/portfolio_backtest.py 0.006 0.003 > "$OUT/b12_$Y.log" 2>&1 &
done
wait
grep -h "^PORTFOLIO" "$OUT"/b12_*.log | cut -c1-210
echo ALL_DONE
