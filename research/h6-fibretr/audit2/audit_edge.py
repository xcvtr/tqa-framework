#!/usr/bin/env python3
"""Независимый аудит edge fibretr: воспроизведение + плацебо + издержки + концентрация.

НЕ использует торговые движки (ampl_seq2/portfolio_backtest) — своя M1-симуляция
стопа и выхода. Канон: detect(M1) X=70 both L=5 rat>=4, вход лимиткой на 70% отката
(или пробой), стоп = основание импульса, выход = close последнего бара сессии.

Тесты:
  A. Репродукция: mean/WR/cross/t по паре и по годам.
  B. Baseline: вход open[t+1], тот же выход (эдж = селекция отката).
  C. Плацебо: вход в случайный M1-бар того же окна по рынку, тот же стоп/выход
     (200 прогонов) -> где лежит фактический mean в распределении.
  D. Честность филла: доля стопов, где бар открылся ЗА стопом (исполнение по open),
     и доля лимиток, где бар открылся за уровнем (гэп).
  E. Издержки: спред x1/x2/x3, слиппедж 1bp.
  F. Концентрация: вклад топ-1% сделок, эффект удаления лучшей пары.
"""
import os, sys, json, time
from datetime import timezone
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS

PAIRS = os.environ.get('PAIRS',
    'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy').split(',')
START = os.environ.get('START', '2019-01-01')
END = os.environ.get('END', '2026-12-04')
CFG = {'X': 70, 'entry': 'both', 'L': 5, 'rat': 4.0, 'atr_n': 14}
NPLAC = int(os.environ.get('NPLAC', '200'))
OUT = os.environ.get('OUT', '/home/user/projects/tqa-f/research/h6-fibretr/audit2/audit2.json')
rng = np.random.default_rng(20261205)


def arr(bars):
    ts = np.array([int(b['ts'].replace(tzinfo=timezone.utc).timestamp()) for b in bars], dtype='int64')
    op = np.array([b['opn'] for b in bars], dtype='float64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    yr = np.array([b['ts'].year for b in bars], dtype='int16')
    return ts, op, hi, lo, cl, yr


def run_pair(p):
    pip = SPECS[p][1]
    spread = SPECS[p][3]
    _ov = os.environ.get('SPREAD_PX', '')
    if _ov:
        _d = dict(x.split(':') for x in _ov.split(','))
        if p in _d:
            spread = float(_d[p]) / pip   # спред задан в цене, а не в пунктах
    bars = load_ticker_bars(p, START, END)
    ts, op, hi, lo, cl, yr = arr(bars)
    n = len(cl)
    import fibretr_mtm_amp as FB
    b15 = FB.resample(bars)          # канон: детект на 15m, симуляция на M1
    ev = detect(b15, CFG)

    def _sec(dt):
        return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())
    trades = []
    n_gap_entry = n_stop_gap = 0
    for e in ev:
        ts_imp = _sec(b15[e['idx_impulse']]['ts'])
        t = int(np.searchsorted(ts, ts_imp + 840, side='right')) - 1   # последний M1-бар импульса
        d = 1 if e['direction'] == 'LONG' else -1
        end_pos = int(np.searchsorted(ts, _sec(e['sess_end_ts']), side='left')) - 1
        if end_pos <= t:
            continue
        hh, ll = e['hh'], e['ll']
        lvl, brk = e['level_limit'], e['level_break']
        stop = ll if d == 1 else hh
        w_lo = lo[t + 1:end_pos + 1]; w_hi = hi[t + 1:end_pos + 1]
        # филл: лимитка в приоритете; гэп-исполнение по open, если бар открылся за уровнем
        fi = -1; epx = np.nan; kind = ''
        if d == 1:
            m = np.nonzero(w_lo <= lvl)[0]
            if len(m): fi = t + 1 + int(m[0]); kind = 'limit'
            else:
                m = np.nonzero(w_hi > brk)[0]
                if len(m): fi = t + 1 + int(m[0]); kind = 'break'
        else:
            m = np.nonzero(w_hi >= lvl)[0]
            if len(m): fi = t + 1 + int(m[0]); kind = 'limit'
            else:
                m = np.nonzero(w_lo < brk)[0]
                if len(m): fi = t + 1 + int(m[0]); kind = 'break'
        if fi < 0:
            continue
        if kind == 'limit':
            epx = min(op[fi], lvl) if d == 1 else max(op[fi], lvl)
        else:
            epx = max(op[fi], brk) if d == 1 else min(op[fi], brk)
        if (kind == 'limit' and ((d == 1 and op[fi] < lvl) or (d == -1 and op[fi] > lvl))) or \
           (kind == 'break' and ((d == 1 and op[fi] > brk) or (d == -1 and op[fi] < brk))):
            n_gap_entry += 1
        # стоп: первый бар после филла, где экстремум пробил стоп
        seg_lo = lo[fi + 1:end_pos + 1]; seg_hi = hi[fi + 1:end_pos + 1]
        hit = (seg_lo <= stop) if d == 1 else (seg_hi >= stop)
        si = int(np.argmax(hit)) if hit.any() else -1
        if si >= 0:
            j = fi + 1 + si
            # честный филл: если бар открылся за стопом — исполнение по open
            if (d == 1 and op[j] < stop) or (d == -1 and op[j] > stop):
                xpx = op[j]; n_stop_gap += 1
            else:
                xpx = stop
            reason = 'stop'
        else:
            j = end_pos; xpx = cl[end_pos]; reason = 'sess'
        pips = d * (xpx - epx) / pip - spread
        risk = abs(epx - stop) / pip
        rmult = (d * (xpx - epx) / pip) / risk if risk > 0 else np.nan
        _qj = p.endswith('jpy')
        usd = (d * (xpx - epx) - spread * pip) * SPECS[p][0] * (1.0 / epx if _qj else 1.0)
        nostop = d * (cl[end_pos] - epx) / pip - spread
        base_pips = d * (cl[end_pos] - op[t + 1]) / pip - spread
        trades.append(dict(pair=p, year=int(yr[fi]), t=int(ts[t]), d=d, fi=int(fi), j=int(j), si=int(j if si >= 0 else -1),
                           entry=float(epx), exit=float(xpx), pips=float(pips),
                           base=float(base_pips), nostop=float(nostop), kind=kind, reason=reason,
                           r=float(rmult), usd=float(usd), risk=float(risk),
                           lvl=float(lvl), brk=float(brk), stop=float(stop), hh=float(hh), ll=float(ll),
                           t1=int(t + 1), end=int(end_pos), nwin=int(end_pos - t)))
    # ---- плацебо: вход по рынку в случайный M1-бар того же окна, тот же стоп/выход
    plc = np.zeros(NPLAC)
    if trades:
        acc = np.zeros(NPLAC)
        for tr in trades:
            a, b = tr['t1'], tr['end']
            if b <= a:
                continue
            rs = rng.integers(a, b + 1, size=NPLAC)
            xp = np.where(tr['si'] > rs, tr['stop'], cl[tr['end']])
            acc += tr['d'] * (xp - cl[rs]) / pip - spread
        plc = acc / len(trades)
    return trades, dict(pair=p, n=len(trades), n_events=len(ev), n_gap_entry=n_gap_entry,
                        n_stop_gap=n_stop_gap, placebo=plc.tolist(),
                        n_dup=len(ev) - len({(e['day'], e['sess'], e['direction']) for e in ev}))


