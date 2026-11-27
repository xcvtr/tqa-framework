#!/bin/bash
# Запуск заданного подмножества пар foreground (не фон). $@ = пары
cd /home/user/projects/tqa-f/research/h6-fibretr
for P in "$@"; do
  echo "[$(date +%T)] start $P"
  python3 -u ampl_worker.py "$P" "ptrades/$P.json" 2>&1
  echo "[$(date +%T)] end   $P rc=$? json=$(test -f ptrades/$P.json && echo YES || echo NO)"
done