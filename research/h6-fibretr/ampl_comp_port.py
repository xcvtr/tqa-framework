#!/usr/bin/env python3
"""КОМБО pyr×comp, два честных режима реинвеста (ISO vs PORT).

ISO : каждая пара — свой компаундер от 250К; notional=w*g*eq_пары(до входа).
PORT: ОДИН пул n_pairs*250К; size события = w*g*(E_total_до_входа / n_pairs),
      E_total — ГЛОБАЛЬНАЯ equity портфеля на общем M1-timeline (сумма кривых всех
      пар на одних ts, MTM по барам). Глобальная итерация до стабильности size.

Параметр regime: 'iso' | 'port' | 'both'. Выводит per-pair и агрегатные метрики.
"""
import sys, json, os, time, itertools
import numpy as np

HERE = '/home/user/projects/tqa-f/research/h6-fibretr'
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, HERE)
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars

import ampl_boost as AB

BASE_CAP = 250_000.0
SPECFILE = HERE + '/alfaspecs/ALFA_parsed.json'
OUTDIR = HERE + '/ampl_comp_pyr'
STEPS   = [0.25]
NLVLS   = [1, 2]
ADDS    = [0.5, 1.0]
COMP_G  = [0.10, 0.15, 0.20]
DD_LIMIT = 20.0
ITERS = 12


def ev_arrays(events):
    S = np.array([e[0] for e in events], dtype='int64')
    E = np.array([e[1] for e in events], dtype='int64')
    D = np.array([e[2] for e in events], dtype='float64')
    EP = np.array([e[3] for e in events], dtype='float64')
    BU = np.array([e[4] for e in events], dtype='float64')
    return S, E, D, EP, BU


def pair_eq_curve(S, E, D, EP, BU, notional, cl, leverage, p):
    """eq-кривая и событийные массивы пары, отсортированные по входу."""
    order = np.argsort(S, kind='stable')
    Sr, Er, Dr, EPr, BUr = S[order], E[order], D[order], EP[order], BU[order]
    no = np.asarray(notional, dtype='float64')[order]
    n = len(cl)
    eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, no, cl, n, leverage, p)
    return eq, mdd_pct, net, no, Sr


def build_global_eq(ts_list, eq_list, start_total, subtract_base=True):
    """Сумма вкладов всех пар по ОБЩЕМУ timeline (union ts) с forward-fill.

    ВАЖНО: кривые разных пар имеют РАЗНУЮ длину и разные ts (разные стартовые
    флеты/ч часовые пояса). Наивный concatenate+cumsum по union ts интерливирует
    кумулятивный pnl каждой пары на каждом баре -> ложный провал (фантомный MDD).
    Правильно: для каждой пары берём её КУМУЛЯТИВНЫЙ pnl (eq-BASE) и
    forward-fill'им на общий union ts (последнее известное значение держится до
    следующего бара пары; до первого бара пары -> 0). Затем суммируем по барам.
    Возвращает (ts_uniq, total)."""
    ts_all = np.concatenate([np.asarray(t, dtype='int64') for t in ts_list])
    uniq = np.unique(ts_all)
    total = np.full(len(uniq), float(start_total), dtype='float64')
    for ts, eq in zip(ts_list, eq_list):
        ts = np.asarray(ts, dtype='int64')
        cum = (np.asarray(eq, dtype='float64') - BASE_CAP) if subtract_base else np.asarray(eq, dtype='float64')
        # j = индекс последнего бара пары с ts <= uniq[i] (forward-fill), -1 если пара ещё не стартовала
        j = np.searchsorted(ts, uniq, side='right') - 1
        contrib = np.where(j >= 0, cum[np.clip(j, 0, len(cum) - 1)], 0.0)
        total += contrib
    return uniq, total


def eq_at(ts, E_total, target_ts):
    idx = np.clip(np.searchsorted(ts, target_ts, side='right') - 1, 0, len(ts) - 1)
    return E_total[idx]


