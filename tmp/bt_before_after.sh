#!/bin/bash
# корректность входа: до/после фикса short-ветки make_events
set -u
PY=/home/user/venvs/tqa/main/bin/python3
cd /home/user/projects/tqa-f/research/h6-fibretr || exit 1
cp fibretr_mtm_amp.py /tmp/amp_fixed.py
git -C /home/user/projects/tqa-f show HEAD:research/h6-fibretr/fibretr_mtm_amp.py > fibretr_mtm_amp.py
echo "=== BEFORE (HEAD) ==="; $PY portfolio_backtest.py 2>&1 | tail -8
cp /tmp/amp_fixed.py fibretr_mtm_amp.py
echo "=== AFTER (fix) ==="; $PY portfolio_backtest.py 2>&1 | tail -8
echo DONE
