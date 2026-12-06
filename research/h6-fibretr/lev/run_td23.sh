#!/usr/bin/env bash
# Пер-сделочная сверка: базовый порог vs «резаный», 2023, дампы.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
run() {
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=$4 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=2023 TDUMP=$OUT/td_$1_2023.csv python3 research/h6-fibretr/portfolio_backtest.py $2 $3 > $OUT/td_$1_2023.log 2>&1
}
run base 0.006 0.003 0
run A 0.010 0.005 3
echo ALL_DONE
