#!/usr/bin/env python3
"""Универсальный параллельный пайплайн H6-fibretr на весь universe из SPECS.

Обёртка над проверенным ampl_seq3.run_pair (векторный бэктест, M1-MTM MDD
per-pair, конвертация quote->USD из QUOTE_RATE/to_usd). Отличия от ampl_seq3:
  - universe берётся из tqa_f/data/forex_specs.SPECS (не хардкод 13 пар);
  - пары считаются параллельно по процессам (multiprocessing, fork), каждая
    пишет свой <outdir>/<pair>.json (гонок нет);
  - идемпотентность: существующий файл пары пропускается (можно перезапуск);
  - к сводке ampl_seq3 добавлена доходность в ₽ от базы 50 000 (net_usd*USDRUB).

Запуск: python3 research/h6-fibretr/ampl_univ.py [OUTDIR] [max_workers]
Пример: python3 research/h6-fibretr/ampl_univ.py research/h6-fibretr/ptrades_u 6
Период и параметры детектирования — те же, что в ampl_seq3 (2019-2026, X=70...).
"""
import sys, os, json, time
import numpy as np
import multiprocessing as mp

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from tqa_f.data.forex_specs import SPECS, QUOTE_RATE

import importlib.util as _ilu
_A_PATH = os.path.join(os.path.dirname(__file__), 'ampl_seq3.py')
_A_S = _ilu.spec_from_file_location('ampl_seq3', _A_PATH)
A = _ilu.module_from_spec(_A_S); _A_S.loader.exec_module(A)  # run_pair, mdd_pips, константы

PIP_JPY_XAU = {'usdjpy','audjpy','gbpjpy','eurjpy','xauusd'}
BARS_TS_ARY = None  # не используется


def seed_pair(tk):
    """В текущем (дочернем) процессе подгружаем rate-бар для котируемой валюты пары и usdrub."""
    quote = tk[3:].upper()
    if quote != 'USD':
        sym_r = QUOTE_RATE[quote][0]
        if sym_r not in A.RATE_BARS:
            b = load_ticker_bars(sym_r, '2019-01-01', '2026-12-31')
            A.RATE_BARS[sym_r] = (np.array([int(x['ts'].timestamp()) for x in b], dtype='int64'),
                                  np.array([x['prc'] for x in b], dtype='float64'))
    if not getattr(A, '_USDRUB', None):
        rub = load_ticker_bars('usdrub', '2019-01-01', '2026-12-31')
        A._USDRUB = float(np.mean([x['prc'] for x in rub])) if rub else 90.0


def worker(tk, outdir):
    outpath = os.path.join(outdir, tk + '.json')
    if os.path.exists(outpath):
        return ('skip', tk)
    try:
        seed_pair(tk)
        r = A.run_pair(tk)
    except Exception as e:
        return ('error', f'{tk}: {e}')
    if not r or r.get('error'):
        return ('nodata', tk)
    usdrub = getattr(A, '_USDRUB', 90.0)
    res = {'pair': tk, 'usdrub': usdrub,
           'n_base': r.get('n_base'), 'n_trail': r.get('n_trail'), 'n_pyr': r.get('n_pyr')}
    for cfg in ('base', 'trail', 'pyr'):
        c = r.get(cfg) or {}
        net_usd = c.get('net_usd', 0.0)
        net_rub = net_usd * usdrub
        res[cfg] = {
            'n': c.get('n'),
            'net_usd': round(net_usd, 2),
            'net_rub': round(net_rub, 2),
            'roi_pct': round(net_rub / A.BASE_RUB * 100.0, 2) if A.BASE_RUB else None,
            'mdd_pips': c.get('mdd_pips'),
            'mdd_pct': c.get('mdd_pct'),
            'gpeak_pips': c.get('gpeak_pips'),
        }
    json.dump(res, open(outpath, 'w'))
    return ('ok', tk)


_POOL_OUTDIR = None
def _wt(t):
    return worker(t, _POOL_OUTDIR)


def main():
    global _POOL_OUTDIR
    outdir = sys.argv[1] if len(sys.argv) > 1 else 'research/h6-fibretr/ptrades_u'
    max_workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    _POOL_OUTDIR = outdir
    os.makedirs(outdir, exist_ok=True)
    universe = sorted(SPECS.keys())
    t0 = time.time()
    print(f'[universe] {len(universe)} пар, workers={max_workers}', flush=True)
    with mp.get_context('fork').Pool(max_workers) as pool:
        for status, tk in pool.imap_unordered(_wt, universe):
            if status != 'skip':
                print(f'[{tk}] {status} tot={time.time()-t0:.0f}s', flush=True)
    # сводка
    YRS = 8.0
    cfg_sum = {'base': {'usd': 0.0, 'n': 0}, 'trail': {'usd': 0.0, 'n': 0}, 'pyr': {'usd': 0.0, 'n': 0}}
    mdd_agg = {'base': [], 'trail': [], 'pyr': []}
    usdrub = 90.0
    npairs = 0
    for tk in universe:
        f = os.path.join(outdir, tk + '.json')
        if not os.path.exists(f):
            continue
        npairs += 1
        d = json.load(open(f))
        usdrub = d.get('usdrub', usdrub)
        for cfg in cfg_sum:
            c = d.get(cfg)
            if c and c.get('n'):
                cfg_sum[cfg]['usd'] += c['net_usd']; cfg_sum[cfg]['n'] += c['n']
                if c.get('mdd_pct') is not None:
                    mdd_agg[cfg].append(c['mdd_pct'])
    print(f'\n[summary] pairs={npairs} usdrub={usdrub:.2f} tot={time.time()-t0:.0f}s', flush=True)
    for cfg, v in cfg_sum.items():
        rub = v['usd'] * usdrub
        roi = rub / A.BASE_RUB * 100.0
        ann = (rub / A.BASE_RUB) / YRS * 100.0
        m = mdd_agg[cfg]
        mdd_max = max(m) if m else float('nan')
        mdd_med = sorted(m)[len(m) // 2] if m else float('nan')
        print(f'=== {cfg}: n={v["n"]} net_usd={v["usd"]:,.0f} net_rub={rub:,.0f} '
              f'ROI%={roi:,.0f} год%={ann:,.0f} MDD1(max per-pair)={mdd_max:.1f}% меd={mdd_med:.1f}%', flush=True)


if __name__ == '__main__':
    main()
