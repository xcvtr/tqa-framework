#!/usr/bin/env python3
"""Гоняет ampl_seq2.run_pair для заданных пар (foreground), пишет ptrades/<pair>.json."""
import sys, json, time, os
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
import ampl_seq2 as A
OUTDIR = A.OUTDIR
def main():
    os.makedirs(OUTDIR, exist_ok=True)
    pairs = sys.argv[1:]
    for tk in pairs:
        f = os.path.join(OUTDIR, tk + '.json')
        if os.path.exists(f):
            print(f'[{tk}] SKIP (exists)', flush=True); continue
        print(f'[{tk}] start', flush=True)
        lt = time.time()
        r = A.run_pair(tk)
        with open(f, 'w') as fh:
            json.dump(r, fh)
        print(f'[{tk}] n_base={len(r.get("base", []))} t={time.time()-lt:.0f}s', flush=True)
    print('BATCH_DONE', flush=True)
if __name__ == '__main__':
    main()