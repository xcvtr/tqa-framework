#!/usr/bin/env bash
# 2025 при спреде x2 даёт DD -26.4% (>20%). Два способа уложить в лимит:
#   D = порог fibo 0.009 (мельче отсечка)
#   E = A + жёстче DD-тормоз (0.10 -> 0.18)
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
P=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
for y in 2024 2025 2026; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.12 DDMAX=0.20 DDFLOOR=0.3 \
      PRES_YEAR=$y python3 research/h6-fibretr/portfolio_backtest.py 0.009 0.0045 > $OUT/D2x_$y.log 2>&1
done
for y in 2024 2025 2026; do
  env PRES_PAIRS=$P SPREAD=2 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 \
      TRAILK=0.5 TRAILACT=1.0 MINSD=3 PRIO=fibo MAXLEV=15 DDPROT=0.10 DDMAX=0.18 DDFLOOR=0.3 \
      PRES_YEAR=$y python3 research/h6-fibretr/portfolio_backtest.py 0.010 0.005 > $OUT/E2x_$y.log 2>&1
done
echo ALL_DONE
