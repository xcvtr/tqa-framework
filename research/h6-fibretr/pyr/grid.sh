#!/usr/bin/env bash
# Сетка: пирамидинг (доля/ступени) x тормоз DD x реинвест, по годам.
set -u
cd /home/user/projects/tqa-f
OUT=research/h6-fibretr/pyr
PAIRS=eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd
BASE="PRES_PAIRS=$PAIRS SPREAD=1 SLIP=0.0001 MAXLEV=15 PLEV=25 STOPMODE=touch"
run() { # name year extra...
  local name=$1 year=$2; shift 2
  [ -s "$OUT/$name.log" ] && { echo "skip $name"; return; }
  env $BASE PRES_YEAR=$year "$@" python3 research/h6-fibretr/portfolio_backtest.py > "$OUT/$name.log" 2>&1
  echo "done $name $(grep -h '^PORTFOLIO' $OUT/$name.log | head -1)"
}
for Y in 2026 2025 2024; do
  run base_nr_$Y     $Y REINV=0
  run comp_$Y        $Y REINV=1
  run comp_dd10_$Y   $Y REINV=1 DDPROT=0.10 DDMAX=0.20
  run comp_dd15_$Y   $Y REINV=1 DDPROT=0.15 DDMAX=0.30
  run pyr0.5x2_$Y    $Y REINV=0 PYR_ADD=0.5 PYR_MAX=2
  run pyr1.0x2_$Y    $Y REINV=0 PYR_ADD=1.0 PYR_MAX=2
  run pyr1.0x3_$Y    $Y REINV=0 PYR_ADD=1.0 PYR_MAX=3
  run pyr1.5x3_$Y    $Y REINV=0 PYR_ADD=1.5 PYR_MAX=3
  run comp_pyr_dd_$Y $Y REINV=1 PYR_ADD=1.0 PYR_MAX=3 DDPROT=0.10 DDMAX=0.20
done
echo ALL_DONE
