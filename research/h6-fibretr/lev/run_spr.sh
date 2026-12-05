#!/usr/bin/env bash
# Стресс спреда (SPREAD теперь множитель): 1 (регресс) / 2 / 3. 5 лет для 2 и 3.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
one(){ env PRES_PAIRS=$PAIRS SPREAD=$1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
        TRAILK=0.5 TRAILACT=1.0 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
        PRES_YEAR=$2 python3 research/h6-fibretr/portfolio_backtest.py 0.006 0.003 > "$OUT/$3.log" 2>&1; }
one 1 2026 chk1_2026
for S in 2 3; do
  for Y in 2022 2023 2024 2025 2026; do
    while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 5; done
    one $S $Y spr${S}_$Y &
  done
done
wait
echo ALL_DONE
