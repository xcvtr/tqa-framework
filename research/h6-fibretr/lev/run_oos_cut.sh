#!/usr/bin/env bash
# OOS-проверка «резать мелочь»: 3 кандидата x 5 лет (2022-2026).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
run() { # name fibo grid minsd year
  env PRES_PAIRS=$P SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=$4 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$5 python3 research/h6-fibretr/portfolio_backtest.py $2 $3 > $OUT/oos_$1_$5.log 2>&1
}
for y in 2022 2023 2024 2025 2026; do
  run A 0.010 0.005 3 $y
done
for y in 2022 2023 2024 2025 2026; do
  run B 0.012 0.006 3 $y
done
for y in 2022 2023 2024 2025 2026; do
  run C 0.010 0.005 5 $y
done
echo ALL_DONE
