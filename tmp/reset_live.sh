#!/bin/bash
# Чистый старт после сброса счёта брокером на 2400. Запускать ТОЛЬКО после сброса.
set -e
D=/home/user/projects/tqa-f/strategies/fibretr
T=$(date -u +%Y%m%d_%H%M%S)
mkdir -p $D/state_bak
for f in .live_state .halt_state; do [ -f "$D/$f" ] && cp "$D/$f" "$D/state_bak/$f.$T"; done
rm -f $D/.live_state $D/.halt_state
systemctl --user restart tqa-f-fibretr
sleep 25
echo "=== cold-start"
grep -E "cold-start|fibretr-live:" $D/live.log | tail -3
echo "=== poll"
tail -3 $D/live.log
