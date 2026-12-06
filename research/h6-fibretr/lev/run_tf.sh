#!/usr/bin/env bash
# Причина «скальпинга»: детектор на M15 (resample 15min), импульс = 2..5 баров = 30-75 мин,
# выход по часам (session end), без цели. Проверка: тот же протокол на M30/M60/M240.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for tf in 30min 60min 240min; do
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=2026 FB_TF=$tf TDUMP=$OUT/tf_${tf}_2026.csv \
      python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/tf_${tf}_2026.log 2>&1
done
echo ALL_DONE
