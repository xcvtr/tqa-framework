import os, sys, json, collections, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
import psycopg2

pg = psycopg2.connect(host="10.0.0.64", dbname="forex", user="postgres")
cur = pg.cursor(); cur.execute("select yaml from shared.strategies where name='fibretr' and version='live'")
cfg = json.loads(cur.fetchone()[0])
pairs = cfg["pairs"].split(",")
start = (datetime.datetime.utcnow() - datetime.timedelta(days=8)).strftime("%Y-%m-%d")
per_day = collections.Counter(); per_pair = collections.Counter()
for p in pairs:
    bars = load_ticker_bars(p, start=start)
    if not bars:
        print(p, "NO DATA"); continue
    ev = detect(bars, cfg)
    for e in ev:
        d = str(e.get("ts") or e.get("t"))[:10]
        per_day[d] += 1; per_pair[p] += 1
print("cfg keys:", sorted(cfg)[:12])
print("events/day:", dict(sorted(per_day.items())))
print("events/pair:", dict(per_pair.most_common()))
print("total:", sum(per_day.values()))
print("now utc:", datetime.datetime.utcnow())
