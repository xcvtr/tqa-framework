#!/usr/bin/env python3
"""Run tmp/pb_skip.py (skip-reason instrumented copy) for one year."""
import os, sys, json
cfg = json.loads(sys.argv[1])
os.environ.update(cfg)
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/tmp')
import pb_skip as PB
PB.run(float(sys.argv[2]), float(sys.argv[3]))
