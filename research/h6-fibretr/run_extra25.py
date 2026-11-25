#!/usr/bin/env python3
"""Прогон extra-25 (вне канона 115) через ampl_seq5 в ptrades6."""
import os, sys
sys.path.insert(0, '/home/user/projects/tqa-f')
import ampl_seq5 as A
A.OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades6'
A.SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/EXTRA25.json'
os.makedirs(A.OUTDIR, exist_ok=True)
A.main()
