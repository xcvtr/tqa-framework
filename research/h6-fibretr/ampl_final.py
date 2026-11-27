#!/usr/bin/env python3
"""H6-fibretr: базовая сетка конфигов (запуск ≤15 мин), 13 пар, честный спред AlfaForex.
Конфиги: base, trail_1.0_2.0, pyr_0.5_2. Векторизованный детект + расчёт.
Результат -> ampl_final.json
"""
import sys, json, time
from datetime import timezone
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP

PAIRS = ['audusd','audjpy','eurgbp','eurjpy','eurusd','gbpjpy','gbpusd',
         'usdcad','usdchf','usdjpy','nzdusd','euraud','xauusd']
PIP = {p: (0.01 if p in ('usdjpy','audjpy','gbpjpy','eurjpy','xauusd') else 0.0001)
       for p in PAIRS}
X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
GO = 723130.0
OUT = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_final.json'

L_MIN, L_MAX = 2, 5
SESS_END_HOUR = {0: 8, 1: 13, 2: 22}

def ps(p): return PIP[p]

def pip_cost_usd(pair, prc):
    s = SPECS[pair]; contract = s[0]; pip = ps(pair)
    quote = QUOTE_MAP.get(pair, 'USD')
    cvt = 1.0
    if quote != 'USD':
        cvt = prc if pair[3:] == 'USD' else (1.0 / prc if prc > 0 else float('nan'))
    return contract * pip * cvt

def tstat(vals):
    v = np.asarray(vals, dtype=float); v = v[np.isfinite(v)]
    if len(v) < 2: return 0.0
    m = float(np.mean(v)); sd = float(np.std(v, ddof=1))
    return 0.0 if sd <= 0 else m / (sd / np.sqrt(len(v)))

# ---------- быстрый векторный детект (логика strategies/fibretr/detect.py 1:1) ----------
def fast_detect(bars):
    m = len(bars)
    if m < ATR_N + L_MIN:
        return []
    ts = np.empty(m, dtype='int64')
    op = np.empty(m, dtype='float64'); hi = np.empty(m, dtype='float64')
    lo = np.empty(m, dtype='float64'); cl = np.empty(m, dtype='float64')
    for i, b in enumerate(bars):
        dt = b['ts']
        # ts — datetime naive UTC
        ts[i] = int(dt.replace(tzinfo=timezone.utc).timestamp())
        op[i] = b['opn']; hi[i] = b['hi']; lo[i] = b['lo']; cl[i] = b['prc']

    # ATR = SMA(TR,14)
    tr = np.empty(m, dtype='float64')
    tr[0] = hi[0] - lo[0]
    if m > 1:
        tr[1:] = np.maximum(hi[1:] - lo[1:],
                            np.maximum(np.abs(hi[1:] - cl[:-1]), np.abs(lo[1:] - cl[:-1])))
    atr = np.full(m, np.nan, dtype='float64')
    cs = np.cumsum(tr)
    atr[ATR_N - 1] = cs[ATR_N - 1] / ATR_N
    if m > ATR_N:
        atr[ATR_N:] = (cs[ATR_N:] - cs[:-ATR_N]) / ATR_N

    # час и день для каждого бара (один раз)
    from datetime import datetime as _dt
    hrs = np.empty(m, dtype='int16')
    dates = np.empty(m, dtype=object)
    for i, b in enumerate(bars):
        d = b['ts']
        hrs[i] = d.hour
        dates[i] = d.date().isoformat()
    sess = np.where(hrs < 8, 0, np.where(hrs < 13, 1, np.where(hrs < 22, 2, -1)))

    # конец сессии для каждого бара: unix-epoch
    end_epoch = np.empty(m, dtype='int64')
    valid_end = np.zeros(m, dtype=bool)
    for i in range(m):
        s = sess[i]
        if s < 0:
            continue
        d = bars[i]['ts']
        eh = SESS_END_HOUR[s]
        ed = d.replace(hour=eh, minute=0, second=0, microsecond=0)
        end_epoch[i] = int(ed.replace(tzinfo=timezone.utc).timestamp())
        valid_end[i] = True

    # move матрица (m, L_MAX) и best r/L
    move = np.full((m, L_MAX + 1), np.nan, dtype='float64')
    for L in range(L_MIN, L_MAX + 1):
        mv = np.abs(cl[L - 1:] - op[:m - L + 1])
        move[L - 1:, L] = mv
    r_mat = move / atr[:, None]  # (m, L_MAX+1)
    # маска r >= RAT
    ok = (r_mat >= RAT) & np.isfinite(r_mat)
    # best r и L для каждого t
    best_r = np.full(m, np.nan, dtype='float64')
    best_L = np.zeros(m, dtype='int16')
    for t in range(L_MIN - 1, m):
        row_ok = ok[t]
        if not row_ok.any():
            continue
        cand = np.where(row_ok)[0]
        # L значения candidate + L_MIN? row_ok индексируется по L (0..L_MAX), реальный L = индекс
        real_L = cand  # move[:, L] лежит в столбце L, реальный L = индекс столбца
        rr = r_mat[t, cand]
        bi = int(np.argmax(rr))
        best_r[t] = rr[bi]
        best_L[t] = real_L[bi]

    events = []
    for t in range(L_MIN - 1, m):
        if not np.isfinite(best_r[t]):
            continue
        s = int(sess[t])
        if s < 0:
            continue
        if not valid_end[t]:
            continue
        ee = end_epoch[t]
        end_pos = int(np.searchsorted(ts, ee, side='left')) - 1
        if end_pos <= t:
            continue
        L = int(best_L[t])
        ddir = 'LONG' if cl[t] >= op[t - L + 1] else 'SHORT'
        hh = float(np.max(hi[t - L + 1:t + 1]))
        ll = float(np.min(lo[t - L + 1:t + 1]))
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        f = X / 100.0; rng = hh - ll
        if ddir == 'LONG':
            lvl = hh - f * rng; brk = hh
        else:
            lvl = ll + f * rng; brk = ll
        events.append({
            'idx_impulse': int(t), 'direction': ddir, 'hh': hh, 'll': ll,
            'level_limit': lvl, 'level_break': brk,
            'sess_end_ts': bars[t]['ts'].replace(hour=SESS_END_HOUR[s],
                                                 minute=0, second=0, microsecond=0),
            'sess': s, 'day': dates[t], 'L': L, 'rat': float(best_r[t]),
            'entry': ENTRY, 'move': float(best_r[t] * atr[t]), 'atr': float(atr[t]),
        })
    events.sort(key=lambda e: e['idx_impulse'])
    return events

