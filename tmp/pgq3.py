
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("""select ts,symbol,action,volume,price,comment from fx_top.mt5_trade_log
               where ts > now() - interval '20 hours' order by ts""")
for r in cur.fetchall(): print(r)
print("---signals")
cur.execute("""select created_at,type,action,symbol,entry,lot_size,ticket,ref from fx_top.mt5_signals
               where created_at > now() - interval '20 hours' order by created_at""")
for r in cur.fetchall(): print(r)
