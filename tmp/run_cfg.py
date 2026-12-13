#!/usr/bin/env python3
"""Run tmp/pb_instr.py (copy of portfolio_backtest with logging only) under a config from argv."""
import os, sys, json
cfg = json.loads(sys.argv[1])
os.environ.update(cfg)
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/tmp')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
import pb_instr as PB
RF = float(sys.argv[2]); RG = float(sys.argv[3])
PB.run(RF, RG)