def gen_pyr(base, hi, lo, cl, dates, atr, p, spread_pts, spread_pct, swap_l, swap_s, step_atr, n_levels):
    out = []
    for (bar_in, end_idx, ddir, entry_px, _, nights) in base:
        if end_idx <= bar_in: continue
        atr0 = float(atr[bar_in]) if bar_in < len(atr) else 0.0
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        end_px = cl[end_idx]
        spread = (entry_px*(spread_pct/100.0)/p) if spread_pct is not None else spread_pts
        swap_px = swap_l if ddir==1 else swap_s
        for k in range(1, n_levels+1):
            epx_k = entry_px + k*step_atr*atr0 if ddir==1 else entry_px - k*step_atr*atr0
            if ddir==1:
                hit = np.nonzero(hi[bar_in+1:end_idx+1] >= epx_k)[0]
            else:
                hit = np.nonzero(lo[bar_in+1:end_idx+1] <= epx_k)[0]
            if hit.size==0: continue
            j = bar_in+1+int(hit[0])
            if j >= end_idx: continue
            nj = int(dates[end_idx]-dates[j])
            bu = (end_px-epx_k)*ddir/p - spread + swap_px*nj
            out.append((j, end_idx, ddir, epx_k, bu))
    return out


def build_pair_events(hlo, s, p, spread_pts, spread_pct, swap_l, swap_s, step, nlv):
    hi, lo, cl, ts, dates, atr = hlo
    base = s['base']
    if not base: return None
    pyr = gen_pyr(base, hi, lo, cl, dates, atr, p, spread_pts, spread_pct, swap_l, swap_s, step, nlv)
    Sb, Eb, Db, EPb, BUb = ev_arrays(base)
    wb = np.ones(len(Sb))
    if pyr:
        Sp, Ep, Dp, EPp, BUp = ev_arrays(pyr)
        S = np.concatenate([Sb, Sp]); E = np.concatenate([Eb, Ep])
        D = np.concatenate([Db, Dp]); EP = np.concatenate([EPb, EPp])
        BU = np.concatenate([BUb, BUp])
        w = np.concatenate([wb, np.full(len(Sp), ADD_SCALE)])
    else:
        S, E, D, EP, BU, w = Sb, Eb, Db, EPb, BUb, wb
    return S, E, D, EP, BU, w


def run_iso(pev, cl, leverage, p, g):
    S, E, D, EP, BU, w = pev
    order = np.argsort(S, kind='stable')
    Sr, Er, Dr, EPr, BUr, wr = S[order], E[order], D[order], EP[order], BU[order], w[order]
    n = len(cl)
    notional = np.full(len(Sr), g * BASE_CAP)
    eq = None
    for it in range(ITERS):
        eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, p)
        eq_at_in = eq[np.clip(Sr - 1, 0, n - 1)]
        new = wr * g * eq_at_in
        if it and np.allclose(new / np.maximum(1.0, notional), 1.0, atol=1e-4):
            notional = new; break
        notional = new
    eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, p)
    return eq, notional, mdd_pct, net


