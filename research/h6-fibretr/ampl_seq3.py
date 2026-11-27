#!/usr/bin/env python3
"""H6-fibretr пересчёт с M1-MTM MDD и доходностью от базы 50 000 ₽ (AlfaForex).
Тот же векторный цикл, что ampl_seq2.py, но сохраняет полные события
(bar_in, exit_bar, dir, entry_px, pnl_usd) и строит M1-MTM экити per-pair
(реализованная + нереализованная по бару, формула канона agg2 mdd_pair_global).
Выход: ptrades3/<pair>.json + сводка по 3 конфигам.
"""
import sys, json, time, os
from datetime import timezone
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series
from tqa_f.data.forex_specs import SPECS, to_usd, QUOTE_RATE

PAIRS = ['nzdusd','usdchf','eurgbp','usdcad','eurjpy','gbpjpy','audjpy',
         'euraud','gbpusd','usdjpy','eurusd','xauusd','audusd']
PIP = {'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades3'
BASE_RUB = 50_000.0

def ps(p): return PIP.get(p, 0.0001)
def pip_cost_usd(pair, rate):
    s = SPECS[pair]; contract, pip = s[0], s[2]
    quote = pair[3:].upper()
    return contract * pip * to_usd(quote, rate)

# канон: M1-MTM экити (pips) = реализ. + нереализ. по закрытию бара
def mdd_pips(n, cl, p, evs):
    cnt = np.zeros(n + 2); sm = np.zeros(n + 2); rr = np.zeros(n + 2)
    for s, e, d, ep, net in evs:
        s = int(s); e = int(e)
        if s >= e:
            if 0 <= e < n + 2: rr[e] += net
            continue
        cnt[s] += 1; cnt[e] -= 1
        sm[s] += ep * d; sm[e] -= ep * d
        rr[e] += net
    cc = np.cumsum(cnt)[:n]; ss = np.cumsum(sm)[:n]; rrv = np.cumsum(rr)[:n]
    U = (cc * cl[:n] - ss) / p
    eq = rrv + U
    peak = np.maximum.accumulate(eq)
    mdd = float((peak - eq).max()) if len(eq) else 0.0
    gpeak = float(peak.max()) if len(peak) else 0.0
    mdd_pct = (mdd / gpeak * 100.0) if gpeak > 0 else np.nan
    return mdd, mdd_pct, gpeak

def run_pair(tk):
    t0 = time.time()
    bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
    if not bars:
        return {'pair': tk, 'error': 'nodata'}
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    p = ps(tk); spread = float(SPECS[tk][3]); n = len(cl)
    atr = atr_series(bars, ATR_N)
    base_evs = []; trail_evs = []; pyr_evs = []
    usd_acc = {'base': 0.0, 'trail': 0.0, 'pyr': 0.0}
    n_acc = {'base': 0, 'trail': 0, 'pyr': 0}
    def commit(cfg, ev, pips, cost):
        (base_evs if cfg == 'base' else (trail_evs if cfg == 'trail' else pyr_evs)).append(ev)
        usd_acc[cfg] += pips * cost; n_acc[cfg] += 1
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= n - 1: continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll: continue
        end_ep = int(e['sess_end_ts'].replace(tzinfo=timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
        if end_idx <= t: continue
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w]); rmax = np.maximum.accumulate(hi[w])
        f = X / 100.0; rng = hh - ll
        lvl = hh - f * rng if ddir == 1 else ll + f * rng
        if ddir == 1:
            lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))
            lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl
            bo_pos = int(np.searchsorted(rmax, hh, side='right'))
            bo_ok = bo_pos < len(rmax) and rmax[bo_pos] > hh
        else:
            lim_pos = int(np.searchsorted(rmax, lvl, side='left'))
            lim_ok = lim_pos < len(rmax) and rmax[lim_pos] >= lvl
            bo_pos = int(np.searchsorted(-rmin, -ll, side='right'))
            bo_ok = bo_pos < len(rmin) and rmin[bo_pos] < ll
        if not (lim_ok or bo_ok): continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        bar_in = t + 1 + pos
        quote_r = tk[3:].upper(); rate = 1.0
        if quote_r != 'USD':
            sym_r, _ = QUOTE_RATE[quote_r]
            tsr, clr = RATE_BARS[sym_r]
            jr = min(int(np.searchsorted(tsr, ts[t], side='left')), len(clr) - 1)
            rate = float(clr[jr])
        cost = pip_cost_usd(tk, rate); atr0 = float(atr[t])
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        end_px = cl[end_idx]
        bu = ((end_px - entry_px) * ddir / p - spread)
        commit('base', (bar_in, end_idx, ddir, entry_px, bu), bu, cost)
        # trail
        seg_i = t + 1 + pos + 1
        if seg_i > end_idx:
            seg_lo = np.empty(0); seg_hi = np.empty(0)
            commit('trail', (bar_in, end_idx, ddir, entry_px, bu), bu, cost)
        else:
            seg_lo = lo[seg_i:end_idx + 1]; seg_hi = hi[seg_i:end_idx + 1]
            px_out, exit_i = end_px, end_idx
            if ddir == 1:
                runmax = np.maximum.accumulate(seg_hi)
                act = runmax - entry_px >= 1.0 * atr0
                if act.any():
                    hit = act & (seg_lo <= runmax - 2.0 * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmax[i] - 2.0 * atr0; exit_i = seg_i + i
            else:
                runmin = np.minimum.accumulate(seg_lo)
                act = entry_px - runmin >= 1.0 * atr0
                if act.any():
                    hit = act & (seg_hi >= runmin + 2.0 * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmin[i] + 2.0 * atr0; exit_i = seg_i + i
            tpips = (px_out - entry_px) * ddir / p - spread
            commit('trail', (bar_in, exit_i, ddir, entry_px, tpips), tpips, cost)
        # pyr: nadd+1 инстансов, все с bar_in до end_idx, epx_k
        if seg_hi.size:
            if ddir == 1: maxgain = float(np.max(seg_hi)) - entry_px
            else: maxgain = entry_px - float(np.min(seg_lo))
        else:
            maxgain = 0.0
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
        for k in range(nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            pk = (end_px - epx_k) * ddir / p - spread
            commit('pyr', (bar_in, end_idx, ddir, epx_k, pk), pk, cost)
    # сводка
    out = {'pair': tk, 'n_base': len(base_evs), 'n_trail': len(trail_evs), 'n_pyr': len(pyr_evs)}
    for cfg, evs in (('base', base_evs), ('trail', trail_evs), ('pyr', pyr_evs)):
        _n = n_acc[cfg]; _usd = usd_acc[cfg]
        out[cfg] = {
            'n': _n,
            'net_usd': round(_usd, 2),
            'net_mean_usd': (round(_usd / _n, 2) if _n else 0.0),
            'mdd_pips': None, 'mdd_pct': None, 'gpeak_pips': None,
        }
        if evs:
            a = mdd_pips(n, cl, p, evs)
            out[cfg]['mdd_pips'] = round(a[0], 2)
            out[cfg]['mdd_pct'] = round(a[1], 3) if not np.isnan(a[1]) else None
            out[cfg]['gpeak_pips'] = round(a[2], 2)
        out[cfg]['events'] = [[int(x[0]), int(x[1]), int(x[2]), float(x[3]), float(x[4])] for x in evs]
    out['t_total'] = round(time.time() - t0, 1)
    return out

RATE_BARS = {}
def main():
    os.makedirs(OUTDIR, exist_ok=True)
    t0 = time.time()
    # rate-пары для конверсии quote->USD
    for sym_r in sorted({QUOTE_RATE[tk[3:].upper()][0] for tk in PAIRS if tk[3:] != 'usd'}):
        b = load_ticker_bars(sym_r, '2019-01-01', '2026-12-31')
        RATE_BARS[sym_r] = (np.array([int(x['ts'].timestamp()) for x in b], dtype='int64'),
                            np.array([x['prc'] for x in b], dtype='float64'))
    # usdrub д��я перевода в ₽
    rub = load_ticker_bars('usdrub', '2019-01-01', '2026-12-31')
    USDRUB = float(np.mean([x['prc'] for x in rub])) if rub else 90.0
    print(f'[usdrub] mean={USDRUB:.2f}', flush=True)
    done = {f[:-5] for f in os.listdir(OUTDIR) if f.endswith('.json')}
    for tk in PAIRS:
        if tk in done:
            print(f'[{tk}] SKIP', flush=True); continue
        print(f'[{tk}] start', flush=True)
        lt = time.time()
        r = run_pair(tk)
        with open(f'{OUTDIR}/{tk}.json', 'w') as f:
            json.dump(r, f)
        print(f'[{tk}] n={r.get("n_base")} t={time.time()-lt:.0f}s tot={time.time()-t0:.0f}s', flush=True)
    # совокупная сводка по 3 конфигам (₽, от базы 50k)
    YRS = 8.0
    cfg_sum = {'base': {'usd': 0.0, 'n': 0}, 'trail': {'usd': 0.0, 'n': 0}, 'pyr': {'usd': 0.0, 'n': 0}}
    mdd_agg = {'base': [], 'trail': [], 'pyr': []}
    for tk in PAIRS:
        f = f'{OUTDIR}/{tk}.json'
        if not os.path.exists(f): continue
        d = json.load(open(f))
        for cfg in cfg_sum:
            if cfg in d and d[cfg]:
                cfg_sum[cfg]['usd'] += d[cfg]['net_usd']
                cfg_sum[cfg]['n'] += d[cfg]['n']
                if d[cfg]['mdd_pct'] is not None: mdd_agg[cfg].append(d[cfg]['mdd_pct'])
    for cfg, v in cfg_sum.items():
        usd = v['usd']; rub = usd * USDRUB
        roi = rub / BASE_RUB * 100.0
        ann = (rub / BASE_RUB) / YRS * 100.0
        m = mdd_agg[cfg]
        mdd_max = max(m) if m else float('nan')
        mdd_med = sorted(m)[len(m) // 2] if m else float('nan')
        print(f'\n=== {cfg}: n={v["n"]} net_usd={usd:,.0f} net_rub={rub:,.0f} '
              f'ROI%={roi:,.0f}  год%={ann:,.0f}  MDD1(max per-pair)={mdd_max:.1f}%  мед={mdd_med:.1f}%', flush=True)
    print('\nALL_DONE', round(time.time() - t0, 1), 's', flush=True)

if __name__ == '__main__':
    main()