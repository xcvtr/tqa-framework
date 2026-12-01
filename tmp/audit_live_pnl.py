"""Аудит live fibretr: модель (self.desired + MTM) vs факт брокера.
Read-only: ничего не шлёт в mt5_signals. Печатает построчную сверку.
"""
import os, sys, json
from datetime import datetime, timezone
sys.path.insert(0, "/home/user/projects/tqa-f")
sys.path.insert(0, "/home/user/projects/tqa-f/strategies/fibretr")

os.environ.setdefault("FOREX_ROLL_DAYS", "30")
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64")
os.environ.setdefault("FOREX_PG_PORT", "5432")
os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_USER", "postgres")
os.environ.pop("FOREX_EXEC", None)

import numpy as np
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg, _eid, _ts_of
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

pg = dict(host="10.0.0.64", port="5432", dbname="forex", user="postgres", password=None)
cfg = load_cfg(pg=pg)
pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]
eng = LiveEngine(cfg, ex=None)
# эпоха старта сервиса = первая строка live.log[cold-start] (или FOREX_START_TS)
ST = os.environ.get("FOREX_START_TS")
if not ST:
    print("нужен FOREX_START_TS из лога [cold-start]"); 
eng.start_ts = int(ST) if ST else None
# eq_offset как у сервиса: баланс брокера - START
import psycopg2
c = psycopg2.connect(host="10.0.0.64", port=5432, dbname="forex", user="postgres")
cur = c.cursor(); cur.execute("SELECT balance, equity, profit FROM fx_top.mt5_account")
bal, beq, bprofit = cur.fetchone()
eng.eq_offset = float(bal) - eng.START
d0 = (datetime.now(timezone.utc) - __import__("datetime").timedelta(days=eng.roll_days)).strftime("%Y-%m-%d")
eng.load_history(load_bars, pairs, d0)
print(f"bars_total={sum(map(len, eng.bars.values()))} eq={eng.eq:.2f} mtm={eng.mtm} eq_full={eng.eq_full:.2f}")

# брокер
cur.execute("SELECT positions FROM fx_top.mt5_account")
pos = cur.fetchone()[0] or []
fact = {}
for p in pos:
    sym = p["symbol"].lower().replace("rfd", "")
    eid = (p.get("comment") or "").replace("TQA-", "")
    fact[eid] = dict(sym=sym, dir=p["type"].upper(), vol=p["volume"], op=p["price_open"],
                     cp=p["price_current"], profit=p["profit"], ticket=p["ticket"])

rows = []
model_mtm = 0.0
LEV_lot = 100000.0
for strat, pair, short, nom, en in eng.desired:
    eid = _eid(strat, pair, short, en)
    lot = nom / LEV_lot
    rows.append((strat, pair, "SHORT" if short else "LONG", eid, lot, en, nom))
print(f"\nmodel positions={len(rows)} mtm_total={sum(eng.mtm.values()):.2f}")
print(f"{'pair':8}{'dir':6}{'eid':14}{'model_lot':>10}{'model_en':>11}{'brk_lot':>9}{'brk_open':>11}{'brk_profit':>11}")
tot_brk = 0.0; matched = 0
for strat, pair, d, eid, lot, en, nom in rows:
    f = fact.get(eid)
    if f:
        matched += 1; tot_brk += f["profit"]
        print(f"{pair:8}{d:6}{eid:14}{lot:10.3f}{en:11.5f}{f['vol']:9.2f}{f['op']:11.5f}{f['profit']:11.2f}")
    else:
        print(f"{pair:8}{d:6}{eid:14}{lot:10.3f}{en:11.5f}{'—':>9}{'—':>11}{'НЕТ У БРОКЕРА':>11}")
print(f"\nmatched={matched}/{len(rows)}  profit_matched={tot_brk:.2f}  broker_profit_all={float(bprofit):.2f}")
extra = [k for k in fact if k not in {r[3] for r in rows}]
print(f"лишние у брокера (нет в модели): {extra}")
print(f"balance={float(bal):.2f} equity_broker={float(beq):.2f} | eq_full_model={eng.eq_full:.2f} diff={eng.eq_full-float(beq):+.2f}")

# цена CH vs цена брокера по последнему бару
print("\nсвежесть цен: last CH bar vs broker price_current")
for strat, pair, d, eid, lot, en, nom in rows:
    bl = eng.bars.get(pair)
    f = fact.get(eid)
    if not bl or not f: continue
    ts = _ts_of(bl[-1]); age = (datetime.now(timezone.utc).timestamp() - ts) / 60
    print(f"  {pair:8} ch={bl[-1]['prc']:.5f} brk={f['cp']:.5f} lag={age:5.1f}мин")
