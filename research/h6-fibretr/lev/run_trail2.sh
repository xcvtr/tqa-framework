#!/usr/bin/env bash
# Сетка 2: тренд из сетки 1 — больше TRAILACT и меньше TRAILK лучше.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
run() {
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=$2 TRAILACT=$1 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=2026 FB_TF=15min XHOLD=1440 TDUMP=$OUT/tr2_a$1_k$2.csv \
      python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/tr2_a$1_k$2.log 2>&1
}
for act in 0.7 1.0 1.5; do
  for k in 0.2 0.3 0.4; do
    run $act $k &
    while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 5; done
  done
done
wait
echo ALL_DONE
