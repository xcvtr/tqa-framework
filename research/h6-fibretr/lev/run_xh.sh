#!/usr/bin/env bash
# Проверка причины: убрать выход по часам (XHOLD=1440) на M15 и M60.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for tf in 15min 60min; do
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=2026 FB_TF=$tf XHOLD=1440 TDUMP=$OUT/xh_${tf}_2026.csv \
      python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/xh_${tf}_2026.log 2>&1
done
echo ALL_DONE
