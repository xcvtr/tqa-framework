#!/usr/bin/env python3
"""Сравнить СПИСКИ сделок: ENG._fibo_trades vs REF.fibo_trades_unified (детектор-уровень)."""
import os, sys, pickle
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
os.environ.setdefault('SLIP', '0.0001'); os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0'); os.environ.setdefault('PRIO', 'fibo')
os.environ.setdefault('RISK_F', '0.003'); os.environ.setdefault('RISK_G', '0.0015')
import psycopg2, json
c = psycopg2.connect(host='10.0.0.64', port='5432', dbname='forex', user='postgres'); cur = c.cursor()
cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
y = cur.fetchone()[0]; c.close(); y = y if isinstance(y, dict) else json.loads(y)
PAIRS = y['pairs'].split(',')
os.environ['PRES_PAIRS'] = y['pairs']
import fibretr_mtm_amp as FB
CACHE = '/tmp/pd_base/bars.pkl'
if os.path.exists(CACHE):
    raw = pickle.load(open(CACHE, 'rb'))
    print('[cache] bars loaded', flush=True)
else:
    raw = {}
    for p in PAIRS:
        raw[p] = FB.load_ticker_bars(p, '2026-01-01', '2026-12-31')
    pickle.dump(raw, open(CACHE, 'wb'), protocol=4)
    print('[cache] bars saved', flush=True)
print('[bars]', {p: len(v) for p, v in raw.items()}, flush=True)

# --- ENG путь
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg=None); cfg['pairs'] = y['pairs']; cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
eng = LiveEngine(cfg); eng.load_batch(raw)
ef = eng._fibo_trades()
# --- REF путь
import portfolio_backtest as PB
rf = PB.fibo_trades_unified()
print('[n] ENG=%d REF=%d' % (len(ef), len(rf)), flush=True)
import pandas as pd
E = pd.DataFrame(ef, columns=['strat','pair','ts_entry','ts_exit','en','st','ex','short'])
R = pd.DataFrame([('fibo',)+tuple(t) for t in rf], columns=['strat','pair','ts_entry','ts_exit','en','st','ex','short'])
E.to_csv('/tmp/pd_base/eng_tr.csv', index=False); R.to_csv('/tmp/pd_base/ref_tr.csv', index=False)
print('[per-pair]'); print(pd.concat([R.groupby('pair').size().rename('REF'), E.groupby('pair').size().rename('ENG')], axis=1).to_string(), flush=True)
kE = set(zip(E.pair, E.ts_entry, E.short)); kR = set(zip(R.pair, R.ts_entry, R.short))
print('only REF %d only ENG %d' % (len(kR-kE), len(kE-kR)), flush=True)
d = sorted(kR-kE)[:5]; print('sample only-REF', d, flush=True)
d2 = sorted(kE-kR)[:5]; print('sample only-ENG', d2, flush=True)
