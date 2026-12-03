
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select balance,equity,positions_count,updated_at from fx_top.mt5_account order by updated_at desc limit 1"); print(cur.fetchone())
cur.execute("select ts,symbol,action,volume,price,pnl,comment from fx_top.mt5_trade_log where ts > now() - interval '30 minutes' order by ts")
for r in cur.fetchall(): print(r)
