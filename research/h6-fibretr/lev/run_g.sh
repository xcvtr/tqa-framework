#!/usr/bin/env bash
# PLEV не влияет на размер позиции (только ГО: mu=sum(nom/LEV)) -> масштаб риска задаёт risk_fibo.
# G: risk 0.0075 (в 1.33 раза меньше A), 5 лет, спред x2.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for y in 2022 2023 2024 2025 2026; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$y python3 research/h6-fibretr/portfolio_backtest.py 0.0075 0.00375 > $OUT/G2x_$y.log 2>&1
done
echo ALL_DONE
