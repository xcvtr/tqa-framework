#!/usr/bin/env bash
# Чистая база (без трейла) на SPREAD=2, 5 лет — для сравнения «спред до/после трейла».
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for Y in 2022 2023 2024 2025 2026; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$Y FB_TF=15min \
      python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 \
      > $OUT/bs2x_$Y.log 2>&1 &
done
wait
echo done
