#!/usr/bin/env python3
"""H6-fibretr риск-сайзинг (доля капитала g, компаунд) на 115 инструментах AlfaForex.
MDD MTM M1 per-pair, подгонка g под MDD<=15%.

Модель риск-сайзинга (позиция фикс. доля стартового капитала, БЕЗ реинвеста):
  ноционал сделки = g × 50,000 руб ; pnl в пунктах × g × pip → руб
  real_rub_k = g*BASE*bu_k*p/ep_k ; unreal(t)=g*BASE*(cl[t]-ep_x)*d/ep_x
Канон MDD: peak=maximum.accumulate, MDD%=(peak-eq)/peak*100.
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
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades4'
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'


def _utc(s): return s.replace(tzinfo=__import__('datetime').timezone.utc)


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
        for k in range(nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            out['pyr'].append((bar_in, end_idx, ddir, epx_k, (end_px - epx_k) * ddir / p - spread))
    return out


def equity_curve(evs, cl, g, p):
    """Эквити (руб) по M1, позиция фикс. g×BASE (баз 50k, БЕЗ реинвеста).
    Линейна в g: real_rub_k=g*BASE*bu*p/ep ; unreal=g*BASE*(cl[t]-ep)*d/ep.
    Возвращает (eq ndarray, mdd_pct)."""
    n = len(cl)
    if not evs:
        return np.full(n, BASE_RUB), 0.0
    S = []; E = []; D = []; EP = []; BU = []
    for (s, e, d, ep, bu) in evs:
        s = int(s); e = int(e)
        if not (0 <= s < e < n - 1):
            continue
        S.append(s); E.append(e); D.append(int(d)); EP.append(float(ep)); BU.append(float(bu))
    if not S:
        return np.full(n, BASE_RUB), 0.0
    S = np.array(S, dtype='int64'); E = np.array(E, dtype='int64')
    D = np.array(D, dtype='float64'); EP = np.array(EP, dtype='float64'); BU = np.array(BU, dtype='float64')
    const = g * BASE_RUB
    real = np.zeros(n + 1); adiff = np.zeros(n + 1); bdiff = np.zeros(n + 1)
    np.add.at(real, E, const * BU * p / EP)
    np.add.at(adiff, S, const * D / EP); np.subtract.at(adiff, E, const * D / EP)
    np.add.at(bdiff, S, const * D); np.subtract.at(bdiff, E, const * D)
    real_c = np.cumsum(real)[:n]
    A = np.cumsum(adiff)[:n]
    B = np.cumsum(bdiff)[:n]
    eq = BASE_RUB + real_c + cl * A - B
    peak = np.maximum.accumulate(eq)
    mdd = float((peak - eq).max()) if n else 0.0
    mdd_pct = (mdd / peak.max() * 100.0) if peak.max() > 0 else float('nan')
    return eq, mdd_pct


def mdd_at(evs, cl, g, p):
    _, mdd = equity_curve(evs, cl, g, p)
    return mdd


def find_g(evs, cl, p, max_g):
    """Максимальный g с MDD<=15%, ограниченный плечом max_g. Двухэтапно."""
    if not evs or max_g <= 0:
        return None, None, None
    if np.isfinite(max_g) and mdd_at(evs, cl, max_g, p) <= MDD_TARGET:
        eq, mddv = equity_curve(evs, cl, max_g, p)
        net = float(eq[-1] - BASE_RUB)
        return max_g, mddv, net
    hi = float(max_g)
    lo = 0.0
    for _ in range(26):
        mid = (lo + hi) / 2.0
        m = mdd_at(evs, cl, mid, p)
        if m <= MDD_TARGET:
            lo = mid
        else:
            hi = mid
    eq, mddv = equity_curve(evs, cl, lo, p)
    net = float(eq[-1] - BASE_RUB)
    return lo, mddv, net


def canon_point(tk, spec):
    """Каноничный point из forex_specs (FX/metals/crypto); иначе None (оценка из данных)."""
    if tk in SPECS_CANON:
        return float(SPECS_CANON[tk][1])
    return None


def leverage_of(spec):
    """Максимальное плечо (число) из строки '1:40' -> 40.0."""
    lev = spec.get('leverage')
    if isinstance(lev, str) and ':' in lev:
        try:
            return float(lev.split(':')[1])
        except Exception:
            pass
    return 40.0


def run_pair(tk, spec, bars, cl_arr):
    p = spec['point']
    max_g = leverage_of(spec)
    s = detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'))
    res = {'pair': tk, 'type': spec['type'], 'point': p, 'leverage': max_g,
           'n_base': len(s['base']), 'n_trail': len(s['trail']), 'n_pyr': len(s['pyr'])}
    for cfg in ('base', 'trail', 'pyr'):
        evs = s[cfg]
        res[cfg] = None
        if evs:
            g_opt, mdd, net = find_g(evs, cl_arr, p, max_g)
            if g_opt is not None:
                res[cfg] = {'n': len(evs), 'g_opt': g_opt, 'mdd_pct': mdd,
                            'net_rub': net, 'roi_pct': net / BASE_RUB * 100.0}
    return res


def estimate_point(bars):
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    d = np.abs(np.diff(cl))
    d = d[d > 0]
    if len(d) == 0:
        return 0.0001
    return float(np.min(d))


def load_specs():
    return json.load(open(SPECFILE))


def main():
    SPECS4 = load_specs()
    pairs = sorted(SPECS4.keys())
    os.makedirs(OUTDIR, exist_ok=True)
    only = os.environ.get('ONLY_PAIRS')
    if only:
        pairs = [x.strip() for x in only.split(',') if x.strip()]
    t0 = time.time()
    done = set(f[:-5] for f in os.listdir(OUTDIR) if f.endswith('.json'))
    if not os.environ.get('FORCE'):
        pairs = [tk for tk in pairs if tk not in done]
        if only:  # при ONLY_PAIRS всё равно уважать resume
            pairs = [tk for tk in pairs if tk not in done]
    print(f'resume: {len(pairs)} remaining of universe', flush=True)
    for tk in pairs:
        spec = SPECS4[tk]
        lt = time.time()
        bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
        if not bars:
            print(f'[{tk}] nodata', flush=True); continue
        cl = np.array([b['prc'] for b in bars], dtype='float64')
        cp = canon_point(tk, spec)
        if cp is not None:
            spec['point'] = cp
        elif spec.get('point') in (None, 0, 'auto'):
            spec['point'] = estimate_point(bars)
        r = run_pair(tk, spec, bars, cl)
        c = r.get('base')
        print(f'[{tk}] p={spec["point"]} n_b={r["n_base"]} '
              f'g={(c["g_opt"] if c else None):.2f} mdd={(c["mdd_pct"] if c else None):.2f} '
              f'roi={(c["roi_pct"] if c else None):.0f} t={time.time()-lt:.0f}s tot={time.time()-t0:.0f}s', flush=True)
        with open(f'{OUTDIR}/{tk}.json', 'w') as f:
            json.dump(r, f, ensure_ascii=False)
        del bars, cl, r
        import gc; gc.collect()
    print('ALL_DONE', round(time.time() - t0, 1), 's', flush=True)


if __name__ == '__main__':
    main()
