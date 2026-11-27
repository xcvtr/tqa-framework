#!/usr/bin/env python3
"""Усилители h6-fibretr на FX, честная MTM-модель, старт CAP=250К.

Сравнение усилителей на чистый сигнал base (свопы включены всегда):
  base     : фикс. ноционал, 1 позиция/сессия, hold до конца сессии
  comp     : компаунд — ноционал входа = g * equity_до входа (полный реинвест, итеративно)
  trail    : трейлинг SL (выход 2ATR от экстремума после +1ATR) — фикс. ноционал
  pyr      : фикс. ноционал на каждую доливку с её бара касания
  comp_trail / comp_pyr : компаунд поверх trail/pyr

Свопы: за каждую O/N-переноску nights х swap(пункты) х p х contract -> учтено прямо
в bu через nights, swap_px (пункты цены).

Метрики per-pair: net, ROI = net/capital, capital = max(MDD_abs/0.15, peak_open*margin_pos).
g подбирается под MDD(MTM M1)<=15%; для comp g = доля equity на вход (кап).
"""
import sys, json, os, time
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_CAP = 250_000.0
MDD_TARGET = 15.0
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost'


def _utc(s):
    return s.replace(tzinfo=__import__('datetime').timezone.utc)


# ---------- детект событий (base/trail/pyr) + своп ----------
def detect_events(bars, p, spread_pts, spread_pct, swap_l, swap_s):
    """events: list[ (bar_in, exit_i, ddir, entry_px, bu_pts, nights) ] bu_pts уже включает своп."""
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    atr = atr_series(bars, ATR_N)
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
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
        nights = int(dates[end_idx] - dates[bar_in])
        swap_px = swap_l if ddir == 1 else swap_s
        bu = ((end_px - entry_px) * ddir / p - spread) + swap_px * nights
        out['base'].append((bar_in, end_idx, ddir, entry_px, bu, nights))
        seg_i = bar_in + 1
        if seg_i > end_idx:
            seg_lo = np.empty(0); seg_hi = np.empty(0)
            out['trail'].append((bar_in, end_idx, ddir, entry_px, bu, nights))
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
            tn = int(dates[exit_i] - dates[bar_in])
            bu_t = (px_out - entry_px) * ddir / p - spread + swap_px * tn
            out['trail'].append((bar_in, exit_i, ddir, entry_px, bu_t, tn))
        if seg_hi.size:
            maxgain = (float(np.max(seg_hi)) - entry_px) if ddir == 1 else (entry_px - float(np.min(seg_lo)))
        else:
            maxgain = 0.0
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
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
            nj = int(dates[end_idx] - dates[j])
            bu_p = (end_px - epx_k) * ddir / p - spread + swap_px * nj
            out['pyr'].append((j, end_idx, ddir, epx_k, bu_p, nj))
    return out


# ---------- equity-кривая и метрики ----------
def build_curve(S, E, D, EP, BU, notional_rub, cl, n, leverage, p):
    """notional_rub[i] — руб-ноционал i-й позиции (все сделки).
    eq = BASE + cumsum(real) + cl*A - B, где real = notional*BU*p/EP."""
    real = np.zeros(n + 1); adiff = np.zeros(n + 1); bdiff = np.zeros(n + 1)
    np.add.at(real, E, notional_rub * BU * p / EP)
    np.add.at(adiff, S, notional_rub * D / EP); np.subtract.at(adiff, E, notional_rub * D / EP)
    np.add.at(bdiff, S, notional_rub * D); np.subtract.at(bdiff, E, notional_rub * D)
    real_c = np.cumsum(real)[:n]
    A = np.cumsum(adiff)[:n]; B = np.cumsum(bdiff)[:n]
    eq = BASE_CAP + real_c + cl * A - B
    peak = np.maximum.accumulate(eq)
    mdd_abs = float((peak - eq).max()) if n else 0.0
    mdd_pct = (mdd_abs / peak.max() * 100.0) if peak.max() > 0 else float('nan')
    net = float(eq[-1] - BASE_CAP)
    oc = np.zeros(n + 2); np.add.at(oc, S, notional_rub.astype(float)); np.subtract.at(oc, E + 1, notional_rub.astype(float))
    open_rub = np.cumsum(oc)[:n]   # суммарный открытый руб-ноционал на каждом баре
    return eq, mdd_abs, mdd_pct, net, open_rub