def run_port(pairs_bundle, g, n_pairs, start_total):
    """pairs_bundle: list of (pev, cl, leverage, p, ts). PORT cash-pool компаунд.

    Пул (cash) растёт ТОЛЬКО от реализованного PnL закрытых сделок (не MTM open) —
    иначе бумажная прибыль открытых позиций самонакачивает реинвест. Размер входа
    i = wr[i]*g*pool(до входа)/n_pairs. Глобальная итерация до стабильности size."""
    arrays = []
    for (pev, cl, leverage, p, ts) in pairs_bundle:
        S, E, D, EP, BU, w = pev
        order = np.argsort(S, kind='stable')
        arrays.append((S[order], E[order], D[order], EP[order], BU[order], w[order], cl, leverage, p, ts))
    # --- событийный 1-pass cash-pool компаунд (без рекурсии, без итераций) ---
    # Событие входа i: размер s_i = wr[i]*g*pool(до Sr_i)/n_pairs. real_i зачисляется
    # в pool при наступлении Er_i. Единый поток времени по (вход->установка размера,
    # закрытие->зачисление real). pool на вход учитывает только real с Er <= Sr_i.
    entries = []  # (time, kind, pair_idx, ev_idx); kind 0=вход(pool до credit), 1=зачисление
    real_known = {}
    per = []
    offset = 0
    for pi, (Sr, Er, Dr, EPr, BUr, wr, cl, leverage, p, ts) in enumerate(arrays):
        n = len(Sr)
        for j in range(n):
            entries.append((int(Sr[j]), 0, pi, j))
            entries.append((int(Er[j]), 1, pi, j))
        per.append((n))
    # сортировка: при равенстве времени вход(0) раньше зачисления(1) — чтобы
    # сделка, входящая и закрывающаяся на одном баре, видела до входа pre-real.
    entries.sort(key=lambda r: (r[0], r[1]))
    pool = float(start_total)
    flat_size = np.zeros(sum(nn for nn in per))
    base_off = 0
    pair_off = []
    off = 0
    for nn in per:
        pair_off.append(off); off += nn
    for (time, kind, pi, j) in entries:
        o = pair_off[pi] + j
        if kind == 0:
            sz = arrays[pi][5][j] * g * (max(pool, 1.0) / n_pairs)
            flat_size[o] = sz
        else:  # зачислить real
            Sr, Er, Dr, EPr, BUr, wr, cl, leverage, p, ts = arrays[pi]
            s = flat_size[o]
            pool += s * BUr[j] * p / EPr[j]
    # финальные eq (MTM по барам) для честного портфельного MDD
    eq_list = []; mdd_list = []; net_list = []; peak_list = []
    for pi, (Sr, Er, Dr, EPr, BUr, wr, cl, leverage, p, ts) in enumerate(arrays):
        o0 = pair_off[pi]
        sz = flat_size[o0:o0 + len(Sr)]
        n = len(cl)
        eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, sz, cl, n, leverage, p)
        po = AB.max_open_rub(Sr, Er, sz, n)
        eq_list.append(eq); mdd_list.append(mdd_pct); net_list.append(net); peak_list.append(po)
    gts, E_total = build_global_eq([a[9] for a in arrays], eq_list, start_total)
    gmd = float(((np.maximum.accumulate(E_total) - E_total) / np.maximum.accumulate(E_total)).max() * 100)
    gnet = float(pool - start_total)
    return gnet, gmd, {'per_pair_net': net_list, 'per_pair_mdd': mdd_list,
                       'per_pair_peak': peak_list, 'final_sizes': flat_size}


def load_one(tk, spec):
    p = spec.get('point'); lev = spec.get('leverage'); leverage = 40.0
    if isinstance(lev, str) and ':' in lev:
        try: leverage = float(lev.split(':')[1])
        except: pass
    elif isinstance(lev, (int, float)) and lev:
        leverage = float(lev)
    spec = dict(spec)
    cp = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
    if cp is not None: p = cp
    elif not p:
        cl_ = np.array([b['prc'] for b in load_ticker_bars(tk, '2023-01-01', '2026-12-31')], dtype='float64')
        d_ = np.abs(np.diff(cl_)); d_ = d_[d_>0]
        p = float(np.min(d_)) if len(d_) else 0.0001
    spec['point'] = p
    bars = load_ticker_bars(tk, '2023-01-01', '2026-12-31')
    if not bars: return None
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
    s = AB.detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'),
                         spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0)
    atr = AB.atr_series(bars, AB.ATR_N)
    del bars
    return {'tk': tk, 'hlo': (hi, lo, cl, ts, dates, atr), 'p': p,
            'leverage': leverage, 'spec': spec, 'base': s['base'], 'n_base': len(s['base'])}


ADD_SCALE = 0.0  # заполняется циклом


