#!/usr/bin/env python3
"""H6-fibretr риск-сайзинг v5 — честные метрики.

Фиксы против ampl_seq4:
  1. PYR: каждый доливок-лот букается с СВОЕГО бара касания epx_k (real bar_in),
     не с общего bar_in входа (ampl_seq4 букал 3-лот одним батчем с баре входа —
     фантомный unrealized, locked 3x).
  2. Честный капитал: capital = max(MDD_abs/0.15, peak_open * margin_pos),
     где margin_pos = g*BASE/leverage (маржа на 1 открытую позицию).
     ROI% = net/capital, CAGR = (1+net/capital)^(1/years)-1.
  3. Репорт cap-bound (g==leverage) — там MDD НЕ подгонка, кап плеча.

Модель позиции фикс. ноционал (БЕЗ реинвеста): notional = g*50_000 руб.
"""
import sys, json, time, os
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_RUB = 50_000.0
MDD_TARGET = 15.0
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades5'
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'


def _utc(s):
    return s.replace(tzinfo=__import__('datetime').timezone.utc)


def detect_events(bars, p, spread_pts, spread_pct):
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    atr = atr_series(bars, ATR_N)
    out = {'base': [], 'trail': [], 'pyr': []}
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= n - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_idx = int(np.searchsorted(ts, int(_utc(e['sess_end_ts']).timestamp()), side='left')) - 1
        if end_idx <= t:
            continue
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
        if not (lim_ok or bo_ok):
            continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        bar_in = t + 1 + pos
        atr0 = float(atr[t])
        if not np.isfinite(atr0) or atr0 <= 0:
            atr0 = 0.0001
        end_px = cl[end_idx]
        spread = (entry_px * (spread_pct / 100.0) / p) if spread_pct is not None else spread_pts
        bu = ((end_px - entry_px) * ddir / p - spread)
        out['base'].append((bar_in, end_idx, ddir, entry_px, bu))
        seg_i = bar_in + 1
        if seg_i > end_idx:
            seg_lo = np.empty(0); seg_hi = np.empty(0)
            out['trail'].append((bar_in, end_idx, ddir, entry_px, bu))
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
            out['trail'].append((bar_in, exit_i, ddir, entry_px, (px_out - entry_px) * ddir / p - spread))
        if seg_hi.size:
            maxgain = (float(np.max(seg_hi)) - entry_px) if ddir == 1 else (entry_px - float(np.min(seg_lo)))
        else:
            maxgain = 0.0
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
        # доливки: каждая с СВОЕГО бара касания epx_k (real pyramid)
        for k in range(1, nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            if ddir == 1:
                hitb = np.nonzero(hi[bar_in:end_idx + 1] >= epx_k)[0]
            else:
                hitb = np.nonzero(lo[bar_in:end_idx + 1] <= epx_k)[0]
            if hitb.size == 0:
                continue
            j = bar_in + int(hitb[0])
            if j >= end_idx:
                continue
            out['pyr'].append((j, end_idx, ddir, epx_k, (end_px - epx_k) * ddir / p - spread))
    return out


def equity_and_metrics(evs, cl, n, p, g, leverage, compute_peak=True):
    """Один pass по барам: equity (руб), *_abs, peak_open, честный капитал/ROI/CAGR."""
    if not evs:
        return {'n': 0, 'mdm15': True}
    S = []; E = []; D = []; EP = []; BU = []
    for (s, e, d, ep, bu) in evs:
        s = int(s); e = int(e)
        if not (0 <= s < e < n - 1):
            continue
        S.append(s); E.append(e); D.append(int(d)); EP.append(float(ep)); BU.append(float(bu))
    if not S:
        return {'n': 0, 'mdm15': True}
    S = np.array(S, dtype='int64'); E = np.array(E, dtype='int64')
    D = np.array(D, dtype='float64'); EP = np.array(EP, dtype='float64'); BU = np.array(BU, dtype='float64')
    const = g * BASE_RUB
    real = np.zeros(n + 1); adiff = np.zeros(n + 1); bdiff = np.zeros(n + 1)
    np.add.at(real, E, const * BU * p / EP)
    np.add.at(adiff, S, const * D / EP); np.subtract.at(adiff, E, const * D / EP)
    np.add.at(bdiff, S, const * D); np.subtract.at(bdiff, E, const * D)
    real_c = np.cumsum(real)[:n]
    A = np.cumsum(adiff)[:n]; B = np.cumsum(bdiff)[:n]
    eq = BASE_RUB + real_c + cl * A - B
    peak = np.maximum.accumulate(eq)
    mdd_abs = float((peak - eq).max()) if n else 0.0
    mdd_pct = (mdd_abs / peak.max() * 100.0) if peak.max() > 0 else float('nan')
    # пик одновременно открытых позиций (каждая = 1 ноционал)
    peak_open = 0.0
    if compute_peak:
        oc = np.zeros(n + 2)
        np.add.at(oc, S, 1); np.subtract.at(oc, E + 1, 1)
        peak_open = float(np.cumsum(oc).max()) if n else 0.0
    net = float(eq[-1] - BASE_RUB)
    margin_pos = const / leverage if leverage and leverage > 0 else const
    capital = max(mdd_abs / (MDD_TARGET / 100.0), peak_open * margin_pos)
    roi_pct = net / capital * 100.0 if capital > 0 else float('nan')
    # годы из временной оси (примерно): full period ~7.9y
    years = 7.9
    cagr = (1 + net / capital) ** (1 / years) - 1 if capital > 0 and (1 + net / capital) > 0 else float('nan')
    return {
        'n': int(len(S)), 'g_opt': float(g), 'leverage': float(leverage),
        'mdd_pct': float(mdd_pct), 'mdd_abs': float(mdd_abs), 'net_rub': float(net),
        'peak_open': float(peak_open), 'margin_pos': float(margin_pos),
        'capital_rub': float(capital), 'roi_pct': float(roi_pct), 'cagr': float(cagr),
        'cap_bound': bool(g and leverage and abs(g - leverage) <= 1e-6),
        'mdm15': bool(mdd_pct <= MDD_TARGET + 1e-9),
    }


def find_g(evs, cl, p, max_g, leverage):
    if not evs or max_g <= 0:
        return None
    n = len(cl)
    # cheap mdd for bisection (no peak_open)
    def mdd(g):
        return equity_and_metrics(evs, cl, n, p, g, leverage, compute_peak=False)['mdd_pct']
    if mdd(max_g) <= MDD_TARGET:
        return max_g
    hi = float(max_g); lo = 0.0
    for _ in range(26):
        mid = (lo + hi) / 2.0
        if mdd(mid) <= MDD_TARGET:
            lo = mid
        else:
            hi = mid
    return lo


def canon_point(tk, spec):
    if tk in SPECS_CANON:
        return float(SPECS_CANON[tk][1])
    return None


def leverage_of(spec):
    lev = spec.get('leverage')
    if isinstance(lev, str) and ':' in lev:
        try:
            return float(lev.split(':')[1])
        except Exception:
            pass
    return 40.0


def estimate_point(bars):
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    d = np.abs(np.diff(cl)); d = d[d > 0]
    if len(d) == 0:
        return 0.0001
    return float(np.min(d))


def run_pair(tk, spec, bars, cl_arr):
    p = spec['point']
    leverage = leverage_of(spec)
    max_g = leverage
    n = len(cl_arr)
    s = detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'))
    res = {'pair': tk, 'type': spec['type'], 'point': p, 'leverage': leverage,
           'n_base': len(s['base']), 'n_trail': len(s['trail']), 'n_pyr': len(s['pyr'])}
    for cfg in ('base', 'trail', 'pyr'):
        evs = s[cfg]
        res[cfg] = None
        if evs:
            g = find_g(evs, cl_arr, p, max_g, leverage)
            if g is not None:
                res[cfg] = equity_and_metrics(evs, cl_arr, n, p, g, leverage)
    return res


def load_specs():
    return json.load(open(SPECFILE))


_SPECS4 = None


def worker(tk, spec_local):
    """Прогнать ОДНУ пару, сохранить json. spec_local — копия (не мутировать глобал)."""
    lt = time.time()
    bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
    if not bars:
        print(f'[{tk}] nodata', flush=True)
        return
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    cp = canon_point(tk, spec_local)
    if cp is not None:
        spec_local['point'] = cp
    elif spec_local.get('point') in (None, 0, 'auto'):
        spec_local['point'] = estimate_point(bars)
    r = run_pair(tk, spec_local, bars, cl)
    c = r.get('base')
    gs = f'{c["g_opt"]:.2f}' if c else 'None'
    ms = f'{c["mdd_pct"]:.2f}' if c else 'None'
    cas = f'{c["cagr"]*100:.1f}%' if c else 'None'
    capn = c['capital_rub'] if c else 0
    print(f'[{tk}] p={spec_local["point"]} n_b={r["n_base"]} g={gs} mdd={ms} cap={capn:,.0f} cagr={cas} t={time.time()-lt:.0f}s', flush=True)
    with open(f'{OUTDIR}/{tk}.json', 'w') as f:
        json.dump(r, f, ensure_ascii=False)


def _proc_pair(tk):
    if _SPECS4 is None:
        raise RuntimeError('parallel worker needs specs')
    worker(tk, dict(_SPECS4[tk]))


def _init_specs():
    global _SPECS4
    _SPECS4 = load_specs()


def single_worker(tk):
    global _SPECS4
    if _SPECS4 is None:
        _SPECS4 = load_specs()
    worker(tk, dict(_SPECS4[tk]))


def main():
    global _SPECS4
    _SPECS4 = load_specs()
    pairs = sorted(_SPECS4.keys())
    os.makedirs(OUTDIR, exist_ok=True)
    only = os.environ.get('ONLY_PAIRS')
    if only:
        pairs = [x.strip() for x in only.split(',') if x.strip()]
    t0 = time.time()
    done = set(f[:-5] for f in os.listdir(OUTDIR) if f.endswith('.json'))
    if not os.environ.get('FORCE'):
        pairs = [tk for tk in pairs if tk not in done]
    print(f'resume: {len(pairs)} remaining of {len(_SPECS4)}', flush=True)
    np_ = int(os.environ.get('PARALLEL', '1'))
    if np_ > 1:
        import multiprocessing as mp
        ctx = mp.get_context('spawn')
        with ctx.Pool(np_, initializer=_init_specs) as pool:
            for _ in pool.imap_unordered(_proc_pair, pairs):
                pass
        print('ALL_DONE', round(time.time() - t0, 1), 's', flush=True)
        return
    for tk in pairs:
        single_worker(tk)
    print('ALL_DONE', round(time.time() - t0, 1), 's', flush=True)


if __name__ == '__main__':
    main()