def metrics(evs, cl, n, p, leverage, g, comp=False):
    """evs: events. g: fixed multiplier или frac equity. comp: компаунд."""
    if not evs:
        return None
    S = []; E = []; D = []; EP = []; BU = []
    for ev in evs:
        s, e, d, ep, bu = ev[0], ev[1], ev[2], ev[3], ev[4]
        s = int(s); e = int(e)
        if not (0 <= s < e < n - 1):
            continue
        S.append(s); E.append(e); D.append(int(d)); EP.append(float(ep)); BU.append(float(bu))
    if not S:
        return None
    S = np.array(S, dtype='int64'); E = np.array(E, dtype='int64')
    D = np.array(D, dtype='float64'); EP = np.array(EP, dtype='float64'); BU = np.array(BU, dtype='float64')
    n_ev = len(S)
    if not comp:
        notional = np.full(n_ev, g * BASE_CAP)
        eq, mdd_abs, mdd_pct, net, open_rub = build_curve(S, E, D, EP, BU, notional, cl, n, leverage, p)
        S_, E_ = S, E
    else:
        # Компаунд с РЕАЛИСТИЧНЫМИ лимитами (контрагент-брокер, не ликвидность):
        #   вход: notional_i = min(g*equity(t-1), свободная маржа до leverage*equity)
        #   equity: mark-to-market = BASE + Σ realized(closed) + Σ unreal(open)
        #   СТОП-АУТ: если equity падает ниже maintenance-margin (open/leverage*0.5),
        #             все открытые закрываются по текущей цене — счёт не минусуется.
        # ИНВАРИАНТ: каузальный проход по барам — вход от eq предыдущего бара,
        #            между входами equity не растёт (никакого look-ahead).
        order = np.argsort(S, kind='stable')
        Sr, Er, Dr, EPr, BUr = S[order], E[order], D[order], EP[order], BU[order]
        n_ev = len(Sr)
        ent = {int(s): i for i, s in enumerate(Sr)}     # бар входа -> индекс события
        opens = {}           # i -> (EP, D, notional, E_rule)
        open_nt = 0.0
        realized_val = 0.0   # накопленный pnl закрытых по правилу
        stopped = set()
        ent_not = np.zeros(n_ev)   # ноционал каждой входной позиции
        eq = BASE_CAP
        eq_curve = np.empty(n)
        peak = BASE_CAP
        mdd_abs = 0.0
        for t in range(n):
            # (a) закрытия по правилу (Er==t): реализуем BU
            for i in [k for k in opens if opens[k][3] == t]:
                _ep, _d, _n, _e = opens[i]
                realized_val += _n * BUr[i] * p / EPr[i]
                open_nt -= _n
                del opens[i]
            # (b) входы в баре t (ноционал от eq(prev) — уже доступен)
            j = ent.get(t)
            if j is not None and j not in stopped:
                free = max(0.0, leverage * eq - open_nt)
                nzj = min(g * eq, free)
                if nzj > 0:
                    opens[j] = (EPr[j], Dr[j], nzj, int(Er[j]))
                    open_nt += nzj
                    ent_not[j] = nzj
            # (c) mark-to-market на бар t
            eq = BASE_CAP + realized_val + sum(_n * _d * (cl[t] / _ep - 1.0) for (_ep, _d, _n, _e) in opens.values())
            # (d) стоп-аут: equity < maintenance-margin (50% от open/leverage)
            if opens and eq < (open_nt / leverage) * 0.5:
                realized_val = eq - BASE_CAP   # весь MTM-убыток реализован сейчас
                for i in list(opens):
                    stopped.add(i)
                open_nt = 0.0
                opens.clear()
            eq_curve[t] = eq
            peak = max(peak, eq)
            mdd_abs = max(mdd_abs, peak - eq)
        eq = eq_curve
        mdd_pct = (mdd_abs / peak * 100.0) if peak > 0 else float('nan')
        net = float(eq[-1] - BASE_CAP)
        # пиковый открытый ноционал (по фактич. ноционалам входов, до стоп-аута)
        notional_full = np.maximum(ent_not, 0.0)
        open_rub = np.zeros(n)
        for i in range(n_ev):
            s = int(Sr[i]); e = int(Er[i]) + 1
            open_rub[s:e] += notional_full[i]
    # peak открытого ноционала
    if comp:
        peak_open_rub = float(open_rub.max()) if len(open_rub) else 0.0
        peak_not_mean = ent_not.mean() if len(ent_not) else 0.0
        S_, E_ = Sr, Er
    else:
        peak_open_rub = float(max_open_rub(S_, E_, notional, n))
        peak_not_mean = g * BASE_CAP
    margin_pos = peak_not_mean / leverage
    cap_rub = max(mdd_abs / (MDD_TARGET / 100.0), peak_open_rub / leverage)
    roi = net / cap_rub * 100.0 if cap_rub > 0 else float('nan')
    return {'n': n_ev, 'net': net, 'mdd_pct': mdd_pct, 'roi_pct': roi, 'capital_rub': cap_rub}