def main():
    regime = os.environ.get('REGIME', 'both')
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    existing = [f.replace('.json','') for f in os.listdir(HERE+'/ampl_data') if f.endswith('.json')]
    fx = {k: v for k, v in fx.items() if k in existing}
    lim = os.environ.get('LIMIT')
    if lim:
        just = {t.strip() for t in lim.split(',')}
        fx = {k: v for k, v in fx.items() if k in just}
    os.makedirs(OUTDIR, exist_ok=True)
    n_pairs = len(fx)
    start_total = n_pairs * BASE_CAP
    print(f"pairs={n_pairs} total={start_total:,.0f} regime={regime} "
          f"combos={len(STEPS)*len(NLVLS)*len(ADDS)*len(COMP_G)}", flush=True)
    # загрузка всех пар (параллельно по ядрам; load_one — чистый, без GIL-тупиков)
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing as mp
    items = list(fx.items())
    nworkers = min(int(os.environ.get('LOAD_WORKERS', '16')), max(1, mp.cpu_count()))
    loaded = {}
    with ProcessPoolExecutor(nworkers) as ex:
        futs = {ex.submit(load_one, tk, spec): tk for tk, spec in items}
        from concurrent.futures import as_completed
        for f in as_completed(futs):
            tk = futs[f]
            try:
                r = f.result()
            except Exception as e:
                r = None
                print(f'load [{tk}] ERR {e!r}', flush=True)
            if r: loaded[tk] = r
            print(f'load [{tk}] n_base={r["n_base"] if r else "no"}', flush=True)
    print(f'loaded {len(loaded)}/{n_pairs}', flush=True)

    for step, nlv, add, cg in itertools.product(STEPS, NLVLS, ADDS, COMP_G):
        global ADD_SCALE
        ADD_SCALE = add
        res = {'step_atr': step, 'n_levels': nlv, 'add_scale': add, 'comp_g': cg, 'pairs': {}}
        # собираем события всех пар для этого combo
        bundles = []
        for tk, pl in loaded.items():
            pev = build_pair_events(pl['hlo'], pl, pl['p'], pl['spec'].get('spread_pts'),
                                    pl['spec'].get('spread_pct'), pl['spec'].get('swap_l') or 0.0,
                                    pl['spec'].get('swap_s') or 0.0, step, nlv)
            if pev is None: continue
            _hlo = pl['hlo']
            bundles.append((pev, _hlo[2], pl['leverage'], pl['p'], _hlo[3], tk))
        # --- ISO по каждой паре (+честный global MDD через суммир. кривых) ---
        if regime in ('iso', 'both'):
            sum_net = 0.0; iso_eqs = []; iso_tss = []
            for pev, cl, leverage, p, ts, tk in bundles:
                eq, no, mdd, net = run_iso(pev, cl, leverage, p, cg)
                po = AB.max_open_rub(pev[0], pev[1], no, len(cl))
                res['pairs'][tk] = {'iso_net': net, 'iso_mdd': mdd, 'iso_peak': po}
                sum_net += net
                iso_eqs.append(eq); iso_tss.append(ts)
            gts, E_iso = build_global_eq(iso_tss, iso_eqs, start_total)
            iso_mdd = float(((np.maximum.accumulate(E_iso) - E_iso) /
                             np.maximum.accumulate(E_iso)).max() * 100)
            res['iso_agg'] = {'net': sum_net, 'mdd_pct': iso_mdd}
        # --- PORT по всему пулу ---
        if regime in ('port', 'both'):
            pb = [(pev, cl, leverage, p, ts) for (pev, cl, leverage, p, ts, tk) in bundles]
            gnet, gmd, det = run_port(pb, cg, len(pb), start_total)
            res['port_agg'] = {'net': gnet, 'mdd_pct': gmd,
                               'n_pairs_used': len(pb)}
        # доп. ISO base для сравнения
        eq_b = np.zeros(1)
        out_path = f'{OUTDIR}/{step}_{nlv}_{add}_{cg}.json'
        with open(out_path, 'w') as fo: json.dump(res, fo, ensure_ascii=False)
        print(f'combo step={step} nlv={nlv} add={add} g={cg} '
              f'iso_net={res.get("iso_agg",{}).get("net",0):,.0f} iso_mdd={res.get("iso_agg",{}).get("mdd_pct",0):.1f} '
              f'port_net={res.get("port_agg",{}).get("net",0):,.0f} port_mdd={res.get("port_agg",{}).get("mdd_pct",0):.1f}',
              flush=True)
    print('DONE', flush=True)


if __name__ == '__main__':
    main()