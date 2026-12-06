#!/usr/bin/env bash
# Потолок: риск x1 / x1.5 / x2 при MAXLEV=15, трейлинг k0.5, спред ВКЛЮЧЁН (прод-набор 13 пар).
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
mkdir -p "$OUT"
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
BASE="PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 TRAILK=0.5 TRAILACT=1.0 PRIO=fibo MAXLEV=15"
run() { # $1=rf $2=rg $3=YEAR $4=tag
  local name="r$4_$3"
  [ -s "$OUT/$name.log" ] && grep -q '^PORTFOLIO' "$OUT/$name.log" && { echo "skip $name"; return; }
  env $BASE PRES_YEAR=$3 python3 research/h6-fibretr/portfolio_backtest.py "$1" "$2" > "$OUT/$name.log" 2>&1
  echo "done $name $(grep -h '^PORTFOLIO' "$OUT/$name.log" | head -1 | cut -c1-190)"
}
export -f run; export OUT BASE
for Y in 2026 2025 2024; do
  echo "0.003 0.0015 $Y x1"
  echo "0.0045 0.00225 $Y x15"
  echo "0.006 0.003 $Y x2"
done | xargs -P 6 -n 4 bash -c 'run "$0" "$1" "$2" "$3"'
echo ALL_DONE