# ---------- расчёт сделок ----------
def run_pair(pair, bars):
    events = fast_detect(bars)
    if not events:
        return None
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    p = ps(pair); spread = float(SPECS[pair][3])
    base = []; trail = []; pyr = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= len(cl) - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_dt = e['sess_end_ts']
        end_ep = int(end_dt.replace(tzinfo=timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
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
        cost = pip_cost_usd(pair, entry_px)

        def usd(px_out, exit_idx):
            return ((px_out - entry_px) * ddir / p - spread) * cost, int(ts[exit_idx])

        # BASE
        bu, bex = usd(cl[end_idx], end_idx)
        base.append((pair, entry_px, bex, bu))
        seg_lo = lo[pos + 1:end_idx + 1]; seg_hi = hi[pos + 1:end_idx + 1]
        if len(seg_lo) == 0:
            trail.append((pair, entry_px, bex, bu)); pyr.append((pair, entry_px, bex, bu))
            continue
        # TRAIL act=1.0, trail=2.0
        px_out, exit_i = cl[end_idx], end_idx
        if ddir == 1:
            runmax = np.maximum.accumulate(seg_hi)
            act = runmax - entry_px >= 1.0 * float(e['atr'])
            if act.any():
                hit = act & (seg_lo <= runmax - 2.0 * float(e['atr']))
                if hit.any():
                    i = int(np.argmax(hit))
                    px_out = runmax[i] - 2.0 * float(e['atr']); exit_i = pos + 1 + i
        else:
            runmin = np.minimum.accumulate(seg_lo)
            act = entry_px - runmin >= 1.0 * float(e['atr'])
            if act.any():
                hit = act & (seg_hi >= runmin + 2.0 * float(e['atr']))
                if hit.any():
                    i = int(np.argmax(hit))
                    px_out = runmin[i] + 2.0 * float(e['atr']); exit_i = pos + 1 + i
        tu, tex = usd(px_out, exit_i)
        trail.append((pair, entry_px, tex, tu))
        # PYR P=0.5, N=2
        if ddir == 1:
            rm2 = np.maximum.accumulate(seg_hi); maxgain = float(rm2[-1]) - entry_px
        else:
            rm2 = np.minimum.accumulate(seg_lo); maxgain = entry_px - float(rm2[-1])
        atr0 = float(e['atr'])
        full = int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0
        nadd = min(2, full)
        pnl_usd = 0.0
        for k in range(nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            pnl_usd += ((cl[end_idx] - epx_k) * ddir / p - spread) * cost
        pyr.append((pair, entry_px, bex, pnl_usd))
    return {'base': base, 'trail': trail, 'pyr': pyr}

def main():
    t0 = time.time()
    all_rows = {'base': [], 'trail': [], 'pyr': []}
    per_pair = {'base': {}, 'trail': {}, 'pyr': {}}
    pair_pips_base = {}
    for tk in PAIRS:
        print(f'load {tk}', flush=True)
        lt = time.time()
        bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
        print(f'  {tk}: bars={len(bars)} load={time.time()-lt:.1f}s', flush=True)
        if not bars:
            continue
        lt = time.time()
        r = run_pair(tk, bars)
        print(f'  {tk}: detect+run={time.time()-lt:.1f}s', flush=True)
        if not r:
            continue
        if r['base']:
            pips_arr = np.array([u / pip_cost_usd(tk, ep) for _, ep, _, u in r['base']])
            pair_pips_base[tk] = float(pips_arr.mean())
        for c in all_rows:
            all_rows[c].extend(r[c])
            vals = np.array([u for _, _, _, u in r[c]])
            per_pair[c][tk] = float(vals.mean()) if len(vals) else float('nan')
        print(f'  {tk}: events={len(r["base"])} done={time.time()-t0:.0f}s', flush=True)

    out = {'period': '2019-01-01..2026-12-31', 'pairs': PAIRS, 'go_usd': GO,
           'configs': {}}
    for c in ('base', 'trail', 'pyr'):
        rows = all_rows[c]
        if not rows:
            out['configs'][c] = {'n': 0}; continue
        rows_sorted = sorted(rows, key=lambda x: x[2])
        pnl = np.array([u for _, _, _, u in rows_sorted], dtype=float)
        n = len(pnl)
        mean_usd = float(pnl.mean()); sum_usd = float(pnl.sum())
        wr = float((pnl > 0).mean())
        ec = np.cumsum(pnl)
        mdd_usd = float((np.maximum.accumulate(ec) - ec).max())
        ppm = np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c]])
        cross = int((ppm > 0).sum()); t = tstat(ppm)
        roi = sum_usd / GO * 100.0
        out['configs'][c] = {
            'n': int(n), 'mean_usd': round(mean_usd, 2), 'sum_usd': round(sum_usd, 0),
            'wr': round(wr, 4), 'cross': cross, 't': round(t, 2),
            'mdd_usd': round(mdd_usd, 0), 'roi_pct': round(roi, 2),
            'by_pair': {p: round(per_pair[c][p], 2) for p in PAIRS},
        }
    out['mean_pips_base'] = {k: round(v, 3) for k, v in pair_pips_base.items()}
    with open(OUT, 'w') as fp:
        json.dump(out, fp, indent=1)
    print('=== RESULT ===', flush=True)
    for c in ('base', 'trail', 'pyr'):
        d = out['configs'][c]
        if d.get('n', 0) == 0:
            print(c, 'empty'); continue
        print(f"{c:14s} n={d['n']:>7d} mean=${d['mean_usd']:>9.2f} sum=${d['sum_usd']:>13,.0f} "
              f"wr={d['wr']:.3f} cross={d['cross']}/13 mdd=${d['mdd_usd']:>11,.0f} t={d['t']:.2f} roi={d['roi_pct']:.1f}%", flush=True)
    print('mean pips/base per pair:', out['mean_pips_base'], flush=True)
    print('OUT', OUT, 'total', round(time.time() - t0, 1), 's', flush=True)

if __name__ == '__main__':
    main()