def tstat(v):
    v = np.asarray(v, dtype=float); v = v[np.isfinite(v)]
    if len(v) < 2: return float('nan')
    return float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v))))


def main():
    t0 = time.time(); allt = []; per = []
    for p in PAIRS:
        try:
            tr, meta = run_pair(p)
        except Exception as ex:
            print('FAIL', p, repr(ex), flush=True); continue
        allt += tr; per.append(meta)
        m = np.array([x['pips'] for x in tr]) if tr else np.array([])
        ns = np.array([x['nostop'] for x in tr]) if tr else np.array([])
        plc = np.array(meta['placebo'])
        R = np.array([x['r'] for x in tr]) if tr else np.array([])
        U = np.array([x['usd'] for x in tr]) if tr else np.array([])
        print(f"{p}: n={meta['n']} mean={m.mean():+.2f}pp meanR={np.nanmean(R):+.3f} usd/lot={U.mean():+.1f} (nostop {ns.mean():+.2f}) WR={(m>0).mean()*100:.1f}% "
              f"base={np.mean([x['base'] for x in tr]) if tr else float('nan'):+.2f} "
              f"gapE={meta['n_gap_entry']} gapS={meta['n_stop_gap']} "
              f"placebo={plc.mean():+.2f} [{np.percentile(plc,5):+.2f},{np.percentile(plc,95):+.2f}] "
              f"({time.time()-t0:.0f}s)", flush=True)
    if not allt:
        print('no trades'); return
    P = np.array([x['pips'] for x in allt]); B = np.array([x['base'] for x in allt])
    NS = np.array([x['nostop'] for x in allt])
    stop_share = float(np.mean([x['reason'] == 'stop' for x in allt]) * 100)
    pairs = sorted({x['pair'] for x in allt})
    pm = {p: np.mean([x['pips'] for x in allt if x['pair'] == p]) for p in pairs}
    ym = {y: np.mean([x['pips'] for x in allt if x['year'] == y]) for y in sorted({x['year'] for x in allt})}
    blocks = {}
    for x in allt: blocks.setdefault((x['pair'], x['t'] // 864000), []).append(x['pips'])
    t = tstat([sum(v) for v in blocks.values()])
    # издержки
    def cost_mult(k, slip=0.0):
        s = []
        for x in allt:
            pip = SPECS[x['pair']][1]; sp = SPECS[x['pair']][3]
            g = x['pips'] + sp  # gross pips
            s.append(g - sp * k - slip * 1e4 * 0)  # slip учтён ниже
        return np.mean(s)
    def cost_mult2(k, slip_bp=0.0):
        out = []
        for x in allt:
            pip = SPECS[x['pair']][1]; sp = SPECS[x['pair']][3]
            gross = x['pips'] + sp
            entry_slip = x['entry'] * slip_bp / 1e4 / pip
            exit_slip = x['exit'] * slip_bp / 1e4 / pip
            out.append(gross - sp * k - entry_slip - exit_slip)
        return float(np.mean(out))
    # концентрация
    order = np.argsort(P)
    top1 = P[order[-max(1, len(P) // 100):]].sum() / P.sum() * 100
    best = max(pm, key=pm.get)
    rest = np.mean([x['pips'] for x in allt if x['pair'] != best])
    def pstat(pp):
        v = np.array([x['pips'] for x in allt if x['pair'] == pp])
        r = np.array([x['r'] for x in allt if x['pair'] == pp])
        u = np.array([x['usd'] for x in allt if x['pair'] == pp])
        sp = SPECS[pp][3]
        blk = {}
        for x in allt:
            if x['pair'] == pp:
                blk.setdefault(x['t'] // 864000, 0.0)
                blk[x['t'] // 864000] += x['pips']
        bv = np.array(list(blk.values()))
        return dict(n=int(len(v)), mean=round(float(v.mean()), 2), t=round(tstat(v), 2),
                    mean_r=round(float(np.nanmean(r)), 3), usd_lot=round(float(u.mean()), 1),
                    mean_2x=round(float(v.mean() - sp), 2),
                    mean_3x=round(float(v.mean() - 2 * sp), 2),
                    wr=round(float((v > 0).mean() * 100), 1))
    res = dict(cfg=CFG, start=START, end=END, n=len(P), mean=float(P.mean()),
               wr=float((P > 0).mean() * 100), t=t, base_mean=float(B.mean()),
               mean_nostop=float(NS.mean()), wr_nostop=float((NS > 0).mean() * 100), stop_share=stop_share,
               cross=int(sum(1 for v in pm.values() if v > 0)), npairs=len(pm),
               per_pair={k: round(v, 2) for k, v in pm.items()},
               per_year={str(k): round(float(v), 2) for k, v in ym.items()},
               per_year_r={str(y): round(float(np.nanmean([x['r'] for x in allt if x['year'] == y])), 3) for y in sorted({x['year'] for x in allt})},
               per_year_usd={str(y): round(float(np.mean([x['usd'] for x in allt if x['year'] == y])), 1) for y in sorted({x['year'] for x in allt})},
               cost=dict(x1=cost_mult2(1), x2=cost_mult2(2), x3=cost_mult2(3),
                         x1_slip1bp=cost_mult2(1, 1.0), x1_slip2bp=cost_mult2(1, 2.0)),
               top1pct_share=float(top1), best_pair=best, mean_ex_best=float(rest),
               gap_entry=int(sum(m['n_gap_entry'] for m in per)),
               stop_gap=int(sum(m['n_stop_gap'] for m in per)),
               dup_events=int(sum(m['n_dup'] for m in per)),
               placebo={m['pair']: dict(mean=float(np.mean(m['placebo'])),
                                        p5=float(np.percentile(m['placebo'], 5)),
                                        p95=float(np.percentile(m['placebo'], 95))) for m in per},
               per_pair_stats={pp: pstat(pp) for pp in pairs},
               per_pair_meta=per)
    # плацебо-сводка: mean по всем парам за прогон k
    if per:
        nmin = min(len(m['placebo']) for m in per)
        tot = np.zeros(nmin); wsum = 0
        for m in per:
            tot += np.array(m['placebo'][:nmin]) * m['n']; wsum += m['n']
        tot /= wsum
        res['placebo_all'] = dict(mean=float(tot.mean()), p5=float(np.percentile(tot, 5)),
                                  p95=float(np.percentile(tot, 95)),
                                  pctile_of_actual=float((tot < P.mean()).mean() * 100))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ('per_pair_meta',)}, ensure_ascii=False, indent=1))
    print('saved', OUT, f'{time.time()-t0:.0f}s')


if __name__ == '__main__':
    main()