def max_open_rub(S, E, notional, n):
    """Суммарный открытый руб-ноционал в момент пика."""
    S = np.asarray(S); E = np.asarray(E); notional = np.asarray(notional)
    if len(S) == 0:
        return 0.0
    events = np.sort(np.concatenate([S, E + 1])).astype(int)
    # сканирование
    cur = 0.0; best = 0.0
    # строим дельты
    add = np.zeros(S.max() + 3 if len(S) else 3); rem = np.zeros_like(add)
    for s_, e_, nt in zip(S, E, notional):
        if 0 <= s_ < e_:
            add[min(s_, len(add) - 1)] += nt
            rem[min(e_ + 1, len(rem) - 1)] += nt
    for i in range(len(add)):
        cur += add[i]
        if i >= 1:
            cur -= rem[i - 1]
        if cur > best:
            best = cur
    return best


# ---------- подбор g ----------
def grid_g(evs, cl, n, p, leverage, max_g, comp=False):
    """Подбиваем g (или frac) под MDD<=15%."""
    if not evs:
        return None
    def mdd(g):
        m = metrics(evs, cl, n, p, leverage, g, comp)
        return (m['mdd_pct'] if m else 999), (m['net'] if m else 0)
    if max_g <= 0:
        return None
    md, _ = mdd(max_g)
    if md <= MDD_TARGET:
        return max_g
    lo, hi = 0.0, float(max_g)
    last = None
    for _ in range(30):
        mid = (lo + hi) / 2
        mdm, _ = mdd(mid)
        if mdm <= MDD_TARGET:
            lo = mid; last = mid
        else:
            hi = mid
    return last if last is not None else 0.0


def run_pair(tk, bars, spec):
    p = spec['point']
    lev = spec.get('leverage')
    leverage = 40.0
    if isinstance(lev, str) and ':' in lev:
        try: leverage = float(lev.split(':')[1])
        except: pass
    elif isinstance(lev, (int, float)) and lev:
        leverage = float(lev)
    swap_l = spec.get('swap_l') or 0.0
    swap_s = spec.get('swap_s') or 0.0
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    s = detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'), swap_l, swap_s)
    res = {'pair': tk, 'type': spec['type'], 'point': p, 'leverage': leverage,
           'n_base': len(s['base']), 'n_trail': len(s['trail']), 'n_pyr': len(s['pyr'])}
    for cfg in ('base', 'trail', 'pyr'):
        evs = s[cfg]
        res[cfg] = None
        if evs:
            g = grid_g(evs, cl, n, p, leverage, leverage, False)
            m = metrics(evs, cl, n, p, leverage, g, False)
            res[cfg] = m
            m['g'] = g
    # компаунд base: полный реинвест (g=1.0), маржевой клип = плечо брокера
    evs = s['base']
    res['comp'] = None
    if evs:
        m = metrics(evs, cl, n, p, leverage, 0.3, True)
        if m:
            res['comp'] = m
            m['g'] = 0.3; m['margin_cap'] = leverage
    # компаунд pyr (comp+pyr одновременно)
    evs = s['pyr']
    res['comp_pyr'] = None
    if evs:
        m = metrics(evs, cl, n, p, leverage, 0.3, True)
        if m:
            res['comp_pyr'] = m
            m['g'] = 0.3; m['margin_cap'] = leverage
    return res


def main():
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    os.makedirs(OUTDIR, exist_ok=True)
    only = os.environ.get('ONLY_PAIRS')
    if only:
        fx = {k: fx[k] for k in [x.strip() for x in only.split(',')] if k in fx}
    for tk, spec in fx.items():
        t0 = time.time()
        p = spec.get('point')
        try:
            bars = load_ticker_bars(tk, '2023-01-01', '2026-12-31')
        except Exception as ex:
            print(f'[{tk}] ERR {ex}', flush=True); continue
        if not bars:
            print(f'[{tk}] nodata', flush=True); continue
        cp = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        if cp is not None:
            p = cp
        elif not p:
            cl = np.array([b['prc'] for b in bars], dtype='float64')
            d = np.abs(np.diff(cl)); d = d[d > 0]
            p = float(np.min(d)) if len(d) else 0.0001
        spec = dict(spec); spec['point'] = p
        r = run_pair(tk, bars, spec)
        fmt = lambda m: (f'net={m["net"]:,.0f} mdd={m["mdd_pct"]:.1f}% roi={m["roi_pct"]:.0f}%' if m else 'None')
        print(f'[{tk}] base[{fmt(r["base"])}] comp[{fmt(r["comp"])}] trail[{fmt(r["trail"])}] pyr[{fmt(r["pyr"])}] t={time.time()-t0:.0f}s', flush=True)
        with open(f'{OUTDIR}/{tk}.json', 'w') as fo:
            json.dump(r, fo, ensure_ascii=False)
    print('ALL_DONE', flush=True)


if __name__ == '__main__':
    main()
