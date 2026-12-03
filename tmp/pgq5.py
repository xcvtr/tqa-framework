
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select ts,symbol,action,volume,price,pnl,comment from fx_top.mt5_trade_log where symbol like 'USDCAD%' and ts > now() - interval '3 hours' order by ts")
for r in cur.fetchall(): print(r)
cur.execute("select created_at,action,symbol,lot_size,ticket,ref from fx_top.mt5_signals where symbol like 'USDCAD%' and created_at > now() - interval '3 hours' order by created_at")
print('--- signals')
for r in cur.fetchall(): print(r)
