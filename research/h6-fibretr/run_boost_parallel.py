#!/usr/bin/env python3
"""Параллельный пересчёт ampl_boost для всех FX-пар с добавленным comp_pyr."""
import json, os, time
from concurrent.futures import ProcessPoolExecutor
import ampl_boost as AB

def work(args):
    tk, spec = args
    t0 = time.time()
    try:
        bars = AB.load_ticker_bars(tk, '2023-01-01', '2026-12-31')
    except Exception as ex:
        return (tk, {'pair': tk, 'err': str(ex)})
    if not bars:
        return (tk, {'pair': tk, 'err': 'nodata'})
    cp = AB.SPECS_CANON[tk][1] if tk in AB.SPECS_CANON else None
    p = spec.get('point')
    if cp is not None:
        p = cp
    elif not p:
        import numpy as np
        cl = np.array([b['prc'] for b in bars], dtype='float64')
        d = np.abs(np.diff(cl)); d = d[d > 0]
        p = float(np.min(d)) if len(d) else 0.0001
    spec = dict(spec); spec['point'] = p
    r = AB.run_pair(tk, bars, spec)
    return (tk, r)

def main():
    specs = json.load(open(AB.SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    os.makedirs(AB.OUTDIR, exist_ok=True)
    items = sorted(fx.items())
    n = int(os.environ.get('WORKERS', 16))
    with ProcessPoolExecutor(max_workers=n) as ex:
        for tk, r in ex.map(work, items, chunksize=1):
            if 'err' in r:
                print(f'[{tk}] ERR {r["err"]}', flush=True); continue
            m = r.get('comp_pyr')
            if m:
                print(f'[{tk}] comp_pyr net={m["net"]:,.0f} mdd={m["mdd_pct"]:.1f}% g={m.get("g")} roi={m["roi_pct"]:.0f}%', flush=True)
            else:
                print(f'[{tk}] comp_pyr None', flush=True)
            with open(f'{AB.OUTDIR}/{tk}.json', 'w') as fo:
                json.dump(r, fo, ensure_ascii=False)
    print('ALL_DONE', flush=True)

if __name__ == '__main__':
    main()
