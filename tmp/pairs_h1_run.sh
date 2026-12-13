#!/bin/bash
cd /home/user/projects/tqa-f
export PYTHONPATH=.:research/h6-fibretr:strategies/fibretr
PY=/home/user/venvs/tqa/main/bin/python3
for y in 2022 2023 2024 2025 2026; do
  $PY tmp/pairs_h1_stats.py $y > tmp/pairs_h1_$y.log 2>&1
  echo "year $y exit $?" >> tmp/pairs_h1_all.log
done
echo ALLDONE >> tmp/pairs_h1_all.log
