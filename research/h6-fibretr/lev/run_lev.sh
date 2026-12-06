#!/usr/bin/env bash
# Сетка: кэп плеча (MAXLEV) при трейлинге k0.5 на прод-наборе 13 пар (PLEV=40 = брокер).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
mkdir -p "$OUT"
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
BASE="PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 TRAILK=0.5 TRAILACT=1.0 PRIO=fibo"
run() { # $1=MAXLEV $2=YEAR
  local name="ml$1_$2"
  [ -s "$OUT/$name.log" ] && grep -q '^PORTFOLIO' "$OUT/$name.log" && { echo "skip $name"; return; }
  env $BASE PRES_YEAR=$2 MAXLEV=$1 python3 research/h6-fibretr/portfolio_backtest.py > "$OUT/$name.log" 2>&1
  echo "done $name $(grep -h '^PORTFOLIO' "$OUT/$name.log" | head -1 | cut -c1-160)"
}
export -f run; export OUT BASE
for Y in 2026 2025 2024; do for L in 20 25 30 40; do echo "$L $Y"; done; done \
  | xargs -P 6 -n 2 bash -c 'run "$0" "$1"'
echo ALL_DONE
