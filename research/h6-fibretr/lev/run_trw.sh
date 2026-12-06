#!/usr/bin/env bash
# Итог: трейл внутри сессии (TRAILACT=0.4 TRAILK=0.25, выход по часам сохранён).
# Доп. проверка: спред x2 на 2025 при более широком трейле (k=0.3/0.35).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for k in 0.3 0.35; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=$k TRAILACT=0.4 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=2025 FB_TF=15min TDUMP=$OUT/trw_k${k}_2025.csv \
      python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/trw_k${k}_2025.log 2>&1 &
done
wait
echo ALL_DONE
