#!/usr/bin/env bash
# «Резать мелочь»: сетка трейлинга (дать прибыли дойти) + отсев по стоп-дистанции.
# Базовая: TRAILK=0.5 TRAILACT=1.0 MINSD=0 (канон).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
Y=${1:-2026}
run() { # name TRAILK TRAILACT MINSD
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=$2 TRAILACT=$3 MINSD=$4 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$Y python3 research/h6-fibretr/portfolio_backtest.py 0.006 0.003 > $OUT/cut_$1_$Y.log 2>&1
}
run k5a10_m0 0.5 1.0 0
run k5a15_m0 0.5 1.5 0
run k5a20_m0 0.5 2.0 0
run k5a30_m0 0.5 3.0 0
run k8a20_m0 0.8 2.0 0
run k5a10_m3 0.5 1.0 3
run k5a20_m3 0.5 2.0 3
run k5a20_m5 0.5 2.0 5
echo ALL_DONE
