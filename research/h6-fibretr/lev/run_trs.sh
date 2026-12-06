#!/usr/bin/env bash
# Компромисс: трейлинг SL есть, но позиция всё равно закрывается в конце сессии (XHOLD=0).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for spr in 1 2; do
  for y in 2022 2023 2024 2025 2026; do
    env PRES_PAIRS=$P SPREAD=$spr SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
        TRAILK=0.25 TRAILACT=0.4 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
        PRES_YEAR=$y FB_TF=15min \
        python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/trs${spr}x_$y.log 2>&1 &
    while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 5; done
  done
done
wait
echo ALL_DONE
