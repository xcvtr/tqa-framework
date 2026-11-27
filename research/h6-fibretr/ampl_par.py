#!/usr/bin/env python3
"""Драйвер: запускает 13 ampl_worker параллельно через subprocess.Popen.
Без multiprocessing (resource_tracker падает в этой песке). ОДИН фоновый процесс.
"""
import subprocess, sys, os, time

WORKER = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_worker.py'
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades'
# Порядок лёгкие→audusd последняя; MAX_CONC = конкурентных воркеров (не OOM)
PAIRS = ['nzdusd','usdchf','eurgbp','usdcad','eurjpy','gbpjpy','audjpy',
         'euraud','gbpusd','usdjpy','eurusd','xauusd','audusd']
MAX_CONC = 2

def main():
    os.makedirs(OUTDIR, exist_ok=True)
    t0 = time.time()
    procs = {}          # tk -> (p, log)
    queue = list(PAIRS)
    # активные пары, цикл пока не все готовы
    while queue or procs:
        # запускаем пока есть слоты
        while queue and len(procs) < MAX_CONC:
            tk = queue.pop(0)
            log = open(f'{OUTDIR}/../worker_{tk}.log', 'w')
            p = subprocess.Popen(
                [sys.executable, '-u', WORKER, tk, f'{OUTDIR}/{tk}.json'],
                stdout=log, stderr=subprocess.STDOUT, cwd=os.path.dirname(WORKER))
            procs[tk] = (p, log)
            print(f'[{tk}] spawned pid={p.pid} t={time.time()-t0:.0f}s', flush=True)
        # ждём любой колл
        done_tk = []
        for tk, (p, log) in procs.items():
            rc = p.poll()
            if rc is not None:
                log.close()
                sz = os.path.getsize(f'{OUTDIR}/{tk}.json') if os.path.exists(f'{OUTDIR}/{tk}.json') else -1
                print(f'[{tk}] exit={rc} json_bytes={sz} t={time.time()-t0:.0f}s', flush=True)
                done_tk.append(tk)
        for tk in done_tk:
            del procs[tk]
        if not done_tk:
            time.sleep(1)
    print('ALL_DONE', round(time.time()-t0,1), 's', flush=True)
    for tk in PAIRS:
        sz = os.path.getsize(f'{OUTDIR}/{tk}.json') if os.path.exists(f'{OUTDIR}/{tk}.json') else -1
        if sz <= 0:
            print(f'[{tk}] FAILED json_bytes={sz}', flush=True)

if __name__ == '__main__':
    main()