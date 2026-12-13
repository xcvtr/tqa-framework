
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
for t in ("mt5_equity","mt5_account_history","equity","mt5_equity_history"):
    cur.execute("select table_schema||'.'||table_name from information_schema.tables where table_name=%s",(t,))
    print("T",t,cur.fetchall())
cur.execute("select count(*), count(pnl) from fx_top.mt5_trade_log")
print("trade_log", cur.fetchone())
cur.execute("select ts,symbol,action,volume,pnl,comment from fx_top.mt5_trade_log order by ts desc limit 8")
for r in cur.fetchall(): print("L",r)
cur.execute("select type,count(*) from fx_top.mt5_signals where created_at>now()-interval '24 hours' group by type")
print("SIG24", cur.fetchall())
