
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("select column_name from information_schema.columns where table_schema='fx_top' and table_name='mt5_account'")
print("ACC", [r[0] for r in cur.fetchall()])
cur.execute("select * from fx_top.mt5_account")
r=cur.fetchone(); print("ROW", r[:6] if r else None)
cur.execute("select ts,sum(pnl) over (order by ts), pnl from fx_top.mt5_trade_log where ts>now()-interval '3 days' order by ts")
rows=cur.fetchall()
print("DEALS_3d", len(rows), "cum_pnl", rows[-1][1] if rows else None)
cur.execute("select sum(pnl), count(*), min(ts), max(ts) from fx_top.mt5_trade_log")
print("ALL", cur.fetchone())
