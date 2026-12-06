#!/usr/bin/env bash
# 2025 при x2 не лечится DD-тормозом (D/E оба -25.4%). Масштаб риска: PLEV 40->30, 5 лет, x2.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for y in 2022 2023 2024 2025 2026; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=30 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$y python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/F2x_$y.log 2>&1
done
echo ALL_DONE
