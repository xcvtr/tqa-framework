"""Аудит трейлинг-стопа: стоп на выходе реально пробит баром и не выше экстремума,
достигнутого до выхода (нет look-ahead)."""
import sys
sys.path.insert(0, '/home/user/projects/tqa-f')
import numpy as np, pandas as pd, datetime
from strategies.trend_sma.data_provider import load_ticker_bars

YEAR = int(sys.argv[1] if len(sys.argv) > 1 else 2024)
CSV = sys.argv[2] if len(sys.argv) > 2 else 'research/h6-fibretr/pyr/td_tr24.csv'
df = pd.read_csv(CSV)
df = df[(df.strat == 'fibo') & (df.why == 'stop')]
recs = df.sample(min(400, len(df)), random_state=7).to_dict('records')

cache = {}
def bars(p):
    if p not in cache:
        b = load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR}-12-31')  # как PB: диапазон до 31.12
        ts = np.array([int(x['ts'].replace(tzinfo=datetime.timezone.utc).timestamp()) for x in b])
        cache[p] = (ts, np.array([float(x['hi']) for x in b]), np.array([float(x['lo']) for x in b]))
    return cache[p]

ok = bad_hit = above_extr = 0
ex = []
for r in recs:
    ts, hi, lo = bars(r['pair'])
    i = int(np.searchsorted(ts, r['ts'], side='right')) - 1   # как в PB: последний бар <= ts
    if i >= len(ts): continue
    hit = lo[i] <= r['st'] + 1e-12 if not r['short'] else hi[i] >= r['st'] - 1e-12
    if not hit:
        bad_hit += 1
        if len(ex) < 3: ex.append(('nohit', r['pair'], r['ts'], r['st'], lo[i], hi[i]))
        continue
    ok += 1
    # стоп лонга не может быть выше максимума, достигнутого ДО бара выхода
    prev_hi = hi[:i].max() if i else hi[0]
    prev_lo = lo[:i].min() if i else lo[0]
    if (not r['short'] and r['st'] > prev_hi + 1e-12) or (r['short'] and r['st'] < prev_lo - 1e-12):
        above_extr += 1
        if len(ex) < 3: ex.append(('above_extr', r['pair'], r['ts'], r['st'], prev_hi, prev_lo))
print(f'sample={len(recs)} hit_ok={ok} not_hit={bad_hit} stop_beyond_prior_extreme={above_extr}')
for e in ex: print(e)
