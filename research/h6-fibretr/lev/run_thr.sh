#!/usr/bin/env bash
# «Резать мелочь» через порог входа: только глубокие откаты (крупный импульс) => крупное движение.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
Y=${1:-2026}
run() { # name fibo grid
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=0 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$Y python3 research/h6-fibretr/portfolio_backtest.py $2 $3 > $OUT/thr_$1_$Y.log 2>&1
}
run f8  0.008 0.004
run f10 0.010 0.005
run f12 0.012 0.006
run f16 0.016 0.008
run f20 0.020 0.010
echo ALL_DONE
