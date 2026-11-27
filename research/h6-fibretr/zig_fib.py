#!/usr/bin/env python3
"""Что делать с огромными импульсами: эмпирика коррекции.
Топ-импульсы (зигзаг 15м, rat>=5, топ1/сессия) -> после вершины t1:
 меряем макс глубину отката (в % от move и в фибо-зонах), время до неё,
 факт пробоя в сторону импульса. Без look-ahead: только бары после t1.
"""
import sys, os, pickle
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','xauusd','eurjpy','eurgbp']
YEAR = 2025
ATR_N = 14
PIVOT = 3
MIN_RAT = 5.0
HOLD_BARS = 96   # после вершины смотрим окно (15м*96 = 24ч торговли)
CACHE = 'ampl_boost/_m1cache'
os.makedirs(CACHE, exist_ok=True)

def load_min(p):
    fp = os.path.join(CACHE, f'{p}_m1.pkl')
    if os.path.exists(fp):
        return pickle.load(open(fp, 'rb'))
    bars = [b for b in load_ticker_bars(p) if b['ts'].year == YEAR]
    pickle.dump(bars, open(fp, 'wb'))
    return bars

def resample_minutes(bars, rule='15min'):
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'], 'l': b['lo'],
                        'c': b['prc']} for b in bars]).set_index('ts')
    out = pd.DataFrame({
        'o': df['o'].resample(rule).first().dropna(),
        'h': df['h'].resample(rule).max().dropna(),
        'l': df['l'].resample(rule).min().dropna(),
        'c': df['c'].resample(rule).last().dropna(),
    }).dropna()
    return out

def atr(df, n=ATR_N):
    tr = np.maximum(df['h'] - df['l'],
          np.maximum((df['h'] - df['c'].shift(1)).abs(), (df['l'] - df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/n, adjust=False).mean()

def zigzag(df, min_bars):
    h, l, c, a = df['h'].values, df['l'].values, df['c'].values, atr(df).values
    n = len(c); look = min_bars
    piv_hi = [i for i in range(look, n-look)
              if h[i] == h[i-look:i+look+1].max() and h[i] > h[i-1]]
    piv_lo = [i for i in range(look, n-look)
              if l[i] == l[i-look:i+look+1].min() and l[i] < l[i-1]]
    piv = sorted(piv_hi + piv_lo)
    return piv, h, l, c, a

def main():
    # кеш ресемпла по паре
    dfa = {p: resample_minutes(load_min(p)) for p in PAIRS}

    all_imp = []
    for p in PAIRS:
        df = dfa[p]
        piv, h, l, c, a = zigzag(df, PIVOT)
        idx = df.index
        for i in range(len(piv)-1):
            i0, i1 = piv[i], piv[i+1]
            rng = h[i0:i1+1].max() - l[i0:i1+1].min()
            a0 = a[i0]
            if not np.isfinite(a0) or a0 <= 0:
                continue
            rat = rng / a0
            if rat < MIN_RAT:
                continue
            d = 1 if c[i1] > c[i0] else -1
            all_imp.append((p, idx[i0], idx[i1], rng, a0, rat, d, i1))
    imp = pd.DataFrame(all_imp, columns=['pair','t0','t1','move','atr','rat','dir','i1'])
    imp['sess'] = np.where(imp['t1'].dt.hour<8,0,np.where(imp['t1'].dt.hour<13,1,2))
    top = imp.loc[imp.groupby(['pair',imp['t1'].dt.date,'sess'])['rat'].idxmax()]
    top = top.reset_index(drop=True)
    print(f"импульсов rat>={MIN_RAT}: {len(imp)}, топ1/сессия: {len(top)}", flush=True)

    # после каждой вершины t1: максим. глубина отката в % от move, до какого фибо дошло, время, пробой
    rows = []
    for _, r in top.iterrows():
        p, i1 = r['pair'], r['i1']
        df = dfa[p]
        h, l, c = df['h'].values, df['l'].values, df['c'].values
        move = r['move']; d = int(r['dir'])
        end = min(i1 + 1 + HOLD_BARS, len(c))
        if end <= i1 + 1:
            continue
        # вершина импульса. dir>0: up-импульс вершина=hi, откат вниз.
        seg_h = h[i1+1:end].copy(); seg_l = l[i1+1:end].copy()
        if len(seg_l) == 0:
            continue
        if d > 0:
            ep = (h[i1:i1+1])[0]
            depth = ep - seg_l              # насколько вернулось вниз от вершины
            broke = bool((seg_h > ep).any())
            deepest_t = int(seg_l.argmin())
        else:
            ep = (l[i1:i1+1])[0]
            depth = seg_h - ep
            broke = bool((seg_h if False else (seg_l < ep)).any())
            deepest_t = int(seg_h.argmax())
        retr_pct = depth / move
        max_r = float(retr_pct.max())
        reached = {k: bool(max_r >= v) for k, v in
                   {'0.236':0.236,'0.382':0.382,'0.5':0.5,'0.618':0.618,'0.786':0.786}.items()}
        rows.append((p, d, move/ (r['atr'] or 1), float(max_r), deepest_t, broke,
                     reached['0.236'], reached['0.382'], reached['0.5'],
                     reached['0.618'], reached['0.786']))
    f = pd.DataFrame(rows, columns=['pair','dir','rat','max_retr_frac','t_deep','broke',
                                    'r236','r382','r50','r618','r786'])
    print(f"\nпроанализировано топ-импульсов после окна: {len(f)}", flush=True)
    brk = f['broke'].sum()/len(f)
    print(f"пробой вершины в сторону импульса (за {HOLD_BARS} бар·15м): {100*brk:.1f}%", flush=True)
    frac = f['max_retr_frac']
    print(f"\nмакс глубина отката (доля от impulse-хода): med={frac.median():.3f} p25={frac.quantile(.25):.3f} "
          f"p50={frac.median():.3f} p75={frac.quantile(.75):.3f} p90={frac.quantile(.9):.3f} max={frac.max():.3f}", flush=True)
    for k,col in [('0.236','r236'),('0.382','r382'),('0.500','r50'),('0.618','r618'),('0.786','r786')]:
        print(f"  цена дошла до фибо {k}: {100*f[col].mean():.1f}%", flush=True)
    # избегание: где центр массы отката
    print(f"\nвремя до макс отката: med={f['t_deep'].median():.0f} баров(15м)={f['t_deep'].median()*15/60:.1f}ч", flush=True)
    f.to_csv('zig_fib_stats.csv', index=False)
    # детали для хвоста
    print("\nхвост max_retr_frac>0.618:", len(f[f.max_retr_frac>0.618]),
          " >0.786:", len(f[f.max_retr_frac>0.786]), flush=True)

if __name__ == '__main__':
    main()
