#!/usr/bin/env bash
# Риск x2 + кэп плеча: ищем потолок дохода при MTM DD <= 20%.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/lev
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
BASE="PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 PLEV=40 STOPMODE=touch REINV=1.0 CAP=20 TRAILK=0.5 TRAILACT=1.0 PRIO=fibo"
run() { # $1=rf $2=rg $3=YEAR $4=MAXLEV
  local name="rx2_ml$4_$3"
  [ -s "$OUT/$name.log" ] && grep -q '^PORTFOLIO' "$OUT/$name.log" && { echo "skip $name"; return; }
  env $BASE PRES_YEAR=$3 MAXLEV=$4 python3 research/h6-fibretr/portfolio_backtest.py "$1" "$2" > "$OUT/$name.log" 2>&1
  echo "done $name $(grep -h '^PORTFOLIO' "$OUT/$name.log" | head -1 | cut -c1-190)"
}
export -f run; export OUT BASE
for Y in 2026 2025 2024; do for L in 20 25; do echo "0.006 0.003 $Y $L"; done; done \
  | xargs -P 6 -n 4 bash -c 'run "$0" "$1" "$2" "$3"'
echo ALL_DONE
