#!/usr/bin/env bash
# Устойчивость DD-тормоза: DDPROT 0.10 / 0.15 (риск x2, MAXLEV=15).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for P in 0.10 0.15; do
  for Y in 2022 2023 2024 2025 2026; do
    while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 5; done
    env PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
        TRAILK=0.5 TRAILACT=1.0 PRIO=fibo MAXLEV=15 DDPROT=$P DDMAX=0.20 DDFLOOR=0.3 \
        PRES_YEAR=$Y python3 research/h6-fibretr/portfolio_backtest.py 0.006 0.003 \
        > "$OUT/ddp${P#0.}_$Y.log" 2>&1 &
  done
done
wait
grep -h "^PORTFOLIO" "$OUT"/ddp*.log | cut -c1-200
echo ALL_DONE
